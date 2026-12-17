"""PatternComposer 2: the program started by PatternComposer2.py, one module per topic.

  config            constants and the per-run Spacing value
  colour            sRGB <-> CIE Lab
  motifs            loading SVG / PNG motifs, masks, layers
  torus             wrap-around grid helpers (every tile is seamless)
  fast              compiled inner loops (Numba): distances, score parts, placing
  layout            motif roles, angles, symmetry orbits, the Layout class
  scatter           Dense / Airy / Packed / Spaced / Tossed, golden ladder, Fractal,
                    hidden ends, filling holes
  repeats           Grid, Full drop, Half drop, Half brick, Mirror, Diagonal, Columns
  structure         Stripe, Lattice, Trailing, Morris
  botanical         Botanical: motifs grow out of one another
  placed            Border, placement, Medallion
  score             quality score (the design rules)
  improve           Improve: polishing the shown scatters
  polish            Improve + defect repair of the shown results, in worker processes
  analytics         Fit: motif measurements, pair scores, best sets
  motif_report      Analysis page: every motif in numbers, its companions and why
  backgrounds       backgrounds from the motif palette, mesh gradients
  strokes           lattice / vine / ribbon lines under the motifs
  hero_collection   Collection: hero print + coordinates
  mosaic            Mosaic kaleidoscope tilings
  render            drawing a tile (PNG), saving at another scale
  describe          the math lines under every result
  svg_export        Save SVG
  creative_fabrica  Creative Fabrica pack (EPS through Inkscape, previews)
  adobe_stock       Adobe Stock set
  advice            Advice: Gemini looks at the opened pattern and suggests changes
  composer          Composer: candidates -> score -> best six
  exports, marks, auto   the rest of Composer: saving, My collection, Auto
  server            web server, website mode (--site), command line
  page.html         the browser page
  analysis.html     the Analysis page
"""
