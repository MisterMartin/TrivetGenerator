#!/usr/bin/env python3
"""Check exported designs without using any trivet.py code.

    python3 tools/verify.py gallery designs rows

Reads only the SVG, details.json and how_to_cut.md files, simulates flipping the
wood left to right, like a page, and checks: closed paths, wood between slots,
cutter fit, border, light area, that both ends of every slot show completely
through, the Shaper Origin settings, and any guide pin holes. For rows made by combine.py, it flips the back file over the top
one and checks that each design matches its own files on both faces.
Needs: numpy, shapely, svgelements.
"""
import glob
import json
import math
import os
import sys
from xml.etree import ElementTree

import numpy as np
import svgelements as S
from shapely import affinity
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union

PPI = 72
SHAPER = "{http://www.shapertools.com/namespaces/shaper}"


def settings_trouble(path, info):
    """Check the Shaper Origin settings: outline, then pockets, any pin holes, then the bounding box."""
    root = ElementTree.parse(path).getroot()
    paths = list(root.iter("{http://www.w3.org/2000/svg}path"))
    kinds = [p.get(SHAPER + "cutType") for p in paths]
    pins, back = info.get("pins", False), path.endswith("_back.svg")
    first = [] if pins and not back else ["outside"]
    last = (["guide"] * 3 if back else ["inside"] * 2 + ["guide"]) if pins else \
        ["guide" if "_square_" in os.path.basename(path) else "outside"]
    if kinds != first + ["pocket"] * (len(paths) - len(first + last)) + last:
        return "old or wrong cut types"
    for p in paths:     # the outline and the bounding box go right through
        kind = p.get(SHAPER + "cutType")
        if kind == "guide":
            continue
        deep = info["thickness"] / (2 if kind == "pocket" else 1) + (0.25 if kind == "inside" else 0.01)
        depth, tool = p.get(SHAPER + "cutDepth"), p.get(SHAPER + "toolDia")
        if not depth.endswith("mm") or abs(float(depth[:-2]) / 25.4 - deep) > 1e-4:
            return "cut depth is " + depth
        if not tool.endswith("in") or abs(float(tool[:-2]) - info["cutter"]) > 1e-5:
            return "cutter is " + tool
    x0, y0, x1, y1 = S.Path(paths[-1].get("d")).bbox()
    box = [float(v) for v in root.get("viewBox").split()]
    if max(abs(a - b) for a, b in zip((x0, y0, x1, y1), box)) > 1e-3:
        return "bounding box is not the edge of the drawing"
    if not first:
        return None
    x0, y0, x1, y1 = S.Path(paths[0].get("d")).bbox()
    if abs(x0 + x1 - box[2]) > 2e-3 or abs(y0 + y1 - box[3]) > 2e-3:
        return "design is not centred in the bounding box"
    if pins:
        return None
    if not (-1e-3 < box[2] - (x1 - x0) < PPI / 8 and -1e-3 < box[3] - (y1 - y0) < PPI / 8):
        return "bounding box is not the size of the blank"


def pin_trouble(top_file, back_file, info):
    """Check that the pin holes are the right size, clear of the trivet, and still in place after the flip."""
    top, size = load_row(top_file)
    back, back_size = load_row(back_file)
    holes, edge = sorted(p[1] for p in top["inside"]), back["outside"][0][1]
    guides = sorted(p[1] for p in back["guide"])[1:]     # the board's edge comes first
    if size != back_size:
        return "the two files differ in size"
    if np.abs(np.array(guides) - holes).max() > 1e-4 or abs(holes[0][0] + holes[1][2]) > 1e-4:
        return "pin holes do not land on each other"
    if any(abs(b[2] - b[0] - 0.252) > 1e-4 or abs(b[1] + b[3]) > 1e-4 for b in holes):
        return "pin holes are the wrong size, or off centre"
    if max(abs(g - 2 * info["cutter"]) for g in (edge[0] - holes[0][2], holes[1][0] - edge[2])) > 1e-3:
        return "pin holes are not two cutters from the trivet"
    if holes[0][0] + size[0] / 2 < 0.25 - 1e-4 or edge[1] + size[1] / 2 < 2 * info["cutter"] - 1e-3:
        return "too little wood at the board's edge"


def load(path, radius):
    """Return outline (None in a top file with pin holes), slots and slot ends, in inches from the centre."""
    svg = S.SVG.parse(path, ppi=PPI)
    w, h = svg.width / PPI, svg.height / PPI
    outline, slots, ends = None, [], []
    # the last path is the bounding box, not part of the design
    for e in [e for e in svg.elements() if isinstance(e, S.Path)][:-1]:
        kind = setting(e, "cutType")
        if kind not in ("outside", "pocket"):
            continue
        assert isinstance(e[-1], S.Close), "open path in " + path
        pts, caps = [], []
        for s in e:
            if isinstance(s, S.Arc):
                pts += [s.point(t) for t in np.linspace(0, 1, 40)]
                if abs(s.rx / PPI - radius) < 0.002:
                    caps.append((s.center.x / PPI - w / 2, s.center.y / PPI - h / 2, abs(s.sweep)))
            elif isinstance(s, S.Line):
                pts += [s.start, s.end]
        shape = Polygon([(p.x / PPI - w / 2, p.y / PPI - h / 2) for p in pts])
        assert shape.is_valid, "bad path in " + path
        if kind == "outside":
            outline = shape
        else:
            found = []
            for x, y, _ in caps:
                turn = sum(q for a, b, q in caps if math.dist((a, b), (x, y)) < 0.01)
                # a rounded end turns further than any bend (at most 90 degrees)
                if turn > 1.7 and all(math.dist((x, y), f) > 0.01 for f in found):
                    found.append((x, y))
            ends.append(found)
            slots.append(shape)
    return outline, slots, ends


