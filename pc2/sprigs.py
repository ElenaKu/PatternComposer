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


# Rosettes (Elena, 14 Dec, two prints made from one motif each: morning glory
# sprigs and a lily): copies of one motif turned round a point, stem ends in
# the middle (curling into one another), heads facing out, a rosette; between
# the rosettes the same motif stands alone, upright. Rosettes and single
# motifs take turns like the squares of a checkerboard (a half drop of rosettes).
#   kind -> (copies in a rosette, direction of the first head from the centre,
#            extra turn of every head off its spoke = how much the rosette whirls)
ROSETTE_KINDS = {'four': (4, 45.0, 25.0), 'six': (6, 90.0, 0.0), 'eight': (8, 90.0, 0.0)}
ROSETTE_TEXT = {'four': 'four copies on the diagonals, a little whirl',
                'six': 'six copies like petals',
                'eight': 'eight copies overlapping, like petals'}
# Which end of the motif faces the middle (Elena, 17 Dec: not always the stem).
#   facing -> (turn of the head off its spoke for every copy (a list: copies take
#              turns), distances of the motif centre from the rosette centre to try,
#              in motif sizes)
ROSETTE_FACINGS = {
    'out': ((0.0,), (0.36, 0.42, 0.30, 0.48)),           # stems in, heads out
    'in': ((180.0,), (0.46, 0.54, 0.40, 0.62)),          # heads in, stems out
    'side': ((90.0,), (0.50, 0.60, 0.44, 0.70)),         # lying round the ring, a wreath
    'mixed': ((0.0, 180.0), (0.42, 0.50, 0.36, 0.58)),   # stem in, head in, by turns
}
FACING_TEXT = {'out': 'stem ends in the middle, heads out',
               'in': 'heads in the middle, stems out',
               'side': 'lying sideways round the middle like a wreath',
               'mixed': 'every other copy turned head in'}
FACING_LABELS = {'out': '', 'in': 'heads in', 'side': 'wreath', 'mixed': 'in-out'}


_STEMS = {}


def stem_head_angle(motif, flip):
    """Direction (degrees, counter-clockwise, 0 = right) from the stem end to the
    head, for rosettes, where a wrong guess turns every copy inside out. The
    stem end is the thinnest end of the silhouette: of 72 directions, the one
    whose outermost slab (12 % of the length that way) holds the least paint.
    Motifs are usually drawn upright, so straight down wins a near tie."""
    key = (id(motif), flip)
    if key not in _STEMS:
        alpha = np.asarray(motif.alpha_thumb, float)
        if flip:
            alpha = alpha[:, ::-1]
        ys, xs = np.nonzero(alpha > 90)
        if len(xs) < 10:
            _STEMS[key] = 90.0
        else:
            x, y = xs - xs.mean(), ys.mean() - ys          # y up
            ends = {}
            for deg in range(0, 360, 5):
                proj = x * math.cos(math.radians(deg)) + y * math.sin(math.radians(deg))
                lo, hi = proj.min(), proj.max()
                ends[deg] = np.count_nonzero(proj > hi - 0.12 * (hi - lo))
            low = min(ends.values())
            stem = 270 if ends[270] <= 1.5 * low else min(ends, key=ends.get)
            _STEMS[key] = float((stem + 180) % 360)
        _STEMS[(id(motif), 'keep')] = motif             # keep id() from being reused
    return _STEMS[key]


def build_rosettes(roles, rng, kind='four', scale=1.0, rotation='auto', facing='out'):
    mains, fillers = main_pools(roles)
    if not mains:
        return Layout('rosettes')
    copies, first, twist = ROSETTE_KINDS[kind]
    turns, radii = ROSETTE_FACINGS[facing]
    if facing == 'side' and rng.random() < 0.5:
        turns = (-90.0,)                                 # the wreath runs the other way
    # the rosette is one motif; a second selected motif stands alone between them
    rose, single = mains[0], mains[1] if len(mains) > 1 else mains[0]
    n = int(np.clip(2 * round(1.0 / scale), 2, 8))      # cells per side, always even
    s = 1.0 / n
    flip = rng.random() < 0.5 if rotation != 'off' else False
    base_rose, base_single = stem_head_angle(rose, flip), stem_head_angle(single, flip)
    near = 1.0 / gap_factor()
    best = None
    # r: motif centre from the rosette centre, in motif sizes; the smaller r,
    # the more the copies overlap in the middle (stem ends curl into one another)
    for r in radii:
        for size in np.arange(0.95, 0.30, -0.03) * s * near:
            groups = []
            for i in range(n):
                for j in range(n):
                    cx, cy = (i + 0.5) * s, (j + 0.5) * s
                    if (i + j) % 2:
                        # single motif, head up
                        angle = int(round(90.0 - base_single)) % 360
                        groups.append([(single, cx, cy, size * 0.95, angle)])
                        continue
                    group = []
                    for q in range(copies):
                        a = first + 360.0 * q / copies
                        ux, uy = math.cos(math.radians(a)), -math.sin(math.radians(a))
                        turn = turns[q % len(turns)]
                        angle = int(round(a + twist + turn - base_rose)) % 360
                        group.append((rose, (cx + ux * r * size) % 1.0,
                                      (cy + uy * r * size) % 1.0, size, angle))
                    groups.append(group)
            trial = Layout('rosettes')
            ok = True
            for group in groups:
                # copies of one rosette may overlap, rosettes and singles may not
                if not all(trial.fits(m.mask(max(3, round(sz * GRID)), angle, flip, 1), x, y)
                           for m, x, y, sz, angle in group):
                    ok = False
                    break
                for k, (m, x, y, sz, angle) in enumerate(group):
                    trial.add(m, 'medium', x, y, sz, angle, flip, 1, z=float(k))
            if ok:
                if best is None or size > best[0]:
                    best = (size, trial, r)
                break
    if best is None:
        return Layout('rosettes')
    layout = best[1]
    if fillers:
        # small accents at the cell corners, where two rosettes and two singles meet
        points = [(i * s, j * s) for i in range(n) for j in range(n)]
        add_accents(layout, fillers, points, s, rng.randrange(len(fillers)),
                    sizes=(0.26, 0.20, 0.16))
    layout.math = dict(rule='rosettes', kind=kind, facing=facing, cells=n, step=round(s, 3),
                       size=round(best[0] / s, 2), r=best[2],
                       motifs=1 if single is rose else 2)
    return layout
