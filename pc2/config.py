"""Constants (not user settings - tuned once), and spacing: the Spacing slider
of the running Compose.
"""

import math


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
CF_PX = 5000                # Creative Fabrica pack: PNG / SVG tile size (300 dpi)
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
    # sprigs: one size, four turns, evenly spread
    'sprigs': dict(coverage=0.30, hero=0.0, medium=0.0, filler=0.0,
                   margin=0.0, hole=0.26),
    # rosettes: four sprigs round a point + single sprigs between, a checkerboard
    'rosettes': dict(coverage=0.30, hero=0.0, medium=0.0, filler=0.0,
                     margin=0.0, hole=0.26),
    'lattice': dict(coverage=0.32, hero=0.0, medium=0.0, filler=0.0,
                    margin=0.0, hole=0.26),
    'trailing': dict(coverage=0.30, hero=0.0, medium=0.0, filler=0.0,
                     margin=0.0, hole=0.28),
    # botanical: motifs grow out of one another, an even, airy cover
    'botanical': dict(coverage=0.50, hero=0.0, medium=0.0, filler=0.0,
                      margin=0.006, hole=0.10),
    # collection blender: one small motif tossed sparsely, all about the same size
    'blender': dict(coverage=0.13, hero=0.10, medium=0.095, filler=0.085,
                    margin=0.06, hole=0.30),
    # fractal: every motif at several sizes, each one GOLDEN times the one before
    'fractal': dict(coverage=0.50, hero=0.34, medium=0.21, filler=0.13,
                    margin=0.012, hole=0.11),
}
ORDERED = ('grid', 'stripe', 'lattice', 'sprigs', 'rosettes', 'trailing', 'diagonal',
           'blocks')
# every layout in the browser: key -> label (the key is also the saved file's style)
LAYOUTS = {
    'dense': 'Dense', 'airy': 'Airy', 'packed': 'Packed', 'spaced': 'Spaced',
    'tossed': 'Tossed', 'oneway': 'One-way', 'twoway': 'Two-way', 'fractal': 'Fractal',
    'grid': 'Grid', 'fulldrop': 'Full drop', 'halfdrop': 'Half drop',
    'brick': 'Half brick', 'mirror': 'Mirror', 'diagonal': 'Diagonal',
    'columns': 'Columns', 'blocks': 'Blocks', 'symmetry': 'Symmetry',
    'mosaic': 'Mosaic', 'sprigs': 'Sprigs', 'rosettes': 'Rosettes',
    'stripe': 'Stripe', 'lattice': 'Lattice',
    'trailing': 'Trailing', 'morris': 'Morris', 'reference': 'Reference', 'botanical': 'Botanical', 'border': 'Border', 'medallion': 'Medallion',
}
SQRT3 = math.sqrt(3.0)
# golden ratio: the size step of the Fractal layout
GOLDEN = (math.sqrt(5.0) - 1.0) / 2.0          # 0.618
# fillers never outnumber the other motifs by more than 1 / GOLDEN; one motif
# should not be more than REPEAT_SHARE of all copies on a tile (see the score)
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
    # without mirrors: turns and glides only, so no kaleidoscope look
    'p2': (1.0, 1.0, 0.70),             # half-turns
    'p4': (1.0, 1.0, 0.90),             # quarter-turns about the cell centre and corners
    'p3': (1.0, SQRT3, 0.72),           # third-turns on a hexagonal lattice
    'p6': (1.0, SQRT3, 0.72),           # sixth-turns on a hexagonal lattice
    'pg': (1.0, 1.0, 0.70),             # a glide: shifted half a cell and flipped
    'pgg': (1.0, 1.0, 0.90),            # two crossing glides + half-turns
}
MIRROR_FREE = ('p2', 'p4', 'p3', 'p6', 'pg', 'pgg')
# Symmetry layouts: whole motifs (never cut) repeated by turns / mirrors.
# name: hero and medium size factor (more copies -> smaller motifs)
SYMMETRIES = {
    'pinwheel': 0.80,       # four quarter-turns about the tile centre (p4)
    'halfturn': 1.00,       # half-turn (p2)
    'mirror': 0.80,         # two mirrors, motifs flipped not cut (pmm)
    'rosette': 0.62,        # quarter-turns + mirrors (p4m)
}
# The 12 wallpaper groups that fit a square tile, for the Symmetry layout:
# name -> the copies of one placement, as (x, y, angle, mirrored) maps of the
# offset from the tile centre (u, v) = (x - 0.5, y - 0.5), the motif angle a
# and its mirroring f. The tile is one lattice cell; positions wrap around.
# (The 5 hexagonal groups p3, p3m1, p31m, p6, p6m need a hexagonal cell,
# which a square tile cannot repeat; Mosaic has p6m and p3m1 as tilings.)
_I = lambda u, v, a, f: (u, v, a, f)
_R2 = lambda u, v, a, f: (-u, -v, a + 180, f)                 # half-turn
_R4 = lambda u, v, a, f: (v, -u, a + 90, f)                   # quarter-turn
_MX = lambda u, v, a, f: (-u, v, -a, not f)                   # mirror, vertical axis
_MY = lambda u, v, a, f: (u, -v, 180 - a, not f)              # mirror, horizontal axis
_GY = lambda u, v, a, f: (-u, v + 0.5, -a, not f)             # glide along y
_GX = lambda u, v, a, f: (u + 0.5, -v, 180 - a, not f)        # glide along x
_C = lambda u, v, a, f: (u + 0.5, v + 0.5, a, f)              # centring
_MA = lambda u, v, a, f: (0.5 - v, 0.5 - u, 270 - a, not f)   # mirror x + y = 1/2


