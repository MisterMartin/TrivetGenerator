# Gallery

[![All twelve designs](gallery.png)](gallery.png)

The same designs with notes are in [trivet_gallery.pdf](trivet_gallery.pdf).

Run these commands from the project folder, the one above this. They recreate
the designs in `designs/`:

| Design | Command |
|---|---|
| [bars_square_83705-1](bars_square_83705-1/bars_square_83705-1_preview.png) | `python3 trivet.py --pattern bars --seed 83705 --tries 30` |
| [basket_square_83705-1](basket_square_83705-1/basket_square_83705-1_preview.png) | `python3 trivet.py --pattern basket --seed 83705 --tries 30` |
| [boxes_hexagon_83705-1](boxes_hexagon_83705-1/boxes_hexagon_83705-1_preview.png) | `python3 trivet.py --pattern boxes --seed 83705 --tries 30` |
| [chevron_circle_83705-1](chevron_circle_83705-1/chevron_circle_83705-1_preview.png) | `python3 trivet.py --pattern chevron --seed 83705 --tries 30` |
| [cube_circle_83705-1](cube_circle_83705-1/cube_circle_83705-1_preview.png) | `python3 trivet.py --pattern cube --seed 83705 --tries 30` |
| [flow_circle_83705-1](flow_circle_83705-1/flow_circle_83705-1_preview.png) | `python3 trivet.py --pattern flow --seed 83705 --tries 30` |
| [pinwheel_circle_83705-1](pinwheel_circle_83705-1/pinwheel_circle_83705-1_preview.png) | `python3 trivet.py --pattern pinwheel --seed 83705 --tries 30` |
| [pinwheel_circle_83706-1](pinwheel_circle_83706-1/pinwheel_circle_83706-1_preview.png) | `python3 trivet.py --seed 83706 --tries 30` |
| [ripple_square_83705-1](ripple_square_83705-1/ripple_square_83705-1_preview.png) | `python3 trivet.py --pattern ripple --seed 83705 --tries 30` |
| [spiral_circle_83709-1](spiral_circle_83709-1/spiral_circle_83709-1_preview.png) | `python3 trivet.py --pattern spiral --blank circle --seed 83709 --tries 40` |
| [waves_hexagon_83705-1](waves_hexagon_83705-1/waves_hexagon_83705-1_preview.png) | `python3 trivet.py --pattern waves --seed 83705 --tries 30` |
| [zigzag_circle_83705-1](zigzag_circle_83705-1/zigzag_circle_83705-1_preview.png) | `python3 trivet.py --pattern zigzag --seed 83705 --tries 30` |

If the way `trivet.py` generates designs changes, these commands may give
different results. The SVGs in this folder stay as they are.

## Two designs from one board

[![The spiral and the basket side by side on one board, top and back](row_spiral_basket/row_spiral_basket_preview.png)](row_spiral_basket/)

[row_spiral_basket](row_spiral_basket/) holds `spiral_circle_83709-1` and
`basket_square_83705-1`, laid out by `combine.py` to be cut from one board. The
[cutting steps](row_spiral_basket/how_to_cut.md) include the board size and how to
flip it. To make it again, in `rows/`:

    python3 combine.py gallery/spiral_circle_83709-1 gallery/basket_square_83705-1 --name row_spiral_basket
