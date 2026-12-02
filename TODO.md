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

- [ ] Even out the large and medium motifs before the holes are filled (Voronoi
      relaxation). Measure first how many score points it gives and how much slower
      Compose gets.
- [ ] Golden ladder for Airy, Packed and Spaced with one or two motifs, after the
      check of Dense.
- [ ] Golden-ratio sizes in the scattered layouts with three or more motifs:
      large, large x 0.618, large x 0.382.
- [ ] Golden section grid: large motifs on the 0.382 and 0.618 lines of the tile,
      used in the score.
- [ ] Golden ring: small motifs around a large one by the golden angle (137.5 degrees).
- [ ] Blue noise for small motifs (guaranteed minimum distance between neighbours).
- [ ] Visual weight balance: the centre of mass of the tile close to its middle.
- [ ] The 17 wallpaper symmetry groups as layouts.
- [ ] Colour harmony in the score: hue angles on the colour wheel, the 60-30-10 rule.
- [ ] Math line for the ordered layouts (Half drop, Diagonal, Lattice and others):
      lattice step, drop, row and column counts instead of one general phrase.
- [ ] Switch that hides the math lines (debug view for Elena, hidden on the public site).

## Smart Pattern Composer: motif analytics (no AI models)

- [ ] Measure every motif once when a folder is loaded: visual weight (area x fill x
      contrast), direction, a palette of 3-5 main colours with shares, outline
      character (round or angular, solid or lacy). Complexity, fill, proportions and
      mean Lab colour are measured already.
- [ ] Pair score: size and weight contrast (best near the golden ratio), colour
      kinship, character kinship, complementary shapes.
- [ ] Suggest motif sets with a score ("this large motif goes best with these").
- [ ] Assign the roles by weight and contrast, not by complexity alone.
- [ ] Warn about a motif that does not fit the others.
- [ ] Show the compatibility table openly.
- [ ] Tune the weights on a few motif sets Elena calls good and a few she calls bad.
      Needs those sets from Elena.
- [ ] Later: check the formulas against what sells on Spoonflower.

## From Pattern UI

- [ ] Block layouts in automatic mode: the program builds one block (bouquet) and
      repeats it on half-drop, brick and grid lattices, with mirror and alternate
      (columns, rows, checker) variants; the best ones by score.
- [ ] Edit step: the Pattern UI editor opened on a chosen result (move, rotate,
      scale, flip, blocks, layers, shapes, guides, palettes). Its settings live only
      in Edit, so the Compose step stays simple.
- [ ] Move the editor from the old `PatternComposer.py` engine to the
      `patterncomposer` package (motif loading, wrap-around tile, rendering, saving),
      so there is one engine.

## Collection and companions

- [ ] Richer coordinates: the geometric ones (argyle, harlequin, chevron, stripe,
      check) are too primitive. Build coordinates from the motifs themselves: a small
      detail on the lattice instead of a spot, a row of motifs instead of a stripe,
      motif silhouettes in a checker, tone-on-tone silhouettes.
- [ ] More geometric families: scales, paisley, honeycomb, wave, basket weave, dots
      at golden-ratio sizes.
- [ ] Choice of which coordinates go into a collection (tabs), several variants per
      type to click, More for the next ones.

## Recolouring (later, after composition)

- [ ] Move SVG recolouring from Pattern UI into the Edit step.
- [ ] Fix the ugly colours. Cause: colours are mapped to the palette by lightness
      rank only, onto 3-4 palette colours, so hue is ignored and shades collapse.
      New rule: group motif colours into hue families (OKLCH), give every family one
      palette colour by its role (area share, 60-30-10, accent stays accent), keep
      the shades inside a family as lighter and darker steps, check the contrast with
      the background.
- [ ] Palette from a reference picture: 5-7 colours with their shares, roles taken
      from the shares, the palette shown as a strip where a colour can be removed
      with one click. Pattern UI already has "palettes from an image" to start from.

## Website

- [ ] Interface mock-up for both steps (Compose and Edit) for Elena to review before
      anything is built: loading motifs, choosing a layout, six results with the math,
      the way into the editor, download.
- [ ] Uploads and downloads instead of folders on disk.
- [ ] Separate state per visitor (now one shared list of results and one shared
      Spacing value).
- [ ] Decide by measurement where the calculation runs: on a server (hosting with a
      CPU and a queue; one Compose took 7-20 s of CPU here) or in the visitor's browser.
- [ ] Hosting, and sign-in if needed.

## Ideas mentioned, not confirmed

- [ ] Every result shown at once on a light, a dark and a coloured background from
      its own palette.
- [ ] Preview at two scales, large and small, to see the pattern as on fabric from afar.
