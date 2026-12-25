# Trivet designer

Creates two-sided trivet designs: slots cut halfway through from the top, and
halfway through from the back, so light shows where they cross.

## Setup (once)

    python3 -m pip install -r requirements.txt

## Use

    python3 trivet.py                                 # one random design
    python3 trivet.py --count 12                      # twelve designs and a gallery picture
    python3 trivet.py --pattern spiral --blank circle
    python3 trivet.py --cutter 1/8 --size 8           # inches; 6mm also works
    python3 trivet.py --list                          # describe the patterns
    python3 trivet.py --help                          # every option

Each design gets its own folder in `designs/`:

| File | What it is |
|---|---|
| `NAME.svg` | Cutting paths, when one file does both sides |
| `NAME_top.svg`, `NAME_back.svg` | Cutting paths, when the sides differ. The back is already mirrored |
| `NAME_preview.png` | Finished piece, light pattern, top face and back face |
| `how_to_cut.txt` | Which file to cut, and how to flip and turn the wood |
| `details.json` | Settings and measurements |

To make a design again, repeat the command with the `seed` in its `details.json`.

## Rules every design meets

- Slots are the cutter diameter plus `--clearance` (0.03 in) wide, for a roughing and a finish pass.
- At least one cutter diameter of wood remains between slots on the same face.
- Both ends of every slot show completely through a slot on the opposite face.
- No large uncut or dark areas, no overlong openings, and evenly spread light.
- All the remaining wood is joined in one piece.

The program tries `--tries` candidates (40) and keeps the best balanced one.
More tries give better balance but take longer.

SVGs are full size. Each path carries a Shaper Origin cut depth of half of
`--thickness` (0.5 in); other CAM software ignores it, so set the depth there.
