"""Sprigs: one sprig turned four ways (p4), the copies meeting head to head.

Elena, 8 Dec ("вот такой паттерн", a ditsy of rose sprigs on black): small
sprigs, all one size, each turned a quarter-turn from its neighbour, so four
flower heads meet in a cluster at one point and four stem ends at the next.
The sprigs lie on the diagonals of a square lattice, so their stems draw a
diamond lattice over the whole cloth. Nothing is cut, nothing overlaps.

Kinds:
  cross     heads point along the diagonal: four heads meet at every corner of
            a cell, four stems at its centre (the reference)
  pinwheel  the same turned off the diagonal: the four heads spiral round
            the corner instead of meeting straight on
  ring      the sprigs lie across the diagonal: four of them chase each other
            round the cell centre, a wreath / whirl
"""

import math

import numpy as np

from .config import GRID
from .layout import Layout, add_accents, gap_factor
from .structure import main_pools

SPRIG_KINDS = {'cross': (0.0, 0.0), 'pinwheel': (28.0, 0.10), 'ring': (90.0, 0.0)}
SPRIG_TEXT = {'cross': 'four heads meet at every corner, four stems at every centre',
              'pinwheel': 'four heads spiral round every corner (turned off the diagonal)',
              'ring': 'four sprigs chase each other round every centre'}

_AXES = {}


def head_angle(motif, flip):
    """Direction (degrees, counter-clockwise, 0 = right) from the end of the
    stem to the flower head: from the farthest tip of the silhouette to its
    centre of weight. An upright motif without a clear tip points up."""
    key = (id(motif), flip)
    if key not in _AXES:
        alpha = np.asarray(motif.alpha_thumb, float)
        if flip:
            alpha = alpha[:, ::-1]
        ys, xs = np.nonzero(alpha > 90)
        if len(xs) < 10:
            _AXES[key] = 90.0
        else:
            w = alpha[ys, xs]
            cx, cy = np.average(xs, weights=w), np.average(ys, weights=w)
            d = np.hypot(xs - cx, ys - cy)
            far = d >= np.quantile(d, 0.97)
            tx, ty = xs[far].mean(), ys[far].mean()
            if math.hypot(cx - tx, cy - ty) < 0.15 * max(alpha.shape):
                _AXES[key] = 90.0                       # round: no stem to speak of
            else:
                _AXES[key] = math.degrees(math.atan2(ty - cy, cx - tx))   # y down
        _AXES[(id(motif), 'keep')] = motif              # keep id() from being reused
    return _AXES[key]


def build_sprigs(roles, rng, kind='cross', scale=1.0, rotation='auto'):
    mains, fillers = main_pools(roles)
    twist, side = SPRIG_KINDS[kind]
    # cells per tile side: about three across at size 1; two or more motifs
    # take turns cell by cell (a checkerboard), which needs an even count
    n = int(np.clip(round(3.0 / scale), 2, 8))
    if len(mains) > 1 and n % 2:
        n += 1
    s = 1.0 / n
    mains = mains[:2] if len(mains) > 1 else mains
    flip = rng.random() < 0.5 if rotation != 'off' else False
    near = 1.0 / gap_factor()
    best = None
    for r in (0.50, 0.45, 0.55):                   # motif centre: share of the half diagonal
        for size in np.arange(0.95, 0.35, -0.03) * s * near:
            trial = Layout('sprigs')
            ok = True
            plan = []
            for i in range(n):
                for j in range(n):
                    motif = mains[(i + j) % len(mains)]
                    base = head_angle(motif, flip)
                    bx, by = (i + 0.5) * s, (j + 0.5) * s
                    for q in range(4):
                        # direction from the cell centre to a corner (math angle)
                        a = 45.0 + 90.0 * q
                        ux, uy = math.cos(math.radians(a)), -math.sin(math.radians(a))
                        px, py = -uy, ux                      # sideways (pinwheel)
                        dist = r * s * math.sqrt(0.5)
                        x = bx + ux * dist + px * side * s
                        y = by + uy * dist + py * side * s
                        angle = int(round(a + twist - base)) % 360
                        plan.append((motif, x % 1.0, y % 1.0, angle))
            size_px = max(3, round(size * GRID))
            for motif, x, y, angle in plan:
                mask = motif.mask(size_px, angle, flip, 1)
                if not trial.fits(mask, x, y):
                    ok = False
                    break
                trial.add(motif, 'medium', x, y, size, angle, flip, 1)
            if ok:
                if best is None or size > best[0]:
                    best = (size, trial, r)
                break
    if best is None:
        return Layout('sprigs')
    layout = best[1]
    if fillers:
        # small accents where two cells meet side by side (the empty gaps)
        points = [((i + 0.5) * s, j * s) for i in range(n) for j in range(n)] \
            + [(i * s, (j + 0.5) * s) for i in range(n) for j in range(n)]
        add_accents(layout, fillers, points, s, rng.randrange(len(fillers)),
                    sizes=(0.30, 0.24, 0.19))
    layout.math = dict(rule='sprigs', kind=kind, cells=n, step=round(s, 3),
                       mains=len(mains), size=round(best[0] / s, 2))
    return layout
