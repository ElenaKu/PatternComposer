"""Layout builders
"""

import itertools
import math

import numpy as np
from scipy import ndimage

from .config import (FILLER_LIMIT, FRACTAL_LEVELS, GOLDEN, GRID, KALEIDO, MAX_HIDDEN, R2,
    SYMMETRY_SIZE, TIP_SHARE)
from .layout import Layout, motif_orbit, orbit, pick_angle
from .torus import free_distance, torus_delta, torus_dist, wrap_index


GOLDEN_ANGLE = 137.50776      # degrees: 360 x (1 - 0.618), the sunflower angle
# Plain scatters (Dense, Airy, Packed, Spaced ...) try several placement rules;
# every candidate draws one of each, the score picks the winners and the rule
# is shown under the result. key -> choices
SCATTER_RULES = dict(
    sizes=('classic', 'golden'),            # golden: large, x 0.618, x 0.382
    heroes=('spread', 'golden'),            # golden: Fibonacci lattice
    small=('holes', 'ring', 'blue'),        # ring: golden angle; blue: blue noise
)


def build_scatter(roles, style_name, rng, symmetry=None, scale=1.0, rotation='auto',
                  region=None, centre=False):
    """region: cells the motifs must stay in (Border, Medallion); centre: the
    first hero goes in the middle of the tile."""
    layout = Layout(style_name, region)
    style = dict(layout.params)
    layout.symmetry = symmetry
    copies = len(orbit(symmetry, 0.31, 0.17, 0, False, 0.01))
    area = 1.0 if region is None else float(region.mean())
    if symmetry:
        style['hero'] *= SYMMETRY_SIZE[symmetry]
        style['medium'] *= SYMMETRY_SIZE[symmetry]
        if symmetry in KALEIDO:         # small cells: the small motifs shrink too
            style['filler'] *= 1 / KALEIDO[symmetry][1] ** 0.5
    plain = symmetry is None and region is None and not centre and not any(
        m.tuck for pool in roles.values() for m in pool)
    rules = {k: rng.choice(v) for k, v in SCATTER_RULES.items()} if plain else None
    if rules and rules['sizes'] == 'golden':   # large, large x 0.618, large x 0.382
        style['medium'] = style['hero'] * GOLDEN
        style['filler'] = style['hero'] * GOLDEN ** 2
    for role in ('hero', 'medium', 'filler'):          # user size: S / M / L / XL
        style[role] = min(style[role] * scale, 0.62)
    margin_px = max(1, round(style['margin'] * GRID))
    jitter = lambda: rng.uniform(0.88, 1.12)

    def cycle(pool):
        order = pool[:]
        rng.shuffle(order)
        i = 0
        while True:
            yield order[i % len(order)]
            i += 1
            if i % len(order) == 0:
                rng.shuffle(order)

    def same_motif_gap(motif, x, y):
        gaps = [torus_dist(x, y, it['x'], it['y']) for it in layout.items
                if it['motif'] == motif.index]
        return min(gaps) if gaps else 1.0

    # motifs with a tucked end wait until there is something to hide it under;
    # if nothing else was picked they are placed normally (upright)
    everyone = list(dict.fromkeys(roles['hero'] + roles['medium'] + roles['filler']))
    tucked = [m for m in everyone if m.tuck]
    # only tucked motifs picked (e.g. alliums alone): stems hide under the heads
    # of the same motifs; a few seeds go first and get covered at the end
    alone = len(tucked) == len(everyone)
    if alone:
        tucked = []
    free = lambda pool: [m for m in pool if m not in tucked]

    # 1. heroes: best-candidate sampling -> even spread, no rows / columns
    heroes = roles['hero']
    hero_area = np.mean([m.fill for m in heroes]) * style['hero'] ** 2
    hero_count = int(np.clip(round(0.5 * style['coverage'] * area / hero_area / copies),
                             2 if copies == 1 else 1, 7))
    hero_free = free(heroes)
    source = cycle(hero_free) if hero_free else None
    todo = round(hero_count * len(hero_free) / len(heroes))
    if centre and hero_free:
        motif = next(source)
        size = style['hero'] * 1.15
        for _try in range(8):
            angle, flip = pick_angle(motif, rng, rotation), rng.random() < 0.5
            points = motif_orbit(motif, symmetry, 0.5, 0.5, angle, flip, size, rotation)
            if layout.orbit_fits(motif, round(size * GRID), points, margin_px):
                layout.add_orbit(motif, 'hero', points, size, margin_px)
                todo -= 1
                break
            size *= 0.9
    if symmetry in KALEIDO and hero_free and todo:
        # a rosette: the first large motif close round a turn centre, pointing
        # away from it, so its copies meet there (a mosaic of whole motifs)
        n = KALEIDO[symmetry][1]
        motif = next(source)
        size = style['hero'] * jitter()
        for r in np.linspace(0.3, 0.9, 13) * size:
            theta = rng.randrange(0, 360, 15)
            c, s_ = math.cos(math.radians(theta)), math.sin(math.radians(theta))
            angle = 0 if motif.fixed or rotation == 'off' else \
                round(math.degrees(math.atan2(-c, -s_))) % 360
            x, y = (0.5 + r * n * c) / n, (0.5 + r * n * s_) / n
            points = motif_orbit(motif, symmetry, x, y, angle, False, size, rotation)
            if layout.orbit_fits(motif, round(size * GRID), points, margin_px):
                layout.add_orbit(motif, 'hero', points, size, margin_px)
                todo -= 1
                break
    if rules and rules['heroes'] == 'golden':
        golden_heroes(layout, source, todo, style, rng, rotation, margin_px, jitter)
        todo = 0
    for _ in range(todo):
        motif = next(source)
        size = style['hero'] * jitter()
        best = None
        for _try in range(60):
            x, y = rng.random(), rng.random()
            angle, flip = pick_angle(motif, rng, rotation), rng.random() < 0.5
            points = motif_orbit(motif, symmetry, x, y, angle, flip, size, rotation)
            if not layout.orbit_fits(motif, round(size * GRID), points, margin_px):
                continue
            others = [it for it in layout.items if it['role'] == 'hero']
            spread = min([torus_dist(x, y, o['x'], o['y']) for o in others] or [1.0])
            aligned = min([min(torus_delta(x, o['x']), torus_delta(y, o['y']))
                           for o in others] or [1.0])
            value = spread + 0.8 * min(aligned, 0.12) + 0.3 * same_motif_gap(motif, x, y)
            if best is None or value > best[0]:
                best = (value, points)
        if best:
            layout.add_orbit(motif, 'hero', best[1], size, margin_px)

    # 2. mediums: drop into the widest gaps, away from copies of themselves
    mediums = roles['medium']
    medium_area = np.mean([m.fill for m in mediums]) * style['medium'] ** 2
    medium_count = int(np.clip(round(0.35 * style['coverage'] * area / medium_area / copies),
                               3 if copies == 1 else 1, 18))
    if alone:
        seeds = len(layout.items)
        done = build_alone(layout, roles, style, rng, margin_px, hero_count, medium_count,
                           copies, jitter, same_motif_gap)
        if done is not None:
            return grown(done, style)
        # no end could be hidden (e.g. the top end of a flower on a stem): never
        # an empty tile - lay the motifs out the usual way, upright
        layout = rebuild(layout, list(range(seeds)), {m.index: m for m in everyone},
                         margin_px, plain=True)
        layout.note = 'untucked'
    medium_free = free(mediums)
    # fillers the user made bigger get some copies here, in the wide gaps (the
    # holes left for fillers are too small for them)
    big = [m for m in free(roles['filler']) if m.size > 1.05 and m not in medium_free]
    pool = medium_free + big
    source = cycle(pool) if pool else None
    for _ in range(round(medium_count * len(pool) / len(mediums))):
        motif = next(source)
        size = style['filler' if motif in big else 'medium'] * jitter()
        for shrink in (1.0, 0.85):
            size_px = round(size * shrink * GRID)
            distance = free_distance(layout.blocked)
            ys, xs = np.nonzero(distance >= 0.33 * size_px)
            if not len(ys):
                continue
            weights = distance[ys, xs] ** 2
            picks = rng.choices(range(len(ys)), weights=weights.tolist(), k=24)
            best = None
            for p in picks:
                x, y = (xs[p] + 0.5) / GRID, (ys[p] + 0.5) / GRID
                angle, flip = pick_angle(motif, rng, rotation), rng.random() < 0.5
                points = motif_orbit(motif, symmetry, x, y, angle, flip, size * shrink, rotation)
                if not layout.orbit_fits(motif, size_px, points, margin_px):
                    continue
                value = min(same_motif_gap(motif, x, y), 0.45) \
                    + 0.5 * distance[ys[p], xs[p]] / GRID
                if best is None or value > best[0]:
                    best = (value, points)
            if best:
                layout.add_orbit(motif, 'medium', best[1], size * shrink, margin_px)
                break

    # 3. tucked motifs: the end (a cut stem) goes under a motif placed already,
    #    and is drawn below it; a motif that finds no cover is left out. They are
    #    placed one by one, also in Symmetry (turned copies would not stay upright)
    if tucked:
        plan = tuck_plan(tucked, roles, hero_count, medium_count, copies)
        tuck_pass(layout, plan, style, rng, margin_px, jitter, same_motif_gap, False)

    # 4. fillers: close every hole wider than the style allows
    #    One small motif must not take over the tile: with fewer than three
    #    filler motifs the mediums (then the heroes) join them at filler size,
    #    every hole gets the motif whose nearest copy is farthest away, and the
    #    fillers never outnumber the other motifs by more than the golden ratio.
    fillers = free(roles['filler']) or free(roles['medium']) or free(roles['hero'])
    pool = list(fillers)
    for more in (free(roles['medium']), free(roles['hero'])):
        if len(pool) < 3:
            pool += [m for m in more if m not in pool]
    if len(pool) < 2:                   # a single motif: nothing to balance
        fill_holes(layout, fillers, style, rng, rotation, symmetry, margin_px)
        if rules:
            layout.math = dict(rule='scatter', **dict(rules, small='holes'))
        return grown(layout, style)
    limit = max(6, round(FILLER_LIMIT * len(layout.items)))
    start = len(layout.items)
    if rules and rules['small'] == 'ring':
        golden_ring(layout, pool, style, rng, rotation, margin_px, limit)
    elif rules and rules['small'] == 'blue':
        blue_noise(layout, pool, style, rng, rotation, margin_px, limit)
    fill_holes(layout, pool, style, rng, rotation, symmetry, margin_px, spread=True,
               limit=limit - (len(layout.items) - start))
    if rules:
        layout.math = dict(rule='scatter', **rules)
    return grown(layout, style)


