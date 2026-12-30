# Trivet generator

`trivet.py` creates two-sided wooden trivet designs for a CNC router: slots cut
halfway through from the top, wood flipped, slots cut halfway through from the
back. Light shows where the two sets cross. It writes SVG cutting paths, preview
images and cutting steps. `README.md` covers usage and options.

## Layout

- `trivet.py`: the whole program. Needs numpy, shapely 2, pillow, and reportlab for the PDF (`requirements.txt`).
- `combine.py`: lays finished designs out in a row, cut from one board. Works from their saved files, not by making them again.
- `rows/`: its default output, ignored by git. The user's own; don't delete without asking.
- `gallery/`: twelve chosen designs, `gallery.png`, `trivet_gallery.pdf` and a `README.md` with the commands that recreate them. Also `row_spiral_basket/`, an example made by `combine.py` from two of them; make it again, then the PDF (its last page), if they or `combine.py` change. Tracked in git.
- `designs/`: default output, ignored by git. The user's own trial designs land here; don't delete them without asking.
- `svg-samples/`, `images/`: the user's original designs and photos of the finished pieces.
- `tools/verify.py`: independent check of exported files. Also needs svgelements.
- `tools/make_gallery_pdf.py`: rebuilds the PDF. Also needs reportlab (below 3.7 on Python 3.8).

The user's Mac has Python 3.8.2, so keep the code compatible with it. Install
the tools' extra libraries in a virtual environment outside Google Drive.

## The user's design rules

1. A design is one file used on both sides (wood flipped, or flipped and turned), or two files (wood flipped only).
2. The same shape appears on both faces.
3. The cutter diameter is selectable; default 1/4 in.
4. Paths are closed shapes slightly wider than the cutter, for a roughing pass and a finish pass.
5. At least one cutter diameter of wood remains between slots on a face.
6. No large uncut areas.
7. Most important: the see-through crossings are frequent and evenly spread, so the piece feels balanced.
8. Both ends of every slot show completely through a slot on the other face.

## How it works

`attempt()` makes one candidate: `draw()` (every random choice) -> `build()`
(`layout()`, `end_on_crossings()`, `widen()`, `measure()`) -> `problems()` and
`one_piece()`. `create()` keeps the best `score()` of `--tries` candidates, and
searches up to five times longer if none pass.

- **Patterns** return centrelines that overrun the blank, most important first. `@pattern(modes, blanks)` registers one, with the ways it can be cut and the blanks it suits. The docstring is its `--list` description.
- **`layout()`** trims centrelines to the border and to each other. This is what guarantees rule 5.
- **`end_on_crossings()`** guarantees rule 8. Slots on both faces have equal width, so an end shows fully exactly when it sits on an opposite centreline. Trimming one path can remove a crossing another needs, so it repeats until stable. With one file for both faces, both copies of a path must be trimmed alike.
- **`replay()`** (`--details`) repeats a design by replaying the options in its `details.json`, then compares parameters and measurements. `requested` in that file records the pattern and mode as asked for (`random`, `auto`), because they feed the random numbers; the top-level `pattern` and `mode` are what was picked. By the user's choice no other option except `--out` is allowed with it.
- **`adjust()`** (`--adjust`) replays a design, then changes only clearance, margin or cutter. It keeps the drawn centrelines if they still fit (`crowded()`), otherwise repeats the same random choices (`Design.state`) so the spacing adapts. Strength rules stay hard; balance limits become notes. The file saves the whole original in `adjusted_from` and the edits in `changes`, and a second adjustment starts again from the original.
- **`one_piece()`** checks that all the wood stays joined through the two layers.
- **`problems()`** holds the hard limits, **`score()`** the preference for even light.

## Conventions that are easy to break

