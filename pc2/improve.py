"""Improve: after Compose, every shown scatter is polished by local search -
small changes are tried one at a time and kept when the score goes up
(now and then a slightly worse one too, early on, to get out of a dead end):
move a motif a little, move it into the widest gap or from a crowded area to
a bare one, make it a bit larger or smaller, let two motifs of the same role
trade places, add a small motif to the widest gap, take one away.
Nothing is ever placed over another motif (the usual margins are kept).
"""

import copy
import math
import time

import numpy as np

from .config import GRID, ROLE_ORDER
from .layout import _WIDE
from .score import score_layout
from .torus import free_distance, wrap_blur, wrap_index


IMPROVE_TRIES = 120         # scored changes per shown layout
IMPROVE_SECONDS = 0.6       # ... but never longer than this (a slow computer)
IMPROVE_STYLES = ('dense', 'airy', 'packed', 'spaced', 'fractal')   # Tossed, One-way: 'dense'
IMPROVE_MOVES = dict(move=3, gap=2, level=3, resize=2, swap=2, add=3, remove=1)


def improvable(layout):
    """Free scatters only: symmetry, regions, drawn lines, tucked ends, stems
    hidden behind neighbours (Botanical, Morris) and ordered repeats have their
    own rules that moving motifs would break."""
    return (layout is not None and layout.symmetry is None and layout.region is None
            and layout.style in IMPROVE_STYLES and layout.strokes is None
            and (layout.math or {}).get('rule') in ('scatter', 'fractal', 'ladder')
            and len(layout.items) >= 3
            and not any(it.get('tucked') for it in layout.items))