def golden_heroes(layout, source, count, style, rng, rotation, margin_px, jitter):
    """Large motifs on a Fibonacci lattice: copy i at x = i x 0.618, y = (i + 0.5) / n
    (shifted at random). The golden step never lines two copies up in a row or a
    column and spreads them evenly. A copy that does not fit looks close by."""
    ox, oy = rng.random(), rng.random()
    for i in range(count):
        motif = next(source)
        size = style['hero'] * jitter()
        bx, by = ox + i * GOLDEN, oy + (i + 0.5) / count
        for _try in range(12):
            reach = 0.0 if _try < 3 else 0.06
            x = (bx + rng.uniform(-reach, reach)) % 1.0
            y = (by + rng.uniform(-reach, reach)) % 1.0
            angle, flip = pick_angle(motif, rng, rotation), rng.random() < 0.5
            if layout.fits(motif.mask(round(size * GRID), angle, flip), x, y):
                layout.add(motif, 'hero', x, y, size, angle, flip, margin_px)
                break


def least_used(pool, used, rng):
    return min(pool, key=lambda m: used[m.index] + rng.uniform(0, 0.5))


def golden_ring(layout, pool, style, rng, rotation, margin_px, limit):
    """Small motifs around every large one, turning by the golden angle (137.5
    degrees, like seeds in a sunflower), every next one a little farther out."""
    used = {m.index: sum(it['motif'] == m.index for it in layout.items) for m in pool}
    placed = 0
    heroes = [it for it in layout.items if it['role'] == 'hero']
    size = style['filler']
    for hero in heroes:
        base = math.sqrt(hero['area'] / math.pi) + 0.6 * size
        turn = rng.uniform(0, 360)
        for k in range(5):
            if placed >= limit:
                return
            a = math.radians(turn + k * GOLDEN_ANGLE)
            r = base + 0.35 * size * math.sqrt(k)
            x = (hero['x'] + r * math.cos(a)) % 1.0
            y = (hero['y'] + r * math.sin(a)) % 1.0
            motif = least_used(pool, used, rng)
            s = size * rng.uniform(0.9, 1.1)
            angle, flip = pick_angle(motif, rng, rotation), rng.random() < 0.5
            if layout.fits(motif.mask(round(s * GRID), angle, flip), x, y):
                layout.add(motif, 'filler', x, y, s, angle, flip, margin_px)
                used[motif.index] += 1
                placed += 1


