import math

import numpy as np

from .config import GRID
from .layout import Layout, add_accents, gap_factor, pick_angle
from .torus import free_distance


def main_pools(roles):
    """Motifs for the cells of an ordered layout + separate small accents."""
    mains = list(dict.fromkeys(roles['hero'] + roles['medium']))
    fillers = [m for m in roles['filler'] if m not in mains]
    return mains, fillers


def shuffled_cycle(pool, rng):
    order = []
    while True:
        if not order:
            order = pool[:]
            rng.shuffle(order)
        yield order.pop()


def equal_size(motif, wanted, limit):
    """Same painted area for every motif (a dot is drawn larger than a leaf)."""
    return min(math.sqrt(wanted ** 2 / max(motif.fill, 0.05)), limit)


def build_stripe(roles, rng, scale=1.0, rotation='auto'):
    """Stripe: motifs in horizontal bands, small accents in narrow bands between."""
    layout = Layout('stripe')
    if any(m.tuck for pool in roles.values() for m in pool):
        layout.note = 'ends'
    mains, fillers = main_pools(roles)
    pairs = max(1, round(2.2 / scale))
    bands = []                                  # (centre y, height, accent?)
    if fillers:
        for p in range(pairs):
            y0, h = p / pairs, 1.0 / pairs
            bands += [(y0 + 0.34 * h, 0.68 * h, False), (y0 + 0.84 * h, 0.32 * h, True)]
    else:
        count = 2 * pairs
        bands = [((b + 0.5) / count, 1.0 / count, False) for b in range(count)]
    shift = rng.random()
    turning = rotation in ('tilt', 'free')
    single = rng.random() < 0.5                 # one motif per band, or all mixed
    source = shuffled_cycle(mains, rng)
    accent = shuffled_cycle(fillers, rng) if fillers else None
    lines, counts = [], []
    for b, (yc, h, is_accent) in enumerate(bands):
        cap = (0.72 if is_accent else 0.86) * h * (0.8 if turning else 1.0)
        n = max(1, round(1.0 / (cap * (1.7 if is_accent else 1.15) * gap_factor())))
        if is_accent:
            order = [next(accent) for _ in range(n)]
        elif single:
            order = [next(source)] * n
        else:
            if len(mains) <= n:                 # whole runs of the motif sequence
                n = max(len(mains), round(n / len(mains)) * len(mains))
            order = [next(source) for _ in range(n)]
        cap = min(cap, 0.92 / n)
        offset = rng.random() / n
        y = (yc + shift) % 1.0
        flip_all = rng.random() < 0.5
        for i in range(n):
            motif = order[i]
            size = equal_size(motif, (0.42 if is_accent else 0.62) * h
                              / math.sqrt(gap_factor()), cap)
            angle = pick_angle(motif, rng, rotation) if turning else 0
            flip = flip_all != (i % 2 == 1) if single else rng.random() < 0.5
            layout.add(motif, 'filler' if is_accent else 'medium',
                       ((i + 0.5) / n + offset) % 1.0, y, size, angle, flip, 1)
        if is_accent:
            lines += [(yc - h / 2 + shift) % 1.0, (yc + h / 2 + shift) % 1.0]
        counts.append(n)
    if lines and rng.random() < 0.5:             # ribbons: thin lines along the accents
        layout.strokes = dict(kind='lines', ys=lines, width=0.0035)
    layout.math = dict(rule='stripe', bands=len(bands), accents=sum(b[2] for b in bands),
                       counts=counts, single=single)
    return layout


LATTICES = ('ogee', 'diamond', 'scale', 'ogee vine', 'diamond vine')
# vine frames (Elena's references, 8 Dec): the frame is a thin stem dressed with
# small motifs, each lying along the line, heads all one way, every other one
# mirrored so the leaves fall to both sides - a garland, not a ruled line
GARLAND_STEP = 1.10          # distance between garland motifs / their size
GARLAND_SIZE = 0.34          # garland motif size / the cell limit


