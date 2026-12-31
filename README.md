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

### Options

Lengths are in inches unless they end in `mm`: `0.25`, `1/4` and `6mm` all work.

| Option | What it sets | Default |
|---|---|---|
| `--pattern` | `bars`, `basket`, `boxes`, `chevron`, `cube`, `flow`, `hexspiral`, `pinwheel`, `ripple`, `spiral`, `waves`, `zigzag` or `random`. `--list` describes them | `random` |
| `--blank` | Shape of the trivet: `square`, `circle`, `hexagon` or `random` | `random` |
| `--mode` | How the back relates to the top: `flip` (same slots), `rotate` (same slots, turned), `two` (different slots) or `auto` (any that suit the pattern). The wood is flipped the same way for all of them | `auto` |
| `--size` | Diameter, side, or distance across a hexagon's flats | 7 in |
| `--cutter` | Cutter diameter | 1/4 in |
| `--clearance` | How much wider than the cutter the slots are | 0.03 in |
| `--web` | Least wood between slots; can't be less than the cutter diameter | the cutter diameter |
| `--margin` | Least uncut border around the edge | 0.3 in |
| `--thickness` | Wood thickness, which sets the cutting depths | 0.5 in |
| `--pins` | Adds a margin around the trivet and a hole at each end for 1/4 in guide pins. See [Lining up with guide pins](#lining-up-with-guide-pins) | off |
| `--count` | Number of designs to make | 1 |
| `--tries` | Candidates considered for each design. More is slower but better balanced | 40 |
| `--seed` | A whole number that picks the design, or `random` for a new one every run | 83705 |
| `--out` | Folder to save designs in; created if needed | `designs` |
| `--details FILE` | Makes an earlier design again from its `details.json` | |
| `--adjust FILE` | Changes the clearance, margin or cutter of an earlier design, or adds guide pins | |
| `--list` | Describes the patterns and exits | |
| `--help` | Shows every option and exits | |

`--details` and `--adjust` are explained under [Repeating or changing a design](#repeating-or-changing-a-design).

### What you get

Each design gets its own folder in `designs/`, or in the `--out` folder:

| File | What it is |
|---|---|
| `NAME_top.svg` | Cutting paths for the top |
| `NAME_back.svg` | Cutting paths for the back, already turned or mirrored to suit the flip |
| `NAME_preview.png` | Finished piece, light pattern, top face and back face |
| `NAME_3d.png` | Finished piece only, shown in `how_to_cut.md` |
| `how_to_cut.md` | The command that makes the design again, size of the rectangular blank to start with, and the steps for both sides |
| `how_to_cut.pdf` | The same on one letter page, for printing |
| `details.json` | Settings and measurements |

Every design is cut the same way: cut the top with `NAME_top.svg`, flip the wood
left to right, like turning a page, and cut the back with `NAME_back.svg`. Never
turn the wood. Any turning or mirroring the design needs is already in the back
file.

### Lining up with guide pins

    python3 trivet.py --pattern waves --pins

Without `--pins`, the wood is cut to the exact size of the trivet, and you find
its centre again after flipping it. With `--pins`, you start with a larger board
on a scrap board, and two pins line up the back instead:

- A hole at each end, 0.252 in across, fits any 1/4 in pin, such as the shank of a cutter. The holes go 1/4 in into the scrap board, which must not move between the two sides.
- The holes are two cutter diameters from the trivet, with at least 1/4 in of wood beyond them. There are two cutter diameters of wood above and below the trivet. A 7 in circle needs a board 9 1/8 x 8 in.
- The pins come out before cutting the back. The trivet's outline is cut last, from the back, so tape the wood down securely.
- The cutter can be 1/4 in at most.

`how_to_cut.pdf` has the board size and the full steps.

### Repeating or changing a design

The same command always gives the same design, because `--seed` defaults to
83705. Use another number for a different design, or `--seed random` for a new
one every run.

Changing any other option, even `--clearance` or `--margin`, can give quite a
different design from the same seed. To get an earlier design back exactly, use
its details file:

    python3 trivet.py --details designs/NAME/details.json

The file sets everything, so only `--out` can be used with it. The new design is
checked against the file, and nothing is saved if it doesn't match.

To keep a design but change it slightly, use `--adjust` with one or more of
`--clearance`, `--margin`, `--cutter` and `--pins`:

    python3 trivet.py --adjust designs/NAME/details.json --clearance 0.05
    python3 trivet.py --adjust designs/NAME/details.json --pins

The slots stay where they were if there is room. If that would leave too little
wood between them, the pattern is kept but its spacing changes. The program says
which it did, and notes anything that makes the result less balanced. The new
folder's name ends in `_adjusted`, and its details file works with `--details`
and `--adjust` too.

## Gallery

[gallery/](gallery/README.md) holds twelve finished designs, with pictures and the
commands that recreate them.

## Cutting several designs from one board

    python3 combine.py "designs/4 inchers"                 # every design in a folder
    python3 combine.py designs/A designs/B designs/B       # these, left to right; repeats allowed
    python3 combine.py "designs/4 inchers" --name gifts    # choose the name

This lays finished designs out in a row and saves the result in `rows/`: an SVG
for the top of the board, one for the back, a picture of both sides and the
cutting steps (`how_to_cut.pdf`). Cut the top, flip the board end for end over
two 1/4 in guide pins, tape it down, take the pins out, then cut the back. The
back file already has the designs in reverse order.

See [an example](gallery/README.md#two-designs-from-one-board) in the gallery.

- All the designs must use the same cutter, 1/4 in or smaller, and the same wood thickness.
- The gap between designs is twice the cutter, so no wood is left between them.
- Any 1/4 in pins will do, such as the shanks of two cutters. They only line the board up; the tape holds it during cutting.
- The two pin holes are 0.252 in across. They go through the wood and 1/4 in into a scrap board underneath, which must not move between the two sides.
- The trivets are cut out last, from the back. Their own bounding boxes and pin holes aren't used, so designs made with and without `--pins` can be mixed.

## Checking designs

    python3 -m pip install svgelements
    python3 tools/verify.py gallery designs rows

This re-reads the exported files, simulates flipping the wood like a page, and reports any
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

With `--pins`, the rectangle around the design is only a guide, showing the
smallest board. Without it, the rectangle is the bounding box, the exact size of the
blank. On circles and hexagons it's another outside cut, right through. Cut it
with the top, before flipping the wood, so that the blank's centre can be found
exactly for the back. Skip it only if the blank is already the exact size. On
squares it's only a guide, because the trivet's own outline does the same job:
cut the outline with the top instead. Other CAM software ignores these settings,
so set the depths there.

## License

[MIT](LICENSE)