def blue_noise(layout, pool, style, rng, rotation, margin_px, limit):
    """Small motifs by blue noise (Poisson disc): random spots, but no two small
    motifs closer than 1.6 x their size, so they never clump."""
    used = {m.index: sum(it['motif'] == m.index for it in layout.items) for m in pool}
    size = style['filler']
    gap = 1.6 * size
    spots = []
    for _dart in range(300):
        if len(spots) >= limit:
            return
        x, y = rng.random(), rng.random()
        if any(torus_dist(x, y, a, b) < gap for a, b in spots):
            continue
        motif = least_used(pool, used, rng)
        s = size * rng.uniform(0.9, 1.1)
        angle, flip = pick_angle(motif, rng, rotation), rng.random() < 0.5
        if layout.fits(motif.mask(round(s * GRID), angle, flip), x, y):
            layout.add(motif, 'filler', x, y, s, angle, flip, margin_px)
            used[motif.index] += 1
            spots.append((x, y))


def build_fractal(motifs, rng, scale=1.0, rotation='auto'):
    """Fractal: equal paint on every size, so every level has
    1 / GOLDEN ** 2 = 2.6 times the copies of the level above."""
    return build_ladder(motifs, 'fractal', rng, scale, rotation, 1.0 / GOLDEN ** 2, 'fractal')


