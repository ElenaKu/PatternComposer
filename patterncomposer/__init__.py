r"""
PatternComposer 2 - seamless PNG patterns from a folder of motifs (SVG + PNG).

You pick motifs in the browser, choose a layout and press
"Compose". The program builds many layouts, scores every one of them against
surface-pattern design rules and shows only the best six.

What is decided automatically:
  * motif roles (hero / medium / filler) from visual complexity
  * motif sizes, rotation (upright motifs only tilt), mirroring
    (two optional overrides: Size S/M/L/XL and Rotation Auto/Off/Tilt/Free)

Per motif (corner badge on its thumbnail, remembered in
composed_patterns/motif_settings.json):
  * upright only - the motif is never turned, whatever Rotation says
  * bottom / top end hidden - upright, and that end (e.g. a cut stem) is
    always placed under another motif, which is drawn on top of it.
    Dense, Airy and Symmetry styles; Grid keeps such motifs upright only,
    Mosaic mirrors the whole tile and cannot keep them upright.
  * placement on a torus - every layout is seamless by construction
  * real-silhouette collisions, gap filling with small motifs
  * background colours taken from the motif palette, contrast-checked;
    Background "Mesh" turns that colour into a soft seamless mesh gradient
  * Suggest (next to My colours): 3-5 backgrounds worked out from the selected
    motifs' colours (contrast, complementary, harmonies, the motifs' own colours);
    click one to put it first in My colours and compose with it
  * quality score: holes, stripes ("tracking"), density, repeats of the same
    motif side by side, colour balance, hero spacing, size hierarchy
    and one motif taking over the tile (more than 38 % of all copies)
  * small motifs: with fewer than three of them the medium motifs join in at
    small size; every hole gets the motif whose nearest copy is farthest
  * under every result: the math behind it (copies per motif, sizes and
    their ratios, angles, placement rule, what the score lost points for)

Layouts (the buttons on the left):
  Scatter    Dense, Airy, Packed (allover, motifs overlap), Spaced (sparse),
             Tossed (turned every way), One-way (directional), Two-way (up/down)
             Fractal (every motif at four sizes, each 0.618 - the golden ratio -
             of the one before; the largest are spread by the R2 quasi-random
             sequence, the smaller ones go into the widest gaps)
  Repeat     Grid (picked by score), Full drop, Half drop, Half brick, Mirror,
             Diagonal (selected motifs in turn, upright, dense diagonal rows: the lower motif
             covers the stem of the one above; sliders Density and Drop),
             Columns (motifs in turn in vertical chains, head on the stem end above,
             half drop; mirror every other motif or every other column)
  Structure  Symmetry, Mosaic, Stripe, Lattice (ogee / diamond / scale
             framework), Trailing (vines join the motifs), Morris (Packed laid out
             like a Morris print: mirrored in pairs, large motifs on the bends of an
             invisible meander, medium ones along it, small ones in the gaps; Wave)
  Placed     Border (band along one edge, repeats left-right) / placement
             (one bouquet), Medallion (radial mandala: a single image, or Repeat
             Grid / Half drop: repeated seamlessly, small motifs in the gaps)
  Collection hero print + coordinates in one palette taken from the motifs:
             Hero (all motifs; ogee / allover / half drop / diamond / scale /
             airy in turn), Blender (the simplest motif tossed sparsely),
             Geometric (argyle / harlequin / chevron), Stripe (wide / ticking /
             awning), Check (gingham / spot), Trailing (smaller motifs on vines),
             shown together on a collection board. "More" gives the next one.
Ordered layouts (Grid, Stripe, Lattice, Trailing) keep marked motifs upright
but do not hide their ends.

Styles in detail: Symmetry keeps every motif
whole and repeats it by turns and mirrors (pinwheel, half-turn, mirror,
rosette). Mosaic works like Repper: a piece of a
scattered layout is mirrored over the plane (mirror, square, hexagon and
triangle kaleidoscopes); the best piece for every tiling is picked by score.
Hexagon and triangle tiles are rectangular, not square - that is correct.

Output (click a result, then "Save PNG"):
  <folder>/composed_patterns/<name>.png              4096 px tile, 300 DPI
  <folder>/composed_patterns/previews/<name>_3x3.png 3 x 3 repeat (3 x 1 for a
                                                     border, none for a single image)
  <folder>/composed_patterns/layouts/<name>.json     layout (re-render later)
"Save SVG": <folder>/composed_patterns/<name>.svg    the same seamless tile as SVG
     (same print size). SVG motifs stay vectors (defined once, placed as clones /
     symbols), PNG motifs and Mesh backgrounds are embedded images, Mosaic is
     one embedded image (its mirrors cut through the motifs).
  "Creative Fabrica" (opened pattern): <folder>/composed_patterns/creative_fabrica/<name>/
      two 3:2 preview JPGs + <name>.zip with an SVG and a 5000 px JPG per background
  "Save collection": <folder>/composed_patterns/collections/<name>_collection_NNN/
     01_hero_*.png/.svg ... 06_trailing.png/.svg (4096 px tiles), board.png,
     collection.json

Install:
    pip install pillow numpy scipy resvg-py      (resvg-py only for SVG motifs)

Usage:
    python PatternComposer2.py D:\motifs\nordic_flora
    python PatternComposer2.py D:\motifs\nordic_flora --port 8762
    python -m patterncomposer D:\motifs\nordic_flora
    python -m patterncomposer --site     website: every visitor uploads their own
                                         motifs (add --public to listen on all
                                         network addresses)
"""