def _then(g, h):
    return lambda u, v, a, f: g(*h(u, v, a, f))


_P4 = [_I, _R4, _then(_R4, _R4), _then(_R4, _then(_R4, _R4))]
WALLPAPER = {
    'p1': [_I],
    'p2': [_I, _R2],
    'pm': [_I, _MX],
    'pg': [_I, _GY],
    'cm': [_I, _MX, _C, _then(_C, _MX)],
    'pmm': [_I, _MX, _MY, _R2],
    'pmg': [_I, _MX, _GX, _then(_MX, _GX)],
    'pgg': [_I, _R2, _then(_C, _MY), _then(_C, _MX)],
    'cmm': [_I, _MX, _MY, _R2, _C, _then(_C, _MX), _then(_C, _MY), _then(_C, _R2)],
    'p4': _P4,
    'p4m': _P4 + [_then(r, _MX) for r in _P4],
    'p4g': _P4 + [_then(r, _MA) for r in _P4],
}
WALLPAPER_SIZE = {1: 1.0, 2: 1.0, 4: 0.8, 8: 0.62}
# Mosaic of whole motifs (Elena, 8 Dec: the mosaic must not cut motifs): a mirror
# group on a lattice of n x n cells per tile, every motif placed whole with all its
# mirrored / turned copies, packed so that the copies meet into rosettes.
# name -> (wallpaper group, cells per tile side)
KALEIDO = {'kaleidoscope 8': ('p4m', 2), 'mirror 4': ('pmm', 2), 'diamond': ('cmm', 2),
           'pinwheel': ('p4g', 2), 'turns 4': ('p4', 2), 'kaleidoscope 8 large': ('p4m', 1)}
KALEIDO_TEXT = {'p4m': 'quarter-turns and mirrors: eight copies meet in a rosette',
                'pmm': 'mirrors both ways: four copies meet at every crossing',
                'cmm': 'mirrors both ways with every other cell shifted: diamonds',
                'p4g': 'quarter-turns with mirrors between them: a woven pinwheel',
                'p4': 'quarter-turns: four copies wheel round every centre'}
WALLPAPER_TEXT = {
    'p1': 'shifts only', 'p2': 'half-turns', 'pm': 'mirrors in one direction',
    'pg': 'glide mirrors (mirror + half a step)', 'cm': 'mirrors, every other row shifted',
    'pmm': 'mirrors both ways', 'pmg': 'mirrors one way, glides the other way',
    'pgg': 'glides both ways', 'cmm': 'mirrors both ways, centred',
    'p4': 'quarter-turns (pinwheel)', 'p4m': 'quarter-turns + mirrors (rosette)',
    'p4g': 'quarter-turns + mirrors between the turn centres',
}
WALLPAPER_SHOWN = 6         # Symmetry: groups tried per Compose (More: the next ones)
# radial (medallion) symmetries about the tile centre: name -> (turns, mirrored)
RADIAL = {'radial6': (6, False), 'mandala6': (6, True), 'mandala8': (8, True)}
# size factor of every symmetry (Symmetry style ones above + the others)
SYMMETRY_SIZE = dict(SYMMETRIES, twoway=1.0, radial6=0.62, mandala6=0.50, mandala8=0.42)
SYMMETRY_SIZE.update({k: WALLPAPER_SIZE[len(v)] for k, v in WALLPAPER.items()})
SYMMETRY_SIZE.update({k: WALLPAPER_SIZE[len(WALLPAPER[g])] / n ** 0.5
                      for k, (g, n) in KALEIDO.items()})
KIND_LABELS = {'radial6': 'radial 6', 'mandala6': 'mandala 6', 'mandala8': 'mandala 8',
               'halfdrop': 'half drop', 'brick': 'half brick'}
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
# My collection: patterns marked with the star while composing (their recipes, so
# they survive a restart), exported together into my_collections/collection_NNN
MARKS_FILE = 'my_collection.json'
TIP_SHARE = 0.12            # height share of the end that must be hidden
MAX_HIDDEN = 0.40           # a tucked motif may hide at most this share of itself
# Rotation option in the browser
ROTATIONS = ('auto', 'off', 'tilt', 'free')