def build_ladder(motifs, style_name, rng, scale=1.0, rotation='auto', growth=1.0 / GOLDEN,
                 rule='ladder'):
    """Every motif at FRACTAL_LEVELS sizes, each GOLDEN (0.618) times the one
    before - self-similar, like a fractal. Every level has `growth` times the
    copies of the level above: 1 / GOLDEN = 1.618 gives Fibonacci-like counts
    (5, 8, 13, 21) with less paint on every smaller size, 1 / GOLDEN ** 2
    gives equal paint on every size (Fractal). The largest copies are spread
    by the R2 quasi-random sequence; every smaller level goes into the widest
    gaps left, away from its own copies. Used by Fractal, and by Dense, Airy,
    Packed and Spaced when only one or two motifs are selected (their size
    hierarchy can come from nothing but size)."""
    layout = Layout(style_name)
    style = layout.params
    margin_px = max(1, round(style['margin'] * GRID))
    base = min(style['hero'] * scale, 0.62)
    order = motifs[:]
    rng.shuffle(order)
    fill = float(np.mean([m.fill for m in motifs]))
    share = sum((growth * GOLDEN ** 2) ** k for k in range(FRACTAL_LEVELS))
    first = max(2, round(style['coverage'] / share / (fill * base ** 2)))
    ox, oy = rng.random(), rng.random()
    turn, sizes, counts = 0, [], []

    def same_motif_gap(motif, x, y):
        gaps = [torus_dist(x, y, it['x'], it['y']) for it in layout.items
                if it['motif'] == motif.index]
        return min(gaps) if gaps else 1.0

    for level in range(FRACTAL_LEVELS):
        size = base * GOLDEN ** level
        size_px = round(size * GRID)
        role = ('hero', 'medium', 'filler')[min(level, 2)]
        placed = 0
        for i in range(round(first * growth ** level)):
            motif = order[turn % len(order)]
            turn += 1
            best = None
            if level == 0:
                x, y = (ox + (i + 1) * R2[0]) % 1.0, (oy + (i + 1) * R2[1]) % 1.0
                for _try in range(6):
                    angle, flip = pick_angle(motif, rng, rotation), rng.random() < 0.5
                    points = motif_orbit(motif, None, x, y, angle, flip, size, rotation)
                    if layout.orbit_fits(motif, size_px, points, margin_px):
                        best = (0.0, points)
                        break
            else:
                distance = free_distance(layout.blocked)
                ys, xs = np.nonzero(distance >= 0.33 * size_px)
                if not len(ys):
                    break
                weights = distance[ys, xs] ** 2
                for p in rng.choices(range(len(ys)), weights=weights.tolist(), k=24):
                    x, y = (xs[p] + 0.5) / GRID, (ys[p] + 0.5) / GRID
                    angle, flip = pick_angle(motif, rng, rotation), rng.random() < 0.5
                    points = motif_orbit(motif, None, x, y, angle, flip, size, rotation)
                    if not layout.orbit_fits(motif, size_px, points, margin_px):
                        continue
                    value = min(same_motif_gap(motif, x, y), 0.45) \
                        + 0.5 * distance[ys[p], xs[p]] / GRID
                    if best is None or value > best[0]:
                        best = (value, points)
            if best:
                layout.add_orbit(motif, role, best[1], size, margin_px)
                placed += 1
        sizes.append(round(size, 3))
        counts.append(placed)
    closed = 0
    if rule == 'ladder':                # a scatter: no hole wider than the style allows
        before = len(layout.items)
        smallest = base * GOLDEN ** (FRACTAL_LEVELS - 1)
        fill_holes(layout, order, dict(style, filler=smallest, medium=smallest * 1.5), rng,
                   rotation, None, margin_px, hole_factor=1.0, spread=len(order) > 1,
                   limit=max(3, round(counts[-1] * GOLDEN)))
        closed = len(layout.items) - before
    layout.math = dict(rule=rule, ratio=round(GOLDEN, 3), growth=round(growth, 3),
                       sizes=sizes, counts=counts, closed=closed)
    return grown(layout, style)         # Packed: drawn a little larger, overlapping


