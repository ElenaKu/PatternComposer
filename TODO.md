# Pattern Composer: to-do

Task list agreed on 2 December 2026. Work goes on in the branch
`pattern-composer-unified`; `main` still holds the single-file PatternComposer2.py.

## Goal

One Pattern Composer: all functionality of PatternComposer 2 and Pattern UI in one
program, published as a website with a good new interface.

Principles:

- Composition comes first. Recolouring is less important and comes later.
- Everything is plain math, no AI models.
- Minimum of settings: the program decides, the user picks from the results.
- No black box: the placement rule and the numbers are shown under every result.
- No dropdown lists in the interface, tabs instead.

## Done

- [x] Refactoring: PatternComposer2.py split into the `patterncomposer` package
      (16 modules, page in `patterncomposer/web/index.html`), output byte-identical.
      Pull request #40, not merged into `main` yet.
- [x] Separate branch `pattern-composer-unified` for the combined program.
- [x] Dense, three or more motifs: small motifs take turns (mediums and large ones
      join at small size when there are fewer than three small motifs), every hole
      gets the motif whose nearest copy is farthest, small motifs never outnumber the
      others by more than 1.618.
- [x] Score rule "repeats": a motif with more than 38 % of all copies loses points.
- [x] A wide hole gets one motif of up to medium size instead of several small ones.
- [x] Dense, one or two motifs: golden-ratio size ladder (sizes x0.618, copies x1.618).
- [x] New layout Fractal: every motif at four sizes, each 0.618 of the one before,
      largest copies placed by the R2 quasi-random sequence.
- [x] The math under every result: copies per motif, sizes and ratios, angles,
      placement rule, what the score lost points for.

## To check by Elena on her own motifs

- [ ] Run the usual motif sets on SVG motifs once after the refactoring (the check
      here used a stand-in for resvg-py).
- [ ] Dense with three or more motifs: are the small motifs varied enough, do large
      motifs look good at small size.
- [ ] Dense with one and with two motifs: is the golden ladder better than before
      (the score of the best result went down from 88 to 84 and from 87 to 82).
- [ ] Fractal: compare with Dense for one and two motifs.
- [ ] Merge pull request #40 into `main`, or say what blocks it. Local uncommitted
      edits of PatternComposer2.py would conflict and must be moved into the modules.

## Composition

- [x] Even out the large and medium motifs before the holes are filled (Voronoi
      relaxation). Measure first how many score points it gives and how much slower
      Compose gets.
      Measured on 4 of Elena's crane motifs: best score 79.4 with and without, Compose 20 % slower. Not switched on.
- [x] Golden ladder for Airy, Packed and Spaced with one or two motifs, after the
      check of Dense.
      Best score with 1 / 2 motifs: Airy 80 -> 87 / 82 -> 83, Packed 86 -> 87 / 80 -> 83, Spaced 77 -> 82 / 67 -> 76.
- [x] Golden-ratio sizes in the scattered layouts with three or more motifs:
      large, large x 0.618, large x 0.382.
      A placement rule every candidate may draw; the score picks (see below).
- [x] Golden section grid: large motifs on the 0.382 and 0.618 lines of the tile,
      used in the score.
      Done as a Fibonacci lattice for the large motifs (x step 0.618, y step 1 / n): a seamless tile has no edges, so fixed 0.382 / 0.618 lines would only put the large motifs in rows. Candidates with it scored 1.4-1.7 higher on average.
- [x] Golden ring: small motifs around a large one by the golden angle (137.5 degrees).
- [x] Blue noise for small motifs (guaranteed minimum distance between neighbours).
- [x] Visual weight balance: the centre of mass of the tile close to its middle.
      Score rule "balance": dark and saturated paint weighs more; seamless tiles must spread the weight evenly, placed designs (Border, Medallion) keep the centre of weight in the middle.
- [x] The 17 wallpaper symmetry groups as layouts.
      The 12 groups that fit a square tile are in Symmetry (six per Compose, More shows the next ones). The 5 hexagonal ones need a hexagonal cell that a square tile cannot repeat.
- [x] Colour harmony in the score: hue angles on the colour wheel, the 60-30-10 rule.
      Score rules "harmony" (hues fit monochrome, analogous, complementary, split complementary or triad) and "proportion" (colour families by hue and lightness about 60-30-10).
