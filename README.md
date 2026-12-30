# Trivet designer

[![A round trivet with pinwheel slots: the finished piece, held up to the light, and both faces](gallery/pinwheel_circle_83705-1/pinwheel_circle_83705-1_preview.png)](gallery/pinwheel_circle_83705-1/)

Examples can be seen in [trivet_gallery.pdf](gallery/trivet_gallery.pdf).

This python program creates two-sided geometric designs as SVG files, which can be used for CNC
cutting: slots cut halfway through from the top, and halfway through from the
back, so light shows where they cross. 

Cutting instructions are generated in PDF and markdown.

[HOW_IT_WORKS.md](HOW_IT_WORKS.md) explains how the program makes and chooses designs.

## Setup (once)

    python3 -m pip install -r requirements.txt

## Use

    python3 trivet.py                                 # one design, the same every time
    python3 trivet.py --seed random                   # a new design every time
    python3 trivet.py --count 12                      # twelve designs and a gallery picture
    python3 trivet.py --pattern spiral --blank circle
    python3 trivet.py --pattern hexspiral             # a spiral shaped like its hexagon
    python3 trivet.py --cutter 1/8 --size 8           # inches; 6mm also works
    python3 trivet.py --out my-trivets                # save somewhere other than designs/
    python3 trivet.py --list                          # describe the patterns
    python3 trivet.py --help                          # every option

Options for the layout and the output folder:

| Option | What it sets | Default |
|---|---|---|
| `--out` | Folder to save designs in; created if needed | `designs` |
| `--margin` | Least uncut border around the edge | 0.3 in |
| `--web` | Least wood between slots; can't be less than the cutter diameter | the cutter diameter |

Each design gets its own folder in `designs/`, or in the `--out` folder:

| File | What it is |
|---|---|
| `NAME.svg` | Cutting paths, when one file does both sides |
| `NAME_top.svg`, `NAME_back.svg` | Cutting paths, when the sides differ. The back is already mirrored |
| `NAME_preview.png` | Finished piece, light pattern, top face and back face |
| `NAME_3d.png` | Finished piece only, shown in `how_to_cut.md` |
| `how_to_cut.md` | The command that makes the design again, size of the rectangular blank to start with, which file to cut, and how to flip and turn the wood |
| `how_to_cut.pdf` | The same on one letter page, for printing |
| `details.json` | Settings and measurements |

The same command always gives the same design, because `--seed` defaults to
83705. Use another number for a different design, or `--seed random` for a new
one every run.

Whenever one file can cut both sides, that's all you get. `how_to_cut.md` says
how to flip the wood for the back, which isn't the same for every design: left to
right, left to right and then a 90 degree turn, or top to bottom. A design gets
separate top and back files only when none of those work, and then the flip is
always left to right. Hexagons are never turned, because their blank isn't square.

Changing any other option, even `--clearance` or `--margin`, can give quite a
different design from the same seed. To get an earlier design back exactly, use
its details file:

    python3 trivet.py --details designs/NAME/details.json

The file sets everything, so only `--out` can be used with it. The new design is
checked against the file, and nothing is saved if it doesn't match.

To keep a design but change it slightly, use `--adjust` with one or more of
`--clearance`, `--margin` and `--cutter`:

    python3 trivet.py --adjust designs/NAME/details.json --clearance 0.05

The slots stay where they were if there is room. If that would leave too little
wood between them, the pattern is kept but its spacing changes. The program says
which it did, and notes anything that makes the result less balanced. The new
folder's name ends in `_adjusted`, and its details file works with `--details`
and `--adjust` too.

## Gallery

`gallery/` holds twelve finished designs. See them all in
[gallery.png](gallery/gallery.png), or with notes in
[trivet_gallery.pdf](gallery/trivet_gallery.pdf). These commands recreate them
in `designs/`:

