#!/usr/bin/env python3
"""Trivet designer: two-sided, half-depth CNC slot patterns.

Slots are cut halfway through from the top, the wood is flipped, and slots are
cut halfway through from the back. Light shows wherever the two sets cross.

    python trivet.py                         one design, the same every time
    python trivet.py --seed random           a new design every time
    python trivet.py --pattern spiral        choose the pattern
    python trivet.py --count 12              twelve designs plus a gallery image
    python trivet.py --details FILE          make an earlier design again
    python trivet.py --adjust FILE --clearance 0.05    the same design, slightly changed
    python trivet.py --list                  describe the patterns
    python trivet.py --cutter 6mm --size 8   lengths are inches unless marked mm

Coordinates are inches, origin at the centre of the blank, y pointing down (as
in SVG). Both faces are held "as seen from the top"; a separate back file is
mirrored on export because the wood has been turned over by then.
"""
import argparse
import copy
import hashlib
import html
import json
import math
import random
import re
import sys
from pathlib import Path

import numpy as np
import shapely
from PIL import Image, ImageDraw, ImageFont
from shapely import affinity
from shapely.geometry import LineString, MultiLineString, Point, Polygon, box
from shapely.ops import substring, unary_union

TAU = 2 * math.pi
UNITS = 72          # SVG user units per inch, as in the sample files
STEP = 0.04         # spacing of points along curved centrelines, inches
SEED = 83705        # used when --seed is not given; made most of the gallery
TOL = 0.0008        # how closely exported arcs follow the geometry, inches


class Spec:
    """Everything fixed by the wood and the machine."""

    def __init__(self, blank="square", size=7.0, cutter=0.25, clearance=0.03,
                 web=None, margin=0.3, thickness=0.5):
        self.blank, self.size, self.cutter = blank, size, cutter
        self.clearance, self.margin, self.thickness = clearance, margin, thickness
        self.web = cutter if web is None else web
        self.slot = cutter + clearance
        self.pitch = self.slot + self.web + 0.004   # closest centreline spacing
        self.shortest = 2.4 * self.slot             # shorter leftovers look like mistakes
        self.reach = size * 0.85                    # covers the blank at any angle
        self.outline = self._outline()
        self.field = self.outline.buffer(-margin, join_style=2)
        shapely.prepare(self.field)
        self.centre_field = self.outline.buffer(-(margin + self.slot / 2), quad_segs=32)
        # angle that maps the blank onto itself when the wood is turned
        self.turn = 60 if blank == "hexagon" else 90

    def _outline(self):
        s = self.size
        if self.blank == "circle":
            return Point(0, 0).buffer(s / 2, quad_segs=64)
        if self.blank == "square":
            r = min(0.5, s / 8)
            return box(-s / 2 + r, -s / 2 + r, s / 2 - r, s / 2 - r).buffer(r, quad_segs=32)
        c = s / math.sqrt(3)     # size is measured across the flats
        return Polygon([(c * math.cos(TAU * i / 6), c * math.sin(TAU * i / 6)) for i in range(6)])


# --------------------------------------------------------------------------
# Patterns. Each returns centrelines that overrun the blank, most important
# first; layout() trims them to the blank and to each other.
# --------------------------------------------------------------------------
PATTERNS = {}


def pattern(modes, blanks=("square", "circle", "hexagon")):
    def add(fn):
        PATTERNS[fn.__name__] = dict(fn=fn, modes=modes, blanks=blanks, doc=fn.__doc__)
        return fn
    return add


def polar(points, cx=0.0, cy=0.0):
    return [(cx + r * math.cos(a), cy + r * math.sin(a)) for r, a in points]


def rotated(lines, degrees):
    return [affinity.rotate(ln, degrees, origin=(0, 0)) for ln in lines]


def stack(sp, profile, spacing, phase):
    """Repeat the curve y = profile(x) down the blank."""
    xs = np.arange(-sp.reach, sp.reach + STEP, STEP)
    ys = profile(xs)
    ys = ys - (ys.max() + ys.min()) / 2
    n = int(sp.reach / spacing) + 2
    return [LineString(np.column_stack([xs, ys + (k + phase) * spacing])) for k in range(-n, n + 1)]


def broken_ring(ring, starts, gap):
    """Open a closed ring at the given fractions so no slot is a full loop."""
    total = ring.length
    cuts = sorted((s % 1) * total for s in starts)
    pts = shapely.get_coordinates(ring)
    corners = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(pts, axis=0).T))])[:-1]
    corners = np.concatenate([corners, corners + total])
    out = []
    for a, b in zip(cuts, cuts[1:] + [cuts[0] + total]):
        a, b = a + gap / 2, b - gap / 2
        if b - a >= gap:
            inside = corners[(corners > a + 1e-6) & (corners < b - 1e-6)]
            at = np.concatenate([[a], inside, [b]]) % total
            out.append(LineString(shapely.line_interpolate_point(ring, at)))
    return out


@pattern(("flip", "two"))
def bars(sp, rng):
    """Straight parallel slots that cross at an angle."""
    spacing = sp.pitch * rng.uniform(1.0, 1.35)
    lines = stack(sp, lambda x: 0 * x, spacing, rng.choice((0, 0.5)))
    return rotated(lines, rng.choice((30, 45, 60, rng.uniform(20, 70)))), {"spacing": spacing}


@pattern(("rotate", "two"))
def zigzag(sp, rng):
    """Rows of lightning-bolt slots."""
    slope = rng.uniform(0.55, 1.0)
    spacing = sp.pitch * math.hypot(1, slope) * rng.uniform(1.0, 1.25)
    half = rng.choice((spacing / 2, spacing, rng.uniform(0.45, 1.1)))
    half = max(half, 1.3 * sp.slot)

    # built from exact corner points so the bends stay crisp
    n, m = int(sp.reach / half) + 2, int(sp.reach / spacing) + 2
    shift, phase = rng.choice((0, 0.5)), rng.choice((0, 0.5))
    lines = [LineString([((i + shift) * half, (k + phase) * spacing + (0.5 if i % 2 else -0.5) * slope * half)
                         for i in range(-n, n + 1)]) for k in range(-m, m + 1)]
    return lines, {"spacing": spacing, "leg": half * math.hypot(1, slope), "slope": slope}


@pattern(("rotate", "two"))
def waves(sp, rng):
    """Rows of smooth sine waves."""
    slope = rng.uniform(0.45, 1.0)
    length = rng.uniform(max(1.2, 8 * slope * sp.slot / 2), 3.4)
    amp = slope * length / TAU
    phase = rng.choice((0, math.pi / 2))
    spacing = sp.pitch * math.hypot(1, slope) * rng.uniform(1.0, 1.2)
    return (stack(sp, lambda x: amp * np.sin(TAU * x / length + phase), spacing, rng.choice((0, 0.5))),
            {"spacing": spacing, "wavelength": length, "slope": slope})


@pattern(("rotate", "two"))
def flow(sp, rng):
    """Abstract, irregular rolling curves; no two alike."""
    parts = [(rng.uniform(0.15, 0.5), rng.uniform(1.6, 6.0), rng.uniform(0, TAU)) for _ in range(3)]

    def profile(x):
        return sum(s * w / TAU * np.sin(TAU * x / w + p) for s, w, p in parts)
    xs = np.arange(-sp.reach, sp.reach, STEP)
    slope = float(np.abs(np.gradient(profile(xs), xs)).max())
    spacing = sp.pitch * math.hypot(1, slope) * rng.uniform(1.0, 1.1)
    return (rotated(stack(sp, profile, spacing, rng.random()), rng.uniform(-15, 15)),
            {"spacing": spacing, "slope": slope})


@pattern(("flip", "two"), ("circle", "hexagon", "square"))
def pinwheel(sp, rng):
    """Curved arms sweeping out from the centre."""
    n = rng.randint(7, 14)
    twist = rng.uniform(0.9, 2.6)
    power = rng.uniform(0.6, 1.3)
    r0 = n * sp.pitch / TAU * rng.uniform(1.02, 1.35)
    r1 = sp.reach

    def arm(start, base):
        rs = np.linspace(r0 + start, r1, 220)
        span = sp.size / 2 - r0
        return LineString(polar((r, base + twist * ((r - r0) / span) ** power) for r in rs))
    lines = [arm(0, TAU * k / n) for k in range(n)]
    # shorter arms fill the widening gaps; layout() trims them back to fit
    lines += [arm(0, TAU * (k + 0.5) / n) for k in range(n)]
    return lines, {"arms": n, "twist_degrees": math.degrees(twist), "centre": r0}


