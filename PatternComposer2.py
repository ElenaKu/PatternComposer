#!/usr/bin/env python3
"""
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

Layouts (the buttons on the left):
  Scatter    Dense, Airy, Packed (allover, motifs overlap), Spaced (sparse),
             Tossed (turned every way), One-way (directional), Two-way (up/down)
  Repeat     Grid (picked by score), Full drop, Half drop, Half brick, Mirror,
             Diagonal (selected motifs in turn, upright, dense diagonal rows: the lower motif
             covers the stem of the one above; sliders Density and Drop),
             Columns (motifs in turn in vertical chains, head on the stem end above,
             half drop; mirror every other motif or every other column)
  Structure  Symmetry, Mosaic, Stripe, Lattice (ogee / diamond / scale
             framework), Trailing (vines join the motifs), Morris (Packed laid out
             like a Morris print: mirrored in pairs, large motifs on the bends of an
             invisible meander, medium ones along it, small ones in the gaps; Wave),
             Botanical (the motifs grow out of one another: every stem end hides
             behind a neighbour, turned along a slow flow, flowers first)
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
  "Creative Fabrica" (opened pattern): <folder>/composed_patterns/creative_fabrica/pattern_NNN/
      two 3:2 preview JPGs + pattern_NNN.zip with an SVG, an EPS (needs Inkscape) and a 5000 px PNG per background
      and on a transparent background
  "Adobe Stock" (opened pattern): <folder>/composed_patterns/adobe_stock/pattern_NNN/
      pattern_NNN.eps (the first 3 backgrounds side by side on white, soft shadows, vector) +
      pattern_NNN.jpg (the same picture); adobe_stock/adobe_stock.csv: title + keywords
  Star on a pattern = My collection (kept in composed_patterns/my_collection.json);
  "Export without background": <folder>/composed_patterns/my_collections/collection_NNN/
      pattern_001.png (5000 px, transparent) + .svg (+ .eps with Inkscape) ..., collection.json
  Zoom bar: Scale 33% / 50% (the tile repeated 3x3 / 2x2, smaller motifs) / 100% /
      200% (twice the size) for Save PNG and Save SVG: <name>_50pct.png ...
  My collection: a click opens the pattern on the backgrounds; "Export with
      backgrounds" adds pattern_001_<colour>.png/.svg for every My colour
  "Auto" (next to Compose): every layout by itself, the best pattern of each, for
      the selected motifs, for up to 5 best motif sets of the folder (Fit), or for
      every motif of the folder alone; one group per run, "Export with backgrounds":
      <folder>/composed_patterns/auto/<group>_NNN/pattern_001.png/.svg + _<colour>
  "Save collection": <folder>/composed_patterns/collections/<name>_collection_NNN/
     01_hero_*.png/.svg ... 06_trailing.png/.svg (4096 px tiles), board.png,
     collection.json

Editing by hand: "Edit" on an opened pattern opens a page where a motif is clicked
and then dragged, turned, resized, mirrored, replaced or deleted; the tile stays
seamless, Save puts the change back into the pattern and its backgrounds.

Debugging: "motif analysis" in the top line of the page opens a page with every
motif of the folder measured (outline straight / curved, line thickness, symmetry,
weight, colours) and the companions that go with it, with the numbers behind them.

Install:
    pip install pillow numpy scipy resvg-py      (resvg-py only for SVG motifs)
    Inkscape 1.x (inkscape.org) only for the EPS files of the Creative Fabrica pack

Usage:
    python PatternComposer2.py                     (the last folder, or pick one)
    python PatternComposer2.py D:\\motifs\\nordic_flora
    python PatternComposer2.py D:\\motifs\\nordic_flora --port 8762

The folder line at the top of the page (folder icon + name) opens a folder
dialog: the motifs of the chosen folder replace the current ones, results are
saved into its composed_patterns. The last folder is remembered in
~/.patterncomposer2.json and opened when the program starts without a folder.

The program itself is the folder pc2 next to this file, one module per topic
(see pc2/__init__.py); keep the two together.

Website (every visitor uploads their own motifs and downloads the files):
    python PatternComposer2.py --site              (port 7860, or $PORT)
    See SITE.md for putting it online.
"""

from pc2.server import main

if __name__ == '__main__':
    main(__doc__)