def lattice_cells(kind, scale):
    """Framework geometry: (stroke spec, cell centres, crossing points, cell size)."""
    if kind == 'diamond':
        m = max(1, round(2.1 / scale))
        cells = [(i / m, j / m) for i in range(m) for j in range(m)] \
            + [((i + 0.5) / m, (j + 0.5) / m) for i in range(m) for j in range(m)]
        nodes = [((i + 0.5) / m, j / m) for i in range(m) for j in range(m)] \
            + [(i / m, (j + 0.5) / m) for i in range(m) for j in range(m)]
        return dict(kind=kind, m=m, width=0.0045), cells, nodes, 0.52 / m
    if kind == 'ogee':
        m = max(2, round(3.2 / scale))
        q = max(1, round(m / 2.6))
        cells = [(k / m, (0.25 + 0.5 * j) / q) for k in range(m) for j in range(2 * q)] \
            + [((k + 0.5) / m, 0.5 * j / q) for k in range(m) for j in range(2 * q)]
        nodes = [(k / m, 0.5 * j / q) for k in range(m) for j in range(2 * q)] \
            + [((k + 0.5) / m, (0.25 + 0.5 * j) / q) for k in range(m) for j in range(2 * q)]
        return dict(kind=kind, m=m, q=q, width=0.0045), cells, nodes, \
            0.62 * min(1.0 / m, 0.5 / q)
    m = max(2, round(3.1 / scale))                 # scale: rows of fish scales
    r = 0.5 / m
    cells, nodes = [], []
    for j in range(2 * m):
        for i in range(m):
            cx = (i + 0.5 * (j % 2)) / m
            cells.append((cx, j * r + 0.22 * r))
            nodes.append((cx, (j + 1) * r))
    return dict(kind=kind, m=m, width=0.004), cells, nodes, 1.15 * r


def build_lattice(roles, rng, kind, scale=1.0, rotation='auto'):
    """Ogee / diamond / scale: a drawn framework, one motif inside every cell
    and small accents on the crossings."""
    layout = Layout('lattice')
    if any(m.tuck for pool in roles.values() for m in pool):
        layout.note = 'ends'
    mains, fillers = main_pools(roles)
    vine = kind.endswith(' vine')
    spec, cells, nodes, limit = lattice_cells(kind.split()[0], scale)
    garland = []
    if vine:
        # the smallest motifs dress the frame; the others go in the cells
        garland = fillers or mains[-1:]
        if not fillers and len(mains) > 1:
            mains = mains[:-1]
        fillers = []
        spec = dict(spec, width=0.0022)
        add_garland(layout, garland, spec, GARLAND_SIZE * limit / gap_factor(), rng)
    turning = rotation in ('tilt', 'free')
    if turning:
        limit *= 0.85
    source = shuffled_cycle(mains, rng)
    mirror = rng.random() < 0.5
    for k, (x, y) in enumerate(cells):
        motif = next(source)
        size = equal_size(motif, 0.78 * limit / gap_factor(), limit)
        angle = pick_angle(motif, rng, rotation) if turning else 0
        layout.add(motif, 'medium', x % 1.0, y % 1.0, size, angle, mirror and k % 2 == 1, 1)
    if fillers:
        add_accents(layout, fillers, nodes, limit, rng.randrange(len(fillers)))
    layout.strokes = spec
    layout.math = dict(rule='framework', kind=kind, m=spec['m'], cells=len(cells),
                       accents=len(nodes) if fillers else 0,
                       garland=len(layout.items) - len(cells) if vine else 0)
    return layout


def frame_lines(spec):
    """The frame lines of one tile, each once: [(x(t), y(t)) arrays over t]
    (positions wrap; a line may run past the tile and come back)."""
    t = np.linspace(0.0, 1.0, 400, endpoint=False)
    lines = []
    if spec['kind'] == 'diamond':
        m = spec['m']
        for k in range(m):
            c = (k + 0.5) / m
            lines.append((t, c - t))
            lines.append((t, t - c))
    else:                                           # ogee
        m, q = spec['m'], spec['q']
        for j in range(m):
            for sign in (-1, 1):
                lines.append(((j + sign * 0.5 * np.sin(2 * math.pi * q * t)) / m, t))
    return lines