@pattern(("flip", "two"), ("circle", "hexagon", "square"))
def spiral(sp, rng):
    """One or more coils winding out from the centre."""
    if sp.blank == "hexagon":
        return six_arms(sp, rng)
    arms = rng.randint(1, 5)
    spacing = sp.pitch * rng.uniform(1.0, 1.3) * (1 + 0.012 * arms ** 2)
    r0 = max(sp.pitch * 0.75, arms * sp.pitch / TAU * 1.15)
    lines = []
    for k in range(arms):
        pts, a, r = [], 0.0, r0
        while r < sp.reach:
            pts.append((r, a + TAU * k / arms))
            a += STEP / r
            r = r0 + arms * spacing * a / TAU
        lines.append(LineString(polar(pts)))
    return lines, {"arms": arms, "spacing": spacing}


def six_arms(sp, rng, sharp=None):
    """Spiral with an arm for each corner of a hexagon: any other number leaves corners dark.

    The coils are round, or with `sharp` they follow a hexagon with rounded
    corners; higher gives tighter corners.
    """
    arms = 6
    spacing = sp.pitch * rng.uniform(1.3, 1.75)
    phase = rng.uniform(0, TAU / arms)
    r0 = max(sp.pitch * 0.75, arms * sp.pitch / TAU * 1.15)
    lines = []
    for k in range(arms):
        pts, a, r, flat = [], 0.0, r0, r0      # flat: distance out to the coil's flat sides
        while r < sp.reach and flat < sp.size * 0.75:
            at = a + phase + TAU * k / arms
            r = flat
            if sharp:
                r *= sum(abs(math.cos(at - math.radians(d))) ** sharp for d in (30, 90, 150)) ** (-1 / sharp)
            pts.append((r, at))
            a += STEP / r
            flat = r0 + arms * spacing * a / TAU
        lines.append(LineString(polar(pts)))
    return lines, {"arms": arms, "spacing": spacing, "phase": phase}


@pattern(("flip", "two"), ("hexagon",))
def hexspiral(sp, rng):
    """Six coils that wind out in the shape of a hexagon."""
    sharp = rng.uniform(6, 20)
    lines, params = six_arms(sp, rng, sharp)
    # a separate back must keep its sides along the blank's
    return lines, dict(params, sharpness=sharp, turn=rng.choice((60, 120, 180)))


@pattern(("flip", "rotate", "two"))
def ripple(sp, rng):
    """Rings spreading from an off-centre point, like a stone in water."""
    spacing = sp.pitch * rng.uniform(1.0, 1.3)
    d, a = sp.size * rng.uniform(0.2, 0.75), rng.choice((0, 0, math.pi / 4, rng.uniform(0, TAU)))
    cx, cy = d * math.cos(a), d * math.sin(a)
    lines, r, k = [], spacing * rng.uniform(0.6, 1.0), 0
    while r < d + sp.reach:
        # start at the far side: if a ring leaves the blank at all, it does so there
        ring = LineString(polar(((r, a + t) for t in np.linspace(0, TAU, max(60, int(TAU * r / STEP)))), cx, cy))
        if ring.within(sp.centre_field):
            lines += broken_ring(ring, (0.5 * (k % 2),), sp.pitch)
        else:
            lines.append(ring)
        r += spacing
        k += 1
    return lines, {"spacing": spacing, "source_offset": d}


@pattern(("two",), ("circle", "hexagon"))
def boxes(sp, rng):
    """Nested triangles, squares or hexagons, turned against each other."""
    sides = {"square": 4, "hexagon": rng.choice((3, 6)), "circle": rng.choice((3, 4, 6))}[sp.blank]
    spacing = sp.pitch * rng.uniform(1.0, 1.25)
    at_corner = rng.random() < 0.5
    # the smallest ring whose sides are still worth cutting
    apothem = (sp.pitch + sp.shortest) / (2 * math.tan(math.pi / sides)) * rng.uniform(1.02, 1.3)
    breaks = rng.choice([b for b in (1, 2, 3, 4, 6) if sides % b == 0])
    lines, core, k = [], apothem - sp.pitch, 0
    if 2 * core >= sp.shortest:
        lines.append(LineString([(-core, 0), (core, 0)]))
    while apothem < sp.reach:
        r = apothem / math.cos(math.pi / sides)
        ring = LineString(polar((r, TAU * (i + 0.5) / sides) for i in range(sides + 1)))
        shift = 0 if at_corner else 0.5 / sides
        turn = (k % sides) / sides      # step the breaks around from ring to ring
        lines += broken_ring(ring, [i / breaks + shift + turn for i in range(breaks)], sp.pitch)
        apothem += spacing
        k += 1
    return lines, {"sides": sides, "spacing": spacing, "turn": 180 / sides}


@pattern(("rotate", "two"))
def chevron(sp, rng):
    """Nested arrowheads."""
    slope = rng.uniform(0.5, 1.0)
    spacing = sp.pitch * math.hypot(1, slope) * rng.uniform(1.0, 1.2)
    n, x = int(2 * sp.reach / spacing) + 2, sp.reach
    phase = rng.random()
    lines = [LineString([(-x, y + slope * x), (0, y), (x, y + slope * x)])
             for y in ((k + phase) * spacing for k in range(-n, n + 1))]
    return lines, {"spacing": spacing, "slope": slope}


@pattern(("flip", "rotate", "two"))
def cube(sp, rng):
    """Wedges of straight slots around the centre, like a tumbling block."""
    k = {"square": 4, "hexagon": 3, "circle": rng.choice((3, 4, 6))}[sp.blank]
    wedge = TAU / k
    spacing = sp.pitch * rng.uniform(1.0, 1.25) / math.sin(wedge)
    base = rng.choice((0, wedge / 2)) if sp.blank == "circle" else 0
    lines = []
    for i in range(k):
        a, b = base + i * wedge, base + (i + 1) * wedge
        u, v = (math.cos(a), math.sin(a)), (math.cos(b), math.sin(b))
        # a line in this wedge must also clear the first line of the next one
        start = max(0.0, sp.pitch / math.sin(wedge) - spacing / 2) + 0.01
        for j in range(int(2 * sp.reach / spacing) + 1):
            t = (j + 0.5) * spacing
            lines.append(LineString([(t * v[0] + s * u[0], t * v[1] + s * u[1]) for s in (start, 2 * sp.reach)]))
    return lines, {"wedges": k, "spacing": spacing}


@pattern(("flip", "rotate", "two"), ("square",))
def basket(sp, rng):
    """Blocks of short slots alternating direction, like woven cane."""
    # whole blocks fill the usable width exactly, so none are cut off
    width = sp.size - 2 * sp.margin + sp.web
    fits = [(n, b) for n in (3, 4, 5) for b in range(3, 40) if 1 <= width / (n * b) / sp.pitch <= 1.4]
    n, blocks = rng.choice(fits or [(3, max(3, int(width / (3 * sp.pitch))))])
    spacing = max(sp.pitch, width / (n * blocks))
    cell, shift = n * spacing, 0 if blocks % 2 else 0.5
    half = (cell - sp.pitch) / 2
    m = int(sp.reach / cell) + 2
    lines = []
    for i in range(-m, m + 1):
        for j in range(-m, m + 1):
            cx, cy = (i + shift) * cell, (j + shift) * cell
            for q in range(n):
                o = (q - (n - 1) / 2) * spacing
                if (i + j) % 2:
                    lines.append(LineString([(cx - half, cy + o), (cx + half, cy + o)]))
                else:
                    lines.append(LineString([(cx + o, cy - half), (cx + o, cy + half)]))
    return lines, {"slots_per_block": n, "spacing": spacing}


# --------------------------------------------------------------------------
# From centrelines to a checked two-sided design
# --------------------------------------------------------------------------
def pieces(geom):
    if isinstance(geom, LineString):
        return [] if geom.is_empty else [geom]
    if isinstance(geom, MultiLineString) or hasattr(geom, "geoms"):
        return [p for g in geom.geoms for p in pieces(g)]
    return []


def layout(sp, lines):
    """Trim centrelines to the blank and to each other."""
    kept, tree = [], []
    for ln in lines:
        for part in pieces(ln.intersection(sp.centre_field)):
            near = [z for z in tree if z.intersects(part)]
            if near:
                part = part.difference(unary_union(near))
            for bit in pieces(part):
                if bit.length >= sp.shortest:
                    kept.append(bit)
                    tree.append(bit.buffer(sp.pitch, quad_segs=12))
    return kept


def widen(sp, lines):
    return [ln.buffer(sp.slot / 2, quad_segs=24) for ln in lines]


