"""Constants and layout tables (not user settings - tuned once)."""

import math


# --------------------------------------------------------------------------
# Constants (not user settings - tuned once)
# --------------------------------------------------------------------------
TILE_PX = 4096              # final tile size
PREVIEW_PX = 640            # tile size of the on-screen previews
REPEAT_TILE_PX = 1024       # per-tile size in the saved 3 x 3 preview
MASTER_PX = 1400            # longest side of a motif kept in memory
SMALL_PX = 360              # motif copy used for fast previews
THUMB_PX = 96               # alpha thumbnail used for layout masks
GRID = 160                  # layout grid resolution (cells per tile side)
CANDIDATES = 40             # layouts built per "Compose"
RESULTS = 6                 # layouts shown
OUTPUT_DIR = 'composed_patterns'
CF_PX = 5000                # Creative Fabrica pack: JPG / SVG tile size (300 dpi)
CF_PREVIEW = (2400, 1600)   # Creative Fabrica preview images: 3:2 (they ask 3:2, 1200x800 or more)
PORT = 8788

# size = longest motif side as a share of the tile side
STYLES = {
    'dense': dict(coverage=0.56, hero=0.30, medium=0.19, filler=0.085,
                  margin=0.010, hole=0.085),
    'airy': dict(coverage=0.33, hero=0.25, medium=0.155, filler=0.07,
                 margin=0.028, hole=0.15),
    'grid': dict(coverage=0.40, hero=0.0, medium=0.0, filler=0.0,
                 margin=0.0, hole=0.16),
    'diagonal': dict(coverage=0.60, hero=0.0, medium=0.0, filler=0.0,
                     margin=0.0, hole=0.16),
    # allover / packed: drawn 18 % larger than placed, so motifs overlap a little
    'packed': dict(coverage=0.60, hero=0.30, medium=0.19, filler=0.085,
                   margin=0.0, hole=0.07, grow=1.18),
    'spaced': dict(coverage=0.20, hero=0.22, medium=0.14, filler=0.065,
                   margin=0.05, hole=0.30),
    # ordered layouts (scored like Grid: no penalty for rows and lines)
    'stripe': dict(coverage=0.36, hero=0.0, medium=0.0, filler=0.0,
                   margin=0.0, hole=0.30),
    'lattice': dict(coverage=0.32, hero=0.0, medium=0.0, filler=0.0,
                    margin=0.0, hole=0.26),
    'trailing': dict(coverage=0.30, hero=0.0, medium=0.0, filler=0.0,
                     margin=0.0, hole=0.28),
    # collection blender: one small motif tossed sparsely, all about the same size
    'blender': dict(coverage=0.13, hero=0.10, medium=0.095, filler=0.085,
                    margin=0.06, hole=0.30),
    # fractal: every motif at several sizes, each one GOLDEN times the one before
    'fractal': dict(coverage=0.50, hero=0.34, medium=0.21, filler=0.13,
                    margin=0.012, hole=0.11),
}
ORDERED = ('grid', 'stripe', 'lattice', 'trailing', 'diagonal')
# every layout in the browser: key -> label (the key is also the saved file's style)
LAYOUTS = {
    'dense': 'Dense', 'airy': 'Airy', 'packed': 'Packed', 'spaced': 'Spaced',
    'tossed': 'Tossed', 'oneway': 'One-way', 'twoway': 'Two-way', 'fractal': 'Fractal',
    'grid': 'Grid', 'fulldrop': 'Full drop', 'halfdrop': 'Half drop',
    'brick': 'Half brick', 'mirror': 'Mirror', 'diagonal': 'Diagonal',
    'columns': 'Columns', 'symmetry': 'Symmetry',
    'mosaic': 'Mosaic', 'stripe': 'Stripe', 'lattice': 'Lattice',
    'trailing': 'Trailing', 'morris': 'Morris', 'border': 'Border', 'medallion': 'Medallion',
}
SQRT3 = math.sqrt(3.0)
# golden ratio: the size step of the Fractal layout; fillers never outnumber the
# other motifs by more than 1 / GOLDEN; one motif should not be more than
# REPEAT_SHARE of all copies on a tile (see the score)
GOLDEN = (math.sqrt(5.0) - 1.0) / 2.0          # 0.618
FILLER_LIMIT = 1.0 / GOLDEN                    # 1.618
REPEAT_SHARE = 1.0 - GOLDEN                    # 0.382
FRACTAL_LEVELS = 4
# R2 quasi-random sequence: point i = i * R2 (mod 1). The 2-D relative of the
# golden-ratio sequence (built on the plastic number 1.3247): points fill the
# tile evenly, without clumps, holes or rows.
R2 = (0.7548776662466927, 0.5698402909980532)
# Mosaic (kaleidoscope) tilings, Repper-style: a piece of a scattered layout is
# mirrored over the plane. name: (period x, period y, source size per unit)
TILINGS = {
    'mirror': (2.0, 2.0, 0.5),          # two mirrors (pmm), 4 reflections
    'square': (2.0, 2.0, 0.5),          # square kaleidoscope (p4m), 8 reflections
    'hexagon': (1.0, SQRT3, 0.72),      # hexagon kaleidoscope (p6m), 12 reflections
    'triangle': (3.0, SQRT3, 0.42),     # triangle kaleidoscope (p3m1), 6 reflections
}
# Symmetry layouts: whole motifs (never cut) repeated by turns / mirrors.
# name: hero and medium size factor (more copies -> smaller motifs)
SYMMETRIES = {
    'pinwheel': 0.80,       # four quarter-turns about the tile centre (p4)
    'halfturn': 1.00,       # half-turn (p2)
    'mirror': 0.80,         # two mirrors, motifs flipped not cut (pmm)
    'rosette': 0.62,        # quarter-turns + mirrors (p4m)
}
# radial (medallion) symmetries about the tile centre: name -> (turns, mirrored)
RADIAL = {'radial6': (6, False), 'mandala6': (6, True), 'mandala8': (8, True)}
# size factor of every symmetry (Symmetry style ones above + the others)
SYMMETRY_SIZE = dict(SYMMETRIES, twoway=1.0, radial6=0.62, mandala6=0.50, mandala8=0.42)
KIND_LABELS = {'radial6': 'radial 6', 'mandala6': 'mandala 6', 'mandala8': 'mandala 8'}
ROLE_ORDER = {'filler': 0, 'medium': 1, 'hero': 2}
# per-motif setting (chosen in the browser, kept in motif_settings.json):
#   ''        turns as the Rotation option says
#   'upright' never turned (mirrored left-right at most)
#   'bottom'  upright + the bottom end (a cut stem) is tucked under another motif
#   'top'     upright + the top end is tucked under another motif
MOTIF_MODES = ('', 'upright', 'bottom', 'top')
# per-motif size factor (the badge at the bottom of a motif in the browser),
# on top of the global Size; kept in motif_settings.json too
MOTIF_SIZES = (0.5, 0.7, 0.85, 1.0, 1.2, 1.45, 1.75, 2.1)
MAX_MOTIF_PX = int(0.9 * GRID)  # a motif never gets wider than 90 % of the tile
# spacing between motifs (Spacing slider): -1 tight ... 0 as the layout is ... 3 wide.
# Set by Composer.compose / collection for one run (they hold the lock).
SPACING_RANGE = (-1.0, 3.0)
spacing = 0.0
# Diagonal layout (sliders shown with it): Density -2 airy ... 0 ... 2 packed,
# Drop = how far every next column moves down, as a share of the vertical step
DENSITY_RANGE = (-2.0, 2.0)
DROP_RANGE = (0.15, 0.85)
SETTINGS_FILE = 'motif_settings.json'
TIP_SHARE = 0.12            # height share of the end that must be hidden
MAX_HIDDEN = 0.40           # a tucked motif may hide at most this share of itself
