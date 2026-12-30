#!/usr/bin/env python3
"""Lay several finished designs out in a row, to cut them from one board in one setup.

    python3 combine.py "designs/4 inchers"
    python3 combine.py designs/A designs/B designs/B

Writes one SVG for the top of the board and one for the back. The board is flipped
end for end between them, over two pins, so the back file holds the designs in
reverse order, each turned the way its own instructions say.
"""
import argparse
import json
import math
import re
import shlex
import sys
from pathlib import Path
from types import SimpleNamespace

from PIL import Image, ImageDraw
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union

import trivet
from trivet import UNITS, shaper_cut

PIN = 0.25           # guide pin diameter; the shank of a 1/4 in cutter works
HOLE = 0.255         # hole diameter: a snug fit on the pin
INTO_BASE = 0.25     # how far the holes go into the scrap board underneath
HOLE_TO_END = 0.25   # least wood beyond a hole
GUIDE = 'shaper:cutType="guide" fill="none" stroke="#0068FF" stroke-width="0.5"'


# --------------------------------------------------------------------------
# Paths. trivet.py writes only M, L, circular A and Z, so a path is kept as a list
# of (x, y, r, sweep) in inches from the design's centre; r is 0 on a straight line.
# --------------------------------------------------------------------------
def read_path(d, w, h):
    out = []
    for command, numbers in re.findall(r"([A-Za-z])([^A-Za-z]*)", d):
        n = [float(v) for v in re.findall(r"-?[\d.]+", numbers)]
        if command in "ML" and len(n) == 2:
            r, sweep = 0, 0
        elif command == "A" and len(n) == 7 and n[0] == n[1] and n[3] == 0:
            r, sweep = n[0] / UNITS, int(n[4])
        elif command == "Z":
            continue
        else:
            raise ValueError("unexpected path command " + command)
        out.append((n[-2] / UNITS - w / 2, n[-1] / UNITS - h / 2, r, sweep))
    return out


