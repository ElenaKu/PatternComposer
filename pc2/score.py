"""Quality score (0..100) - the design rules live here
"""

import math

import numpy as np
from scipy import ndimage

from . import fast
from .config import GRID, ORDERED, REPEAT_SHARE
from .torus import free_distance, torus_delta, wrap_blur, wrap_blur_std


# points taken off the 100 for each rule broken completely
WEIGHTS = dict(holes=22, tracking=18, density=18, twins=10, colour=8,
               hero_spread=8, hero_rows=6, coverage=6, hierarchy=4, repeats=10, balance=6,
               harmony=4, proportion=4)
MOSAIC_WEIGHTS = dict(slivers=40, holes=25, density=20, coverage=15, seam=20, repeats=6)


def score_layout(layout, motifs_by_index):
    style = layout.params
    items, occupied = layout.items, layout.occupied
    if len(items) < 2:
        return 0.0, {}
    is_grid = layout.style in ORDERED
    region = layout.region                    # Border / Medallion: only inside counts
    inside = np.ones_like(occupied) if region is None else region
    quick = fast.FAST and region is None
    if quick:                                 # compiled: one pass over the grid
        taken, track = fast.grid_stats(occupied)
        coverage = taken / occupied.size
    else:
        coverage = occupied[inside].mean()
    bad = {}

    # holes: widest empty circle
    gap = fast.widest_gap(occupied) if quick else None
    if gap is None:
        gap = free_distance(occupied | ~inside).max()
    hole = 2 * gap / GRID
    bad['holes'] = np.clip((hole - style['hole']) / style['hole'], 0, 1.5)

    # tracking: stripes of emptiness / density along rows, columns, diagonals
    owner = getattr(layout, 'owner', None)
    eye = None                                # visual weight per item, 0 at the end
    if owner is not None:
        heavy = {i: visual_weight(motifs_by_index[i]) for i in {it['motif'] for it in items}}
        eye = np.array([heavy[it['motif']] for it in items] + [0.0])
    if quick and owner is not None:
        field, field_w, mean_w = fast.paint_fields(occupied, owner, eye)
    else:
        field = occupied.astype(np.float64)
    if quick:
        cv = track / max(coverage, 1e-6)
    elif is_grid or region is not None:
        cv = 0.0
    else:
        profiles = [field.mean(axis=0), field.mean(axis=1)]
        rows = np.arange(GRID)[:, None]        # the two diagonals: row i shifted by i
        profiles += [field[rows, (rows + rows.T) % GRID].mean(axis=0),
                     field[rows, (rows.T - rows) % GRID].mean(axis=0)]
        cv = max(ndimage.uniform_filter1d(p, 5, mode='wrap').std() for p in profiles) \
            / max(coverage, 1e-6)
    bad['tracking'] = 0.0 if is_grid or region is not None else np.clip(cv / 0.50, 0, 1.5)

    # density: blurred coverage must be flat (no clumps, no bald areas)
    if region is None:
        spread = wrap_blur_std(field) if quick else wrap_blur(field).std()
    else:
        inner = ndimage.binary_erosion(region, iterations=6)
        weight = ndimage.gaussian_filter(region.astype(np.float64), GRID * 0.11, mode='wrap')
        blur = ndimage.gaussian_filter(field * region, GRID * 0.11, mode='wrap') \
            / np.maximum(weight, 1e-6)
        spread = blur[inner if inner.any() else region].std()
    bad['density'] = np.clip(spread / max(coverage, 1e-6) / 0.36, 0, 1.5)

    # visual weight balance: paint counts by how much it catches the eye (dark
    # and saturated colours weigh more than pale ones). A seamless tile has no
    # middle, so there the weight must be spread evenly (no heavy corner); a
    # placed design (Border, Medallion) has its centre of weight near the middle.
    bad['balance'] = 0.0
    if owner is not None and (owner >= 0).any():
        if not (quick and owner is not None):
            field_w = eye[owner]              # owner -1 -> the extra 0 at the end
            mean_w = field_w[inside].mean()
        if region is None:
            spread_w = wrap_blur_std(field_w) if quick else wrap_blur(field_w).std()
            bad['balance'] = np.clip(spread_w / max(mean_w, 1e-6) / 0.36 - 0.5, 0, 1.5)
        else:
            yy, xx = np.nonzero(inside)
            w = field_w[yy, xx]
            if w.sum() > 1e-9:
                cx, cy = (xx * w).sum() / w.sum(), (yy * w).sum() / w.sum()
                mx, my = xx.mean(), yy.mean()
                bad['balance'] = np.clip(math.hypot(cx - mx, cy - my) / (0.08 * GRID), 0, 1.5)

    # the same motif must not sit next to itself
    xs = np.array([it['x'] for it in items])
    ys = np.array([it['y'] for it in items])
    ids = np.array([it['motif'] for it in items])
    labs = np.array([motifs_by_index[i].lab for i in ids], np.float64)
    areas = np.array([it['area'] for it in items])
    heroes = [i for i, it in enumerate(items) if it['role'] == 'hero']
    if fast.FAST:
        roles = np.array([ROLE_CODE[it['role']] for it in items], np.int64)
        twins, colour, spread, rows = fast.item_stats(xs, ys, ids, roles, areas, labs, is_grid)
        bad['twins'] = float(twins)
        bad['colour'] = np.clip(colour / 35.0, 0, 1.5)
        bad['harmony'], bad['proportion'] = _harmony(ids, labs, areas)
        bad['hero_spread'], bad['hero_rows'] = float(spread), float(rows)
    else:
        _items_slow(bad, items, xs, ys, ids, labs, areas, heroes, is_grid)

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


