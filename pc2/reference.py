"""Composition from a reference pattern: the user loads any pattern picture,
the program measures its structure and composes the user's motifs with the
same logic (plain measurements, no AI):

  background   the most common colour; everything else is drawn
  elements     connected drawn areas (holes inside a motif filled)
  coverage     share of the picture that is drawn
  sizes        longest side of every element; three size groups (large,
               medium, small) by k-means on the log size, their mean sizes and
               their shares of all copies
  rhythm       irregularity of the spacing: the coefficient of variation of
               the distances to the nearest neighbour (low: a grid)
  direction    elongated elements all pointing one way (one-way) or not
  holes        the widest empty circle

The numbers become a layout style (STYLES['reference']); candidates are
scored as usual and lose points for being unlike the reference.
"""

import base64
import io
import math

import numpy as np
from PIL import Image
from scipy import ndimage

from .torus import torus_delta

SIDE = 360                  # px the picture is measured at
MIN_ELEMENT = 0.0004        # smaller drawn bits (share of the picture) are noise
LIKENESS_POINTS = 30        # score points lost for a fully unlike candidate


def load_picture(data_url):
    return Image.open(io.BytesIO(base64.b64decode(data_url.split(',', 1)[-1])))


def kmeans_1d(values, k=3, steps=30):
    centres = np.quantile(values, np.linspace(0.15, 0.85, k))
    for _ in range(steps):
        label = np.abs(values[:, None] - centres[None]).argmin(1)
        for j in range(k):
            if (label == j).any():
                centres[j] = values[label == j].mean()
    label = np.abs(values[:, None] - centres[None]).argmin(1)
    return centres, label


def nn_irregularity(xs, ys, wrap=False):
    """Coefficient of variation of the nearest-neighbour distances."""
    if len(xs) < 4:
        return 0.5
    if wrap:
        dx, dy = torus_delta(xs[:, None], xs[None]), torus_delta(ys[:, None], ys[None])
    else:
        dx, dy = xs[:, None] - xs[None], ys[:, None] - ys[None]
    d = np.hypot(dx, dy)
    np.fill_diagonal(d, 9)
    nn = d.min(1)
    return float(nn.std() / max(nn.mean(), 1e-9))


def analyse(image):
    """The structure of a pattern picture (see the module text)."""
    image = image.convert('RGB')
    image.thumbnail((SIDE, SIDE))
    w, h = image.size
    px = np.asarray(image, np.float64)
    quant = image.quantize(colors=8, method=Image.Quantize.FASTOCTREE)
    pal = quant.getpalette()
    count, index = max(quant.getcolors())
    background = np.array(pal[index * 3:index * 3 + 3], np.float64)
    drawn = np.linalg.norm(px - background, axis=2) > 38
    drawn = ndimage.binary_closing(drawn, iterations=2)
    drawn = ndimage.binary_fill_holes(drawn)
    labels, n = ndimage.label(drawn)
    side = float(max(w, h))
    elements = []
    for k, sl in enumerate(ndimage.find_objects(labels), 1):
        if sl is None:
            continue
        mask = labels[sl] == k
        area = mask.sum() / (w * h)
        if area < MIN_ELEMENT:
            continue
        ys, xs = np.nonzero(mask)
        cy, cx = ys.mean() + sl[0].start, xs.mean() + sl[1].start
        longest = max(sl[0].stop - sl[0].start, sl[1].stop - sl[1].start) / side
        cov = np.cov(np.vstack([xs, ys])) if len(xs) > 2 else np.eye(2)
        evals, evecs = np.linalg.eigh(cov)
        elong = math.sqrt(max(evals[1], 1e-9) / max(evals[0], 1e-9))
        angle = math.degrees(math.atan2(evecs[1, 1], evecs[0, 1])) % 180
        elements.append(dict(x=cx / w, y=cy / h, area=area, size=longest, elong=elong,
                             angle=angle))
    if len(elements) < 2:
        raise ValueError('Could not find separate motifs in this picture. Use a pattern '
                         'with motifs on a plain background.')
    sizes = np.array([e['size'] for e in elements])
    groups = {}
    if len(elements) >= 6 and sizes.max() / max(sizes.min(), 1e-9) > 1.6:
        centres, label = kmeans_1d(np.log(sizes))
        order = np.argsort(-centres)                   # large first
        for name, j in zip(('large', 'medium', 'small'), order):
            members = sizes[label == j]
            if len(members):
                groups[name] = dict(size=float(members.mean()),
                                    share=float(len(members) / len(sizes)))
    else:
        groups['large'] = dict(size=float(sizes.mean()), share=1.0)
    xs = np.array([e['x'] for e in elements])
    ys = np.array([e['y'] for e in elements])
    long_ = [e for e in elements if e['elong'] > 1.6]
    spread = 90.0
    if len(long_) >= 3:
        a = np.radians([2 * e['angle'] for e in long_])
        r = math.hypot(np.cos(a).mean(), np.sin(a).mean())
        spread = math.degrees(math.sqrt(max(-2 * math.log(max(r, 1e-9)), 0))) / 2
    gap = 2 * ndimage.distance_transform_edt(~drawn).max() / side
    return dict(coverage=float(drawn.mean()), elements=len(elements), groups=groups,
                irregularity=nn_irregularity(xs, ys), direction=round(spread, 1),
                hole=float(gap), background='#%02x%02x%02x' % tuple(int(v) for v in background))