def place(path, turn, dx):
    """Turn a path clockwise about its centre, then move it along the row."""
    c, s = [(1, 0), (0, 1), (-1, 0), (0, -1)][turn // 90 % 4]
    return [(c * x - s * y + dx, s * x + c * y, r, sweep) for x, y, r, sweep in path]


def write_path(path, w, h):
    def xy(p):
        return "%.4f,%.4f" % ((p[0] + w / 2) * UNITS, (p[1] + h / 2) * UNITS)
    bits = ["M" + xy(path[0])]
    for p in path[1:]:
        bits.append("A%.4f,%.4f 0 0 %d %s" % (p[2] * UNITS, p[2] * UNITS, p[3], xy(p)) if p[2] else "L" + xy(p))
    return " ".join(bits) + " Z"


def circle(x, diameter):
    r = diameter / 2
    return [(x - r, 0, 0, 0), (x + r, 0, r, 1), (x - r, 0, r, 1)]


def shape(path):
    """The path as a polygon, for measuring and drawing."""
    pts = [path[0][:2]]
    for x1, y1, r, sweep in path[1:]:
        x0, y0 = pts[-1]
        if r:
            half = math.hypot(x1 - x0, y1 - y0) / 2
            if half < 1e-9:
                continue
            side = math.sqrt(max(0, r * r - half * half)) / (2 * half) * (1 if sweep else -1)
            cx, cy = (x0 + x1) / 2 - (y1 - y0) * side, (y0 + y1) / 2 + (x1 - x0) * side
            a0 = math.atan2(y0 - cy, x0 - cx)
            turn = 2 * math.asin(min(1, half / r)) * (1 if sweep else -1)
            n = math.ceil(abs(turn) / 0.01)      # fine enough for the gaps between round designs
            pts += [(cx + r * math.cos(a0 + turn * k / n), cy + r * math.sin(a0 + turn * k / n)) for k in range(1, n)]
        pts.append((x1, y1))
    return Polygon(pts)


# --------------------------------------------------------------------------
# Designs
# --------------------------------------------------------------------------
def read_svg(path):
    """The outline and the slots of one of trivet.py's files."""
    text = path.read_text()
    w, h = [float(v) / UNITS for v in re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', text).groups()]
    paths = re.findall(r'<path shaper:cutType="(\w+)"[^>]*? d="([^"]+)"', text)
    slots = [read_path(d, w, h) for kind, d in paths if kind == "pocket"]
    if not slots or paths[0][0] != "outside" or 'id="blank"' not in text:
        raise ValueError("it was made by an older version; make it again with --details")
    return read_path(paths[0][1], w, h), slots


def wood_turn(steps):
    """Degrees the wood is turned clockwise after a left-to-right flip, from the cutting steps."""
    if "**top-to-bottom**" in steps:
        return 180
    if "left-to-right" not in steps:
        raise ValueError("how_to_cut.md doesn't say how to flip the wood")
    return 90 if "90 degrees clockwise" in steps else 270 if "90 degrees counterclockwise" in steps else 0


def read_design(folder):
    """One design, with the slots of its back as they are cut after a left-to-right flip."""
    try:
        info = json.loads((folder / "details.json").read_text())
        files = sorted(folder.glob("*.svg"))
        top = [f for f in files if f.name.endswith("_top.svg")]
        back = [f for f in files if f.name.endswith("_back.svg")]
        if len(files) == 1 and not top and not back:
            outline, slots = read_svg(files[0])
            turn = wood_turn((folder / "how_to_cut.md").read_text().partition("## Steps")[2])
            other = [place(p, -turn, 0) for p in slots]      # the board can't turn, so the design does
        elif len(files) == 2 and top and back:
            outline, slots = read_svg(top[0])
            turn, other = None, read_svg(back[0])[1]
        else:
            raise ValueError("expected one SVG, or one _top.svg and one _back.svg")
        x0, y0, x1, y1 = shape(outline).bounds
        return SimpleNamespace(name=folder.resolve().name, folder=folder, outline=outline, top=slots, back=other,
                               turn=turn, wide=x1 - x0, high=y1 - y0,
                               cutter=info["cutter"], thickness=info["thickness"])
    except (OSError, ValueError, KeyError, AttributeError) as e:
        sys.exit("Can't use %s: %s" % (folder, e))


def find_designs(paths):
    """Design folders as given; any other folder stands for all the designs in it."""
    out = []
    for p in paths:
        found = [p] if (p / "details.json").exists() else sorted(f.parent for f in p.glob("*/details.json"))
        if not found:
            sys.exit("No designs in %s" % p)
        out += found
    return out


def check_match(designs, what, why):
    values = sorted({getattr(d, what) for d in designs})
    if len(values) > 1:
        sys.exit("The designs must all have the same %s, because %s:\n%s" % (what, why, "\n".join(
            "  %-8g %s" % (getattr(d, what), d.name) for d in designs)))


# --------------------------------------------------------------------------
# The row
# --------------------------------------------------------------------------
def lay_out(designs):
    """Set each design's x. Returns the holes' distance from the middle, and the board's size."""
    gap = 2 * designs[0].cutter
    x = -(sum(d.wide for d in designs) + gap * (len(designs) - 1)) / 2
    pin = -x + gap + HOLE / 2
    for d in designs:
        d.x = x + d.wide / 2
        x += d.wide + gap
    return pin, [math.ceil(v * 8 - 1e-6) / 8 for v in
                 (2 * (pin + HOLE / 2 + HOLE_TO_END), max(d.high for d in designs) + 2 * gap)]


def write_row(path, designs, pin, board, side, title):
    w, h = board
    cutter = designs[0].cutter
    wood = SimpleNamespace(thickness=designs[0].thickness)

    def line(settings, p):
        return '<path %s d="%s"/>' % (settings, write_path(p, w, h))
    pocket = shaper_cut("pocket", trivet.cut_depth(wood), cutter)
    if side == "top":
        order, holes = designs, shaper_cut("inside", hole_depth(wood), cutter) + ' fill="#FFFFFF" stroke="#000000" stroke-width="0.5"'
        rows = []
    else:       # flipped end for end: the last design comes first
        order, holes = designs[::-1], GUIDE
        edge = shaper_cut("outside", trivet.outline_depth(wood), cutter)
        rows = ['<g id="outlines" fill="#000000">'] + [line(edge, place(d.outline, 0, -d.x)) for d in order] + ["</g>"]
    for i, d in enumerate(order, 1):
        slots, x = (d.top, d.x) if side == "top" else (d.back, -d.x)
        rows += ['<g id="slots%d" fill="#7F7F7F">' % i] + [line(pocket, place(p, 0, x)) for p in slots] + ["</g>"]
    rows += ['<g id="pins">'] + [line(holes, circle(x, HOLE)) for x in (-pin, pin)] + ["</g>"]
    corners = [(-w / 2, -h / 2, 0, 0), (w / 2, -h / 2, 0, 0), (w / 2, h / 2, 0, 0), (-w / 2, h / 2, 0, 0)]
    rows += ['<g id="board">' + line(GUIDE, corners) + "</g>"]
    trivet.svg_file(path, w, h, title, rows)


def hole_depth(wood):
    return wood.thickness + INTO_BASE


def preview(path, designs, pin, board, name):
    """Both faces of the board as they lie while being cut. Light areas are cut right through."""
    ss, pad, head = 2, 24, 40
    scale = min(110, 2400 / board[0])
    size = [round(v * scale) for v in board]
    im = Image.new("RGB", ((size[0] + 2 * pad) * ss, 2 * (size[1] + head + 30 + pad) * ss), "white")
    dr = ImageDraw.Draw(im)
    for k, (title, sign) in enumerate((("Top", 1), ("Back, after flipping end for end", -1))):
        left, top = pad, head + k * (size[1] + head + 30 + pad)

        def spots(geom):
            for g in getattr(geom, "geoms", [geom]):
                if g.geom_type == "Polygon" and g.area > 1e-6:
                    yield [((left + (x + board[0] / 2) * scale) * ss, (top + (y + board[1] / 2) * scale) * ss)
                           for x, y in g.exterior.coords]
        dr.text((left * ss, (top - 30) * ss), "%s: %s" % (name, title) if not k else title,
                fill="#222222", font=trivet.font(20 * ss))
        dr.rectangle([left * ss, top * ss, (left + size[0]) * ss, (top + size[1]) * ss], fill="#d9b383")
        for d in designs:
            near, far = (d.top, d.back) if sign > 0 else (d.back, d.top)
            near = unary_union([shape(place(p, 0, sign * d.x)) for p in near])
            # the other face, seen through the wood
            far = unary_union([shape([(sign * d.x - x, y, r, 1 - s) for x, y, r, s in p]) for p in far])
            edge = next(spots(shape(place(d.outline, 0, sign * d.x))))
            dr.polygon(edge, fill="#cda573")
            dr.line(edge, fill="#222222", width=2 * ss)
            for q in spots(near):
                dr.polygon(q, fill="#6b4f33")
            for q in spots(near.intersection(far)):
                dr.polygon(q, fill="#fff6d8")
            dr.text(((left + (sign * d.x + board[0] / 2) * scale) * ss, (top + size[1] + 6) * ss), d.name,
                    fill="#444444", font=trivet.font(round(min(15, d.wide * scale / 13)) * ss), anchor="ma")
        for x in (-pin, pin):
            dr.polygon(next(spots(Point(x, 0).buffer(HOLE / 2))), fill="white", outline="#222222")
    im.resize((im.width // ss, im.height // ss), Image.LANCZOS).save(path)


def wrapped(command, width=76):
    """Split a long command between its arguments, so that it prints at a readable size."""
    lines = [""]
    for part in re.findall(r"(?:'[^']*'|\S)+", command):
        if lines[-1].strip() and len(lines[-1]) + 1 + len(part) > width:
            lines.append("   ")
        lines[-1] += (" " if lines[-1] else "") + part
    return " \\\n".join(lines)


def how_to_cut(designs, name, board, command):
    d = designs[0]
    deep, deepest = trivet.outline_depth(d), hole_depth(d)
    names = ["`%s`" % x.name for x in designs]
    lines = ["# How to cut %s" % name, "", "## Make this row again", "", "```", wrapped(command), "```", "",
             "## Files", "",
             "- Top: `%s_top.svg`" % name,
             "- Back: `%s_back.svg` (already in reverse order, with every design turned the right way)" % name,
             "- Picture of both sides: `%s_preview.png`" % name,
             "", "## Designs, left to right", "",
             "- **Top:** " + ", ".join(names),
             "- **Back:** " + ", ".join(names[::-1]),
             "", "## Sizes", "",
             "- **Board:** at least %g in wide x %g in high x %g in thick, with a scrap board of the same size under it"
             % (board[0], board[1], d.thickness),
             "- **Cutter:** %.4g in, for everything. It must reach %.4g in deep for the pin holes." % (d.cutter, deepest),
             "- **Pin holes:** %.4g in across, for two %.4g in guide pins, such as the shanks of two cutters. %.4g in deep: through the wood and %.4g in into the scrap board."
             % (HOLE, PIN, deepest, INTO_BASE),
             "- **Slot depth:** %.4g in from each side" % trivet.cut_depth(d),
             "- **Outline depth:** %.4g in, right through the wood" % deep,
             "", "## Important: the two sides only line up if", "",
             "- the **scrap board and the Shaper's workspace don't move** between the two sides, and",
             "- both files are placed at **exactly the same position**. They are the same size, with the pin holes in the same places.",
             "", "## Steps", ""]
    steps = ["Fix the scrap board firmly to the bench. Tape the wood down on top of it; **moderate taping** is enough for the top cut, "
             "because nothing is cut free yet.",
             "Place `%s_top.svg` on the wood and note its position. The blue rectangle is the smallest board that works." % name,
             "Top: cut the two pin holes, then the slots as pockets. Don't cut any trivets out yet.",
             "Lift the wood, leaving the scrap board where it is. Clean off the chips and put the two guide pins in the scrap board's holes. "
             "They should stick up above the wood, so that you can pull them out later.",
             "Flip the wood **end for end**, left to right like turning a page, and press it down over the pins. "
             "This time tape it down **securely, with fresh tape under every trivet**, because the trivets will be cut free "
             "of the surrounding wood.",
             "**Take both pins out** before cutting. The tape holds the wood from here on.",
             "Place `%s_back.svg` at the position you noted. Check that its two blue circles are exactly on the pin holes." % name,
             "Back: cut all the slots as pockets.",
             "Cut the trivet outlines last, right through."]
    lines += ["%d. %s" % (i, s) for i, s in enumerate(steps, 1)]
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description="Lay finished designs out in a row, to cut them from one board.")
    ap.add_argument("designs", nargs="+", type=Path,
                    help="design folders, left to right (repeats allowed), or a folder of designs")
    ap.add_argument("--name", help="name for the row (default: the folder's name, or row)")
    ap.add_argument("--out", type=Path, default=Path("rows"), help="output folder (default rows)")
    a = ap.parse_args(argv)

    designs = [read_design(f) for f in find_designs(a.designs)]
    check_match(designs, "cutter", "the row is cut without changing it")
    check_match(designs, "thickness", "they are cut from one board")
    if designs[0].cutter > PIN:
        sys.exit("These designs use a %.4g in cutter, which is too wide for the %.4g in pin holes." % (designs[0].cutter, HOLE))

    whole_folder = len(a.designs) == 1 and not (a.designs[0] / "details.json").exists()
    base = re.sub(r"[^\w.-]+", "_", a.name or (a.designs[0].resolve().name if whole_folder else "row"))
    name, k = base, 2
    while (a.out / name).exists():
        name, k = "%s_v%d" % (base, k), k + 1
    folder = a.out / name
    pin, board = lay_out(designs)

    command = "python3 combine.py " + " ".join(shlex.quote(str(p)) for p in a.designs)
    command += " --name " + shlex.quote(a.name) if a.name else ""
    command += " --out " + shlex.quote(str(a.out)) if a.out != Path("rows") else ""

    folder.mkdir(parents=True)
    write_row(folder / (name + "_top.svg"), designs, pin, board, "top", name + " top")
    write_row(folder / (name + "_back.svg"), designs, pin, board, "back", name + " back")
    preview(folder / (name + "_preview.png"), designs, pin, board, name)
    steps = how_to_cut(designs, name, board, command)
    (folder / "how_to_cut.md").write_text(steps)
    if not trivet.write_pdf(folder / "how_to_cut.pdf", steps, None):
        print("No how_to_cut.pdf: that needs reportlab (python3 -m pip install -r requirements.txt)")
    (folder / "row.json").write_text(json.dumps(dict(
        command=command, cutter=designs[0].cutter, thickness=designs[0].thickness, board=board, pin_from_middle=pin,
        designs=[dict(folder=str(d.folder), x=d.x, turn=d.turn) for d in designs]), indent=2) + "\n")
    print("%d designs, board at least %g x %g in  -> %s" % (len(designs), board[0], board[1], folder))


if __name__ == "__main__":
    main()
