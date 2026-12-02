"""Motif analytics: plain measurements of every motif and how well two motifs
go together. No AI models: areas, colours, outlines and a few ratios.

measure(motif)       -> dict of numbers, stored on the motif (motif.stats)
pair_score(a, b)     -> 0..100 and its parts
compatibility(...)   -> the table shown in the browser, suggested sets, warnings
"""

import itertools
import math

import numpy as np
from scipy import ndimage

from .config import GOLDEN

PALETTE_SIZE = 5            # main colours per motif
MISFIT = 45                 # mean pair score below this: "does not fit the others"
# weights of the pair score parts (sum 1). To be tuned on sets Elena calls good / bad.
PAIR_WEIGHTS = dict(contrast=0.30, colour=0.30, character=0.25, shape=0.15)


def visual_weight(motif):
    """How much a motif's paint catches the eye: darker and more saturated
    colours weigh more (lightness L and chroma from its mean Lab colour)."""
    L, a, b = (float(v) for v in motif.lab)
    return 0.4 + 0.45 * (100.0 - L) / 100.0 + 0.15 * min(math.hypot(a, b) / 60.0, 1.0)


def palette(lab_pixels, k=PALETTE_SIZE, rng=None):
    """The k main colours (Lab) with their shares, by k-means. Few pixels or
    few distinct colours give fewer entries; shares sum to 1, largest first."""
    pixels = np.asarray(lab_pixels, float)
    if len(pixels) > 4000:
        pixels = pixels[np.random.default_rng(0).choice(len(pixels), 4000, replace=False)]
    k = max(1, min(k, len(np.unique(np.round(pixels / 4), axis=0))))
    # start from spread-out pixels (k-means++ light: farthest point first)
    centres = [pixels[np.argmin(pixels[:, 0])]]
    for _ in range(k - 1):
        d = np.min([((pixels - c) ** 2).sum(axis=1) for c in centres], axis=0)
        centres.append(pixels[np.argmax(d)])
    centres = np.array(centres)
    for _ in range(12):
        label = ((pixels[:, None] - centres[None]) ** 2).sum(axis=2).argmin(axis=1)
        for j in range(k):
            if (label == j).any():
                centres[j] = pixels[label == j].mean(axis=0)
    shares = np.bincount(label, minlength=k) / len(pixels)
    order = np.argsort(-shares)
    keep = [j for j in order if shares[j] >= 0.03]
    total = shares[keep].sum()
    return [(centres[j].tolist(), float(shares[j] / total)) for j in keep]


def measure(motif):
    """Measure a loaded motif once (kept as motif.stats)."""
    if getattr(motif, 'stats', None):
        return motif.stats
    alpha = np.asarray(motif.alpha_thumb, float) / 255.0
    solid = alpha > 0.5
    fill = float(motif.fill)
    L = float(motif.lab[0])
    contrast = visual_weight(motif)
    # direction: main axis of the painted area (0 = upright, 90 = lying)
    ys, xs = np.nonzero(solid)
    if len(xs) > 2:
        cov = np.cov(np.vstack([xs - xs.mean(), ys - ys.mean()]))
        values, vectors = np.linalg.eigh(cov)
        main = vectors[:, -1]
        direction = float(np.degrees(np.arctan2(abs(main[0]), abs(main[1]))))
        elongation = float(1.0 - math.sqrt(max(values[0], 1e-9) / max(values[-1], 1e-9)))
    else:
        direction, elongation = 0.0, 0.0
    # outline character: round (1) or angular / spiky (0), solid (0) or lacy (1)
    area = max(1.0, float(solid.sum()))
    outline = float((solid & ~ndimage.binary_erosion(solid)).sum())
    roundness = float(np.clip(4 * math.pi * area / max(outline, 1.0) ** 2 / 0.8, 0, 1))
    filled = ndimage.binary_fill_holes(ndimage.binary_closing(solid, iterations=3))
    lacy = float(np.clip(1.0 - area / max(1.0, float(filled.sum())), 0, 1))
    motif.stats = dict(
        weight=round(fill * contrast, 4),          # paint x how much it catches the eye
        fill=round(fill, 4), lightness=round(L, 1), contrast=round(contrast, 3),
        direction=round(direction, 1), elongation=round(elongation, 3),
        roundness=round(roundness, 3), lacy=round(lacy, 3),
        complexity=round(float(motif.complexity), 3),
        palette=[([round(v, 1) for v in lab], round(share, 3))
                 for lab, share in palette(motif.lab_pixels)],
    )
    return motif.stats


def palette_distance(pa, pb):
    """Mean Lab distance from each main colour to the nearest colour of the
    other palette, weighted by share, both ways."""
    def one_way(p, q):
        return sum(share * min(math.dist(c, d) for d, _ in q) for c, share in p)
    return 0.5 * (one_way(pa, pb) + one_way(pb, pa))