def _items_slow(bad, items, xs, ys, ids, labs, areas, heroes, is_grid):
    """twins, colour, harmony, hero spread and rows without the compiled code."""
    # the same motif must not sit next to itself
    dist = np.hypot(torus_delta(xs[:, None], xs[None]), torus_delta(ys[:, None], ys[None]))
    np.fill_diagonal(dist, 9)
    main = [i for i, it in enumerate(items) if it['role'] != 'filler']
    bad['twins'] = 0.0
    if len(main) > 2 and len(set(ids[main])) > 1:      # fillers may repeat freely
        sub = dist[np.ix_(main, main)]
        bad['twins'] = float(np.mean(ids[main][sub.argmin(axis=1)] == ids[main]))

    # colour balance: every part of the tile close to the overall colour mix
    overall = (labs * areas[:, None]).sum(axis=0) / areas.sum()
    deltas = []
    for cx in (1 / 6, 0.5, 5 / 6):
        for cy in (1 / 6, 0.5, 5 / 6):
            w = areas * np.exp(-(torus_delta(xs, cx) ** 2 + torus_delta(ys, cy) ** 2) / 0.045)
            if w.sum() > 1e-9:
                deltas.append(np.linalg.norm((labs * w[:, None]).sum(axis=0) / w.sum()
                                             - overall))
    bad['colour'] = np.clip(np.mean(deltas) / 35.0, 0, 1.5)

    # colour harmony: the hues of the motifs on the colour wheel should fit one
    # of the classic schemes, and the paint should split about 60-30-10
    bad['harmony'], bad['proportion'] = colour_harmony(labs, areas)

    # heroes: spread evenly, never lined up in a row or a column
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


_HARMONY = {}


def _harmony(ids, labs, areas):
    """fast.harmony over the motif kinds (copies of one motif share its colour,
    so their areas are added up), remembered: most Improve moves only move
    motifs, so the same kinds with the same areas come back again and again."""
    kinds, first, where = np.unique(ids, return_index=True, return_inverse=True)
    paint = np.bincount(where, weights=areas)
    key = (kinds.tobytes(), paint.round(12).tobytes())
    known = _HARMONY.get(key)
    if known is None:
        if len(_HARMONY) > 4096:
            _HARMONY.clear()
        known = _HARMONY[key] = fast.harmony(np.ascontiguousarray(labs[first]), paint,
                                             *_SECTORS, NEUTRAL_CHROMA)
    return known


def visual_weight(motif):
    """How much a motif's paint catches the eye: darker and more saturated
    colours weigh more (lightness L and chroma from its mean Lab colour)."""
    L, a, b = (float(v) for v in motif.lab)
    return 0.4 + 0.45 * (100.0 - L) / 100.0 + 0.15 * min(math.hypot(a, b) / 60.0, 1.0)


# hue schemes on the colour wheel: sectors (centre offset, width) in degrees,
# turned to fit best - one hue family, analogous, complementary, split
# complementary, triad (Matsuda's templates, simplified)
HUE_SCHEMES = {
    'monochrome': [(0, 30)],
    'analogous': [(0, 90)],
    'complementary': [(0, 30), (180, 30)],
    'split complementary': [(0, 30), (150, 30), (210, 30)],
    'triad': [(0, 30), (120, 30), (240, 30)],
}
NEUTRAL_CHROMA = 12.0      # Lab chroma below this: a neutral, fits every scheme
ROLE_CODE = {'filler': 0, 'medium': 1, 'hero': 2}
# HUE_SCHEMES flat, for the compiled harmony: centre, width, scheme number, schemes
_SECTORS = (np.array([c for v in HUE_SCHEMES.values() for c, _ in v], np.float64),
            np.array([w for v in HUE_SCHEMES.values() for _, w in v], np.float64),
            np.array([n for n, v in enumerate(HUE_SCHEMES.values()) for _ in v], np.int64),
            len(HUE_SCHEMES))


def colour_harmony(labs, areas):
    """(harmony, proportion) penalties 0..1 from the motif colours and paint.

    harmony: share of the coloured paint whose hue lies outside the best
    fitting scheme, weighted by how far outside (30 degrees = full).
    proportion: the paint grouped into colour families (30 degree hue steps,
    neutrals one step, each split into dark / mid / light); the three largest
    should be about 60 %, 30 % and 10 %."""
    chroma = np.hypot(labs[:, 1], labs[:, 2])
    hue = np.degrees(np.arctan2(labs[:, 2], labs[:, 1])) % 360
    coloured = chroma >= NEUTRAL_CHROMA
    harmony = 0.0
    if coloured.sum() > 1:
        w = areas[coloured] / areas[coloured].sum()
        h = hue[coloured]
        best = 1.0
        turns = np.arange(0, 360, 5)[:, None]          # every turn at once
        for sectors in HUE_SCHEMES.values():
            off = np.full((len(turns), len(h)), 180.0)
            for centre, width in sectors:
                d = np.abs((h[None] - turns - centre + 180) % 360 - 180)
                off = np.minimum(off, np.maximum(d - width / 2, 0))
            best = min(best, float((np.clip(off / 30.0, 0, 1) @ w).min()))
        harmony = best
    # a family: hue step (or neutral) and lightness band (dark / mid / light),
    # so a one-hue palette still splits into dominant, secondary and accent
    band = np.digitize(labs[:, 0], (40.0, 65.0))
    families = np.where(coloured, (hue // 30).astype(int), -1) * 3 + band
    shares = sorted((areas[families == f].sum() for f in set(families.tolist())),
                    reverse=True)
    total = sum(shares)
    proportion = 0.0
    if len(shares) > 1 and total > 0:
        top = np.array((shares + [0, 0])[:3]) / total
        proportion = float(np.clip(np.abs(top - (0.6, 0.3, 0.1)).sum() / 0.8, 0, 1))
    return harmony, proportion