def setting(e, name):
    """One of a path's shaper: attributes. Some versions of svgelements drop the prefix."""
    return e.values.get(SHAPER + name, e.values.get(name))


def read_faces(folder):
    """A design's files and shapes, with the back also as seen from the top of the wood."""
    info = json.load(open(os.path.join(folder, "details.json")))
    name = os.path.basename(os.path.normpath(folder))
    cutter, slot = info["cutter"], info["cutter"] + info["clearance"]
    top_file, back_file = [os.path.join(folder, "%s_%s.svg" % (name, side)) for side in ("top", "back")]
    _, top, top_ends = load(top_file, slot / 2)
    outline, back, back_ends = load(back_file, slot / 2)
    with open(os.path.join(folder, "how_to_cut.md")) as f:
        steps = f.read().split("## Steps")[1]
    seen = [affinity.scale(p, -1, 1, origin=(0, 0)) for p in back]      # flipped like a page
    return locals()


def check(folder):
    d = read_faces(folder)
    info, name, cutter, slot, steps = [d[k] for k in ("info", "name", "cutter", "slot", "steps")]
    top_file, back_file, outline, top, back, top_ends, back_ends, seen = [
        d[k] for k in ("top_file", "back_file", "outline", "top", "back", "top_ends", "back_ends", "seen")]
    t, b = unary_union(top), unary_union(seen)

    bad = [w for w in (settings_trouble(f, info) for f in (top_file, back_file)) if w]
    if info.get("pins") and not bad:
        bad += [w for w in [pin_trouble(top_file, back_file, info)] if w]
    svgs = sorted(f for f in os.listdir(folder) if f.endswith(".svg"))
    if any("`%s`" % f not in steps for f in svgs) or len(svgs) != 2 or "**left-to-right**" not in steps or \
            ("two pin holes" in steps) != info.get("pins", False):
        bad.append("steps do not suit the files")
    if outline is None or not top or not back:
        print("BAD  %s  %s" % (name, "; ".join(bad)))
        return False
    web = min(p.distance(q) for face in (top, back) for i, p in enumerate(face) for q in face[i + 1:])
    if web < cutter - 1e-4:
        bad.append("wood between slots is only %.4f" % web)
    r = cutter / 2
    if any(p.difference(p.buffer(1e-3 - r, quad_segs=32).buffer(r, quad_segs=32)).area > 2e-4 for p in top + back):
        bad.append("cutter does not fit a corner")
    if "_circle_" in name:      # exact; the sampled outline is slightly too small
        edge = info["size"] / 2 - max(math.hypot(*q) for p in top + back for q in p.exterior.coords)
    else:
        edge = min(outline.exterior.distance(p) for p in top + back)
    if edge < info["margin"] - 2e-3:
        bad.append("border is only %.3f" % edge)
    light = t.intersection(b).area / outline.area
    if abs(light - info["measurements"]["open_share"]) > 2e-3:
        bad.append("light does not match details.json")
    if any(len(e) != 2 for e in top_ends + back_ends):
        bad.append("could not find both ends of every slot")
    discs = [(Point(p), b) for e in top_ends for p in e]
    discs += [(Point(-p[0], p[1]), t) for e in back_ends for p in e]
    hidden = sum(p.buffer(slot / 2 - 0.002).difference(other).area > 1e-4 for p, other in discs)
    if hidden:
        bad.append("%d ends do not show through" % hidden)
    print("%-4s %-28s web %.3f  border %.3f  light %.1f%%  %s"
          % ("BAD" if bad else "OK", name, web, edge, 100 * light, "; ".join(bad)))
    return not bad


def load_row(path):
    """The paths of a row's file by cut type: (shape, exact bounds, depth, cutter) in inches from the centre."""
    svg = S.SVG.parse(path, ppi=PPI)
    w, h = svg.width / PPI, svg.height / PPI
    out = {}
    for e in [e for e in svg.elements() if isinstance(e, S.Path)]:
        assert isinstance(e[-1], S.Close), "open path in " + path
        pts = []
        for s in e:
            pts += [s.point(t) for t in np.linspace(0, 1, 40)] if isinstance(s, S.Arc) else \
                [s.start, s.end] if isinstance(s, S.Line) else []
        shape = Polygon([(p.x / PPI - w / 2, p.y / PPI - h / 2) for p in pts])
        assert shape.is_valid, "bad path in " + path
        x0, y0, x1, y1 = [v / PPI for v in e.bbox()]
        depth, tool = setting(e, "cutDepth"), setting(e, "toolDia")
        out.setdefault(setting(e, "cutType"), []).append(
            (shape, (x0 - w / 2, y0 - h / 2, x1 - w / 2, y1 - h / 2),
             depth and float(depth[:-2]) / 25.4, tool and float(tool[:-2])))
    return out, (w, h)