def grown(layout, style):
    """Packed: motifs are drawn larger than placed, so they overlap a little
    (tucked motifs keep their size, their end stays under the cover)."""
    if style.get('grow'):
        for item in layout.items:
            if not item.get('tucked'):
                item['size'] *= style['grow']
    return layout


def tuck_plan(motifs, roles, hero_count, medium_count, copies, boost=1.0):
    plan = []
    for motif in motifs:
        role = next(r for r in ('hero', 'medium', 'filler') if motif in roles[r])
        if role == 'hero':
            count = hero_count / len(roles['hero'])
        else:
            count = medium_count / len(roles['medium']) * (1.0 if role == 'medium' else 1.5)
        plan += [(motif, role)] * max(1, round(count * copies * boost))
    return plan


def tuck_pass(layout, plan, style, rng, margin_px, jitter, same_motif_gap, any_cover):
    """Place motifs so their end lies on motifs already there (see tuck_fits)."""
    rng.shuffle(plan)
    depth = room = None
    misses = {}
    for motif, role in plan:
        if misses.get(motif.index, 0) >= 2:               # no cover left for it
            continue
        if depth is None or any_cover:                    # covers grow with any_cover
            depth = free_distance(~layout.occupied)       # how deep inside a motif
            room = free_distance(layout.blocked)
        size = style[role] * jitter()
        size_px = max(3, round(size * GRID))
        band = max(2, round(TIP_SHARE * size_px))
        ys, xs = np.nonzero((depth >= 1.5) & (depth <= band + 2))
        if not len(ys):
            continue
        best, found = None, 0
        for p in rng.sample(range(len(ys)), min(40, len(ys))):
            if found >= 6:
                break
            flip = rng.random() < 0.5
            _, (ox, oy) = motif.tip(size_px, flip)
            x = ((xs[p] + 0.5 - ox) / GRID) % 1.0
            y = ((ys[p] + 0.5 - oy) / GRID) % 1.0
            hosts = layout.tuck_fits(motif, size_px, x, y, flip, margin_px, any_cover)
            if hosts is None:
                continue
            found += 1
            cy, cx = int(y * GRID) % GRID, int(x * GRID) % GRID
            value = min(same_motif_gap(motif, x, y), 0.45) \
                + 0.5 * room[cy, cx] / GRID + 0.05 * rng.random()
            if best is None or value > best[0]:
                best = (value, x, y, flip, hosts)
        if not best:
            misses[motif.index] = misses.get(motif.index, 0) + 1
        else:
            _, x, y, flip, hosts = best
            z = min(layout.items[h]['z'] for h in hosts) - 0.5
            layout.add(motif, role, x, y, size, 0, flip, margin_px, z=z, tucked=True,
                       under=hosts)