def crossings(top, back):
    """Every meeting of the two faces: (top path, distance along, back path, distance along)."""
    tree, out = shapely.STRtree(back), []
    for i, a in enumerate(top):
        for j in tree.query(a, predicate="intersects"):
            b = back[j]
            hit = a.intersection(b)
            for g in getattr(hit, "geoms", [hit]):
                # where paths run together, both ends of the shared stretch count
                for c in {g.coords[0], g.coords[-1]}:
                    out.append((i, a.project(Point(c)), int(j), b.project(Point(c))))
    return out


def end_on_crossings(sp, top, back, same_file):
    """Shorten paths so that every end sits on the centreline of an opposite path.

    Both faces use the same slot width, so that is exactly when the whole
    rounded end shows through. Shortening one path can take away a crossing
    another relied on, so repeat until nothing changes. With one file for both
    faces, path k on the top and path k on the back are kept identical.
    """
    meets = crossings(top, back)
    shortest = 1.8 * sp.slot
    while True:
        spans = ({}, {})
        for i, s, j, t in meets:
            for side, k, d in ((0, i, s), (1, j, t)):
                for face in ((0, 1) if same_file else (side,)):
                    lo, hi = spans[face].get(k, (d, d))
                    spans[face][k] = (min(lo, d), max(hi, d))
        good = [{k: v for k, v in f.items() if v[1] - v[0] >= shortest} for f in spans]
        left = [m for m in meets if m[0] in good[0] and m[2] in good[1]]
        if len(left) == len(meets):
            break
        meets = left
    return tuple([substring(lines[k], *f[k]) for k in sorted(f)] for lines, f in zip((top, back), good))


def hidden_ends(top, back):
    """Number of path ends that do not show completely through."""
    count = 0
    for lines, others in ((top, back), (back, top)):
        other = unary_union(others)
        count += sum(Point(c).distance(other) > 1e-5 for ln in lines for c in (ln.coords[0], ln.coords[-1]))
    return count


def doubles_back(sp, line):
    """True if a slot passes too close to itself (tight coil or sharp bend)."""
    n = max(2, int(line.length / 0.07))
    d = np.linspace(0, line.length, n)
    p = shapely.get_coordinates(shapely.line_interpolate_point(line, d))
    dist = np.hypot(p[:, None, 0] - p[None, :, 0], p[:, None, 1] - p[None, :, 1])
    apart = np.abs(d[:, None] - d[None, :]) > 1.7 * sp.pitch
    return bool((apart & (dist < sp.pitch - 0.006)).any())


def move(polys, matrix):
    a, b, c, d = matrix
    return [affinity.affine_transform(p, (a, b, c, d, 0, 0)) for p in polys]


MIRROR = (-1, 0, 0, 1)


def back_from_same_file(sp, polys, mode):
    """The back of a "flip" or "rotate" design, as seen from the top.

    It is the top as it would land if the wood were flipped left-to-right and, for
    "rotate", turned clockwise by sp.turn. The user only ever flips: save() builds
    the turn into the back file.
    """
    if mode == "rotate":
        polys = [affinity.rotate(p, -sp.turn, origin=(0, 0)) for p in polys]
    return move(polys, MIRROR)


def min_web(polys):
    tree = shapely.STRtree(polys)
    best = math.inf
    for i, p in enumerate(polys):
        for j in tree.query(p, predicate="dwithin", distance=1.0):
            if j > i:
                best = min(best, p.distance(polys[j]))
    return best


def solid_parts(geom):
    return [g for g in getattr(geom, "geoms", [geom]) if g.geom_type == "Polygon" and g.area > 1e-6]


def one_piece(sp, top, back, cutter):
    """Check that all remaining wood is joined through both layers."""
    a, b = (solid_parts(sp.outline.difference(unary_union(x))) for x in (top, back))
    seen, todo = {(0, 0)}, [(0, 0)]
    layers = (a, b)
    while todo:
        side, i = todo.pop()
        for j, other in enumerate(layers[1 - side]):
            if (1 - side, j) not in seen:
                # the glue area must be more than a point contact
                if layers[side][i].intersection(other).buffer(-cutter / 4).area > 0:
                    seen.add((1 - side, j))
                    todo.append((1 - side, j))
    return len(seen) == len(a) + len(b)


def measure(sp, top, back):
    """Numbers describing strength, coverage and how the light is spread."""
    t, b = unary_union(top), unary_union(back)
    windows = [w for w in solid_parts(t.intersection(b))]
    speck = 0.12 * sp.slot ** 2
    clear = [w for w in windows if w.area >= speck]
    x0, y0, x1, y1 = sp.outline.bounds
    step = sp.size / 64
    gx, gy = np.meshgrid(np.arange(x0, x1, step), np.arange(y0, y1, step))
    inside = shapely.contains_xy(sp.field, gx, gy)
    pts = shapely.points(gx[inside], gy[inside])
    light = shapely.union_all(clear) if clear else Point(99, 99)
    shapely.prepare(light)

    def widest_gap(shapes):
        """Diameter of the largest disc that touches none of the shapes."""
        if not shapes:
            return 99.0
        # nearest edge point is enough: spots inside a slot are never the farthest
        edges = shapely.get_coordinates(shapely.segmentize([p.exterior for p in shapes], 0.08))
        edges = np.unique(np.round(edges / 0.04), axis=0) * 0.04
        tree = shapely.STRtree(shapely.points(edges))
        return 2 * float(tree.query_nearest(pts, return_distance=True, all_matches=False)[1].max())

    # local brightness: share of open area near each spot
    openness = np.zeros(gx.shape)
    openness[inside] = shapely.contains_xy(light, gx[inside], gy[inside])
    h, w = gx.shape
    yy, xx = np.ogrid[:2 * h, :2 * w]
    yy, xx = np.minimum(yy, 2 * h - yy), np.minimum(xx, 2 * w - xx)
    disc = (yy ** 2 + xx ** 2 <= (0.17 * sp.size / step) ** 2).astype(float)

    def blur(m):
        big = np.zeros((2 * h, 2 * w))
        big[:h, :w] = m
        return np.fft.irfft2(np.fft.rfft2(big) * np.fft.rfft2(disc), s=big.shape)[:h, :w]
    local = (blur(openness) / np.maximum(blur(inside.astype(float)), 1))[inside]
    centre = shapely.get_coordinates(light.centroid)[0]
    return dict(
        web=min(min_web(top), min_web(back)),
        cut_share=(t.area + b.area) / 2 / sp.outline.area,
        largest_uncut=max(widest_gap(top), widest_gap(back)),
        windows=len(clear),
        specks=len(windows) - len(clear),
        open_share=light.area / sp.outline.area,
        largest_dark=widest_gap(clear),
        longest_window=max((math.hypot(w.bounds[2] - w.bounds[0], w.bounds[3] - w.bounds[1]) for w in clear), default=0),
        unevenness=float(local.std() / max(local.mean(), 1e-9)),
        off_centre=float(math.hypot(*centre)),
    )


def problems(sp, m):
    """Rules every design must meet. Limits are calibrated on the sample trivets."""
    out = []
    if m["hidden_ends"]:
        out.append("a path end does not show through")
    if m["web"] < sp.web - 1e-3:
        out.append("web too thin")
    if m["largest_uncut"] > max(0.23 * sp.size, 3 * sp.pitch):
        out.append("large uncut area")
    if m["largest_dark"] > max(0.30 * sp.size, 4 * sp.pitch):
        out.append("large area with no light")
    if m["windows"] < 24:
        out.append("too few openings")
    if not 0.05 <= m["open_share"] <= 0.24:
        out.append("too little or too much light")
    if m["longest_window"] > 0.22 * sp.size:
        out.append("openings too long")
    if m["off_centre"] > 0.045 * sp.size:
        out.append("light is lopsided")
    if m["unevenness"] > 0.5:
        out.append("light is patchy")
    return out


def score(sp, m):
    """0-100, higher is better balanced."""
    s = 100
    s -= 70 * m["unevenness"]
    s -= 90 * max(0, m["largest_dark"] / sp.size - 0.12)
    s -= 60 * max(0, m["largest_uncut"] / sp.size - 0.10)
    s -= 250 * m["off_centre"] / sp.size
    s -= 250 * max(0, 0.09 - m["open_share"])
    s -= 25 * m["specks"] / max(1, m["windows"])
    return max(0.0, s)


class Design:
    def __init__(self, sp, name, mode, top, back, params, metrics):
        self.sp, self.name, self.mode, self.params = sp, name, mode, params
        self.top, self.back, self.metrics = top, back, metrics
        self.score = score(sp, metrics)