def improve(layout, motifs_by_index, rng, seconds=IMPROVE_SECONDS, score=None,
            tries=IMPROVE_TRIES):
    """(layout, score, detail, moves kept): the best layout found in `tries`
    scored changes (or `seconds`, whichever ends first)."""
    if score is None:
        score = score_layout(layout, motifs_by_index)[0]
    if not improvable(layout):
        return layout, score, None, 0
    grow = layout.params.get('grow') or 1.0          # Packed: drawn larger than placed
    margin_px = max(1, round(layout.params['margin'] * GRID))

    # every layout tried keeps how many motifs (and margins) cover each cell and
    # where each motif lies, so taking one motif away is a subtraction instead
    # of drawing all the others again
    def empty():
        fresh = copy.copy(layout)
        fresh.items = []
        fresh.occupied = np.zeros((GRID, GRID), bool)
        fresh.blocked = np.zeros((GRID, GRID), bool)
        fresh.owner = np.full((GRID, GRID), -1, int)
        fresh.counts = (np.zeros((GRID, GRID), np.int16), np.zeros((GRID, GRID), np.int16))
        fresh.feet = []
        return fresh

    def put(lay, it, check=True):
        motif = motifs_by_index[it['motif']]
        size = it['size'] / motif.size
        size_px = max(3, round(size * GRID))
        mask = motif.mask(size_px, it['angle'], it['flip'])
        if check and not lay.fits(mask, it['x'], it['y']):
            return False
        lay.add(motif, it['role'], it['x'], it['y'], size, it['angle'], it['flip'],
                margin_px, z=it['z'])
        wide = _WIDE[(id(motif), motif.px(size_px), it['angle'], it['flip'], margin_px,
                      False)][1]
        foot = (wrap_index(mask, it['x'] * GRID, it['y'] * GRID), mask,
                wrap_index(wide, it['x'] * GRID, it['y'] * GRID), wide)
        lay.counts[0][foot[0]] += mask
        lay.counts[1][foot[2]] += wide
        lay.feet.append(foot)
        return True

    def build(items):
        lay = empty()
        for it in items:
            put(lay, it, False)
        return lay

    def without(lay, gone=()):
        """lay with the motifs number gone taken away (the others keep their order)."""
        fresh = copy.copy(lay)
        occupied, blocked = lay.counts[0].copy(), lay.counts[1].copy()
        owner = lay.owner.copy()
        for k in sorted(gone, reverse=True):
            index, mask, wide_index, wide = lay.feet[k]
            occupied[index] -= mask
            blocked[wide_index] -= wide
            owner[owner == k] = -1
            owner[owner > k] -= 1
        fresh.counts = (occupied, blocked)
        fresh.occupied, fresh.blocked, fresh.owner = occupied > 0, blocked > 0, owner
        fresh.items = [it for i, it in enumerate(lay.items) if i not in gone]
        fresh.feet = [f for i, f in enumerate(lay.feet) if i not in gone]
        return fresh

    def placed(rest, cand, base=None):
        base = base or without(current, (k,))
        return (rest + [cand], base) if put(base, cand) else (None, None)

    items = [dict(it, size=it['size'] / grow) for it in layout.items]
    current, now = build(items), score
    best = (now, items, current)
    smalls = [it['size'] for it in items if it['role'] == 'filler'] \
        or [min(it['size'] for it in items)]
    small_size = float(np.median(smalls))
    pool = sorted({it['motif'] for it in items if it['role'] == 'filler'}) \
        or sorted({it['motif'] for it in items})
    start_count, kept = len(items), 0
    names, weights = zip(*IMPROVE_MOVES.items())
    started, tried = time.time(), 0
    while tried < tries and (spent := time.time() - started) < seconds:
        move = rng.choices(names, weights)[0]
        k = rng.randrange(len(items))
        it, rest = items[k], items[:k] + items[k + 1:]
        new = lay = None
        if move == 'move':
            step = rng.choice((0.015, 0.03, 0.06, 0.12))
            new, lay = placed(rest, dict(it, x=(it['x'] + rng.gauss(0, step)) % 1.0,
                                         y=(it['y'] + rng.gauss(0, step)) % 1.0))
        elif move == 'gap' and it['role'] != 'hero':
            base = without(current, (k,))
            room = free_distance(base.blocked)
            y, x = np.unravel_index(np.argmax(room), room.shape)
            new, lay = placed(rest, dict(it, x=(x + 0.5) / GRID, y=(y + 0.5) / GRID), base)
        elif move == 'level':
            # a motif from a crowded area (by the blurred paint) to a bare one
            blur = wrap_blur(current.occupied.astype(np.float64))
            at = lambda i: blur[int(i['y'] * GRID) % GRID, int(i['x'] * GRID) % GRID]
            k = rng.choices(range(len(items)), [at(i) ** 3 + 1e-9 for i in items])[0]
            it, rest = items[k], items[:k] + items[k + 1:]
            base = without(current, (k,))
            blur = wrap_blur(base.occupied.astype(np.float64))
            ys, xs = np.nonzero(~base.blocked)
            if len(ys):
                bare = ((blur.max() - blur[ys, xs]) ** 3 + 1e-9).tolist()
                for p in rng.choices(range(len(ys)), bare, k=6):
                    cand = dict(it, x=(xs[p] + 0.5) / GRID, y=(ys[p] + 0.5) / GRID)
                    if put(base, cand):
                        new, lay = rest + [cand], base
                        break
        elif move == 'resize':
            new, lay = placed(rest, dict(it, size=it['size'] *
                                         rng.choice((0.9, 0.95, 1.05, 1.1))))
        elif move == 'swap':
            j = rng.randrange(len(items))
            other = items[j]
            if j != k and other['motif'] != it['motif'] and other['role'] == it['role']:
                rest = [x for i, x in enumerate(items) if i not in (j, k)]
                base = without(current, (j, k))
                a = dict(it, x=other['x'], y=other['y'])
                b = dict(other, x=it['x'], y=it['y'])
                if put(base, a) and put(base, b):
                    new, lay = rest + [a, b], base
        elif move == 'add' and len(items) < 1.25 * start_count:
            room = free_distance(current.blocked)
            y, x = np.unravel_index(np.argmax(room), room.shape)
            motif = motifs_by_index[rng.choice(pool)]
            hole = 2 * room[y, x] / GRID
            cand = dict(motif=motif.index, role='filler', x=(x + 0.5) / GRID,
                        y=(y + 0.5) / GRID, flip=rng.random() < 0.5,
                        size=float(np.clip(hole * 1.2, 0.85 * small_size, 1.4 * small_size))
                        * motif.size,
                        angle=rng.choice([i['angle'] for i in items
                                          if i['motif'] == motif.index] or [0]),
                        z=float(ROLE_ORDER['filler'] * 10))
            base = without(current)
            for _ in range(3):
                if put(base, cand):
                    new, lay = items + [cand], base
                    break
                cand['size'] *= 0.85
        elif move == 'remove' and it['role'] != 'hero' \
                and len(items) > max(4, 0.7 * start_count):
            new, lay = rest, without(current, (k,))
        if new is None:
            continue
        value = score_layout(lay, motifs_by_index)[0]
        done = max(spent / seconds, tried / tries)     # share of the budget used
        tried += 1
        heat = 0.3 * (1 - done)                          # simulated annealing
        if value > now or heat > 0 and rng.random() < math.exp((value - now) / heat):
            items, current, now = new, lay, value
            kept += 1
            if now > best[0]:
                best = (now, items, current)
    now, items, current = best
    if current is layout or now <= score:
        return layout, score, None, 0
    current = copy.copy(current)
    del current.counts, current.feet
    current.items = [dict(it, size=it['size'] * grow) for it in current.items]
    return current, now, score_layout(current, motifs_by_index)[1], kept