def check_row(folder):
    row = json.load(open(os.path.join(folder, "row.json")))
    name = os.path.basename(os.path.normpath(folder))
    top, size = load_row(os.path.join(folder, name + "_top.svg"))
    back, back_size = load_row(os.path.join(folder, name + "_back.svg"))
    n, cutter, thick, bad = len(row["designs"]), row["cutter"], row["thickness"], []
    if size != back_size:
        bad.append("the two files differ in size")
    if {k: len(v) for k, v in top.items() if k != "pocket"} != {"inside": 2, "guide": 1} or \
            {k: len(v) for k, v in back.items() if k != "pocket"} != {"outside": n, "guide": 3}:
        print("BAD  %s  wrong cut types" % name)
        return False
    for paths, kind, deep in ((top, "pocket", thick / 2 + 0.01), (back, "pocket", thick / 2 + 0.01),
                              (back, "outside", thick + 0.01), (top, "inside", thick + 0.25)):
        if any(abs(p[2] - deep) > 1e-4 or abs(p[3] - cutter) > 1e-5 for p in paths[kind]):
            bad.append("wrong depth or cutter for " + kind)
    flip = lambda shape: affinity.scale(shape, -1, 1, origin=(0, 0))
    holes = sorted(p[1] for p in top["inside"])
    if any(abs(b[2] - b[0] - 0.252) > 1e-4 or abs(b[1] + b[3]) > 1e-4 for b in holes) or \
            abs(holes[0][0] + holes[1][2]) > 1e-4:
        bad.append("pin holes do not land on each other")
    guides = sorted(p[1] for p in back["guide"])     # the board's edge comes first
    if np.abs(np.array(guides[1:]) - holes).max() > 1e-4:
        bad.append("pin holes are in different places in the two files")
    if np.abs(np.array(guides[0]) - (-size[0] / 2, -size[1] / 2, size[0] / 2, size[1] / 2)).max() > 1e-4:
        bad.append("the guide is not the edge of the drawing")
    ends = [holes[0]] + sorted(p[1] for p in back["outside"]) + [holes[1]]
    gaps = [b[0] - a[2] for a, b in zip(ends, ends[1:])]
    if max(abs(g - 2 * cutter) for g in gaps) > 1e-3:
        bad.append("gaps are not twice the cutter: %s" % ", ".join("%.4f" % g for g in gaps))
    # everything as seen from the top of the board
    cut_top, cut_back = [p[0] for p in top["pocket"]], [flip(p[0]) for p in back["pocket"]]
    outlines = sorted(((-(p[1][0] + p[1][2]) / 2, flip(p[0])) for p in back["outside"]), key=lambda p: p[0])
    used, area = 0, unary_union
    for item, (x, edge) in zip(row["designs"], outlines):
        d = read_faces(item["folder"])
        near = [[p for p in face if edge.contains(p)] for face in (cut_top, cut_back)]
        used += len(near[0]) + len(near[1])
        for face, mine, own in zip(("top", "back"), near, (d["top"], d["seen"])):
            wrong = area(mine).symmetric_difference(affinity.translate(area(own), x, 0)).area
            # both follow the design to within 0.0008 in, but not always with the same arcs
            if len(mine) != len(own) or wrong > 8e-4 * area(own).length:
                bad.append("%s of %s is wrong" % (face, d["name"]))
        # sampled at different points once flipped, so compare edges and not areas
        with np.errstate(invalid="ignore"):      # shapely warns for no reason here
            off = edge.hausdorff_distance(affinity.translate(d["outline"], x, 0))
        if not off < 3e-3:
            bad.append("outline of %s is wrong" % d["name"])
        light = area(near[0]).intersection(area(near[1])).area / edge.area
        if abs(light - d["info"]["measurements"]["open_share"]) > 2e-3:
            bad.append("light of %s is wrong" % d["name"])
    if used != len(cut_top) + len(cut_back):
        bad.append("some slots belong to no design")
    print("%-4s %-28s row of %d  %s" % ("BAD" if bad else "OK", name, n, "; ".join(bad)))
    return not bad


if __name__ == "__main__":
    places = sys.argv[1:] or ["gallery"]
    folders = [os.path.dirname(f) for a in places for f in sorted(glob.glob(os.path.join(a, "*", "details.json")))]
    rows = [os.path.dirname(f) for a in places for f in sorted(glob.glob(os.path.join(a, "*", "row.json")))]
    failed = [f for f in folders if not check(f)] + [f for f in rows if not check_row(f)]
    print("%d checked, %d failed" % (len(folders) + len(rows), len(failed)))
    sys.exit(1 if failed or not folders + rows else 0)
