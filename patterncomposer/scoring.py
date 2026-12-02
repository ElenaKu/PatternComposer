"""Quality score (0..100) - the design rules live here."""

import math

import numpy as np
from scipy import ndimage

from .config import GRID, ORDERED, REPEAT_SHARE
from .layout import free_distance, torus_delta


# --------------------------------------------------------------------------
# Quality score (0..100) - the design rules live here
# --------------------------------------------------------------------------
# points taken off the 100 for each rule broken completely
WEIGHTS = dict(holes=22, tracking=18, density=18, twins=10, colour=8,
               hero_spread=8, hero_rows=6, coverage=6, hierarchy=4, repeats=10)


def score_layout(layout, motifs_by_index):
    style = layout.params
    items, occupied = layout.items, layout.occupied
    if len(items) < 2:
        return 0.0, {}
    is_grid = layout.style in ORDERED
    region = layout.region                    # Border / Medallion: only inside counts
    inside = np.ones_like(occupied) if region is None else region
    coverage = occupied[inside].mean()
    bad = {}

    # holes: widest empty circle
    hole = 2 * free_distance(occupied | ~inside).max() / GRID
    bad['holes'] = np.clip((hole - style['hole']) / style['hole'], 0, 1.5)

    # tracking: stripes of emptiness / density along rows, columns, diagonals
    field = occupied.astype(np.float64)
    profiles = [field.mean(axis=0), field.mean(axis=1)]
    idx = np.arange(GRID)
    shifted = np.stack([np.roll(field[i], -i) for i in idx])
    profiles += [shifted.mean(axis=0),
                 np.stack([np.roll(field[i], i) for i in idx]).mean(axis=0)]
    cv = max(ndimage.uniform_filter1d(p, 5, mode='wrap').std() for p in profiles) \
        / max(coverage, 1e-6)
    bad['tracking'] = 0.0 if is_grid or region is not None else np.clip(cv / 0.50, 0, 1.5)

    # density: blurred coverage must be flat (no clumps, no bald areas)
    if region is None:
        blur = ndimage.gaussian_filter(field, GRID * 0.11, mode='wrap')
    else:
        inner = ndimage.binary_erosion(region, iterations=6)
        weight = ndimage.gaussian_filter(region.astype(np.float64), GRID * 0.11, mode='wrap')
        blur = ndimage.gaussian_filter(field * region, GRID * 0.11, mode='wrap') \
            / np.maximum(weight, 1e-6)
        blur = blur[inner if inner.any() else region]
    bad['density'] = np.clip(blur.std() / max(coverage, 1e-6) / 0.36, 0, 1.5)

    # the same motif must not sit next to itself
    xs = np.array([it['x'] for it in items])
    ys = np.array([it['y'] for it in items])
    ids = np.array([it['motif'] for it in items])
    dist = np.hypot(torus_delta(xs[:, None], xs[None]), torus_delta(ys[:, None], ys[None]))
    np.fill_diagonal(dist, 9)
    main = [i for i, it in enumerate(items) if it['role'] != 'filler']
    bad['twins'] = 0.0
    if len(main) > 2 and len(set(ids[main])) > 1:      # fillers may repeat freely
        sub = dist[np.ix_(main, main)]
        bad['twins'] = float(np.mean(ids[main][sub.argmin(axis=1)] == ids[main]))

    # colour balance: every part of the tile close to the overall colour mix
    labs = np.array([motifs_by_index[i].lab for i in ids])
    areas = np.array([it['area'] for it in items])
    overall = (labs * areas[:, None]).sum(axis=0) / areas.sum()
    deltas = []
    for cx in (1 / 6, 0.5, 5 / 6):
        for cy in (1 / 6, 0.5, 5 / 6):
            w = areas * np.exp(-(torus_delta(xs, cx) ** 2 + torus_delta(ys, cy) ** 2) / 0.045)
            if w.sum() > 1e-9:
                deltas.append(np.linalg.norm((labs * w[:, None]).sum(axis=0) / w.sum()
                                             - overall))
    bad['colour'] = np.clip(np.mean(deltas) / 35.0, 0, 1.5)

    # heroes: spread evenly, never lined up in a row or a column
    heroes = [i for i, it in enumerate(items) if it['role'] == 'hero']
    bad['hero_spread'] = bad['hero_rows'] = 0.0
    if len(heroes) > 1 and not is_grid:
        sub = dist[np.ix_(heroes, heroes)]
        ideal = 0.9 * math.sqrt(1.0 / len(heroes))
        bad['hero_spread'] = np.clip(1 - sub.min() / ideal, 0, 1)
        pairs = aligned = 0
        for a in range(len(heroes)):
            for b in range(a + 1, len(heroes)):
                pairs += 1
                i, j = heroes[a], heroes[b]
                aligned += min(torus_delta(xs[i], xs[j]), torus_delta(ys[i], ys[j])) < 0.035
        bad['hero_rows'] = aligned / pairs

    # target coverage and size hierarchy (heroes carry 40-60 % of the paint)
    bad['coverage'] = np.clip(abs(coverage - style['coverage']) / style['coverage'] / 0.4,
                              0, 1.5)
    bad['hierarchy'] = 0.0
    if not is_grid and layout.style != 'fractal':     # fractal: equal area per level
        share = areas[heroes].sum() / areas.sum() if heroes else 0.0
        bad['hierarchy'] = np.clip(max(0.40 - share, share - 0.60, 0) / 0.3, 0, 1)

    # repeats: one motif must not take over the tile. With n motifs an even
    # mix gives each 1 / n of the copies; more than REPEAT_SHARE (and more than
    # 1.5 times the even share) is penalised.
    bad['repeats'] = 0.0
    kinds = len(set(ids.tolist()))
    if not is_grid and kinds > 1:
        top = np.bincount(ids).max() / len(ids)
        allowed = max(REPEAT_SHARE, 1.5 / kinds)
        bad['repeats'] = np.clip((top - allowed) / 0.25, 0, 1)

    if layout.symmetry:
        bad['twins'] = bad['hero_rows'] = bad['hero_spread'] = 0.0
    total = 100.0 - sum(WEIGHTS[k] * float(v) for k, v in bad.items())
    return max(0.0, total), {k: round(float(v), 3) for k, v in bad.items()}
