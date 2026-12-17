"""Compiled inner loops (Numba): the parts of the layout score and of Improve
that run thousands of times per Compose.

Numba turns these Python functions into machine code the first time they are
used (the code is kept in __pycache__, so later starts load it in a moment).
Without Numba (pip install numba) the program works as before, only slower:
every caller checks FAST and falls back to the NumPy / SciPy code.

  torus_edt       distance from every cell to the nearest motif on the torus
                  (exact; the same numbers as scipy's distance transform)
  grid_stats      coverage and the tracking value (row / column / diagonal stripes)
  item_stats      twins, colour balance, hero spread / rows over the motif centres
  harmony         colour harmony and the 60-30-10 proportion
"""

import math

import numpy as np

try:
    import numba
    FAST = True
except ImportError:              # pragma: no cover - depends on the machine
    numba = None
    FAST = False


def _jit(function):
    if not FAST:
        return function
    return numba.njit(cache=True, nogil=True)(function)


BIG = 1 << 30


@_jit
def _edt_sq(occupied):
    """Squared distance (in whole cells) from every cell to the nearest True
    cell, wrapped round both edges. BIG where there is no True cell at all."""
    h, w = occupied.shape
    g = np.empty((h, w), np.int32)
    # 1. along every column: distance to the nearest True cell, wrapped
    # (all columns at once, row by row, so the memory is read in order)
    last = np.full(w, -BIG, np.int32)
    left = w                           # columns whose last True cell is not found yet
    for y in range(h - 1, -1, -1):     # the last True cell, one tile up
        for x in range(w):
            if occupied[y, x] and last[x] == -BIG:
                last[x] = y - h
                left -= 1
        if left == 0:
            break
    nxt = np.full(w, BIG, np.int32)
    left = w
    for y in range(h):                 # the first True cell, one tile down
        for x in range(w):
            if occupied[y, x] and nxt[x] == BIG:
                nxt[x] = y + h
                left -= 1
        if left == 0:
            break
    for y in range(h):
        for x in range(w):
            if occupied[y, x]:
                last[x] = y
            g[y, x] = y - last[x]
    for y in range(h - 1, -1, -1):
        for x in range(w):
            if occupied[y, x]:
                nxt[x] = y
            d = nxt[x] - y
            if d < g[y, x]:
                g[y, x] = d
            if g[y, x] > h:
                g[y, x] = BIG
    # 2. along every row: the nearest column distance, looked for outwards
    # from the cell until no farther column can be nearer (exact, integers only)
    out = np.empty((h, w), np.int32)
    gg = np.empty(w, np.int32)
    for y in range(h):
        for x in range(w):
            v = g[y, x]
            gg[x] = BIG if v >= BIG else v * v
        for x in range(w):
            best = gg[x]
            dx = 1
            while dx * dx < best and dx <= w // 2:
                a = x - dx
                if a < 0:
                    a += w
                b = x + dx
                if b >= w:
                    b -= w
                c = (gg[a] if gg[a] < gg[b] else gg[b]) + dx * dx
                if c < best:
                    best = c
                dx += 1
            out[y, x] = best
    return out


def widest_gap(occupied):
    """The longest distance (cells) from a cell to the nearest True cell,
    wrapped (free_distance(occupied).max()); None when there is no True cell."""
    occupied = np.ascontiguousarray(occupied, dtype=np.bool_)
    top = int(_edt_sq(occupied).max())
    return None if top >= BIG else math.sqrt(top)


def torus_edt(occupied):
    """Distances (cells, float64) from every cell to the nearest True cell,
    wrapped; None when there is no True cell (the caller decides then)."""
    occupied = np.ascontiguousarray(occupied, dtype=np.bool_)
    sq = _edt_sq(occupied)
    if sq[0, 0] >= BIG:
        return None
    return np.sqrt(sq.astype(np.float64))


@_jit
def grid_stats(occupied):
    """(cells taken, tracking cv numerator): the largest std of the four
    profiles (mean paint per column, per row and along both diagonals),
    each smoothed by a wrapped running mean of 5."""
    n = occupied.shape[0]
    col = np.zeros(n)
    row = np.zeros(n)
    d1 = np.zeros(n)
    d2 = np.zeros(n)
    taken = 0
    for y in range(n):
        for x in range(n):
            if occupied[y, x]:
                taken += 1
                col[x] += 1.0
                row[y] += 1.0
                # field[rows, (rows + rows.T) % n].mean(axis=0): column j holds
                # cells (i, (i + j) % n); the other diagonal (i, (j - i) % n)
                d1[(x - y) % n] += 1.0
                d2[(x + y) % n] += 1.0
    worst = 0.0
    for p in (col, row, d1, d2):
        s = 0.0
        sm = np.empty(n)
        for i in range(n):
            a = 0.0
            for k in range(-2, 3):
                a += p[(i + k) % n]
            sm[i] = a / 5.0 / n
            s += sm[i]
        mean = s / n
        var = 0.0
        for i in range(n):
            var += (sm[i] - mean) ** 2
        std = math.sqrt(var / n)
        if std > worst:
            worst = std
    return taken, worst