def draw(sp, name, mode, rng):
    """Random choices only: raw centrelines for the top, for a separate back, and the parameters."""
    lines, params = PATTERNS[name]["fn"](sp, rng)
    other = None
    if mode == "two":
        turn = params.get("turn") or rng.choice((30, 45, 60, 90, 90, 120, 180))
        flip = rng.random() < 0.5
        other = rotated(lines, turn)
        if flip:
            other = [affinity.scale(ln, -1, 1, origin=(0, 0)) for ln in other]
        params = dict(params, back_turn=turn, back_mirrored=flip)
    return lines, other, params


def build(sp, name, mode, drawing):
    """Turn a drawing into a Design. Returns None if it would be too weak to use.

    Balance is not judged here; see problems().
    """
    lines, other, params = drawing
    top = layout(sp, lines)
    back = layout(sp, other) if mode == "two" else back_from_same_file(sp, top, mode)
    if not top or not back:
        return None
    top, back = end_on_crossings(sp, top, back, mode != "two")
    if min(len(top), len(back)) < 4 or any(doubles_back(sp, k) for k in top + back):
        return None
    hidden = hidden_ends(top, back)
    top, back = widen(sp, top), widen(sp, back)
    m = dict(measure(sp, top, back), hidden_ends=hidden)
    if hidden or m["web"] < sp.web - 1e-3:
        return None
    d = Design(sp, name, mode, top, back, params, m)
    d.drawing = drawing
    return d


def attempt(sp, name, mode, rng):
    """One random try. Returns a Design, or None if it breaks a rule."""
    state = rng.getstate()
    d = build(sp, name, mode, draw(sp, name, mode, rng))
    if d is None or problems(sp, d.metrics) or not one_piece(sp, d.top, d.back, sp.cutter):
        return None
    d.state = state      # lets adjust() repeat the same random choices
    return d


def crowded(sp, old_sp, drawing):
    """True if slots at their old positions are too close together for the new sizes."""
    def cut_length(pitch):
        trial = copy.copy(sp)
        trial.pitch = pitch
        return sum(k.length for ls in drawing[:2] if ls for k in layout(trial, ls))
    if sp.pitch <= old_sp.pitch:
        return False
    return cut_length(sp.pitch) < 0.97 * cut_length(old_sp.pitch)


def adjust(old, sp):
    """Rebuild a design for a slightly different Spec, changing as little as possible.

    Returns (design, moved, warnings). First choice is to leave every slot where
    it is; if they would be too close, repeat the same random choices so the
    pattern spaces itself for the new sizes. A design that is sound but less
    balanced is allowed, with warnings, since the change was asked for.
    """
    rng = random.Random()
    rng.setstate(old.state)
    options = [] if crowded(sp, old.sp, old.drawing) else [(old.drawing, False)]
    options.append((draw(sp, old.name, old.mode, rng), True))
    found = []
    for drawing, moved in options:
        d = build(sp, old.name, old.mode, drawing)
        if d and one_piece(sp, d.top, d.back, sp.cutter):
            found.append((d, moved, problems(sp, d.metrics)))
    if not found:
        raise ValueError("this design can't be adjusted that far and stay strong enough. "
                         "Nothing was saved. Try a smaller change.")
    return min(found, key=lambda f: bool(f[2]))      # first one without warnings, else the first


def create(sp, name, mode, rng, tries):
    """Best of many random tries, searching longer if nothing passes the rules."""
    modes = PATTERNS[name]["modes"] if mode == "auto" else (mode,)
    best = None
    for i in range(tries * 5):
        if best and i >= tries:
            break
        d = attempt(sp, name, rng.choice(modes), rng)
        if d and (best is None or d.score > best.score):
            best = d
    return best


# --------------------------------------------------------------------------
# SVG
# --------------------------------------------------------------------------
def circle_through(a, b, c):
    d = 2 * (a[0] * (b[1] - c[1]) + b[0] * (c[1] - a[1]) + c[0] * (a[1] - b[1]))
    if abs(d) < 1e-12:
        return None
    sa, sb, sc = (p[0] ** 2 + p[1] ** 2 for p in (a, b, c))
    x = (sa * (b[1] - c[1]) + sb * (c[1] - a[1]) + sc * (a[1] - b[1])) / d
    y = (sa * (c[0] - b[0]) + sb * (a[0] - c[0]) + sc * (b[0] - a[0])) / d
    return x, y, math.hypot(a[0] - x, a[1] - y)


