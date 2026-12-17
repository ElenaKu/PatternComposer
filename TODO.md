# Pattern Composer: to-do

Task list agreed on 2 December 2026, moved to `main` the same day. Work happens in
`PatternComposer2.py`, whose code is in the folder `pc2` since 7 December (and `pattern_ui.py`). The branch `pattern-composer-unified` (the
`patterncomposer` package) is given up: Elena did not like it. The items below were
first built there. Each one is ported into PatternComposer2.py only when its turn
comes, and only where it keeps the interface small. The PR named in an item is the
branch version to port from.

## Goal

One Pattern Composer: all functionality of PatternComposer 2 and Pattern UI in one
program, published as a website with a good new interface.

Principles:

- Composition comes first. Recolouring is less important and comes later.
- Everything is plain math, no AI models.
- Minimum of settings: the program decides, the user picks from the results.
- No black box: the placement rule and the numbers are shown under every result.
- No dropdown lists in the interface, tabs instead.
- The interface stays as small and simple as possible.

## Being done in another thread

- The math under every result, with a switch that hides it.
- New layout Fractal: every motif at four sizes, each 0.618 of the one before.

## Composition

- [x] Dense, three or more motifs: small motifs take turns (mediums and large ones
      join at small size when there are fewer than three small motifs), every hole
      gets the motif whose nearest copy is farthest, small motifs never outnumber the
      others by more than 1.618.
      Done in main: fill_holes(spread=True). Most frequent motif: Dense 4 motifs
      59-60 % -> 26-31 % of all copies, Tossed 3 motifs 46-50 % -> 35-38 %.
- [x] Score rule "repeats": a motif with more than 38 % of all copies loses points.
      Done in main: WEIGHTS repeats=10.
- [x] A wide hole gets one motif of up to medium size instead of several small ones.
      Done in main: fill_holes: up to medium size when spreading.