- [x] Math line for the ordered layouts (Half drop, Diagonal, Lattice and others):
      lattice step, drop, row and column counts instead of one general phrase.
- [x] Switch that hides the math lines (debug view for Elena, hidden on the public site).
      "math: on / off" next to the version, remembered in the browser.

## Smart Pattern Composer: motif analytics (no AI models)

- [x] Measure every motif once when a folder is loaded: visual weight (area x fill x
      contrast), direction, a palette of 3-5 main colours with shares, outline
      character (round or angular, solid or lacy). Complexity, fill, proportions and
      mean Lab colour are measured already.
      patterncomposer/analytics.py: weight, direction and elongation, 3-5 main colours (k-means in Lab) with shares, roundness, lacy. Measured when a motif is first loaded (Fit or Compose), not for the whole folder at start: rendering 50 SVGs up front would slow the start.
- [x] Pair score: size and weight contrast (best near the golden ratio), colour
      kinship, character kinship, complementary shapes.
      contrast 0.30 (lighter / heavier weight near 0.618), colour 0.30, character 0.25, shape 0.15 (long + compact).
- [x] Suggest motif sets with a score ("this large motif goes best with these").
      Fit button: several motifs selected -> best sets of up to 4; one motif selected -> its best partners in its folder. Click a set to select it.
- [x] Assign the roles by weight and contrast, not by complexity alone.
      Role rank = 0.4 weight + 0.2 contrast + 0.4 complexity (each ranked among the selected motifs).
- [x] Warn about a motif that does not fit the others.
      Mean pair score under 45 with the others: named in the Compose status line and in Fit.
- [x] Show the compatibility table openly.
      In Fit: pair table (hover a number for its parts) and every measurement.
- [ ] Tune the weights on a few motif sets Elena calls good and a few she calls bad.
      Needs those sets from Elena.
- [ ] Later: check the formulas against what sells on Spoonflower.

## From Pattern UI

- [x] Block layouts in automatic mode: the program builds one block (bouquet) and
      repeats it on half-drop, brick and grid lattices, with mirror and alternate
      (columns, rows, checker) variants; the best ones by score.
      New layout Blocks: a bouquet (dense scatter in a disc, radius 0.245) repeated 2 x 2 per tile on half drop, half brick and grid; alike, all mirrored, or every other column / row / checker mirrored. Best of each lattice by score.
- [x] Edit step: the Pattern UI editor opened on a chosen result (move, rotate,
      scale, flip, blocks, layers, shapes, guides, palettes). Its settings live only
      in Edit, so the Compose step stays simple.
      Edit button on an opened result: the Pattern UI editor starts inside PatternComposer (its own port, 8769 or the next free one) with the result placed in it. SVG motifs only. Position, size, angle and mirroring checked against the composer preview.
- [x] Move the editor from the old `PatternComposer.py` engine to the
      `patterncomposer` package (motif loading, wrap-around tile, rendering, saving),
      so there is one engine.
      pattern_ui.py now imports patterncomposer only: SVG markup, colours, palettes and the tile SVG moved to patterncomposer/vector.py; Auto, Fill gaps and roles run on the composer (patterncomposer/editor_engine.py: build_scatter, fill_holes, the score, role order). Auto scores are the composer's 0-100, higher is better. PatternComposer.py is no longer used by the editor (kept as the old command line tool).

## Collection and companions

- [x] Richer coordinates: the geometric ones (argyle, harlequin, chevron, stripe,
      check) are too primitive. Build coordinates from the motifs themselves: a small
      detail on the lattice instead of a spot, a row of motifs instead of a stripe,
      motif silhouettes in a checker, tone-on-tone silhouettes.
      New motif coordinates: motif spot (the simplest motif on a half drop), motif row (columns of motifs in the wide band of a stripe), silhouette check (a checker, every square with a silhouette in the other colour), tone on tone (silhouettes of all motifs a shade darker than the ground). They come first in their slots.
- [x] More geometric families: scales, paisley, honeycomb, wave, basket weave, dots
      at golden-ratio sizes.
      scales, honeycomb, wave, basket weave, golden dots (sizes 1 / 0.618 / 0.382), paisley. Checker, golden dots stay vectors in the SVG; the others are embedded as an image in the SVG for now.