def fit(pts, i, j):
    """Line or arc that follows pts[i..j] within TOL, else None."""
    a, b = pts[i], pts[j]
    if j == i + 1:
        return "L", b
    run = pts[i:j + 1]
    chord = b - a
    size = math.hypot(*chord)
    if size < 1e-9:
        return None
    off = (run[:, 0] - a[0]) * chord[1] - (run[:, 1] - a[1]) * chord[0]
    if np.abs(off).max() / size < TOL / 4:
        return "L", b
    c = circle_through(a, pts[(i + j) // 2], b)
    if c is None or c[2] > 60:
        return None
    x, y, r = c
    mids = (run[1:] + run[:-1]) / 2
    for q in (run, mids):
        if np.abs(np.hypot(q[:, 0] - x, q[:, 1] - y) - r).max() > TOL:
            return None
    turn = np.diff(np.unwrap(np.arctan2(run[:, 1] - y, run[:, 0] - x)))
    if not (np.all(turn > 0) or np.all(turn < 0)) or abs(turn.sum()) > 3.0:
        return None
    return "A", b, r, int(turn.sum() > 0)


def outline_commands(poly):
    """Closed outline as straight lines and true arcs."""
    pts = np.array(poly.exterior.coords)[:-1]
    keep = np.hypot(*(pts - np.roll(pts, 1, axis=0)).T) > 1e-6
    pts = pts[keep]
    lengths = np.hypot(*(np.roll(pts, -1, axis=0) - pts).T)
    pts = np.roll(pts, -int(lengths.argmax()), axis=0)
    pts = np.vstack([pts, pts[:1]])
    out, i, last = [("M", pts[0])], 0, len(pts) - 1
    while i < last:
        good, hop = (i + 1, fit(pts, i, i + 1)), 2
        while i + hop <= last:
            f = fit(pts, i, i + hop)
            if f is None and hop > 3:
                break
            if f:
                good = (i + hop, f)
            hop += 1
        out.append(good[1])
        i = good[0]
    return out


def path_data(poly, w, h):
    def xy(p):
        return "%.4f,%.4f" % ((p[0] + w / 2) * UNITS, (p[1] + h / 2) * UNITS)
    bits = []
    for c in outline_commands(poly):
        if c[0] == "A":
            bits.append("A%.4f,%.4f 0 0 %d %s" % (c[2] * UNITS, c[2] * UNITS, c[3], xy(c[1])))
        else:
            bits.append(c[0] + xy(c[1]))
    return " ".join(bits) + " Z"


PIN = 0.25           # guide pin diameter; the shank of a 1/4 in cutter works
HOLE = 0.252         # hole diameter: a snug fit on the pin
INTO_BASE = 0.25     # how far the holes go into the scrap board underneath
HOLE_TO_END = 0.25   # least wood beyond a hole
GUIDE = 'shaper:cutType="guide" fill="none" stroke="#0068FF" stroke-width="0.5"'
HOLE_LOOK = ' fill="#FFFFFF" stroke="#000000" stroke-width="0.5"'

EXTRA_DEPTH = 0.01   # every cut goes this much deeper than needed, in case the wood is thick


def cut_depth(sp):
    """Depth of the slots, from each side."""
    return sp.thickness / 2 + EXTRA_DEPTH


def outline_depth(sp):
    """The outline and the bounding box are each cut once, right through."""
    return sp.thickness + EXTRA_DEPTH


def hole_depth(sp):
    """The pin holes go through the wood and into the scrap board."""
    return sp.thickness + INTO_BASE


def pin_board(wide, high, cutter):
    """The board for finished pieces this wide and high in all: the pin holes'
    distance from its middle, and its size, rounded up to 1/8 in."""
    gap = 2 * cutter
    pin = wide / 2 + gap + HOLE / 2
    return pin, [math.ceil(v * 8 - 1e-6) / 8 for v in (2 * (pin + HOLE / 2 + HOLE_TO_END), high + 2 * gap)]


def pin_holes(settings, pin, w, h):
    """The two pin holes as SVG, on the centre line."""
    r = HOLE / 2 * UNITS
    ends = [((w / 2 + x) * UNITS - r, (w / 2 + x) * UNITS + r) for x in (-pin, pin)]
    return ['<g id="pins">'] + [
        '<path %s d="M%.4f,%.4f A%.4f,%.4f 0 0 1 %.4f,%.4f A%.4f,%.4f 0 0 1 %.4f,%.4f Z"/>'
        % (settings, x0, h / 2 * UNITS, r, r, x1, h / 2 * UNITS, r, r, x0, h / 2 * UNITS) for x0, x1 in ends] + ["</g>"]


def shaper_cut(kind, depth, cutter):
    """Shaper Origin settings for one path, written the way Shaper Studio exports them."""
    return ('shaper:cutType="%s" shaper:cutDepth="%.4fmm" shaper:cutOffset="0in" shaper:toolDia="%.6gin"'
            % (kind, depth * 25.4, cutter))


def svg_file(path, w, h, title, rows):
    Path(path).write_text("\n".join([
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<svg xmlns="http://www.w3.org/2000/svg" '
        'xmlns:shaper="http://www.shapertools.com/namespaces/shaper" version="1.1" '
        'width="%.4fin" height="%.4fin" viewBox="0 0 %.4f %.4f">' % (w, h, w * UNITS, h * UNITS),
        "<title>%s</title>" % title] + rows + ["</svg>", ""]))


def write_svg(path, sp, polys, title, side, pins):
    """The outline, the slots as pockets, and the bounding box.

    Without pins the box is the exact blank and both files hold the same things. With
    pins the box is the smallest board, and each file holds only what that side needs:
    the top has the pin holes, the back has the outline, and the holes as guides.
    """
    x0, y0, x1, y1 = sp.outline.bounds
    pin, (w, h) = pin_board(x1 - x0, y1 - y0, sp.cutter) if pins else (0, rough_blank(sp))
    # The colours mean the same as the cut types: black outside, grey pocket, blue
    # guide. The bounding box is an outside cut too, but isn't filled, because it
    # would hide the outline. On a square the outline does its job, so there it's a guide.
    def cut(kind, depth):
        return shaper_cut(kind, depth, sp.cutter)
    rows = []
    if side == "back" or not pins:
        rows += ['<g id="outline"><path %s fill="#000000" d="%s"/></g>'
                 % (cut("outside", outline_depth(sp)), path_data(sp.outline, w, h))]
    rows += ['<g id="slots" fill="#7F7F7F">']
    rows += ['<path %s d="%s"/>' % (cut("pocket", cut_depth(sp)), path_data(p, w, h))
             for p in polys] + ["</g>"]
    if pins:
        rows += pin_holes(cut("inside", hole_depth(sp)) + HOLE_LOOK if side == "top" else GUIDE, pin, w, h)
    box = (GUIDE if pins or sp.blank == "square" else
           cut("outside", outline_depth(sp)) + ' fill="none" stroke="#000000" stroke-width="0.5"')
    rows += ['<g id="blank"><path %s '
             'd="M0,0 L%.4f,0 L%.4f,%.4f L0,%.4f Z"/></g>'
             % (box, w * UNITS, w * UNITS, h * UNITS, h * UNITS)]
    svg_file(path, w, h, title, rows)


# --------------------------------------------------------------------------
# Pictures
# --------------------------------------------------------------------------
SS = 2   # supersampling


def font(px):
    for f in ("/System/Library/Fonts/Helvetica.ttc", "DejaVuSans.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(f, px)
        except OSError:
            pass
    return ImageFont.load_default()


def mask(px, scale, polys, squash=1.0, spin=0.0):
    im = Image.new("L", (px, px), 0)
    d = ImageDraw.Draw(im)
    c, s = math.cos(spin), math.sin(spin)
    for p in polys:
        q = np.array(p.exterior.coords)
        x, y = q[:, 0] * c - q[:, 1] * s, (q[:, 0] * s + q[:, 1] * c) * squash
        d.polygon(list(zip(px / 2 + x * scale, px / 2 + y * scale)), fill=255)
    return np.array(im) > 127


def wood(px, tone=(205, 165, 115), seed=3):
    r = np.random.RandomState(seed)
    rows = np.zeros((px, px))
    for cells, amount in ((14, 0.05), (60, 0.05), (240, 0.06)):
        small = Image.fromarray(r.rand(cells, 5).astype("float32"))
        rows += (np.array(small.resize((px, px), Image.BICUBIC)) - 0.5) * amount * 2
    return np.clip(np.array(tone)[None, None] * (1 + rows[..., None]), 0, 255)


def finish(img):
    im = Image.fromarray(np.clip(img, 0, 255).astype("uint8"))
    return im.resize((im.width // SS, im.height // SS), Image.LANCZOS)


def face_view(sp, near, far, size, background=(236, 236, 232)):
    """Straight-on view of one face; the opening shows the background."""
    px = size * SS
    scale = px * 0.92 / max(sp.outline.bounds[2] - sp.outline.bounds[0], sp.size)
    body, n, f = (mask(px, scale, x) for x in ([sp.outline], near, far))
    grain = wood(px)
    img = np.empty((px, px, 3))
    img[:] = background
    img[body] = grain[body]
    floor = body & n
    img[floor] = grain[floor] * 0.52
    drop = int(0.07 * scale)       # shadow cast by the upper edge onto the slot floor
    shade = floor & ~np.roll(np.roll(n, drop, 0), drop, 1)
    img[shade] = grain[shade] * 0.34
    img[n & f] = background
    return finish(img)


def light_view(sp, top, back, size):
    """The piece held up to a window."""
    px = size * SS
    scale = px * 0.92 / max(sp.outline.bounds[2] - sp.outline.bounds[0], sp.size)
    body, t, b = (mask(px, scale, x) for x in ([sp.outline], top, back))
    img = np.empty((px, px, 3))
    img[:] = (250, 236, 200)
    img[body] = (52, 38, 28)
    img[t | b] = (88, 64, 44)
    img[t & b] = (255, 226, 140)
    return finish(img)


def tilt_view(sp, top, back, size, clear=False):
    """Three-quarter view built by stacking thin slices; `clear` leaves out the background."""
    px = size * SS
    scale = px * 0.88 / (1.05 * max(sp.size, sp.outline.bounds[2] - sp.outline.bounds[0]))
    if sp.blank == "square":
        scale *= 0.84
    squash, spin = 0.84, math.radians(20)
    body, t, b = (mask(px, scale, x, squash, spin) for x in ([sp.outline], top, back))
    grain = wood(px)
    img = np.empty((px, px, 3))
    img[:] = (240, 241, 240)
    rise = max(8, int(sp.thickness * scale * math.sqrt(1 - squash ** 2)))
    sh = Image.fromarray((body * 255).astype("uint8")).resize((px // 16, px // 16), Image.BILINEAR)
    sh = np.array(sh.resize((px, px), Image.BICUBIC)) / 255.0
    shadow = 0.16 * np.roll(np.roll(sh, rise // 2 + 6 * SS, 0), 5 * SS, 1)
    img *= (1 - shadow)[..., None]
    solid = np.zeros((px, px), bool)
    lower, upper = body & ~b, body & ~t
    for z in range(rise + 1):
        layer = lower if z < rise / 2 else upper
        # the face of each half is lit; the slices under it form the walls
        lit = 0.62 if z == math.ceil(rise / 2) - 1 else 1.0 if z == rise else 0.40 + 0.16 * z / rise
        m = np.roll(layer, rise // 2 - z, 0)
        img[m] = np.roll(grain, rise // 2 - z, 0)[m] * lit
        solid |= m
    if clear:       # the shadow becomes see-through black
        img[~solid] = 0
        img = np.dstack([img, 255 * np.where(solid, 1, shadow)])
    return finish(img)


def preview(d, path, label, size=640):
    sp = d.sp
    panels = [("Finished piece", tilt_view(sp, d.top, d.back, size)),
              ("Held up to the light", light_view(sp, d.top, d.back, size)),
              ("Top face", face_view(sp, d.top, d.back, size)),
              ("Back face, after flipping", face_view(sp, move(d.back, MIRROR), move(d.top, MIRROR), size))]
    pad, head = 24, 74
    im = Image.new("RGB", (2 * size + 3 * pad, 2 * (size + 40) + 2 * pad + head), "white")
    dr = ImageDraw.Draw(im)
    m = d.metrics
    dr.text((pad, 18), label, fill="#222222", font=font(28))
    dr.text((pad, 50), "%g in %s, %g in cutter, %d openings, %.0f%% open, thinnest web %.3f in"
            % (sp.size, sp.blank, round(sp.cutter, 4), m["windows"], 100 * m["open_share"], m["web"]),
            fill="#666666", font=font(17))
    for i, (name, pic) in enumerate(panels):
        x, y = pad + (i % 2) * (size + pad), head + pad + (i // 2) * (size + 40)
        im.paste(pic, (x, y))
        dr.text((x + 4, y + size + 6), name, fill="#444444", font=font(18))
    im.save(path)


def gallery(items, path, size=300):
    cols = min(4, max(1, len(items)))
    rows = math.ceil(len(items) / cols)
    im = Image.new("RGB", (cols * (size + 16) + 16, rows * (2 * size + 60) + 16), "white")
    dr = ImageDraw.Draw(im)
    for i, (label, d) in enumerate(items):
        x, y = 16 + (i % cols) * (size + 16), 16 + (i // cols) * (2 * size + 60)
        im.paste(tilt_view(d.sp, d.top, d.back, size), (x, y))
        im.paste(light_view(d.sp, d.top, d.back, size), (x, y + size + 4))
        dr.text((x + 4, y + 2 * size + 10), label, fill="#333333", font=font(17))
    im.save(path)


# --------------------------------------------------------------------------
# Command line
# --------------------------------------------------------------------------
def rough_blank(sp):
    """Width and height of the board to start with: the finished size, with nothing
    spare at the edges, rounded up to 1/8 in."""
    x0, y0, x1, y1 = sp.outline.bounds
    return [math.ceil(side * 8 - 1e-6) / 8 for side in (x1 - x0, y1 - y0)]


def wrapped(command, width=76):
    """Split a long command over several lines, so that it isn't cut off on paper."""
    lines = [""]
    for part in command.replace(" --", "\n--").split("\n"):
        if lines[-1] and len(lines[-1]) + len(part) > width:
            lines.append("   ")
        lines[-1] += (" " if lines[-1] else "") + part
    return " \\\n".join(lines)


PIN_IMPORTANT = [
    "- the **scrap board and the Shaper's workspace don't move** between the two sides, and",
    "- both files are placed at **exactly the same position**. They are the same size, with the pin holes in the same places."]


def pin_size(sp):
    return ("- **Pin holes:** %.4g in across, for two %.4g in guide pins, such as the shanks of two cutters. "
            "%.4g in deep: through the wood and %.4g in into the scrap board." % (HOLE, PIN, hole_depth(sp), INTO_BASE))


def pin_steps(name, row=False):
    """The steps for cutting over guide pins: one design, or a row made by combine.py."""
    return ["Fix the scrap board firmly to the bench. Tape the wood down on top of it; **moderate taping** is enough for the top cut, "
            "because nothing is cut free yet.",
            "Place `%s_top.svg` on the wood and note its position. The blue rectangle is the smallest board that works." % name,
            "Top: cut the two pin holes, then the slots as pockets. Don't cut %s out yet." % ("any trivets" if row else "the trivet"),
            "Lift the wood, leaving the scrap board where it is. Clean off the chips and put the two guide pins in the scrap board's holes. "
            "They should stick up above the wood, so that you can pull them out later.",
            "Flip the wood **%s, and press it down over the pins. "
            "This time tape it down **securely, with fresh tape under %s**, because %s will be cut free "
            "of the surrounding wood." % (("end for end**, left to right like turning a page", "every trivet", "the trivets")
                                          if row else ("left-to-right**, like turning a page", "the trivet", "it")),
            "**Take both pins out** before cutting. The tape holds the wood from here on.",
            "Place `%s_back.svg` at the position you noted. Check that its two blue circles are exactly on the pin holes." % name,
            "Back: cut all the slots as pockets.",
            "Cut the trivet outline%s last, right through." % ("s" if row else "")]


def how_to_cut(d, name, commands, note="", pins=False):
    """The cutting steps, as Markdown."""
    sp = d.sp
    x0, y0, x1, y1 = sp.outline.bounds
    square = sp.blank == "square"      # its own outline cuts the blank to size
    lines = ["# How to cut %s" % name, "",
             "## Make this design again", "", "```"] + [wrapped(c) for c in commands] + ["```", ""]
    if note:
        lines += [note, ""]
    # beside the lists, not above them, so that it all prints on one page
    lines += ['<img src="%s_3d.png" alt="%s" width="220" align="right">' % (name, name), "",
              "## Files", "",
              "- Top: `%s_top.svg`" % name,
              "- Back: `%s_back.svg` (already turned or mirrored to suit the flip)" % name,
              "", "## Sizes", ""]
    if pins:
        wide, high = pin_board(x1 - x0, y1 - y0, sp.cutter)[1]
        lines += ["- **Board:** at least %g in wide x %g in high x %g in thick, with a scrap board of the same size under it"
                  % (wide, high, sp.thickness)]
    else:
        wide, high = rough_blank(sp)
        lines += ["- **Blank (the bounding box):** rectangle, exactly %g in wide x %g in high x %g in thick"
                  % (wide, high, sp.thickness)]
    lines += ["- **Finished trivet:** %s, %.4g in wide x %.4g in high" % (sp.blank, x1 - x0, y1 - y0),
              "- **Cutter:** %.4g in. Slots are %.4g in wide, leaving %.4g in per side for the finish pass."
              % (sp.cutter, sp.slot, sp.clearance / 2) +
              (" It must reach %.4g in deep for the pin holes." % hole_depth(sp) if pins else "")]
    lines += [pin_size(sp)] if pins else []
    lines += ["- **Slot depth:** %.4g in from each side (half the thickness, plus %.4g in for uneven wood)"
              % (cut_depth(sp), EXTRA_DEPTH),
              "- **Outline%s depth:** %.4g in, right through the wood"
              % ("" if square or pins else " and bounding box", outline_depth(sp)),
              "", "## Important: the two sides only line up if", ""]
    if pins:
        lines += PIN_IMPORTANT
        steps = pin_steps(name)
    else:
        lines += ["- the blank is **perfectly rectangular** and **MUST be the exact size, or CUT TO THE EXACT SIZE "
                  "USING THE %s**, and" % ("OUTLINE" if square else "BOUNDING BOX"),
                  "- the design is **centred exactly on the blank**, for both sides."]
        steps = ["Top: cut the slots in `%s_top.svg` as pockets." % name,
                 "Before moving the wood, cut the outline of the trivet, right through. "
                 "The bounding box is only a guide." if square else
                 "Before moving the wood, cut out the bounding box (the outer rectangle), right through. "
                 "Skip this only if the blank is already the exact size.",
                 "Flip the wood **left-to-right**, like turning a page. Do not rotate it.",
                 "Find the exact centre of the blank, for example with the Shaper's probe and grid, "
                 "and centre the design on it.",
                 "Back: cut the slots in `%s_back.svg` as pockets." % name +
                 (" Do not cut the outline again." if square else "")]
        if not square:
            steps += ["Cut the outline of the trivet last, once, right through. Do not cut the bounding box again."]
    lines += ["", "## Steps", ""] + ["%d. %s" % (i, step) for i, step in enumerate(steps, 1)]
    return "\n".join(lines) + "\n"


def write_pdf(path, text, picture):
    """Print how_to_cut.md on one letter page. Returns False if reportlab is not installed.

    Understands only the Markdown that how_to_cut() writes.
    """
    if sys.version_info < (3, 9) and hashlib.md5.__name__ != "<lambda>":
        md5 = hashlib.md5             # reportlab passes an argument that Python 3.8 lacks
        hashlib.md5 = lambda *a, usedforsecurity=True, **k: md5(*a, **k)
    try:
        from reportlab.lib.pagesizes import letter
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.pdfgen import canvas
        from reportlab.platypus import Paragraph
    except ImportError:
        return False
    page_w, page_h = letter
    margin, pic = 0.9 * 72, 2.2 * 72
    full = page_w - 2 * margin

    def lay_out(size):
        """Place everything using this text size. Returns the drawing steps and the lowest point."""
        todo, y, code, beside = [], page_h - margin, None, 0   # beside: bottom of the picture

        def put(words, font, points, before, indent=0, bullet=None):
            nonlocal y
            y -= before
            room = full - indent - (pic + 12 if y > beside > 0 else 0)
            p = Paragraph(words, ParagraphStyle("x", fontName=font, fontSize=points, leading=points * 1.35))
            height = p.wrap(room, page_h)[1]
            y -= height
            todo.append(lambda c, y=y: p.drawOn(c, margin + indent, y))
            if bullet:
                todo.append(lambda c, top=y + height: (c.setFont("Helvetica", points), c.drawRightString(
                    margin + indent - 5, top - points, bullet)))

        for line in text.split("\n"):
            if line == "```":
                if code is None:
                    code = []
                    continue
                points = min([size - 1] + [(full - 20) / (0.6 * len(x)) for x in code])
                height = len(code) * points * 1.4 + 12
                y -= 6 + height
                todo.append(lambda c, y=y, h=height: (c.setFillGray(0.95), c.rect(
                    margin, y, full, h, stroke=0, fill=1), c.setFillGray(0)))
                for i, x in enumerate(code):
                    todo.append(lambda c, x=x, at=y + height - 6 - points * (1 + 1.4 * i), points=points: (
                        c.setFont("Courier", points), c.drawString(margin + 10, at, x)))
                code = None
            elif code is not None:
                code.append(line)
            elif line.startswith("<img"):
                beside = y - 10 - pic
                todo.append(lambda c, at=beside: c.drawImage(
                    str(picture), margin + full - pic, at, pic, pic, mask="auto"))
            elif line:
                words = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", html.escape(line, quote=False))
                words = re.sub(r"`(.+?)`", r'<font face="Courier">\1</font>', words)
                mark, _, rest = words.partition(" ")
                if mark == "#":
                    put(rest, "Helvetica-Bold", size + 7, 0)
                elif mark == "##":
                    put(rest, "Helvetica-Bold", size + 2, size * 1.3)
                elif mark == "-" or re.match(r"\d+\.$", mark):
                    put(rest, "Helvetica", size, 4, 18, "\u2022" if mark == "-" else mark)
                else:
                    put(words, "Helvetica", size, 6)
        return todo, y

    for size in (11, 10, 9, 8, 7):      # the largest that fits
        todo, bottom = lay_out(size)
        if bottom >= margin:
            break
    c = canvas.Canvas(str(path), pagesize=letter, invariant=1, pageCompression=1)
    c.setTitle(text.split("\n")[0].lstrip("# "))
    for step in todo:
        step(c)
    c.save()
    return True


def save(d, folder, name, info, commands, note):
    folder.mkdir(parents=True)
    pins = info["pins"]
    write_svg(folder / (name + "_top.svg"), d.sp, d.top, name + " top", "top", pins)
    write_svg(folder / (name + "_back.svg"), d.sp, move(d.back, MIRROR), name + " back", "back", pins)
    preview(d, folder / (name + "_preview.png"), name + ("  (cut over guide pins)" if pins else ""))
    tilt_view(d.sp, d.top, d.back, 640, clear=True).save(folder / (name + "_3d.png"))
    steps = how_to_cut(d, name, commands, note, pins)
    (folder / "how_to_cut.md").write_text(steps)
    if not write_pdf(folder / "how_to_cut.pdf", steps, folder / (name + "_3d.png")):
        print("No how_to_cut.pdf: that needs reportlab (python3 -m pip install -r requirements.txt)")
    (folder / "details.json").write_text(json.dumps(
        dict(info, pattern=d.name, mode=d.mode, parameters=d.params, measurements=d.metrics, score=d.score),
        indent=2) + "\n")


def length(text):
    t = text.strip().lower()
    try:
        if t.endswith("mm"):
            v = float(t[:-2]) / 25.4
        else:
            t = t.replace("in", "").replace('"', "")
            v = float(t.split("/")[0]) / float(t.split("/")[1]) if "/" in t else float(t)
    except (ValueError, ZeroDivisionError):
        raise argparse.ArgumentTypeError("not a length: %r (try 0.25, 1/4 or 6mm)" % text)
    if not math.isfinite(v) or v < 0:
        raise argparse.ArgumentTypeError("length must not be negative: %r" % text)
    return v


def seed_value(text):
    if text.strip().lower() == "random":
        return random.SystemRandom().randrange(10 ** 6)
    try:
        return int(text)
    except ValueError:
        raise argparse.ArgumentTypeError("must be a whole number or 'random', not %r" % text)


def usable_patterns(a):
    """The patterns that suit the requested pattern, blank and mode."""
    # hexspiral is left out because generate() swaps it for spiral: adding a name
    # to this list would change what every "random" command makes
    names = [n for n in PATTERNS if n != "hexspiral"] if a.pattern == "random" else [a.pattern]
    if a.pattern == "random" and a.blank != "random":
        names = [n for n in names if a.blank in PATTERNS[n]["blanks"]]
    if a.mode != "auto":
        names = [n for n in names if a.mode in PATTERNS[n]["modes"]]
    return names


def generate(a, only=None):
    """Yield (number, design or None) for each design, or just for number `only`."""
    names, bag = usable_patterns(a), []
    for i in range(a.count):
        rng = random.Random("%d/%d/%s" % (a.seed, i, a.pattern))
        if not bag:       # go through every pattern before repeating one
            bag = names[:]
            rng.shuffle(bag)
        order = [bag.pop()] + rng.sample(names, len(names))
        if only not in (None, i + 1):
            continue
        design = None
        for name in order:
            blank = a.blank if a.blank != "random" else rng.choice(PATTERNS[name]["blanks"])
            if a.pattern == "random" and name == "spiral" and blank == "hexagon":
                name = rng.choice(("spiral", "hexspiral"))
            sp = Spec(blank, a.size, a.cutter, a.clearance, a.web, a.margin, a.thickness)
            design = create(sp, name, a.mode, rng, a.tries)
            if design:
                break
        yield i + 1, design


def same_numbers(a, b):
    """Compare recorded and new values, forgiving only rounding error."""
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same_numbers(a[k], b[k]) for k in a)
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return math.isclose(a, b, rel_tol=1e-6, abs_tol=1e-6)
    return a == b


# what a details file must hold, besides "requested", to repeat a design
RECIPE = ("blank", "size", "cutter", "clearance", "web", "margin", "thickness", "tries", "seed", "number")


ADJUSTABLE = ("cutter", "clearance", "margin")

# commands in how_to_cut.md leave these out; seed is None so that it is always shown
DEFAULTS = dict(pattern="random", blank="random", mode="auto", size=7.0, cutter=0.25, clearance=0.03,
                web=None, margin=0.3, thickness=0.5, pins=False, count=1, tries=40, seed=None)


def read_details(path):
    path = path / "details.json" if path.is_dir() else path
    try:
        info = json.loads(path.read_text())
    except OSError as e:
        raise ValueError("cannot read %s: %s" % (path, e.strerror))
    except ValueError as e:
        raise ValueError("%s is not a details file (%s)" % (path, e))
    if not isinstance(info, dict):
        raise ValueError("%s is not a details file" % path)
    return info


def matches(d, info):
    return ((d.name, d.mode) == (info["pattern"], info["mode"]) and same_numbers(d.params, info["parameters"])
            and same_numbers(d.metrics, info["measurements"]))


def replay(info):
    """Make the design in a details file again. Returns (settings, design).

    Raises ValueError if the file is incomplete or the result differs from it.
    """
    changed = ("this version of trivet.py no longer makes that design, or the details file was edited. "
               "Nothing was saved. The SVG files beside it are still good to cut.")
    try:
        if "adjusted_from" in info:
            a, d, _, _ = apply_changes(info["adjusted_from"], info["changes"])
            if matches(d, info):
                return a, d
            raise ValueError(changed)
        wanted = {k: info[k] for k in RECIPE}
        if info["pattern"] not in PATTERNS or wanted["number"] < 1 or wanted["tries"] < 1:
            raise ValueError("the details file has settings this version does not know")
        # files made before "requested" was recorded don't say what was left to
        # chance, so try each possibility; matches() finds the right one
        asked = info.get("requested")
        asked = [(asked["pattern"], asked["mode"])] if asked else [
            (p, m) for p in (info["pattern"], "random") for m in ("auto", info["mode"])]
        for pattern_asked, mode_asked in asked:
            a = argparse.Namespace(pattern=pattern_asked, mode=mode_asked, count=wanted["number"], **wanted)
            a.pins = info.get("pins", False)      # files made before pins existed don't say
            for _, d in generate(a, only=wanted["number"]):
                if d and matches(d, info):
                    return a, d
    except (KeyError, TypeError, AttributeError) as e:
        raise ValueError("the details file is incomplete (%s: %s)" % (type(e).__name__, e))
    raise ValueError(changed)


def apply_changes(base, changes):
    """Repeat the design in `base`, then adjust it. Returns (settings, design, moved, warnings)."""
    a, old = replay(base)
    for k in ADJUSTABLE:
        if k in changes:
            setattr(a, k, changes[k])
    a.pins = changes.get("pins", a.pins)
    if a.web is not None:
        a.web = max(a.web, a.cutter)
    trouble = size_trouble(a)
    if trouble:
        raise ValueError(trouble)
    sp = Spec(old.sp.blank, a.size, a.cutter, a.clearance, a.web, a.margin, a.thickness)
    return (a,) + adjust(old, sp)


def show_length(v):
    """A length as you would type it, that reads back as exactly the same number."""
    mm = "%.6gmm" % (v * 25.4)
    return mm if len(mm) < len(repr(v)) and length(mm) == v else repr(v)


def option(k, v):
    return " --%s" % k + ("" if v is True else " " + (show_length(v) if isinstance(v, float) else str(v)))


def options(a, names):
    """The given settings as command line options, leaving out the defaults."""
    out = ""
    for k in names:
        v = getattr(a, k)
        if v != DEFAULTS[k]:
            out += option(k, v)
    return out


def commands_for(a, number, extra=None):
    """The commands that make this design again, and a note, for how_to_cut.md."""
    first = argparse.Namespace(**vars(a))
    if extra:       # start from the original design's settings
        vars(first).update({k: extra["adjusted_from"][k] for k in RECIPE})
        first.pins = extra["adjusted_from"].get("pins", False)
    # designs in a batch depend on their number, so the whole batch is made again
    first.count = number
    make = "python3 trivet.py" + options(first, (
        "pattern", "blank", "mode", "size", "cutter", "clearance", "web", "margin", "thickness", "pins", "count",
        "seed", "tries"))
    if extra:
        name = "%s_%s_%d-%d" % (extra["adjusted_from"]["pattern"], extra["blank"], first.seed, number)
        return [make + " --out remake", "python3 trivet.py --adjust remake/%s/details.json" % name + "".join(
            option(k, v) for k, v in extra["changes"].items())], ""
    return [make], "This is number %d of the %d designs it makes." % (number, number) if number > 1 else ""


def size_trouble(a):
    if a.cutter <= 0 or a.thickness <= 0:
        return "cutter and thickness must be positive"
    if a.size - 2 * a.margin < 6 * (2 * a.cutter + a.clearance):
        return "this cutter is too large for this size: there is room for fewer than 6 slots"
    if a.pins and a.cutter > PIN:
        return "a %.4g in cutter is too wide for the %.4g in pin holes, so it can't be used with --pins" % (a.cutter, HOLE)


def store(design, a, number, extra=None):
    """Save a design in a new folder under a.out. Returns the folder's name."""
    base = "%s_%s_%d-%d" % (design.name, design.sp.blank, a.seed, number)
    if extra:
        base += "_adjusted"
    label, k = base, 2
    while (a.out / label).exists():
        label, k = "%s_v%d" % (base, k), k + 1
    keep = ("blank", "size", "cutter", "clearance", "web", "margin", "thickness", "pins", "count", "tries", "seed")
    save(design, a.out / label, label,
         dict({k: getattr(a, k) for k in keep}, out=str(a.out), number=number,
              requested={"pattern": a.pattern, "mode": a.mode}, **(extra or {})),
         *commands_for(a, number, extra and dict(extra, blank=design.sp.blank)))
    print("%-34s %-6s score %3.0f  %d openings  -> %s"
          % (label, design.mode, design.score, design.metrics["windows"], a.out / label))
    return label


def main(argv=None):
    ap = argparse.ArgumentParser(description="Create two-sided CNC trivet designs.",
                                 epilog="Lengths are inches: 0.25, 1/4 or 6mm all work.")
    ap.add_argument("--pattern", default=DEFAULTS["pattern"], choices=["random"] + list(PATTERNS))
    ap.add_argument("--blank", default=DEFAULTS["blank"], choices=["random", "square", "circle", "hexagon"])
    ap.add_argument("--mode", default=DEFAULTS["mode"], choices=["auto", "flip", "rotate", "two"],
                    help="flip: same slots on both sides; rotate: same slots, turned on the back; "
                         "two: different slots. The wood is always just flipped like a page")
    ap.add_argument("--size", type=length, default=DEFAULTS["size"], help="diameter, side, or across flats (default 7)")
    ap.add_argument("--cutter", type=length, default=DEFAULTS["cutter"], help="cutter diameter (default 0.25)")
    ap.add_argument("--clearance", type=length, default=DEFAULTS["clearance"], help="slot width beyond the cutter (default 0.03)")
    ap.add_argument("--web", type=length, help="least wood between slots (default and minimum: cutter diameter)")
    ap.add_argument("--margin", type=length, default=DEFAULTS["margin"], help="least uncut border (default 0.3)")
    ap.add_argument("--thickness", type=length, default=DEFAULTS["thickness"], help="wood thickness (default 0.5)")
    ap.add_argument("--pins", action="store_true", default=DEFAULTS["pins"],
                    help="cut from a larger board, with a hole at each end for 1/4 in guide pins to line the sides up")
    ap.add_argument("--count", type=int, default=DEFAULTS["count"], help="number of designs")
    ap.add_argument("--tries", type=int, default=DEFAULTS["tries"], help="candidates considered per design (default 40)")
    ap.add_argument("--seed", type=seed_value,
                    help="a whole number, or 'random' for new designs every run (default %d)" % SEED)
    ap.add_argument("--out", type=Path, default=Path("designs"), help="output folder (default designs)")
    ap.add_argument("--details", type=Path, metavar="FILE",
                    help="make the design in an earlier details.json again; only --out can be used with it")
    ap.add_argument("--adjust", type=Path, metavar="FILE",
                    help="take the design in an earlier details.json and change only "
                         "--clearance, --margin and/or --cutter, or add --pins")
    ap.add_argument("--list", action="store_true", help="describe the patterns and exit")
    # parse without defaults first, to know which options were really given
    defaults = {x.dest: x.default for x in ap._actions if x.dest != "help"}
    for x in ap._actions:
        x.default = argparse.SUPPRESS
    given = vars(ap.parse_args(argv))
    a = argparse.Namespace(**dict(defaults, **given))
    if a.list:
        for k, v in PATTERNS.items():
            print("%-9s %s  [%s]" % (k, v["doc"], ", ".join(v["modes"])))
        return 0
    if a.details or a.adjust:
        if a.details and a.adjust:
            ap.error("use either --details or --adjust, not both")
        changes = {k: given[k] for k in ADJUSTABLE + ("pins",) if k in given} if a.adjust else {}
        extra = sorted(set(given) - {"details", "adjust", "out"} - set(changes))
        if extra:
            ap.error("%s can't be used with %s"
                     % ("--adjust only changes --clearance, --margin, --cutter and --pins, so it" if a.adjust else
                        "--details already sets the whole design, so it", ", ".join("--" + k for k in extra)))
        if a.adjust and not changes:
            ap.error("--adjust needs something to change: --clearance, --margin, --cutter or --pins")
        try:
            info = read_details(a.details or a.adjust)
            if a.details:
                settings, design = replay(info)
                link = {k: info[k] for k in ("adjusted_from", "changes") if k in info}
            else:
                # adjusting twice starts again from the original design
                base = info.get("adjusted_from", info)
                changes = dict(info.get("changes", {}), **changes)
                settings, design, moved, warnings = apply_changes(base, changes)
                link = {"adjusted_from": base, "changes": changes}
        except ValueError as e:
            ap.error("%s: %s" % (a.details or a.adjust, e))
        settings.out = a.out
        store(design, settings, settings.number, link)
        if a.details:
            print("This is the same design as in %s" % a.details)
        else:
            print("Same pattern, but the slots moved to suit the new sizes." if moved else
                  "Slots are in the same places as before.")
            for w in warnings:
                print("Note: %s. Check the preview." % w)
        return 0
    if a.cutter <= 0 or a.thickness <= 0 or a.count < 1 or a.tries < 1:
        ap.error("cutter, thickness, count and tries must be positive")
    if a.web is not None and a.web < a.cutter:
        ap.error("--web must be at least the cutter diameter (%.4g in)" % a.cutter)
    if size_trouble(a):
        ap.error(size_trouble(a))
    if not usable_patterns(a):
        ap.error("%s works with: %s" % (a.pattern, ", ".join(PATTERNS[a.pattern]["modes"])))

    if a.seed is None:
        a.seed = SEED
        print("Using the default seed %d, so this command always gives the same result. "
              "For something new, add --seed random" % SEED)
    made = []
    for number, design in generate(a):
        if design:
            made.append((store(design, a, number), design))
        else:
            print("No design passed the rules for these settings; try more --tries or a smaller cutter.",
                  file=sys.stderr)
    if len(made) > 1:
        sheet, k = a.out / ("gallery_%d.png" % a.seed), 2
        while sheet.exists():
            sheet, k = a.out / ("gallery_%d_v%d.png" % (a.seed, k)), k + 1
        gallery(made, sheet)
        print("Gallery: %s" % sheet)
    return 0 if len(made) == a.count else 1


if __name__ == "__main__":
    sys.exit(main())
