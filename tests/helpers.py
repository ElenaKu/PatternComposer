"""Measurements on placed motifs (layout items), used by the tests."""
import numpy as np
from scipy import ndimage

import PatternComposer2 as pc


def item_mask(item, by_index):
    """Grid silhouette of one placed item, as it is drawn (its own size)."""
    motif = by_index[item['motif']]
    asked = max(3, round(item['size'] * pc.GRID / motif.size))
    return motif.mask(asked, item['angle'], item['flip'])


def stamp(grid, mask, item):
    index = pc.wrap_index(mask, item['x'] * pc.GRID, item['y'] * pc.GRID)
    sub = grid[index]
    sub |= mask
    grid[index] = sub


def occupancy(items, by_index):
    grid = np.zeros((pc.GRID, pc.GRID), bool)
    for item in items:
        stamp(grid, item_mask(item, by_index), item)
    return grid


def coverage(items, by_index):
    """Share of the tile painted by motifs."""
    return float(occupancy(items, by_index).mean())


def gaps(items, by_index):
    """For every item: distance (tile units) from its silhouette to the nearest
    other motif, on the torus (0 when they touch or overlap)."""
    masks = []
    for item in items:
        grid = np.zeros((pc.GRID, pc.GRID), bool)
        stamp(grid, item_mask(item, by_index), item)
        masks.append(grid)
    out = []
    pad = pc.GRID // 2
    for i, own in enumerate(masks):
        others = np.zeros_like(own)
        for j, m in enumerate(masks):
            if j != i:
                others |= m
        if not others.any():
            continue
        far = ndimage.distance_transform_edt(np.pad(~others, pad, mode='wrap'))
        far = far[pad:-pad, pad:-pad]
        out.append(float(far[own].min()) / pc.GRID)
    return out


def mean_gap(items, by_index):
    values = gaps(items, by_index)
    return float(np.mean(values)) if values else 0.0


SCATTER = ('dense', 'airy', 'packed', 'spaced', 'tossed', 'oneway', 'twoway')
REPEAT = ('grid', 'fulldrop', 'halfdrop', 'brick', 'mirror')
STRUCTURE = ('symmetry', 'mosaic', 'stripe', 'lattice', 'trailing')
PLACED = ('border', 'medallion')
ALL_LAYOUTS = SCATTER + REPEAT + STRUCTURE + PLACED


def compose(composer, style, names=None, **options):
    """Press Compose: returns (shown results, the answer sent to the browser)."""
    ids = [m.index for m in composer.motifs if names is None or m.name in names]
    answer = composer.compose(ids, style, **options)
    return [composer.results[r['id']] for r in answer['results']], answer


def turn(angle):
    """Angle as -180 < a <= 180."""
    a = float(angle) % 360.0
    return a - 360.0 if a > 180.0 else a


def all_items(results):
    return [it for r in results for it in r['items']]