def add_garland(layout, motifs, spec, size, rng):
    """Small motifs along every frame line, lying along it (see GARLAND_STEP)."""
    from .sprigs import head_angle
    step = GARLAND_STEP * size
    k = 0
    for xs, ys in frame_lines(spec):
        dx, dy = np.gradient(xs), np.gradient(ys)
        arc = np.concatenate([[0.0], np.cumsum(np.hypot(np.diff(xs), np.diff(ys)))])
        total = arc[-1]
        count = max(1, int(round(total / step)))
        for i in range(count):
            at = int(np.searchsorted(arc, (i + 0.5) * total / count))
            at = min(at, len(xs) - 1)
            motif = motifs[k % len(motifs)]
            flip = k % 2 == 1
            # tangent as a math angle (y up), heads all running the same way
            tangent = math.degrees(math.atan2(-dy[at], dx[at]))
            angle = int(round(tangent - head_angle(motif, flip))) % 360
            layout.add(motif, 'filler', xs[at] % 1.0, ys[at] % 1.0, size, angle, flip, 0,
                       z=float(5))
            k += 1


def vine_y(vine, x):
    """A seamless wavy vine: y and slope at x (x may be any number)."""
    y0, a1, k1, p1, a2, k2, p2 = vine
    t1, t2 = 2 * math.pi * k1 * x + p1, 2 * math.pi * k2 * x + p2
    return (y0 + a1 * np.sin(t1) + a2 * np.sin(t2),
            a1 * 2 * math.pi * k1 * np.cos(t1) + a2 * 2 * math.pi * k2 * np.cos(t2))