def pair_score(a, b):
    """0..100: how well two motifs go together, with its parts (each 0..1)."""
    sa, sb = measure(a), measure(b)
    big, small = (sa, sb) if sa['weight'] >= sb['weight'] else (sb, sa)
    ratio = small['weight'] / max(big['weight'], 1e-9)
    # size / weight contrast: best when the lighter one is 0.618 of the heavier
    contrast = math.exp(-(math.log(max(ratio, 1e-3) / GOLDEN) / 0.55) ** 2)
    # colour kinship: palettes close on the colour wheel and in lightness
    colour = math.exp(-palette_distance(sa['palette'], sb['palette']) / 28.0)
    # character kinship: both round or both angular, both solid or both lacy
    character = 1.0 - min(1.0, 0.6 * abs(sa['roundness'] - sb['roundness'])
                          + 0.8 * abs(sa['lacy'] - sb['lacy']))
    # complementary shapes: a long motif and a compact one fill gaps well
    shape = min(1.0, abs(sa['elongation'] - sb['elongation']) / 0.5)
    parts = dict(contrast=contrast, colour=colour, character=character, shape=shape)
    total = 100.0 * sum(PAIR_WEIGHTS[k] * v for k, v in parts.items())
    return round(total, 1), {k: round(v, 3) for k, v in parts.items()}


def role_order(motifs):
    """Motifs from most to least suited for the large role: visual weight and
    contrast count as much as complexity (each ranked 0..1 among the motifs)."""
    if len(motifs) < 2:
        return list(motifs)
    stats = [measure(m) for m in motifs]

    def rank(values):
        order = np.argsort(np.argsort(values))
        return order / max(1, len(values) - 1)
    weight = rank([s['weight'] for s in stats])
    contrast = rank([s['contrast'] for s in stats])
    complexity = rank([s['complexity'] for s in stats])
    value = 0.4 * weight + 0.2 * contrast + 0.4 * complexity
    return [motifs[i] for i in np.argsort(-value, kind='stable')]


def best_sets(motifs, size=4, count=3, table=None):
    """The motif sets (of up to `size`) with the highest mean pair score; each
    set starts from a different large motif and adds the best partners."""
    if len(motifs) < 2:
        return []
    table = table or {(a.index, b.index): pair_score(a, b)[0]
                      for a, b in itertools.combinations(motifs, 2)}
    get = lambda a, b: table.get((a.index, b.index), table.get((b.index, a.index), 0.0))
    found = []
    for lead in role_order(motifs):
        chosen = [lead]
        while len(chosen) < min(size, len(motifs)):
            rest = [m for m in motifs if m not in chosen]
            chosen.append(max(rest, key=lambda m: np.mean([get(m, c) for c in chosen])))
        mean = float(np.mean([get(x, y) for x, y in itertools.combinations(chosen, 2)]))
        key = frozenset(m.index for m in chosen)
        if key not in {f[2] for f in found}:
            found.append((round(mean, 1), chosen, key))
    found.sort(key=lambda f: -f[0])
    return [dict(score=s, ids=[m.index for m in c], lead=c[0].index) for s, c, _ in found[:count]]


def compatibility(motifs):
    """Everything the browser shows: per-motif numbers, the pair table,
    suggested sets and the motifs that do not fit the others."""
    for m in motifs:
        measure(m)
    pairs = {}
    for a, b in itertools.combinations(motifs, 2):
        score, parts = pair_score(a, b)
        pairs[(a.index, b.index)] = (score, parts)
    table = {k: v[0] for k, v in pairs.items()}
    misfits = []
    if len(motifs) >= 3:
        for m in motifs:
            mean = np.mean([s for (i, j), s in table.items() if m.index in (i, j)])
            if mean < MISFIT:
                misfits.append(dict(id=m.index, name=m.name, score=round(float(mean), 1)))
    order = role_order(motifs)
    return dict(
        motifs=[dict(id=m.index, name=m.name, **{k: v for k, v in m.stats.items()},
                     rank=order.index(m) + 1) for m in motifs],
        pairs=[dict(a=i, b=j, score=s, parts=p) for (i, j), (s, p) in pairs.items()],
        sets=best_sets(motifs, table=table),
        misfits=misfits,
        weights=PAIR_WEIGHTS,
    )


def partners(lead, motifs, count=5):
    """'This large motif goes best with these': the other motifs by pair score."""
    others = [m for m in motifs if m is not lead]
    scored = sorted(((pair_score(lead, m)[0], m) for m in others), key=lambda t: -t[0])
    return [dict(id=m.index, name=m.name, score=s) for s, m in scored[:count]]