@_jit
def _td(a, b):
    d = abs(a - b)
    return min(d, 1.0 - d)


@_jit
def item_stats(xs, ys, ids, roles, areas, labs, is_grid):
    """(twins, colour, hero_spread, hero_rows) - see score_layout.
    roles: 0 filler, 1 medium, 2 hero."""
    n = len(xs)
    # twins: the nearest non-filler neighbour of every non-filler is the same motif
    twins = 0.0
    main = 0
    first = -1
    kinds = False
    for i in range(n):
        if roles[i] != 0:
            main += 1
            if first < 0:
                first = ids[i]
            elif ids[i] != first:
                kinds = True
    if main > 2 and kinds:
        same = 0
        for i in range(n):
            if roles[i] == 0:
                continue
            best = 9.0
            at = -1
            for j in range(n):
                if j == i or roles[j] == 0:
                    continue
                d = math.hypot(_td(xs[i], xs[j]), _td(ys[i], ys[j]))
                if d < best:
                    best = d
                    at = j
            if at >= 0 and ids[at] == ids[i]:
                same += 1
        twins = same / main
    # colour balance over nine spots of the tile
    total = 0.0
    overall = np.zeros(3)
    for i in range(n):
        total += areas[i]
        for c in range(3):
            overall[c] += labs[i, c] * areas[i]
    for c in range(3):
        overall[c] /= total
    deltas = 0.0
    count = 0
    spots = (1.0 / 6, 0.5, 5.0 / 6)
    for cx in spots:
        for cy in spots:
            ws = 0.0
            mix = np.zeros(3)
            for i in range(n):
                w = areas[i] * math.exp(-(_td(xs[i], cx) ** 2 + _td(ys[i], cy) ** 2) / 0.045)
                ws += w
                for c in range(3):
                    mix[c] += labs[i, c] * w
            if ws > 1e-9:
                s = 0.0
                for c in range(3):
                    s += (mix[c] / ws - overall[c]) ** 2
                deltas += math.sqrt(s)
                count += 1
    colour = deltas / count if count else 0.0
    # heroes: spread evenly, not lined up
    spread = 0.0
    rows = 0.0
    heroes = 0
    for i in range(n):
        if roles[i] == 2:
            heroes += 1
    if heroes > 1 and not is_grid:
        closest = 9.0
        pairs = 0
        aligned = 0
        for i in range(n):
            if roles[i] != 2:
                continue
            for j in range(n):
                if j == i or roles[j] != 2:
                    continue
                d = math.hypot(_td(xs[i], xs[j]), _td(ys[i], ys[j]))
                if d < closest:
                    closest = d
                if j > i:
                    pairs += 1
                    if min(_td(xs[i], xs[j]), _td(ys[i], ys[j])) < 0.035:
                        aligned += 1
        ideal = 0.9 * math.sqrt(1.0 / heroes)
        spread = min(max(1 - closest / ideal, 0.0), 1.0)
        rows = aligned / pairs
    return twins, colour, spread, rows