def build_trailing(roles, rng, scale=1.0, rotation='auto'):
    """Trailing / meander: wavy vines cross the tile; every motif sits on a
    short stem growing from a vine. Upright motifs grow upwards."""
    layout = Layout('trailing')
    if any(m.tuck for pool in roles.values() for m in pool):
        layout.note = 'ends'
    mains, fillers = main_pools(roles)
    fillers = fillers or mains
    count = max(1, round(2.3 / scale))
    gap = 1.0 / count
    shift = rng.random()
    vines = []
    for v in range(count):
        k1 = rng.choice((1, 2))
        vines.append([(v + 0.5) * gap + shift, rng.uniform(0.15, 0.21) * gap, k1,
                      rng.uniform(0, 2 * math.pi), rng.uniform(0.03, 0.07) * gap,
                      k1 + rng.choice((1, 2)), rng.uniform(0, 2 * math.pi)])
    base = float(np.clip(0.2 * scale, 0.3 * gap, 0.5 * gap))
    branches = []
    main_source, small_source = shuffled_cycle(mains, rng), shuffled_cycle(fillers, rng)

    def grow(vine, x, motif, size, role, side):
        y, slope = vine_y(vine, x)
        norm = math.hypot(1.0, slope)
        tx, ty = 1.0 / norm, slope / norm
        turns = not motif.fixed and rotation != 'off'
        tilt_only = rotation == 'tilt' or (rotation == 'auto' and motif.upright)
        if not turns or tilt_only:
            side = -1                               # upright motifs grow upwards
        ux, uy = slope / norm * -side, -1.0 / norm * -side   # away from the vine
        for shrink in (1.0, 0.85, 0.72):
            s = size * shrink
            lateral = rng.uniform(-0.3, 0.3)
            length = math.hypot(1.0, lateral)
            nx, ny = (ux + tx * lateral) / length, (uy + ty * lateral) / length
            angle = 0
            if turns:
                angle = math.degrees(math.atan2(-nx, -ny))
                if tilt_only:
                    angle = float(np.clip(angle, -20, 20))
                angle = int(round(angle / 5.0) * 5) % 360
            flip = rng.random() < 0.5
            mask = motif.mask(max(3, round(s * GRID)), angle, flip)
            ys, xs = np.nonzero(mask)
            h, w = mask.shape
            rx, ry = (xs - w // 2) / GRID, (ys - h // 2) / GRID
            # the part of the silhouette that faces the vine (the foot of a
            # tulip, not the empty middle of its bounding box) gets the stem
            toward = -(rx * nx + ry * ny)
            near = toward >= toward.max() - 1.5 / GRID
            k = np.flatnonzero(near)[np.argmin(np.abs(rx * ny - ry * nx)[near])]
            stem = rng.uniform(0.022, 0.04)
            cx = x + nx * (toward[k] + stem) - (rx[k] + toward[k] * nx)
            cy = y + ny * (toward[k] + stem) - (ry[k] + toward[k] * ny)
            if not layout.fits(mask, cx % 1.0, cy % 1.0):
                continue
            layout.add(motif, role, cx % 1.0, cy % 1.0, s, angle, flip, 1)
            ex, ey = cx + rx[k] + nx * 1.5 / GRID, cy + ry[k] + ny * 1.5 / GRID
            mx, my = (x + ex) / 2 + tx * stem * 0.25, (y + ey) / 2 + ty * stem * 0.25
            branches.append([x, float(y), float(mx), float(my), float(ex), float(ey)])
            return side
        return None

    for vine in vines:
        n = max(2, round(1.0 / (base * 1.05 * gap_factor())))
        offset = rng.random() / n
        sides = []
        for i in range(n):
            motif = next(main_source)
            size = min(base * 0.72 / math.sqrt(max(motif.fill, 0.15)), base * 1.2)
            sides.append(grow(vine, (i + 0.5 + rng.uniform(-0.15, 0.15)) / n + offset,
                              motif, size * rng.uniform(0.92, 1.08), 'hero',
                              1 if i % 2 else -1))
        for i in range(n):                          # buds between the big motifs
            side = -(sides[i] or 1)
            grow(vine, (i + 1.0) / n + offset, next(small_source), base * 0.42,
                 'filler', side)
    layout.strokes = dict(kind='vine', vines=vines, branches=branches, width=0.0055)
    return layout


# Morris (after William Morris): Packed density, but the motifs follow an
# invisible structure instead of falling at random. Wave 0..1 (browser slider)
MORRIS_WAVE = 0.6


def build_morris(roles, rng, scale=1.0, wave=MORRIS_WAVE, rotation='auto'):
    """Packed, laid out the way Morris built his repeats - with no stems drawn:
      * turnover symmetry: the left half of every cell is mirrored to the right
        (wallpaper group pm), so motifs face each other in pairs;
      * an invisible meander: a periodic S-curve x = c + a1 sin(2 pi y + p1)
        + a2 sin(4 pi y + p2) runs down every half cell; with its mirror it makes
        an ogee. The large motifs sit on its bends, the medium ones along it,
        turned with the curve, so the eye follows the line;
      * hierarchy and even density: the gaps are then filled largest-first,
        mirrored, and every motif is drawn 22 % larger than placed (like Packed),
        so they overlap and little background shows.
    One cell repeats m x m times and the curves are periodic: seamless."""
    layout = Layout('lattice')
    if any(m.tuck for pool in roles.values() for m in pool):
        layout.note = 'ends'
    motifs = list(dict.fromkeys(roles['hero'] + roles['medium'] + roles['filler']))
    mains, fillers = main_pools(roles)
    m = max(1, round(1.4 / scale))
    u = 1.0 / m
    wave = float(np.clip(wave, 0, 1))
    a1 = 0.04 + 0.16 * wave
    a2 = a1 * rng.uniform(0.15, 0.4)
    p1, p2 = rng.uniform(0, 2 * math.pi), rng.uniform(0, 2 * math.pi)
    hero = min(0.32 * scale, 0.44 * u) / math.sqrt(gap_factor())
    turning = rotation != 'off'

    def curve(y):
        t = 2 * math.pi * y
        return 0.25 + a1 * math.sin(t + p1) + a2 * math.sin(2 * t + p2)

    def slope(y):
        t = 2 * math.pi * y
        return 2 * math.pi * (a1 * math.cos(t + p1) + 2 * a2 * math.cos(2 * t + p2))

    def angle_for(motif, y, extra=0.0):
        if not turning or motif.fixed or (rotation == 'auto' and motif.upright):
            return 0
        a = -math.degrees(math.atan(slope(y))) + extra      # lean with the curve
        limit = 60 if rotation == 'free' else 30
        return int(round(float(np.clip(a, -limit, limit)) / 5) * 5) % 360

    def place(motif, role, cx, cy, size, angle, check):
        """Motif + its mirror in every cell (one motif if it sits on an axis)."""
        s = size / max(motif.size, 0.5)
        size_px = max(3, round(s * GRID))
        mask = motif.mask(size_px, angle, False)
        on_axis = min(abs(cx - round(cx * 2) / 2), 1) * u * GRID < 0.25 * mask.shape[1]
        if on_axis:
            cx = round(cx * 2) / 2
        spots = []
        for ci in range(m):
            for cj in range(m):
                x, y = (cx + ci) * u % 1.0, (cy + cj) * u % 1.0
                spots.append((x, y, angle, False))
                if not on_axis:
                    spots.append(((ci - cx) * u % 1.0, y, (-angle) % 360, True))
        if check and not all(layout.fits(motif.mask(size_px, a, f), x, y)
                             for x, y, a, f in spots):
            return False
        for x, y, a, f in spots:
            layout.add(motif, role, x, y, s, a, f, 1)
        return True

    # 1. large motifs on the bends of the meander (where it turns back)
    ys = np.linspace(0, 1, 400, endpoint=False)
    xs = np.array([curve(y) for y in ys])
    bends = [i for i in range(len(ys)) if (xs[i] - xs[i - 1]) * (xs[(i + 1) % len(ys)] - xs[i]) <= 0]
    picked = []
    for i in sorted(bends, key=lambda i: -abs(xs[i] - 0.25)):
        if all(min(abs(ys[i] - ys[j]), 1 - abs(ys[i] - ys[j])) > 0.18 for j in picked):
            picked.append(i)
    hero_pool = shuffled_cycle(mains or motifs, rng)
    for i in picked[:3]:
        motif = next(hero_pool)
        size = equal_size(motif, 0.85 * hero, 1.1 * hero)
        place(motif, 'hero', xs[i], ys[i], size, angle_for(motif, ys[i]), False)
    # 2. medium motifs along the curve, between the bends, leaning with it
    mid_pool = shuffled_cycle(motifs, rng)
    steps = max(2, round(1.0 / (0.55 * hero / u)))
    offset = rng.random()
    for k in range(steps):
        y = (k + offset) / steps
        motif = next(mid_pool)
        for shrink in (0.62, 0.5, 0.4):
            size = equal_size(motif, shrink * hero, 0.8 * hero)
            if place(motif, 'medium', curve(y), y, size, angle_for(motif, y), True):
                break
    # 3. fill the gaps, largest first, mirrored, until little is left
    small_pool = shuffled_cycle(fillers or motifs, rng)
    floor = 0.026 * GRID
    for _ in range(200):
        dist = free_distance(layout.blocked)
        idx = int(np.argmax(dist))
        r = dist.flat[idx]
        if r < floor:
            break
        gy, gx = divmod(idx, GRID)
        size = min(2.6 * r / GRID, 0.75 * hero)
        # the spot in cell units (cell 0, left half; place() mirrors it)
        cx, cy = (gx / GRID % u) / u, (gy / GRID % u) / u
        if cx > 0.5:
            cx = 1.0 - cx
        done = False
        for tries in range(3):              # another motif if this one does not fit
            motif = next(mid_pool if size > 0.35 * hero and tries < 2 else small_pool)
            angle = 0
            if turning and not motif.fixed and not (rotation == 'auto' and motif.upright):
                angle = int(rng.choice((-20, -10, 0, 10, 20))) % 360
            role = 'filler' if size < 0.35 * hero else 'medium'
            if any(place(motif, role, cx, cy, size * k, angle, True)
                   for k in (1.0, 0.8, 0.62, 0.48)):
                done = True
                break
        if not done:                        # nothing fits here: leave this spot
            yy, xx = np.ogrid[:GRID, :GRID]
            near = (np.minimum(abs(yy - gy), GRID - abs(yy - gy)) ** 2
                    + np.minimum(abs(xx - gx), GRID - abs(xx - gx)) ** 2) <= (0.5 * r) ** 2
            layout.blocked |= near
    for item in layout.items:          # drawn larger than placed, as in Packed
        item['size'] = min(item['size'] * 1.22, 0.9)
    return layout