def reference_style(stats):
    """(STYLES entry, layout kind, rotation) that build the reference's logic."""
    g = stats['groups']
    large = g.get('large', {}).get('size', 0.25)
    medium = g.get('medium', {}).get('size', large * 0.618)
    small = g.get('small', {}).get('size', medium * 0.618)
    clamp = lambda v, lo, hi: float(min(hi, max(lo, v)))
    style = dict(coverage=clamp(stats['coverage'], 0.15, 0.75),
                 hero=clamp(large, 0.08, 0.5), medium=clamp(medium, 0.05, 0.35),
                 filler=clamp(small, 0.03, 0.2), margin=0.010,
                 hole=clamp(stats['hole'] * 1.1, 0.05, 0.35))
    if stats['coverage'] > 0.6:
        style['margin'] = 0.004
    kind = 'grid' if stats['irregularity'] < 0.2 and stats['elements'] >= 6 else 'scatter'
    rotation = 'straight' if stats['direction'] < 20 else 'free'
    return style, kind, rotation


def layout_stats(layout):
    """The same numbers measured on a composed layout (seamless tile)."""
    items = layout.items
    xs = np.array([it['x'] for it in items])
    ys = np.array([it['y'] for it in items])
    roles = [it['role'] for it in items]
    shares = {name: roles.count(role) / max(len(roles), 1)
              for name, role in (('large', 'hero'), ('medium', 'medium'), ('small', 'filler'))}
    return dict(coverage=float(layout.occupied.mean()), shares=shares,
                irregularity=nn_irregularity(xs, ys, wrap=True))


def unlikeness(layout, stats):
    """0 (like the reference) .. 1: coverage, size shares and rhythm compared."""
    mine = layout_stats(layout)
    d_cov = abs(mine['coverage'] - stats['coverage']) / max(stats['coverage'], 0.1)
    ref = {k: v['share'] for k, v in stats['groups'].items()}
    d_share = 0.5 * sum(abs(mine['shares'].get(k, 0) - ref.get(k, 0))
                        for k in ('large', 'medium', 'small')) if len(ref) > 1 else 0.0
    d_rhythm = abs(mine['irregularity'] - stats['irregularity']) / 0.6
    return float(min(1.0, 0.4 * min(d_cov, 1) + 0.35 * d_share + 0.25 * min(d_rhythm, 1)))


def describe_reference(stats, style, kind, rotation):
    g = stats['groups']
    groups = ', '.join(f"{name} {v['size']:.2f} ({round(100 * v['share'])}%)"
                       for name, v in g.items())
    return (f"Reference: {stats['elements']} motifs, paint {round(100 * stats['coverage'])}%, "
            f"sizes {groups} of the picture side, spacing irregularity "
            f"{stats['irregularity']:.2f}, directions spread {stats['direction']:.0f}°, "
            f"widest gap {stats['hole']:.2f} -> "
            + ('a grid' if kind == 'grid' else 'a scatter')
            + (', all facing one way' if rotation == 'straight' else ', turned freely')
            + f"; candidates lose up to {LIKENESS_POINTS} points for being unlike it")
