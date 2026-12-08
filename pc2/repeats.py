import math

import numpy as np

from .layout import Layout, add_accents, gap_factor, pick_angle


def build_grid(roles, rng, scale=1.0, rotation='auto', kind=None):
    """Ordered repeat: half-drop (preferred), brick or straight lattice.
    kind: force one ('straight' = full drop, 'halfdrop', 'brick') or 'mirror' -
    a full drop where every motif is mirrored in the next column (and turned
    upside down in the next row, unless it is marked upright)."""
    layout = Layout('grid')
    if any(m.tuck for m in roles['hero'] + roles['medium'] + roles['filler']):
        layout.note = 'ends'                    # the lattice does not tuck ends
    mains = list(dict.fromkeys(roles['hero'] + roles['medium']))
    fillers = [m for m in roles['filler'] if m not in mains]
    mirrored = kind == 'mirror'
    vertical = mirrored and rng.random() < 0.6
    if mirrored:
        kind = 'straight'
    kind = kind or rng.choices(('halfdrop', 'brick', 'straight'), weights=(5, 3, 2))[0]
    # equal visual weight: same painted area for every motif; the lattice gets
    # fewer, larger cells when the user asks for bigger motifs
    wanted = 0.125 * scale
    fitting = [n for n in (2, 4, 6, 8) if 0.36 <= wanted * n <= 0.74]
    cells = rng.choice(fitting) if fitting else (2 if wanted > 0.2 else 8)
    cell = 1.0 / cells
    target_area = wanted ** 2
    turning = rotation in ('tilt', 'free')             # grid stays straight on auto
    limit = (0.70 if turning else 0.90) * cell
    order = []
    while len(order) < cells * cells:
        block = mains[:]
        rng.shuffle(block)
        order += block
    mirror = rng.random() < 0.5
    near = 1.0 / gap_factor()               # Spacing: smaller in the cell
    # Elena, 8 Dec: with no sizes set on the motifs, every motif gets the same
    # width (the lattice reads as columns); one width for all, the largest that
    # lets every motif fit its cell both ways (a tall one is limited by height)
    same_width = None
    if not turning and all(m.size == 1.0 for m in mains):
        wide = lambda m: min(1.0, m.aspect)          # width / longest side
        wanted_w = float(np.median([math.sqrt(target_area / max(m.fill, 0.05)) * wide(m)
                                    for m in mains])) * near
        fits = min(limit * max(1.0, near) * min(1.0, m.aspect) for m in mains)
        same_width = min(wanted_w, fits)
    k = 0
    for row in range(cells):
        for col in range(cells):
            x, y = (col + 0.5) * cell, (row + 0.5) * cell
            if kind == 'halfdrop' and col % 2:
                y += cell / 2
            if kind == 'brick' and row % 2:
                x += cell / 2
            if mirrored:                    # one motif per 2 x 2 block, mirrored
                motif = order[(row // 2) * (cells // 2) + col // 2]
                down = vertical and row % 2 == 1 and not motif.fixed and rotation != 'off'
                flip, angle = (col % 2 == 1) != down, 180 if down else 0
            else:
                motif = order[k]
                k += 1
                flip = mirror and (row + col) % 2 == 1
                angle = pick_angle(motif, rng, rotation) if turning else 0
            if same_width is not None:
                size = same_width / min(1.0, motif.aspect)
            else:
                size = min(math.sqrt(target_area / max(motif.fill, 0.05)) * near,
                           limit * max(1.0, near))
            layout.add(motif, 'medium', x % 1.0, y % 1.0, size, angle, flip, 1)
    if fillers:
        # one small motif in every gap of the lattice - all of them or none
        points = []
        for row in range(cells):
            for col in range(cells):
                if kind == 'halfdrop':
                    points.append(((col + 0.5) * cell, row * cell + (cell / 2 if col % 2 else 0)))
                elif kind == 'brick':
                    points.append((col * cell + (cell / 2 if row % 2 else 0), (row + 0.5) * cell))
                else:
                    points.append((col * cell, row * cell))
        add_accents(layout, fillers, points, cell, rng.randrange(len(fillers)),
                    sizes=(0.24, 0.19, 0.15))
    layout.math = dict(rule='grid', kind='mirror' if mirrored else kind, cells=cells,
                       step=round(cell, 3), mains=len(mains), accents=len(fillers))
    return layout


def build_diagonal(motifs, scale=1.0, density=0.0, drop=0.4, choice=0, mirror=None):
    """Upright motifs, all the same size, on a slanted half-drop lattice: n
    columns, m motifs in every column, each next column moved down by `drop`
    of a step, so the motifs run in diagonal rows from top left to bottom
    right. Dense: the columns are narrower than the motifs and the steps
    shorter, so the head of the lower motif lies over the stem of the one
    above (items carry zy: every copy is drawn in order of its height on the
    plane, lower on top, which stays right across the tile edges too).

    Several motifs take turns: motif (row + a * column) % count - with a = 1
    neighbours down a column and along a diagonal row differ; a = 0 (each
    diagonal row one motif) only where a mixed turn would not close up.

    Seamless by construction: drop is rounded to j / n, so after n columns
    the shift is j whole steps; n and m are picked so that the turns of the
    motifs (and of the mirroring) close up too. choice: 0 = the (n, m)
    closest to what the sliders ask, 1, 2 ... the next closest.

    mirror (the Columns layout): vertical chains instead - each motif's head
    meets the end of the stem above, neighbour columns drop by half a step -
    with every other motif ('motif') or every other column ('column') mirrored."""
    if not isinstance(motifs, (list, tuple)):
        motifs = [motifs]
    count = len(motifs)
    layout = Layout('diagonal')
    boxes, heads = [], []
    for motif in motifs:
        w0, h0 = motif.master.size
        boxes.append((w0 / max(w0, h0), h0 / max(w0, h0)))   # motif box per unit size
        # the head: rows at least half as wide as the widest row (a flower
        # without its stem); the step down is the head + a third of the rest
        widths = (np.asarray(motif.alpha_thumb) > 90).sum(axis=1)
        rows = np.nonzero(widths >= 0.5 * widths.max())[0]
        heads.append((rows[-1] - rows[0] + 1) / len(widths))
    wn = sum(w for w, _ in boxes) / count
    hn = sum(h for _, h in boxes) / count
    head = sum(heads) / count
    factor = sum(m.size for m in motifs) / count       # the motifs' own size badges
    tight = 1.15 ** density
    kx, ky = 0.87 / tight, (head + 0.35 * (1.0 - head)) / tight   # step / motif side
    if mirror:
        drop = 0.5
        kx, ky = 0.87 / tight, 0.92 / tight ** 0.5      # chains: closer columns mostly
        longest_k = 1.2                                 # fewer, larger chains
    else:
        longest_k = 1.0
    longest = 0.38 * longest_k * scale * factor
    nt, mt = 1.0 / (kx * wn * longest), 1.0 / (ky * hn * longest)

    def turn(n, m, j):
        """Step `a` of the motifs' turn that repeats across the tile edges
        (mirrors too), or None. Mixed turns (a != 0) first."""
        if mirror and (n % 2 or j * 2 != n):
            return None                        # an exact half drop
        if mirror == 'motif' and (m % 2 or j % 2):
            return None
        if count == 1:
            return 1
        if m % count:
            return None
        return next((a for a in list(range(1, count)) + [0] if (n * a - j) % count == 0),
                    None)

    options = []
    for n in range(2, math.ceil(nt) + 4 * max(2, count)):
        for m in range(2, math.ceil(mt) + 4 * max(2, count)):
            j = max(1, min(n - 1, round(drop * n)))
            a = turn(n, m, j)
            if a is None:
                continue
            # one size for both directions: the geometric best fit
            size = min(math.sqrt((1.0 / n) / (kx * wn) * (1.0 / m) / (ky * hn)), 0.9)
            ex = math.log((1.0 / n) / (kx * wn * size))
            ey = math.log((1.0 / m) / (ky * hn * size))
            es = math.log(size / longest)
            ed = 4 * (j / n - drop)                     # drop moved to close the turns
            err = ex * ex + ey * ey + 2 * es * es + ed * ed + (0.15 if a == 0 else 0)
            options.append((err, n, m, j, a, size))
    options.sort()
    _, n, m, j, a, size = options[min(choice, len(options) - 1)]
    s = j / n
    for c in range(n):
        for r in range(m):
            motif = motifs[(r + a * c) % count]
            x = (c + 0.5) / n
            y = ((r + 0.5 + c * s) / m) % 1.0
            flip = {'motif': r % 2 == 1, 'column': c % 2 == 1}.get(mirror, False)
            own = size * motif.size / factor
            layout.add(motif, 'medium', x, y, own / motif.size, 0, flip, 0)
            layout.items[-1]['size'] = min(own, 0.9)
            layout.items[-1]['zy'] = True
    layout.math = dict(rule='columns' if mirror else 'diagonal', columns=n, rows=m,
                       drop=round(s, 3), turn=a, mirror=mirror, size=round(size, 3))
    return layout