@_jit
def harmony(labs, areas, sector_centre, sector_width, sector_scheme, schemes, neutral):
    """(harmony, proportion) - see score.colour_harmony."""
    n = len(areas)
    hue = np.empty(n)
    coloured = np.zeros(n, np.bool_)
    paint = 0.0
    m = 0
    for i in range(n):
        chroma = math.hypot(labs[i, 1], labs[i, 2])
        hue[i] = math.degrees(math.atan2(labs[i, 2], labs[i, 1])) % 360
        if chroma >= neutral:
            coloured[i] = True
            paint += areas[i]
            m += 1
    result = 0.0
    if m > 1:
        best = 1.0
        for s in range(schemes):
            for turn in range(0, 360, 5):
                cost = 0.0
                for i in range(n):
                    if not coloured[i]:
                        continue
                    off = 180.0
                    for t in range(len(sector_centre)):
                        if sector_scheme[t] != s:
                            continue
                        d = abs((hue[i] - turn - sector_centre[t] + 180) % 360 - 180)
                        o = max(d - sector_width[t] / 2, 0.0)
                        if o < off:
                            off = o
                    cost += min(max(off / 30.0, 0.0), 1.0) * (areas[i] / paint)
                if cost < best:
                    best = cost
        result = best
    # families: hue step (or neutral) x lightness band
    fam = np.empty(n, np.int32)
    for i in range(n):
        L = labs[i, 0]
        band = 0 if L < 40.0 else (1 if L < 65.0 else 2)
        step = int(hue[i] // 30) if coloured[i] else -1
        fam[i] = step * 3 + band
    seen = np.zeros(n, np.bool_)
    shares = np.zeros(n)
    k = 0
    for i in range(n):
        if seen[i]:
            continue
        s = 0.0
        for j in range(i, n):
            if not seen[j] and fam[j] == fam[i]:
                seen[j] = True
                s += areas[j]
        shares[k] = s
        k += 1
    proportion = 0.0
    tot = 0.0
    for i in range(k):
        tot += shares[i]
    if k > 1 and tot > 0:
        top = np.sort(shares[:k])[::-1]
        want = (0.6, 0.3, 0.1)
        dev = 0.0
        for i in range(3):
            share = top[i] / tot if i < k else 0.0
            dev += abs(share - want[i])
        proportion = min(max(dev / 0.8, 0.0), 1.0)
    return result, proportion


@_jit
def paint_fields(occupied, owner, weight):
    """(paint 0/1, paint by visual weight, mean weight) as float grids:
    weight[owner] with owner -1 for the free cells (weight ends with a 0)."""
    h, w = occupied.shape
    field = np.empty((h, w))
    heavy = np.empty((h, w))
    total = 0.0
    for y in range(h):
        for x in range(w):
            field[y, x] = 1.0 if occupied[y, x] else 0.0
            k = owner[y, x]
            v = weight[k] if k >= 0 else weight[len(weight) - 1]
            heavy[y, x] = v
            total += v
    return field, heavy, total / (h * w)


@_jit
def stamp(occupied, owner, blocked, mask, cy, cx, wide, number):
    """Layout.add on the grids: the mask (centred on cell cy, cx, wrapped)
    painted into occupied and owner (as item `number`), the mask with its
    margins (wide, same centre) into blocked. Returns the mask's cell count."""
    n = occupied.shape[0]
    h, w = mask.shape
    y0 = (cy - h // 2) % n
    x0 = (cx - w // 2) % n
    count = 0
    for i in range(h):
        y = (y0 + i) % n
        for j in range(w):
            if mask[i, j]:
                x = (x0 + j) % n
                occupied[y, x] = True
                owner[y, x] = number
                count += 1
    h, w = wide.shape
    y0 = (cy - h // 2) % n
    x0 = (cx - w // 2) % n
    for i in range(h):
        y = (y0 + i) % n
        for j in range(w):
            if wide[i, j]:
                blocked[y, (x0 + j) % n] = True
    return count


@_jit
def rails(pts, eps, half):
    """defects.rails, the search: (most centres on one line through a centre,
    that centre, the line's angle in degrees) over the angles 0, 2 .. 178.
    The tile's 3 x 3 copies of every centre count too."""
    n = len(pts)
    best = 0
    at = -1
    best_deg = 0
    tx = np.empty(9 * n)
    ty = np.empty(9 * n)
    k = 0
    for dx in (-1.0, 0.0, 1.0):
        for dy in (-1.0, 0.0, 1.0):
            for j in range(n):
                tx[k] = pts[j, 0] + dx
                ty[k] = pts[j, 1] + dy
                k += 1
    for deg in range(0, 180, 2):
        t = math.radians(deg)
        ux, uy = math.cos(t), math.sin(t)
        vx, vy = -math.sin(t), math.cos(t)
        top = 0
        top_i = 0
        for i in range(n):
            pv = pts[i, 0] * vx + pts[i, 1] * vy
            pu = pts[i, 0] * ux + pts[i, 1] * uy
            c = 0
            for j in range(9 * n):
                if abs(tx[j] * vx + ty[j] * vy - pv) < eps and \
                        abs(tx[j] * ux + ty[j] * uy - pu) <= half:
                    c += 1
            if c > top:
                top = c
                top_i = i
        if top > best:
            best = top
            at = top_i
            best_deg = deg
    return best, at, best_deg


@_jit
def overlaps(grid, mask, cy, cx):
    """Does the mask (centred on cell cy, cx, wrapped) touch a True cell of grid?"""
    n = grid.shape[0]
    h, w = mask.shape
    y0 = (cy - h // 2) % n
    x0 = (cx - w // 2) % n
    for i in range(h):
        y = (y0 + i) % n
        for j in range(w):
            if mask[i, j] and grid[y, (x0 + j) % n]:
                return True
    return False


def warm_up():
    """Compile every function above (or load it from __pycache__) on tiny
    inputs, so the first Compose does not wait for it. A few seconds the very
    first time, a fraction of a second later."""
    if not FAST:
        return
    grid = np.zeros((8, 8), np.bool_)
    grid[2, 3] = True
    torus_edt(grid)
    widest_gap(grid)
    grid_stats(grid)
    owner = np.full((8, 8), -1, np.int64)
    dot = np.ones((1, 1), np.bool_)
    stamp(grid, owner, grid.copy(), dot, 1, 1, dot, 0)
    overlaps(grid, dot, 1, 1)
    paint_fields(grid, owner, np.array([1.0, 0.0]))
    pts = np.array([[0.1, 0.2], [0.3, 0.4], [0.5, 0.6], [0.7, 0.8]])
    rails(pts, 0.012, 0.5)
    labs = np.array([[50.0, 20.0, 10.0], [60.0, -10.0, 30.0]])
    item_stats(pts[:2, 0].copy(), pts[:2, 1].copy(), np.array([0, 1]), np.array([2, 2]),
               np.array([0.1, 0.2]), labs, False)
    harmony(labs, np.array([0.1, 0.2]), np.array([0.0]), np.array([30.0]),
            np.array([0], np.int64), 1, 12.0)


def status():
    """One line for the start of the program."""
    if FAST:
        return f'Fast mode: on (Numba {numba.__version__})'
    return 'Fast mode: off - "pip install numba" makes Compose about twice as fast'
