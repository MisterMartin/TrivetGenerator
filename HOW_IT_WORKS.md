# How trivet.py works

`trivet.py` makes random slot layouts, forces them to obey the geometry rules,
throws out any that fail the strength or balance checks, and exports the
best-scoring one. By default it tries 40 candidates per design. If none of them
pass, it keeps going up to 200, stopping at the first that does.

See `README.md` for usage and options.

## Making one candidate: `attempt()`

1. **Draw**, `draw()`: a pattern function such as `waves`, `spiral` or `basket`
   picks random parameters and returns slot centrelines that run past the edge
   of the blank. All the random choices for the candidate's shape happen here.
   The back depends on the mode:
   - `flip`: the same slots are used on both sides.
   - `rotate`: the same slots are used, turned on the back.
   - `two`: the back is a separate copy of the lines, turned and possibly
     mirrored.
2. **Trim for strength**, `layout()`: lines are clipped to the border and added
   one at a time. Each new line loses any part that comes too close to those
   already placed. This keeps at least one cutter diameter of wood between
   slots, and it is why patterns list their most important lines first.
3. **Trim the ends**, `end_on_crossings()`: each path is shortened so both ends
   sit on the centreline of a slot on the other face. Slots on both faces are
   equally wide, so the whole rounded end then shows through. Shortening one
   path can remove a crossing another needs, so this repeats until nothing
   changes.
4. **Widen**, `widen()`: centrelines become closed, round-ended slots of cutter
   diameter plus clearance (0.25 + 0.03 in by default).
5. **Measure**, `measure()`: calculates the thinnest wood, the largest uncut and
   dark areas, the number and size of openings, the open share, how patchy the
   light is, and how far off centre it is.

## Choosing the best: `create()`

- **Hard limits**, `problems()`: rejects a candidate with, for example, fewer
  than 24 openings, an open area outside 5-24%, or lopsided or patchy light. The
  limits were calibrated on the finished sample trivets.
- **Holding together**, `one_piece()`: checks that all the remaining wood is
  connected through the two layers.
- **Score**, `score()`: starts at 100 and deducts for uneven light, large dark
  or uncut areas, off-centre light, too little light and tiny specks. The
  highest score wins.

## Output: `store()` and `save()`

- **SVG cutting paths**: real inch sizes, slot outlines as lines and true arcs,
  and Shaper Origin attributes for cut type, depth and cutter. There is always a
  top file and a back file. The back file includes any turning or mirroring, so
  the wood is always just flipped left to right, like a page. `--pins` adds a
  margin and two guide pin holes.
- **Preview images**, including the 3D picture used in the instructions.
- **Cutting steps**: `how_to_cut.md`, plus a PDF if reportlab is installed.
- **`details.json`**: the settings and measurements needed to make the design
  again.

## Repeating or changing a design

- **Same seed and options** always give the same design. The default seed is
  83705; use `--seed random` for something new.
- **`--details FILE`** remakes a saved design and checks that it matches.
- **`--adjust FILE`** changes only clearance, margin or cutter, or adds guide
  pins. It keeps the
  slots where they were if they still fit, and otherwise repeats the same random
  choices with new spacing.

## Patterns

`python3 trivet.py --list` describes them. To add one, write a function with the
`@pattern(...)` decorator that returns centrelines and parameters. The trimming,
checking and export then apply automatically. A new name does change what
existing `--pattern random` commands produce, which breaks saved commands that
rely on it.