- [x] Choice of which coordinates go into a collection (tabs), several variants per
      type to click, More for the next ones.
      On the collection board: the circle arrow on a coordinate gives its next variant (every click the next kind, round and round), the tick leaves it out of the saved collection (the hero always stays). Done as buttons on the pieces instead of separate tabs, to keep the screen short.

## Recolouring (later, after composition)

- [x] Move SVG recolouring from Pattern UI into the Edit step.
      Done: recolouring lives in the editor, and the Edit button of the composer opens the chosen
      variant there (batch 2), so the Edit step is where colours change.
- [x] Fix the ugly colours. Cause: colours are mapped to the palette by lightness
      rank only, onto 3-4 palette colours, so hue is ignored and shades collapse.
      New rule: group motif colours into hue families (OKLCH), give every family one
      palette colour by its role (area share, 60-30-10, accent stays accent), keep
      the shades inside a family as lighter and darker steps, check the contrast with
      the background.
      Done: patterncomposer/recolor.py. Colour shares come from rendered pixels;
      the colours are split into as many OKLab groups (lightness + hue) as the palette has
      colours, groups go to palette colours by lightness rank, shades stay lighter / darker,
      more / less vivid steps, groups too close to the background are moved away. Pure hue
      families were tried first: on the crane set nearly everything is one warm family, so it
      all collapsed onto one palette colour and the accent was lost. Old vs new:
      todo-batch4/recolor_old_new.png (about 50 distinct colours instead of 4).
- [x] Palette from a reference picture: 5-7 colours with their shares, roles taken
      from the shares, the palette shown as a strip where a colour can be removed
      with one click. Pattern UI already has "palettes from an image" to start from.
      Done: recolor.image_palette (exact colours, edge pixels dropped, a tiny vivid
      spot kept as the accent); "From image" shows a strip, width = share, labels bg / acc,
      a click removes a colour.

## Website

- [x] Interface mock-up for both steps (Compose and Edit) for Elena to review before
      anything is built: loading motifs, choosing a layout, six results with the math,
      the way into the editor, download.
      Done: https://claude.ai/artifact/GcSxT4HJ5Lhc8Ze3TQRot2 - first mock-up and
      variants A, B, C. Elena chose A (2026-12-02): motifs left, the pattern large in the
      middle with its six results under it, layouts and settings right. The composer page is
      now laid out that way (patterncomposer/web/index.html).
- [x] Uploads and downloads instead of folders on disk.
      Done: "+ Add motifs" (or drop files on the page) uploads SVG / PNG
      (/api/upload, 40 files, 8 MB each); every save also downloads the file (/download/...),
      a shop pack or collection folder as one ZIP. Local mode still saves into the folder.
- [x] Separate state per visitor (now one shared list of results and one shared
      Spacing value).
      Done: python -m patterncomposer --site: every visitor gets a cookie
      and their own composer on a temporary folder (motifs, results, settings), forgotten
      after 3 idle hours (patterncomposer/sessions.py). Calculations run one at a time for all
      (a queue; Spacing is a module global). Still shared / local only: the editor (Edit
      step), it runs as its own server on 127.0.0.1.
- [x] Decide by measurement where the calculation runs: on a server (hosting with a
      CPU and a queue; one Compose took 7-20 s of CPU here) or in the visitor's browser.
      Done (2026-12-02, 4 crane motifs, one CPU core here): Dense 14.6 s, Symmetry 10.5 s,
      Blocks 10.7 s, Stripe 3.3 s, Grid 1.3 s, Collection 2.0 s; the server process holds about
      0.5 GB with one visitor's motifs loaded. Decision: on a server. In the browser it would
      need Pyodide (numpy, scipy, Pillow: about 30 MB to download before the first Compose,
      2-3x slower on one thread, so Dense 30-45 s) and resvg has no browser build, so all
      rendering would have to be rewritten. Server sizing: 2-4 cores, 4-8 GB RAM; the queue
      (sessions.COMPUTE) runs one Compose at a time, so a second core needs a second process.
- [ ] Hosting, and sign-in if needed.

## Ideas mentioned, not confirmed

- [ ] Every result shown at once on a light, a dark and a coloured background from
      its own palette.
- [ ] Preview at two scales, large and small, to see the pattern as on fabric from afar.