def cover_end(layout, prev, motifs, style, rng, margin_px):
    """Put a motif over the uncovered end of item `prev` (its head on the stem).

    Prefers a motif whose own end lands on a head already there (the chain
    closes); otherwise its end stays open. Returns (index, closed) or None."""
    item = layout.items[prev]
    pmotif = next(m for m in motifs if m.index == item['motif'])
    p_px = round(item['size'] / pmotif.size * GRID)
    tip, _ = pmotif.tip(p_px, item['flip'])
    tipmap = np.zeros((GRID, GRID), bool)
    index = wrap_index(tip, item['x'] * GRID, item['y'] * GRID)
    sub = tipmap[index]
    sub |= tip
    tipmap[index] = sub
    need = tipmap.sum()
    ty, tx = np.nonzero(tip)
    h0, w0 = tip.shape
    tx = item['x'] * GRID + tx.mean() - w0 // 2
    ty = item['y'] * GRID + ty.mean() - h0 // 2
    p_area = pmotif.reach(p_px, item['flip']).sum()
    fallback = None
    for _try in range(70):
        motif = rng.choice(motifs)
        role = rng.choice(('hero', 'medium', 'medium', 'filler'))
        size = style[role] * rng.uniform(0.85, 1.15)
        size_px = max(3, round(size * GRID))
        flip = rng.random() < 0.5
        mask = motif.mask(size_px, 0, flip)
        rows = np.nonzero(mask.any(axis=1))[0]
        if not len(rows):
            continue
        head = np.zeros_like(mask)                        # cover with the top part
        top = rows[:max(1, int(0.55 * len(rows)))]
        head[top] = ndimage.binary_erosion(mask, iterations=1)[top]
        hy, hx = np.nonzero(head)
        if not len(hy):
            continue
        h, w = mask.shape
        # the end goes near a side of the head, so chains zigzag, not stack
        side = np.abs(hx - w / 2) + 0.5
        k = rng.choices(range(len(hy)), weights=(side ** 2).tolist())[0]
        x = ((tx + 0.5 - (hx[k] - w // 2)) / GRID) % 1.0
        y = ((ty + 0.5 - (hy[k] - h // 2)) / GRID) % 1.0
        if tipmap[wrap_index(mask, x * GRID, y * GRID)][mask].sum() < need:
            continue
        reach = motif.reach(size_px, flip)
        if ((layout.owner[wrap_index(reach, x * GRID, y * GRID)] == prev)
                & reach).sum() > MAX_HIDDEN * p_area:
            continue
        hosts = layout.tuck_fits(motif, size_px, x, y, flip, margin_px, True,
                                 above=(prev,), open_end=fallback is None)
        if hosts is None:
            continue
        if hosts:
            fallback = (motif, role, x, y, size, flip, hosts)
            break
        fallback = (motif, role, x, y, size, flip, [])
    if fallback is None:
        return None
    motif, role, x, y, size, flip, hosts = fallback
    layout.add(motif, role, x, y, size, 0, flip, margin_px, z=item['z'] + 0.5,
               tucked=True, under=hosts)
    item['under'] = [len(layout.items) - 1]
    return len(layout.items) - 1, bool(hosts)


def rebuild(layout, keep, by_index, margin_px, plain=False):
    """Layout with only the items in `keep` (indices into layout.items).
    plain: forget the tucked ends (items placed the usual way)."""
    fresh = Layout(layout.style, layout.region)
    fresh.symmetry = layout.symmetry
    new_index = {old: new for new, old in enumerate(keep)}
    for old in keep:
        it = layout.items[old]
        motif = by_index[it['motif']]
        fresh.add(motif, it['role'], it['x'], it['y'], it['size'] / motif.size,
                  it['angle'], it['flip'], margin_px, z=it['z'],
                  tucked=bool(it.get('tucked')) and not plain,
                  under=[] if plain else
                  [new_index[u] for u in it.get('under', []) if u in new_index])
    return fresh


def build_alone(layout, roles, style, rng, margin_px, hero_count, medium_count, copies,
                jitter, same_motif_gap):
    """Only tucked motifs picked (e.g. alliums alone): every end hides under a
    head of the same motifs. Chains grow from a few seeds - each new motif puts
    its head over the last open end - until an end lands on a head already
    there; on the torus that can be the chain's own start. Then more motifs
    hide their ends under the heads, and chains that never closed are dropped."""
    motifs = list(dict.fromkeys(roles['hero'] + roles['medium'] + roles['filler']))
    by_index = {m.index: m for m in motifs}
    seeds = list(range(len(layout.items)))                # the heroes placed so far
    for seed in seeds:
        layout.items[seed]['tucked'] = by_index[layout.items[seed]['motif']].tuck
        layout.items[seed]['under'] = []
        end = seed
        for _link in range(14):
            step = cover_end(layout, end, motifs, style, rng, margin_px)
            if step is None:
                break
            end, closed = step
            if closed:
                break
    plan = tuck_plan(motifs, roles, hero_count, medium_count, copies, 1.2)
    tuck_pass(layout, plan, style, rng, margin_px, jitter, lambda m, x, y: 0.45, True)
    # drop every open end, and everything hidden under a dropped motif
    dropped = {i for i, it in enumerate(layout.items) if not it.get('under')}
    while True:
        more = {i for i, it in enumerate(layout.items) if i not in dropped
                and any(u in dropped for u in it.get('under', []))}
        if not more:
            break
        dropped |= more
    keep = [i for i in range(len(layout.items)) if i not in dropped]
    if len(keep) < len(layout.items):
        layout = rebuild(layout, keep, by_index, margin_px)
    # close the holes with smaller ones
    small = dict(style, hero=style['medium'], medium=style['filler'] * 1.3)
    fill = [(m, r) for m in motifs for r in ('medium', 'filler')] \
        * max(4, round(medium_count * copies))
    tuck_pass(layout, fill, small, rng, margin_px, jitter, lambda m, x, y: 0.45, True)
    if len(layout.items) < max(4, len(seeds)):
        return None                       # hardly anything could be tucked
    return layout


def fill_holes(layout, fillers, style, rng, rotation='auto', symmetry=None, margin_px=1,
               hole_factor=0.75, spread=False, limit=None):
    """Fillers into every hole wider than the style allows (widest hole first).

    spread: instead of taking the fillers in turn, every hole gets the motif
    whose nearest copy is farthest from it (the least used one on a tie), so the
    same small motif never crowds one area. limit: at most this many fillers."""
    order = fillers[:]
    rng.shuffle(order)
    source = itertools.cycle(order)
    dead = np.zeros((GRID, GRID), bool)
    used = {m.index: 0 for m in fillers}
    start = len(layout.items)
    if spread:                          # copies placed already count too
        for it in layout.items:
            if it['motif'] in used:
                used[it['motif']] += 1

    def farthest(cx, cy):
        def value(motif):
            gaps = [torus_dist(cx, cy, it['x'], it['y']) for it in layout.items
                    if it['motif'] == motif.index]
            return min(min(gaps), 0.35) if gaps else 0.35
        return max(order, key=lambda m: value(m) - 0.03 * used[m.index]
                   + rng.uniform(0, 0.01))

    for _ in range(70):
        if limit is not None and len(layout.items) - start >= limit:
            break
        distance = free_distance(layout.blocked | dead)
        y, x = np.unravel_index(np.argmax(distance), distance.shape)
        hole = 2 * distance[y, x] / GRID
        if hole < style['hole'] * hole_factor:
            break
        first = farthest((x + 0.5) / GRID, (y + 0.5) / GRID) if spread else next(source)
        # a motif the user made bigger keeps its size (never shrunk to a hole
        # that is too small); then a plain-sized filler gets the hole instead
        plain_size = [m for m in fillers if m.size <= 1.05 and m is not first]
        tries = [first] + ([rng.choice(plain_size)] if first.size > 1.05 and plain_size
                           else [])
        placed = False
        for motif in tries:
            low = style['filler'] * (0.7 if motif.size <= 1.05 else 0.85)
            # spread: a wide hole gets one motif of up to medium size, not a small
            # one with a ring of still smaller ones around it
            high = max(style['filler'] * 1.5, style['medium']) if spread \
                else style['filler'] * 1.5
            size = float(np.clip(hole * 0.95 / min(motif.size, 1.0), low, high))
            for _try in range(5 if motif.size <= 1.05 else 2):
                angle, flip = pick_angle(motif, rng, rotation), rng.random() < 0.5
                cx, cy = (x + 0.5) / GRID, (y + 0.5) / GRID
                points = motif_orbit(motif, symmetry, cx, cy, angle, flip, size, rotation)
                if layout.orbit_fits(motif, round(size * GRID), points, margin_px):
                    role = 'medium' if spread and size >= 0.85 * style['medium'] else 'filler'
                    layout.add_orbit(motif, role, points, size, margin_px)
                    used[motif.index] += len(points)
                    placed = True
                    break
                size *= 0.88
            if placed:
                break
        if not placed:
            dead[max(0, y - 2):y + 3, max(0, x - 2):x + 3] = True
