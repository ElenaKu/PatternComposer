import numpy as np

from .config import GRID, STYLES
from .layout import Layout, gap_factor
from .scatter import build_scatter, fill_holes
from .structure import equal_size


def band_region(y0, y1):
    ys = (np.arange(GRID) + 0.5) / GRID
    return np.repeat(((ys >= y0) & (ys <= y1))[:, None], GRID, axis=1)


def disc_region(radius):
    ys, xs = (np.mgrid[0:GRID, 0:GRID] + 0.5) / GRID
    return (xs - 0.5) ** 2 + (ys - 0.5) ** 2 <= radius ** 2


def build_border(roles, rng, scale=1.0, rotation='auto'):
    """Border print: a dense band along the bottom edge and a row of small
    motifs above it. Repeats left-right only."""
    layout = build_scatter(roles, 'dense', rng, None, scale, rotation,
                           region=band_region(0.58, 0.97))
    pool = [m for m in roles['filler'] if not m.tuck] or \
        [m for m in roles['medium'] + roles['hero'] if not m.tuck]
    if pool:
        size = STYLES['dense']['filler'] * scale
        n = max(3, round(1.0 / (size * 1.9 * gap_factor())))
        if len(pool) <= n:
            n = max(len(pool), round(n / len(pool)) * len(pool))
        for i in range(n):
            motif = pool[i % len(pool)]
            layout.add(motif, 'filler', (i + 0.5) / n, 0.50,
                       equal_size(motif, 0.7 * size, size * 1.2), 0, i % 2 == 1, 0)
    layout.repeat = 'x'
    return layout


def build_placement(roles, rng, scale=1.0, rotation='auto'):
    """Placement print: one engineered bouquet in the middle (not a repeat)."""
    layout = build_scatter(roles, 'dense', rng, None, scale, rotation,
                           region=disc_region(0.43), centre=True)
    layout.repeat = 'none'
    return layout


# Medallion in a seamless repeat: medallion radius (tile units) and where the
# copies go - 'grid' one per tile (straight rows), 'halfdrop' one in the middle
# and one on the corners (every other column drops by half)
MEDALLION_REPEATS = {'grid': (0.40, [(0.0, 0.0)]),
                     'halfdrop': (0.30, [(0.0, 0.0), (0.5, 0.5)])}


def build_medallion(roles, rng, symmetry, scale=1.0, rotation='auto', repeat='single'):
    """Medallion / mandala: radial symmetry about the centre. 'single': one
    image (not a repeat); 'grid' / 'halfdrop': the medallion repeated seamlessly,
    small motifs fill the gaps between the medallions."""
    if repeat not in MEDALLION_REPEATS:
        layout = build_scatter(roles, 'dense', rng, symmetry, scale, rotation,
                               region=disc_region(0.46), centre=True)
        layout.repeat = 'none'
        return layout
    radius, offsets = MEDALLION_REPEATS[repeat]
    shrink = radius / 0.46                      # motifs scale with the medallion
    medallion = build_scatter(roles, 'dense', rng, symmetry, scale * shrink, rotation,
                              region=disc_region(radius), centre=True)
    layout = Layout('dense')
    style = dict(layout.params)
    style['filler'] = min(style['filler'] * scale * max(shrink, 0.8), 0.62)
    margin_px = max(1, round(style['margin'] * GRID))
    everyone = roles['hero'] + roles['medium'] + roles['filler']
    by_index = {m.index: m for m in everyone}
    count = len(medallion.items)
    for n, (ox, oy) in enumerate(offsets):
        for it in medallion.items:
            motif = by_index[it['motif']]
            layout.add(motif, it['role'], it['x'] + ox, it['y'] + oy,
                       it['size'] / motif.size, it['angle'], it['flip'], margin_px,
                       z=it['z'], tucked=bool(it.get('tucked')),
                       under=[u + n * count for u in it.get('under', [])])
    # the gaps between the medallions: small motifs, the widest gap first
    fillers = [m for m in roles['filler'] if not m.tuck] or \
        [m for m in roles['medium'] + roles['hero'] if not m.tuck]
    if fillers:
        # only between the medallions (never inside one), mirrored about the
        # middle of the tile so the gaps look alike, and kept light
        disc = disc_region(radius + 0.02)
        for ox, oy in offsets:
            layout.blocked |= np.roll(disc, (round(oy * GRID), round(ox * GRID)), (0, 1))
        style['hole'] *= 1.3
        fill_holes(layout, fillers, style, rng, rotation, 'mirror', margin_px, 1.0)
    layout.note = medallion.note
    return layout