| Design | Command |
|---|---|
| [bars_square_83705-1](gallery/bars_square_83705-1/bars_square_83705-1_preview.png) | `python3 trivet.py --pattern bars --seed 83705 --tries 30` |
| [basket_square_83705-1](gallery/basket_square_83705-1/basket_square_83705-1_preview.png) | `python3 trivet.py --pattern basket --seed 83705 --tries 30` |
| [boxes_hexagon_83705-1](gallery/boxes_hexagon_83705-1/boxes_hexagon_83705-1_preview.png) | `python3 trivet.py --pattern boxes --seed 83705 --tries 30` |
| [chevron_circle_83705-1](gallery/chevron_circle_83705-1/chevron_circle_83705-1_preview.png) | `python3 trivet.py --pattern chevron --seed 83705 --tries 30` |
| [cube_circle_83705-1](gallery/cube_circle_83705-1/cube_circle_83705-1_preview.png) | `python3 trivet.py --pattern cube --seed 83705 --tries 30` |
| [flow_circle_83705-1](gallery/flow_circle_83705-1/flow_circle_83705-1_preview.png) | `python3 trivet.py --pattern flow --seed 83705 --tries 30` |
| [pinwheel_circle_83705-1](gallery/pinwheel_circle_83705-1/pinwheel_circle_83705-1_preview.png) | `python3 trivet.py --pattern pinwheel --seed 83705 --tries 30` |
| [pinwheel_circle_83706-1](gallery/pinwheel_circle_83706-1/pinwheel_circle_83706-1_preview.png) | `python3 trivet.py --seed 83706 --tries 30` |
| [ripple_square_83705-1](gallery/ripple_square_83705-1/ripple_square_83705-1_preview.png) | `python3 trivet.py --pattern ripple --seed 83705 --tries 30` |
| [spiral_circle_83709-1](gallery/spiral_circle_83709-1/spiral_circle_83709-1_preview.png) | `python3 trivet.py --pattern spiral --blank circle --seed 83709 --tries 40` |
| [waves_hexagon_83705-1](gallery/waves_hexagon_83705-1/waves_hexagon_83705-1_preview.png) | `python3 trivet.py --pattern waves --seed 83705 --tries 30` |
| [zigzag_circle_83705-1](gallery/zigzag_circle_83705-1/zigzag_circle_83705-1_preview.png) | `python3 trivet.py --pattern zigzag --seed 83705 --tries 30` |

If the way `trivet.py` generates designs changes, these commands may give
different results. The SVGs in `gallery/` stay as they are.

## Cutting several designs from one board

    python3 combine.py "designs/4 inchers"                 # every design in a folder
    python3 combine.py designs/A designs/B designs/B       # these, left to right; repeats allowed
    python3 combine.py "designs/4 inchers" --name gifts    # choose the name

This lays finished designs out in a row and saves the result in `rows/`: an SVG
for the top of the board, one for the back, a picture of both sides and the
cutting steps (`how_to_cut.pdf`). Cut the top, flip the board end for end over
two 1/4 in dowels, then cut the back. The back file already has the designs in
reverse order, each turned the right way.

- All the designs must use the same cutter, 1/4 in or smaller, and the same wood thickness.
- The gap between designs is twice the cutter, so no wood is left between them.
- The two dowel holes are 0.255 in across. They go through the wood and 1/4 in into a scrap board underneath, which must not move between the two sides.
- The trivets are cut out last, from the back. Their own bounding boxes aren't used.

## Checking designs

    python3 -m pip install svgelements
    python3 tools/verify.py gallery designs rows

This re-reads the exported files, simulates flipping the wood, and reports any
design that breaks a rule.

## Rules every design meets

- Slots are the cutter diameter plus `--clearance` (0.03 in) wide, for a roughing and a finish pass.
- At least one cutter diameter of wood remains between slots on the same face.
- Both ends of every slot show completely through a slot on the opposite face.
- No large uncut or dark areas, no overlong openings, and evenly spread light.
- All the remaining wood is joined in one piece.

The program tries `--tries` candidates (40) and keeps the best balanced one.
More tries give better balance but take longer.

## What the score means

The score printed for each design is how evenly light shows through it, from 0
to 100. Higher is better. Every design starts at 100 and loses points for:

| Problem | Meaning |
|---|---|
| Patchy light | Some areas are brighter than others. This usually costs the most |
| Dark areas | A large spot has no openings |
| Uncut areas | A large spot has no slots on one face |
| Lopsided light | The light is centred away from the middle |
| Too little light | Less than 9% of the face is open |
| Specks | Some openings are too tiny to count |

The program uses it to choose the best of its candidates. It doesn't measure
strength, because every saved design has already passed the rules above, or
beauty. `boxes_hexagon_83705-1` has the lowest score in the gallery, 63, because
its centre is dark, but that is part of its star pattern.

## Cutting files

SVGs are full size. For the Shaper Origin, the slots are marked as pockets and
the outline as an outside cut. The slots are set to half of `--thickness` (0.5
in) and the outline to all of it, so it is cut once, right through. Both go 0.01
in deeper than that, in case the wood is a little thick.

The rectangle around the design is the bounding box, the exact size of the
blank. On circles and hexagons it's another outside cut, right through. Cut it
with the top, before flipping the wood, so that the blank's centre can be found
exactly for the back. Skip it only if the blank is already the exact size. On
squares it's only a guide, because the trivet's own outline does the same job:
cut the outline with the top instead. Other CAM software ignores these settings,
so set the depths there.

## License

[MIT](LICENSE)