- Units are inches, origin at the centre, y down. SVGs are 72 units per inch with real `in` sizes, like the samples.
- Both faces are held as seen from the top. A separate back file is mirrored only on export.
- The flip is left to right, like a page. For `rotate`, squares and circles are then turned 90 degrees clockwise. Turning a hexagon 60 degrees is impractical (the user starts from a rectangular blank), so it gets a separate back file with the turn built in and is only flipped. `wood_turn()` decides for every design whether the top file can also cut the back (the user wants one file whenever that works), allowing only turns that suit the blank: 0 or 180 for hexagons, any quarter turn for squares and circles. A 180 turn is written as flipping top to bottom, one step that can't be forgotten. `mode` in `details.json` still says how the design was made (`rotate`, `two`), not how many files it has. `back_from_same_file()`, `how_to_cut()` and `tools/verify.py` (which reads the flip from the steps in `how_to_cut.md`) must agree on this.
- `how_to_cut.md` is Markdown and must print on one page (the user's request), so its picture (`NAME_3d.png`) sits beside the lists. `write_pdf()` turns it into `how_to_cut.pdf`; it understands only the Markdown that `how_to_cut()` writes, so change both together, and it is skipped with a message if reportlab is missing. The user runs Python 3.13 in `~/python3.13`; test with it and 3.8. It starts with the command that makes the design again (`commands_for()`; two commands for an adjusted design, and defaults are left out, so changing `DEFAULTS` breaks saved commands), then the rectangular blank: the finished size rounded up to 1/8 in, so 7 in high by default for every shape. The user wants no spare wood at the edges. The user nearly always cuts the box out with the top, then finds the centre of the flipped piece with the Shaper's probe and grid. Alignment depends on a perfectly rectangular blank with the design centred on it, so both must stay prominent in the steps.
- Hexagon size is across the flats, with points at left and right.
- The Shaper Origin attributes (`shaper:cutType`, `cutDepth` in mm, `cutOffset`, `toolDia`) copy what Shaper Studio exports. By the user's choice the slots are `pocket` cuts, the bounding box (`rough_blank()`, which is also the SVG's size; always the last path) is an `outside` cut on circles and hexagons and a `guide` on squares, where the outline is cut with the top instead of last, and `cutDepth` is half the thickness for slots and all of it for the outline and the box (each cut once, right through), each plus 0.01 in (`EXTRA_DEPTH`) for uneven wood; `toolDia` is the design's cutter. The user's hexagon samples use an older form (`pathType`, depth in metres). Studio defaulted to a 1/8 in cutter when `toolDia` was missing.
- `combine.py` (all by the user's choice unless noted): the gap between outlines is exactly 2 x cutter; the board is flipped end for end; 0.255 in holes at both ends fit any 1/4 in guide pins (cutter shanks will do), which are taken out before cutting because the tape holds the wood, and go 1/4 in into a scrap board; all designs share one cutter. Not the user's request but needed: same thickness, cutter at most 1/4 in, and every outline cut last from the back, squares too, or the pieces would come loose before the flip. The board can't turn per design, so the back file holds each design already turned the opposite way. It reads the flip from the steps in each `how_to_cut.md`, so changing that wording means changing `wood_turn()` in `combine.py` and `read_faces()` in `tools/verify.py`. It parses only the path commands `path_data()` writes.
- Slot outlines are exported as lines and true arcs within 0.0008 in.
- Same seed and options give the same design. `--seed` defaults to 83705 (`SEED`) by the user's choice; `--seed random` picks one. Changing a pattern, the limits, the score or the order of random calls breaks the commands listed in `gallery/README.md` and the PDF. The SVGs in `gallery/` are the lasting copies. If results change, rerun the commands and update both documents.

## Background to the numbers

- The limits in `problems()` were set by measuring the user's finished trivets, which all meet the light and coverage limits. Two of them break rule 5: Arcs narrows to about 0.14 in, the hexagon to 0.22 in.
- The samples' slots are about 0.26 to 0.28 in wide for a 1/4 in cutter, hence the 0.03 in clearance.
- The minimum border went from 0.45 to 0.3 in when rule 8 was added, because trimmed ends already leave extra wood at the edge.
- `boxes` is not offered at random on squares, and `basket` only suits squares. `boxes`, `ripple`, `chevron` and `spiral` (on circles and squares) pass least often.
- Spirals on hexagons always have six arms (`six_arms()`): round for `spiral`, hexagonal for `hexspiral`, both chosen by the user from samples. `hexspiral` reaches `random` only by replacing `spiral` on a hexagon, because a new name in the shuffled list would change every `random` command, including one in the gallery; do the same for future patterns. With one to five arms about 1 in 900 passed, because the corners stayed dark; with six about half do, scoring roughly 75 to 85.

## After changing the generator

1. Make designs in a temporary folder, covering every pattern, all three modes and blanks, and other cutters (1/8, 6mm, 3/8).
2. Run `python3 tools/verify.py FOLDER`. Everything should be OK. Also combine some of them with `combine.py` and check that folder.
3. Look at the preview images. Passing the checks does not mean it looks good.

A candidate takes roughly 0.2 s and a design about 10 s, so run patterns in
parallel. Building the measurements on distances to whole polygons was several
times slower than the present nearest-edge-point method.

## Git and Google Drive

The project stays in Google Drive by the user's choice. Drive puts empty
`Icon<carriage return>` files in every folder, including `.git`, which causes
`bad ref` errors. The user's shell function `fixgit` (in `~/.zshrc` and
`~/.bashrc`) removes them and `.DS_Store` from `.git`. `.gitignore` covers the
rest. The user makes the commits.

## Not settled yet

- Wood thickness: 1/2 in is assumed, not confirmed. It sets the cut depth.
- Whether 0.03 in clearance, 7 in size and the 0.3 in border suit the user.
- Which designs the user likes. The score should be tuned to that.
- Nothing has been reported as cut, or loaded into CNC software, yet.