- [x] Golden-ratio size ladder (sizes x0.618, copies x1.618) for Dense, Airy, Packed
      and Spaced with one or two motifs (PR #44: +1 to +9 score points).
      Done in main: build_ladder (shared with Fractal). Best score, before -> after:
      Dense 1 motif 82-83 -> 84-85, Dense 2 77 -> 83-84, Airy 2 72-74 -> 85, Spaced 2
      69-72 -> 73-74, Packed 1 91-92 -> 87-88. With 2 motifs both now appear about equally
      (was 79-87 % one motif).
- [x] Golden-ratio sizes in the scattered layouts with three or more motifs, large
      motifs on a Fibonacci lattice (PR #44).
      Done in main: SCATTER_RULES: every plain scatter candidate draws
      classic or golden sizes and spread or Fibonacci-lattice heroes; the score picks.
- [x] Golden ring: small motifs around a large one by the golden angle (137.5 degrees)
      (PR #44).
      Done in main: SCATTER_RULES small=ring.
- [x] Blue noise for small motifs (guaranteed minimum distance between neighbours)
      (PR #44).
      Done in main: SCATTER_RULES small=blue. On the cranes (Dense, 4 motifs) the best
      six mixed all rules; golden heroes won 5 of 6. Picture: todo-main1/composition2.png.
- [x] Visual weight balance: the centre of mass of the tile close to its middle
      (PR #44).
      Done in main: score rule balance (6 points).
- [x] The wallpaper symmetry groups as layouts: 12 of the 17 fit a square tile
      (PR #44).
      Done in main: Symmetry tries 6 of the 12 groups per Compose, More the
      next 6. Best score on 3 crane motifs 83-85 -> 84-87.
- [x] Colour harmony in the score: hue angles on the colour wheel, the 60-30-10 rule
      (PR #44).
      Done in main: score rules harmony and proportion (4 points each). The
      three new rules cost every layout 1-3 points, so scores are a little lower overall.

## Smart Pattern Composer: motif analytics (no AI models)

- [x] Measure every motif once when a folder is loaded: visual weight, lightness,
      direction, roundness, lacy or solid, main colours (PR #45).
      Done in main: measure(), once per motif, shown when you hover a motif in the Fit table.
- [x] Pair score and suggested motif sets ("this large motif goes best with these"),
      a Fit button with the table (PR #45).
      Done in main: Fit button next to Compose. Several motifs: best sets + pair table
      (hover a number for its parts). One motif: its best partners in its folder.
- [ ] Assign the roles by weight and contrast, not by complexity alone (PR #45; check
      on the cranes: they came out as fillers there).
      Not changed in main: with the branch formula the leaves become the large motifs
      and a crane is still a filler (Dense 4 cranes: best score 80 -> 75). Needs the
      good / bad sets from Elena.
      8 Dec: roles now come from the native scale (how big the motif is drawn on its
      own canvas, plus the number of SVG shapes) when the motifs differ in it by 1.6x
      or more; otherwise complexity as before. Romantic Serenade (74 motifs): 24 of 24
      scenes are heroes (complexity: 13). Cranes not re-checked yet.
- [x] Warn about a motif that does not fit the others (PR #45).
      Done in main: Compose warns when a motif has a mean pair score below 45.
- [ ] Tune the weights on a few motif sets Elena calls good and a few she calls bad.
- [ ] Later: check the formulas against what sells on Spoonflower.

## Auto and export (asked 3 Dec, in PatternComposer2.py, not on the website yet)

- [x] All layouts for the selected motifs, the best pattern of each, sorted by score.
- [x] Whole folder: every motif alone in every layout.
- [x] Folder analyser: up to 5 best motif sets (Fit), each built in every layout.
- [x] Auto results in groups (collections): all to My collection, export of the group
      without and with backgrounds (My colours) into composed_patterns/auto.
- [x] My collection: a click shows the pattern on the backgrounds, Export with
      backgrounds.
- [x] Save at another scale: 33 %, 50 % (repeated 3x3, 2x2), 100 %, 200 %.
      Done in main: button Auto next to Compose, Scale in the zoom bar. On 2 crane
      motifs all 22 layouts took 108 s; each motif of the folder takes about 2 minutes.

## From Pattern UI

- [x] Block layouts in automatic mode: one block (bouquet) repeated as half drop,
      brick or grid (PR #46).
      Done in main: layout Blocks (Repeat group). The bouquet is a dense scatter in a
      disc (radius 0.245 of the tile), 2 x 2 per tile, all alike / all mirrored / every
      other column, row or checker mirrored; the best of each lattice by score. On 4
      crane motifs: scores 77-79.
- [x] Edit step: the Pattern UI editor opened on a chosen result (PR #46, #47).
      Done in main: Edit button on an opened result starts the Pattern UI editor
      (port 8769 or the next free one) with the result placed in it. SVG motifs only,
      not on the website.

## Collection and companions

- [x] Coordinates made of the motifs (motif row, motif spot, silhouette check, tone on
      tone) and more geometric families: scales, paisley, honeycomb, wave, basket
      weave, golden dots (PR #48).
      Done in main: blender tossed / tone on tone, stripe motif row, check motif spot /
      silhouette check, geometric scales / honeycomb / wave / basket / golden dots /
      paisley (all 19 coordinates checked on the cranes: todo-dec7/coordinates.png).
- [x] Several variants per coordinate (next variant button) and a choice of which
      coordinates go into a collection (PR #48).
      Done in main: on the collection board the circle arrow gives the next variant of a
      coordinate, the tick leaves it out of Save collection (the hero always stays).

## Recolouring (later, after composition)

- [x] Better colours in Pattern UI: motif colours split into as many groups as the
      palette has colours, shades kept as lighter and darker steps instead of 4 flat
      colours (PR #49).
      Done in main: pc2/recolor.py (OKLab groups, lightness rank, shades as steps, kept
      apart from the background), used by the editor and by Colorways.
- [x] Palette from a reference picture: 5-7 colours with their shares, shown as a strip
      where one click removes a colour (PR #49).
      Done in main: in the editor (From image) and in PatternComposer 2 (From picture in
      the Backgrounds window: a strip, width = share, a click leaves a colour out).

- [x] Half drop / Grid / Brick / Full drop: with no sizes set on the motifs, all motifs
      the same width (Elena, 8 Dec: it sized them by the widest one). Done in
      pc2/repeats.py: one width for all, the largest that lets every motif fit its cell
      both ways; with a size set on any motif (or Rotation Tilt / Free) as before.

## Website

- [x] Interface mock-up for Elena to review: https://claude.ai/artifact/GcSxT4HJ5Lhc8Ze3TQRot2
      Elena chose variant A: motifs left, the pattern large in the middle with its six
      results under it, layouts and settings right.
- [x] Where the calculation runs: on a server. Measured on one core: Dense 14.6 s,
      Symmetry 10.5 s, Grid 1.3 s per Compose, about 0.5 GB per active visitor. In the
      browser it would need about 30 MB of Pyodide before the first Compose, run 2-3x
      slower, and the SVG rendering would have to be rewritten.
- [x] The page laid out as variant A (PR #62). Not yet: the first website (3 Dec)
      keeps the PatternComposer 2 page as it is, so it could go online the same day.
      Done 8 Dec, with --site only (the program on the PC keeps its page): motifs and
      uploads left, the chosen result large in the middle (the tile repeated) with the
      six results under it (a click shows one big, a click on the big one opens its
      backgrounds, colorways and downloads), layouts and settings right.
- [x] Uploads and downloads instead of folders on disk (PR #62).
      Done in main: `python PatternComposer2.py --site`. "+ Upload motifs" (or drop
      files on the page), every Save arrives as a download, a folder as a ZIP.
- [x] Separate state per visitor: motifs, results and settings (PR #62).
      Done in main: a cookie per visitor, own temporary folder, forgotten after 3 hours
      idle; at most 20 visitors at once, 40 motifs each; one Compose at a time.
- [x] Compose is slow (Elena, 8 Dec: likes the result, strongly dislikes the wait; the
      user must see results that are already polished, so no "show first, polish later").
      Measured 8 Dec on 8 PNG motifs, 2 cores: Dense / Airy / Packed / Spaced / Tossed
      took 9-10 s, of which Improve 3.6 s and the defect repair 4.9 s: both have a fixed
      time budget per shown result (0.6 s and 0.8 s x 6 results, one after another), so
      a faster machine did not help. Building the 40 candidates takes about 1.4 s,
      scoring 0.2 s, the six previews 0.1 s. Motifs are drawn once at load (cached).
      Others: Grid 0.2 s, Half drop 1.4 s, Symmetry 2 s, Botanical 3.8 s, Mosaic 5.6 s.
      Done (pc2/polish.py): the six results are polished at the same time, each in its
      own worker process (as many as the machine has cores, at most 6), with the same
      budgets and the same scores; shown when all are ready. Workers start with the
      program and are reused; if one dies, that Compose is polished one after another
      and new workers are started. On 2 cores Dense went from 10.2 s to 6.1 s; with 6
      or more cores the six polishes take the time of one (about 1.4 s), so about 3 s.
      To be measured on Elena's machine.
- [x] The polishing loop in a fast language (Elena, 8 Dec: "let us rewrite it at once").
      Measured 8 Dec: one scored move takes about 13 ms (about 75 moves a
      second): 42 % rebuilding the layout grid from all motifs for every move, 39 % the
      score, 20 % the distance map; about a third is already compiled code (scipy,
      numpy). The budgets are in seconds, so a faster loop gives more moves in the
      same time, and a shorter wait only if the budgets are cut with it (0.3 s of
      Improve already gives 92 % of the gain of 0.6 s). A port means the layout grid
      and the whole score written twice and kept the same. Cheaper first steps: change
      one motif on the grid instead of rebuilding it; build the 40 candidates in the
      workers too (1.4 s -> about 0.3 s).
      Done 8 Dec (the cheaper steps; the port itself is still open): Improve keeps a
      count of motifs and margins on every grid cell, so taking a motif away is a
      subtraction (scored moves 105 -> 157 a second, the same scores as a full rebuild,
      checked on 18 layouts); the 40 free-scatter candidates are built and scored in
      the polishing workers. On 4 cores: candidates 1.6-2.0 s -> 0.5-0.9 s, Dense /
      Airy / Packed / Tossed Compose 3.3-4.7 s -> 2.2-3.4 s.
      Done 17 Dec (Elena: "Полное ускорение на быстром языке"): the inner loops are
      compiled with Numba (pc2/fast.py, pip install numba; without it the program runs
      the old NumPy code and says so at start): the wrapped distance map (exact, the same
      numbers as scipy), coverage and tracking, twins / colour / hero spread, colour
      harmony (remembered per motif mix), placing a motif and the "does it fit" check,
      the accidental-line search of the defect check; the blur spread is taken from one
      FFT (Parseval) instead of two. Same seed -> the same layouts as before in all 27
      layouts; scores equal to 1e-12. Scored Improve moves 122 -> ~340 a second, defect
      repair 73 -> 280 checks a second (4 cloud cores). Improve and repair now stop
      after a number of tries (Improve 120, repair 100 / 40) and keep the old seconds
      only as a ceiling, so the speed shortens the wait: 21 Composes 81 s -> 54 s,
      e.g. Airy 4.8 -> 3.0 s, Spaced 3.6 -> 1.9 s, with slightly higher scores after
      polishing (79.8 -> 80.1). The blur itself stays an FFT (NumPy).
- [ ] Hosting, and sign-in if needed.
      Ready: site/Dockerfile for Hugging Face Spaces (free, 2 CPU, 16 GB), steps in
      SITE.md. Waiting for Elena to create the Space. No sign-in yet.

## Professional features (dictated 7 Dec)

From a look at professional pattern software (NedGraphics, AVA, Adobe Textile
Designer, Repper, Artlandia SymmetryWorks): none of them composes a pattern from
motifs by itself; their strength is production work on a finished pattern.

Colorways (confirmed, to be built):

- [x] Several colorways of the current pattern with the composition unchanged.
      Done in main: Colorways button in the Backgrounds window of an opened pattern.
      Every click adds six: presets (terracotta, sage, navy, nordic, blush, noir) and
      colour-wheel harmonies (complement, triads, muted, night). SVG motifs stay vectors.
      Picture: todo-dec7/colorways.png.
- [x] The colorways shown side by side so the user picks by eye, with as few settings
      as possible.
      Done: cards next to the backgrounds, x removes one; no settings.
- [x] Colorway palettes from a picture of swatches (Elena, 8 Dec: "из jpeg такого
      color.adobe.com/explore?q=Luxury"). Done: "+ From picture" on the Colorway settings
      page (pc2/swatches.py): every strip of 3-10 flat colour blocks becomes a palette,
      left to right; the ground is the lightest end, or the darkest when calmer. A photo
      gives one palette of its main colours. Tested on generated screenshots and a
      single-palette JPEG; the Adobe site itself is not reachable from the cloud.
- [x] Export of all chosen colorways in one go.
      Done: Save all saves every card left (PNG + SVG), file names end in the colorway.
- [x] One colour mechanism, not two: check how colorways fit with My colours and with
      the palette from a reference picture (section Recolouring).
      Done: one module (pc2/recolor.py) for the editor, Colorways and From picture; the
      colorways are cards in the same window as the My colours backgrounds.

Composition from a reference pattern (Elena wants it):

- [x] The user loads any pattern they like; the program measures its structure
      (rhythm, density, share of large and small elements) and composes a pattern with
      the same logic from the user's own motifs.
      Done in main: layout Reference (Structure group) with Load picture. pc2/reference.py
      finds the background colour, the drawn elements, paint share, three size groups
      (k-means on the log size) with their shares, spacing irregularity (nearest-neighbour
      distances; below 0.2 a grid), one direction or turned, the widest gap; these become
      the layout's numbers and candidates lose up to 30 points for being unlike the
      picture. The measurements are shown under every result.

Defect check and automatic repair (Elena wants it):

- [x] Measure the three defects a designer looks for by eye: accidental lines (motif
      centres lined up into "rails"), holes and clumps (uneven density), a repeat that
      shows (one motif that catches the eye and reveals the grid).
      Done in main: pc2/defects.py, a line "Defects: ..." under every result. Lines: most
      large / medium centres within 0.012 of one line over a tile length, against what
      chance gives (free layouts only; in a grid the lines are the structure). Holes:
      widest empty circle against the layout's allowed gap. Clumps: densest spot of the
      blurred paint against the mean (over 1.6x). Repeat shows: a motif with 2.5x the
      eye-catch of the others (darkness, colour, size) that comes once or twice a tile.
- [x] Move motifs until the defects are gone; show the numbers under the result.
      Works for every layout and every motif set.
      Done in main: after Compose and Improve, the shown results are repaired: free layouts
      move motifs off the line (or trade places), from a clump into the widest gap, shrink
      a loud motif; ordered layouts (Grid, Blocks...) get small motifs in a too wide hole;
      symmetries and drawn lines are only measured. The score may drop at most 1.5. On
      Dense with the cranes 8 of 10 layouts with lines were cleaned in 1 s.

Asked 8 Dec, next in the queue:

- [x] A simple editor of our own instead of Pattern UI (Elena does not like how Pattern
      UI came out and wants the Edit button to stop opening it): click a motif, then
      move, turn, resize, mirror left-right and top-bottom (she needed a horizontal
      mirror on 7 Dec and it was not there), replace with another motif, delete; the
      tile stays seamless by itself.
      Done: Edit opens our own page /edit (pc2/editor.html, pc2/editing.py); Pattern UI
      is no longer opened (pc2/edit.py removed). Drag a motif (also its faded copies
      around the tile), turn 15° / upright, smaller / bigger, mirror left-right and
      top-bottom, copy, delete, front / back, replace with a motif of its folder, undo;
      keys Q E H V D + - Delete, arrows nudge. Save writes into the pattern: its card,
      backgrounds, colorways and exports follow.
- [x] Mirror modes in the editor (Elena, 9 Dec): left-right, top-bottom and quarters.
      Done: Mirror row on /edit (Off, ↔, ↕, ✚). The motifs of the first half (quarter)
      are yours, the others their live mirror copies (drag, turn, resize or replace one
      and its copies follow; a copy can be dragged too). Switching keeps the motifs of
      the first half; Undo brings the rest back. Save writes all copies.
- [x] Editor: replace every copy of the selected motif (Elena, 9 Dec) and zoom.
      Done: tick "All of this motif in the pattern" under Replace with, then a click on a
      motif replaces all of them. Zoom: mouse wheel (at the cursor), − / 100% / + at the
      top right, keys [ and ]; drag with Space held or the middle mouse button to move.
- [x] Editor (Elena, 9 Dec, video "происходит что то не то"): switching mirrors back and
      forth kept cutting motifs away and left a hole in the middle. Now every switch
      starts from the pattern as it was before the first mirror, until something is
      changed in a mirror mode; Off with no changes gives the original back.
      Frame selection (empty ground, or Shift / Alt anywhere), Shift+click, Ctrl+A,
      Esc; the buttons, Replace and dragging act on all selected. Undo / Redo buttons,
      Ctrl+Z, Ctrl+Y and Ctrl+Shift+Z.
- [x] Mirror modes: one motif in the centre (Elena, 9 Dec). Done: Centre button (key C)
      puts the selected motifs on the mirror axis (the centre in quarters), once and
      not mirrored; dragging slides them along the axis; Centre again mirrors them.
- [x] Layers in the editor (Elena, 9 Dec: the Layer button in My collection was not
      liked). Done: Layers section in Edit, "+ Layer from My collection" lays a starred
      pattern over this one; its name selects the whole layer, drag or arrow keys move
      it, ▲ / ▼ put it over or under everything, × removes it. Saved layers stay layers.
      The Layer button in My collection is gone.
- [x] Editor: Lattice lines (Elena, 9 Dec: not shown in Edit). Done: the frame lines
      (also vine and stripe lines) are drawn in Edit under the motifs; Lines section:
      Hide / Show, − / + fewer or more lines (diamond, ogee, scale, stripe lines).
      Saved with the pattern; lines hidden on the main page can be shown again here.
- [x] A viewer of the starred patterns (My collection), written as a part that can later
      run as a separate program: see all of them, pick several, make a Creative Fabrica
      or an Adobe Stock folder from the picked ones; and build a collection from them:
      pick the hero, the companions, a geometric companion, then "Export as collection".
      Done: pc2/collection_view.py (works from the starred recipes only). In My collection
      every card has a tick (all ticked) and a role tag (hero / companion / geometric).
      Creative Fabrica: one ticked pattern on every background, several each on the first
      colour, a transparent one per pattern, motifs of all. Adobe Stock: the first 3
      ticked. Export as collection: 5000 px PNG + SVG (+ EPS) per piece on the first colour
      + preview.jpg + collection.json in composed_patterns/collections/collection_NNN.
      Companion cards (Companions button) now have their own star and keep their ground.
- [x] Layers in My collection (Elena, 9 Dec): one pattern as a layer over another.
      Done: tick two, press Layer: a new starred pattern, the motifs of one drawn over
      the other, which keeps its background or drawn companion ground (a companion goes
      underneath first); Layer again swaps them. Square seamless tiles only.
- [x] Creative Fabrica pack with many patterns: the first preview (cover) shows only the
      first 6 patterns in its 3 x 2 grid, the second one shows small pictures of all of
      them (Elena, 8 Dec, with 30 patterns selected). To ask: should the cover grid grow
      with the number of patterns?
      Done: the cover keeps 3 x 2 (readable as a thumbnail) and shows the 6 coloured
      patterns that differ most (colour and layout); transparent ones are left out of the
      cover. The second preview still shows all of them.
- [x] Creative Fabrica: a preview like preview 1 for every background (Elena, 17 Dec).
      Done: the pack folder also has pattern_NNN_bgK_preview.jpg (and _transparentK on the
      checkerboard), the same white title band and formats badge as preview 1.
      Elena, 17 Dec: each such preview shows the main pattern and its companions on that
      background in the 3 x 2 grid (main first; companions made on that background with
      the Companions button and ticked). Without companions the pattern fills the picture.

Decided against:

- Physical repeat size (cm, inches, DPI): it is only scale, and the user sets it
  wherever the pattern is uploaded.
- Counterchange (positive and negative alternating like a chessboard): one particular
  pattern style, not a general capability.

Not decided: limited palette (reduce to N colours), borders, presentation sheet and
mock-ups.

## Layers and drawing (dictated 7 Dec)

Elena's example: she wants to draw the background by hand under a composed pattern.

- [x] Layers: the composed motifs on one layer, other layers above and below it (for
      example a hand-drawn background); show, hide and reorder a layer.
      Done in main: Draw button in the Backgrounds window opens a separate page
      (/draw, pc2/draw.html): the composed motifs are one layer, own layers above and
      below; show / hide, up / down, rename, add, delete; a ground colour that can be
      switched off; undo / redo; the drawing is kept in the browser between visits.
- [x] Drawing with the standard drawing tools in seamless mode: a stroke that crosses
      the tile edge continues on the opposite side, so whatever is drawn stays seamless.
      Done in main: pen, line, rectangle, ellipse (outline or filled), colour, width,
      opacity, erase. Every stroke is drawn nine times shifted by a tile and clipped, so
      it comes back on the opposite side. Save SVG + PNG writes composed_patterns/drawn:
      the strokes stay paths in Inkscape layers, the motifs stay vectors, plus the
      drawing as JSON.
- [x] Procreate-like drawing, step 1 (9 Dec, web version, so no pen pressure): Brush
      tool, a filled vector outline whose width follows the mouse speed (slower is
      thicker) with tapered ends; Smooth slider (takes the shake out of the hand);
      Mirror while drawing: left-right, top-bottom, quarters, 6 or 8 turns around the
      tile centre (Erase removes all mirrored copies of a stroke at once). Keys B, P,
      E, [ ]. Next steps: motifs from the folder as stamps on a layer, a motif brush
      (motifs scattered along a stroke), two-finger zoom, eyedropper, layer opacity.
- [x] Procreate-like drawing, step 2 (9 Dec): the folder's motifs as stamps. Motifs
      strip in Draw: click a motif, then the tile; Size and Turn sliders, mirror,
      Tint (one colour), Front, delete; Move tool drags a motif or a stroke. Stamps
      follow the Mirror setting, and dragging one copy moves the whole mirrored set.
      Saved as vectors (the motif SVG, every copy across an edge).
- [x] Procreate-like drawing, step 3 (9 Dec): Motif brush. Click one or more motifs,
      draw a line: a motif every Gap along it, turned with the line (Turn adds to it),
      Jitter varies size, angle, position and mirroring; follows Mirror; Erase removes
      the whole line of motifs. Line / rectangle / ellipse tabs are icons now.
- [x] Procreate-like drawing, step 4 (9 Dec): zoom (wheel, two-finger pinch), move
      the view (Space + drag, middle button, two fingers), Fit (or 0); two-finger tap
      = undo; Eyedropper tab and Alt+click (strokes, motifs, composed layer, ground);
      Layer opacity slider for the active layer (kept in the saved SVG layer).
- Decided 7 Dec: the drawing is vector. Strokes are stored as SVG paths and go into
  the exported SVG; Elena's aim is vectors.
- Decided 7 Dec: the graphic editor (layers and drawing) is in effect a separate
  application that the user opens when they need it. Not everyone needs it and not
  every time, so it is an extra capability; the main Pattern Composer page stays as
  it is.

## Mosaic beyond Repper (dictated 7 Dec)

Elena likes the Repper idea itself: one source gives a huge number of patterns. Its
weak side: after about ten patterns they all look alike. Two causes: the mirror axes
(the kaleidoscope "faces") and one small piece of the source repeated on a rigid grid.
Every item below removes one of the two causes. Elena asked for all six directions.

Today: layout Mosaic (pc2/mosaic.py) has three mirror tilings (square p4m, hexagon
p6m, triangle p3m1) cut from a scattered layout. Symmetry places motifs by 12 of the
17 wallpaper groups. The items below extend Mosaic; where an item needs a picture as
the source, the first item of direction 6 comes first.

Suggested order: 1, 3, 5, then 6, 4, 2 (2 is the largest piece of work).

1. Symmetries without mirrors

- [x] Mosaic tilings built from rotations and glides only: p2, p3, p4, p6, pg, pgg.
      No mirror axis, so no kaleidoscope look; the result reads as drawn, not reflected.
      Done: fold_turns() in pc2/mosaic.py.
- [x] Seams: without a mirror the two sides of a cut do not match by themselves. Take
      the piece from a seamless source so that the edges meet, or blend a narrow band
      along the seam; measure the seam visibility and show it under the result.
      Done: an airy source and the best of 12 piece positions so seams run in the
      ground; "seams through paint N %" under the result, score term seam (20).
      Typical 10-35 %; cut motifs still show at some seams (no blending yet).
- [x] Mosaic tries mirror and mirror-free tilings in one Compose and the score picks;
      no new setting. Done: 10 tilings x 16 candidates; on the cranes p4 85 and p3 72
      next to hexagon 86 (/mnt/project-files/todo-dec7b/mosaic_mirror_free.png). Also
      fixed: slivers now count only the pieces the cut makes (it was 1.5 = -60 for
      every mosaic, scores were ~30, now 80-90).

2. Warped lattice

Removed 8 Dec: Elena did not like Warp (wave, spiral, Droste, hyperbolic disc, PR #76);
the button and pc2/warp.py are gone. Not to be offered again unless she asks.

3. Several sources in one symmetry

- [x] Neighbouring cells take different pieces of the source (or of different sources)
      while the symmetry stays the same, so the eye stops finding one repeated piece.
- [x] Rule for which cell gets which piece: by the orbits of the group, so the result
      is still exactly periodic and seamless. Done: fold() also returns which group
      element made each copy; copy % pieces picks the piece; half of the candidates
      try 2 pieces (label "· 2 pieces").
- [x] Pieces chosen so that they match in density and colour (use measure() from
      pc2/analytics.py) and meet cleanly at the cell borders. Done: pieces of the same
      scatter (same colours), coverage within 0.06; borders are scored by the seam term.
- [x] Score rule: the share of the tile covered by the most frequent piece, as the
      "repeats" rule does for motifs.
      Done: score term repeats (6 points at one piece, 0 at an even split).

- [x] Mosaic from whole motifs (Elena, 8 Dec: "текущая мозаика которая режет элементы мне
      не нравится"). Done: the Mosaic layout no longer cuts: mirror groups p4m, pmm, cmm,
      p4g, p4 on 2 x 2 cells (p4m also 1 x 1), every motif placed whole with all its
      turned and mirrored copies; the first large motif sits close round a turn centre,
      pointing outwards, so its copies meet in a rosette (config.KALEIDO). Mosaic from a
      picture still cuts the picture (that is its point).

4. Scale hierarchy (mosaic inside a mosaic)

- [x] A coarse tiling whose cells hold a finer tiling of another type, for example
      large hexagons filled with a small square mosaic.
      Done: nested fold in pc2/mosaic.py (tiling inner=...), 12 candidates per
      Compose among square / hexagon / triangle / mirror; "hexagon in mirror" scored 93.
- [x] Sizes by the golden ratio (0.618 per level), shared with layout Fractal
      (build_ladder).
      Done: the inner tiling is 0.618^2 = 0.382 of the outer (one step 0.618 read as a
      shift, not as cells inside cells).
- [x] Two levels first; a third only if the result still reads at 100 % scale.
      Done: two levels; no third.
      Fixed 8 Dec (Elena: "мозаика не сходится" - squeezed columns and doubled flowers):
      the inner tiling was 0.382 of the cell and of any other type, so the outer mirrors
      cut its cells at odd places. Now the inner type has the outer mirror lines among
      its own (mirror in square, square in mirror, triangle in hexagon, hexagon in
      triangle) at 1/3 of the cell (1/2 in triangles); older results draw the same way.

5. Hybrid: mosaic under composed motifs

- [x] A mosaic as the background layer and the motifs placed over it by the usual
      layouts (Dense, Tossed, Blocks...). Repper has nothing like it; both halves
      already exist here.
      Done: Mosaic always shows one "under motifs" result (pc2/hybrid.py), on
      square tilings (mirror, square, p2, p4, pg, pgg).
- [x] The mosaic toned down automatically (tone on tone, lower contrast) so that the
      motifs stay readable; contrast between the two layers measured in the score.
      Done: tone on tone, 22 % of the way from the background to the motifs' mean
      colour (about 22 % of their contrast); follows every background in the window;
      the ground's own mosaic score counts 20 %.
- [x] The mosaic cell as a skeleton: large motifs in the nodes of the tiling, small
      ones inside the cells.
      Done: large motifs on the turn centres (cell corners and centres), medium and
      small into the widest holes.
- [x] Both layers open in the Draw page as separate layers.
      Done: Draw shows "Mosaic (composed)" and "Motifs (composed)" as separate layers;
      the saved SVG has them as two Inkscape layers.

6. Automatic choice of the piece

- [x] A picture as the Mosaic source (upload or folder), not only a scattered layout
      of motifs. PNG first; SVG kept as vectors where the cut allows it.
      Done: Picture row on the Mosaic tab (Load picture, x back to motifs); centre
      square of the picture, PNG / JPG. Folder: not yet; SVG pictures: not yet.
- [x] The program tries many pieces (position, size, angle) and all tilings, scores
      every result and shows the best six; the user never drags a frame by hand.
      Done: 14 pieces x 10 tilings = 140 in about 2 s, pieces always inside the
      picture; the best of each tiling shown.
- [x] Score for a mosaic made from a picture: detail inside the piece, colour spread,
      no large flat areas, no loud spot on a mirror axis.
      Done: detail 25, colour 20, flat 25, axis 30 (pc2/picture_mosaic.py); the
      score and the piece are written under every result.
- [x] More gives the next six, as in the other layouts.
      Done: More cuts new random pieces.

## Companions matched to the hero (dictated 7 Dec)

Elena needs simple companions for her motif patterns. Plain rhombuses and stripes
feel too primitive to her, though they are needed too. Her idea: a generator of
simple patterns that picks the companion from the motif, for example stripes for a
round flower. The geometric families already exist (section "Collection and
companions"); what is missing is the choice by the motif and the tie to the hero.

Rule: contrast in shape, kinship in colour and scale.

- [x] Pick the family from the motif measurements (measure() in pc2/analytics.py):
      round motif -> straight lines (stripes, check, herringbone);
      long, directed motif -> dots, scales, rings;
      lacy, thin motif -> solid geometry with large colour areas;
      solid, heavy motif -> light hatching, thin grid, fine speckle;
      angular motif -> waves, arcs, soft spots.
      With several motifs, the measurements of the large ones decide.
      Done (pc2/companions.py, button Companions in the Backgrounds window): the
      motifs of the largest quarter of the hero's items decide; cranes -> angular 0.90
      (waves, arcs) + lacy 0.43 (rhombuses); round flower test set -> round 0.61
      (stripes, check) + solid (hatching).
- [x] Missing simple families added: herringbone, rings, hatching, thin grid, speckle,
      arcs, rhombuses, plain stripes. Done: 15 families drawn as vector paths
      (/mnt/project-files/todo-dec7b/companion_families.png).
- [x] Proportions from the hero: stripe widths and colour areas follow the colour
      shares of the hero pattern (30 % terracotta in the hero -> 30 % in the stripes).
      Done: paint of every item x its motif's palette, close colours merged, top 4;
      stripe widths follow the shares, the rule lists them (#221d29 29 %...).
- [x] Element from the motif: a petal or leaf taken out of the SVG instead of the
      round dot; a rhombus or scale shaped by the motif silhouette. Done as the 4th
      card: the silhouette of the simplest non-round large motif on a half drop, in
      the hero's largest colour (a single petal cut out of an SVG: not yet).
- [x] Hand-drawn unevenness: slight wobble of the lines and varying width, so the
      geometry suits drawn motifs. Still seamless, still vector. Done: wobble and
      width change are sums of sines with whole periods per tile; 2x2 repeats checked.
- [x] Scale from the hero: the companion step is 0.618 or 0.382 of the hero motif size.
- [x] No choice for the user: the program shows two or three fitting families, already
      in the hero's colours and proportions; the rule that picked each one is shown
      under it. Done: 3 drawn families + the motif element; the rule is the card's
      tooltip and the status line.
- [x] Companions follow the background and the colorway (Elena, 8 Dec): the button
      makes companions for every ticked background and colorway card, in its ground
      and its colours; colours that would not show on the ground are left out.
- [x] Companions differ every time (Elena, 8 Dec: "почему компаньоны всегда одни и те же").
      Done: the families are drawn at random from all 15, a family more likely the
      stronger its trait is in the large motifs; the last 9 shown are skipped, so every
      card and every click gets others. Line weight, wobble, direction, colour order,
      step (0.618 / 0.382) and the motif element (motif, colour, half drop / rows /
      tossed) vary too.
- [ ] Check on the cranes and on a round flower set; Elena says which pairs are good.
- [x] Companions in the style of the motifs (Elena, 8 Dec: delicate French-romance motifs
      - stairs, vases, carafes, railings with roses - get a tartan-like check that does
      not belong there; the geometric companions are fine as patterns, but not in the
      motifs' style). Cause: the rule is contrast in shape (round motif -> straight
      lines). Proposed instead: kinship - a companion drawn the way the motif is drawn
      (curved thin motifs -> waves, arcs, scales, speckle; check and zigzag only for
      angular motifs), and more companions made of the motifs' own small elements.
      Done (17 Dec): the Companions button picks by kinship. Curve and line body of the
      large motifs (motif_report.shape_numbers) against each family's own; families
      under kinship 60 are not drawn, the closer ones more often. Thin curly test set
      (rose, carafe, leaf: curve 0.85, body 0.08): straight-line families 23 % -> 0 %
      (scales, arcs, rings, waves, speckle, dots); bold angular set: stripes, rhombuses,
      check. The motif element may now be any motif of the pattern (a small leaf or
      bud too). Picture: companion-kinship/kinship_companions.png. To check on
      Elena's own romantic motifs.
- [x] Analysis page for debugging (Elena, 8 Dec): every loaded motif with its numbers
      next to it, its colours, and the companions that go with it.
      Done: "motif analysis" in the top line of the page opens /analysis
      (pc2/motif_report.py, pc2/analysis.html). Per motif: outline straight / curved /
      sharp turns, curve, body (line thickness), fill, lacy, round, detail, direction,
      symmetry; weight, role and rank in its folder; main colours with shares,
      lightness, chroma, contrast, warmth, hue scheme. Companions two ways: by kinship
      (proposal, 0..100 per family) and what Compose picks now (trait strengths, share
      per family), with a red line where Compose favours a family of low kinship. The
      folder as a set on top, a picture of every family, the formulas on the page.
      Measured on drawn test shapes only (no SVG renderer in that session): to be
      checked on Elena's motifs.

## Paid launch (dictated 7 Dec, prices are a draft)

Goal: on sale before New Year 2027, sold separately from Line Art and SVG2PES. Full
plan with all three apps: https://claude.ai/artifact/HbcVm8wQpjEbRcd1N7RvUo

- [ ] Generating and previewing free; payment for downloads: packs (for example 10
      for $5, 30 for $12) or $6 per month.
- [ ] Stripe, preferably Managed Payments; own Stripe product and payment link.
- [ ] How the site recognises a paying user: license key by email or sign-in by email.
- [ ] Server-side access check and a counter of the pack balance.

## Ideas mentioned, not confirmed

- [ ] Every result shown at once on a light, a dark and a coloured background from
      the palette.
- [ ] Preview at two scales, large and small, to see the pattern as on fabric from afar.
