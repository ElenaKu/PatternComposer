"""Layout builders: one function per layout family."""

import itertools
import math

import numpy as np
from scipy import ndimage

from .config import (
    FILLER_LIMIT, FRACTAL_LEVELS, GOLDEN, GRID, MAX_HIDDEN, R2, STYLES, SYMMETRY_SIZE, TIP_SHARE,
)
from .layout import (
    Layout, free_distance, gap_factor, motif_orbit, orbit, pick_angle, torus_delta, torus_dist,
    wrap_index,
)


# --------------------------------------------------------------------------
# Layout builders
# --------------------------------------------------------------------------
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
                  region=None, centre=False, overrides=None):
    """region: cells the motifs must stay in (Border, Medallion); centre: the
    first hero goes in the middle of the tile. overrides: style numbers to use
    instead of the layout's own (the editor's Auto settings)."""
    layout = Layout(style_name, region)
    if overrides:
        layout.params.update(overrides)
    style = dict(layout.params)
    layout.symmetry = symmetry
    copies = len(orbit(symmetry, 0.31, 0.17, 0, False, 0.01))
    area = 1.0 if region is None else float(region.mean())
    if symmetry:
        style['hero'] *= SYMMETRY_SIZE[symmetry]
        style['medium'] *= SYMMETRY_SIZE[symmetry]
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
            x, y = bx + rng.uniform(-reach, reach), by + rng.uniform(-reach, reach)
            angle, flip = pick_angle(motif, rng, rotation), rng.random() < 0.5
            if layout.fits(motif.mask(round(size * GRID), angle, flip), x, y):
                layout.add(motif, 'hero', x, y, size, angle, flip, margin_px)
                break


def least_used(pool, layout, used, rng):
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
            x, y = hero['x'] + r * math.cos(a), hero['y'] + r * math.sin(a)
            motif = least_used(pool, layout, used, rng)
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
        motif = least_used(pool, layout, used, rng)
        s = size * rng.uniform(0.9, 1.1)
        angle, flip = pick_angle(motif, rng, rotation), rng.random() < 0.5
        if layout.fits(motif.mask(round(s * GRID), angle, flip), x, y):
            layout.add(motif, 'filler', x, y, s, angle, flip, margin_px)
            used[motif.index] += 1
            spots.append((x, y))


def build_fractal(motifs, rng, scale=1.0, rotation='auto'):
    """Fractal layout: equal area on every size, so every level has
    1 / GOLDEN ** 2 = 2.6 times the copies of the level above."""
    return build_ladder(motifs, 'fractal', rng, scale, rotation, 1.0 / GOLDEN ** 2, 'fractal')


def build_ladder(motifs, style_name, rng, scale=1.0, rotation='auto', growth=1.0 / GOLDEN,
                 rule='ladder'):
    """Every motif at FRACTAL_LEVELS sizes, each GOLDEN (0.618) times the one
    before - self-similar, like a fractal. Every level has `growth` times the
    copies of the level above: 1 / GOLDEN = 1.618 gives Fibonacci-like counts
    (5, 8, 13, 21) with less paint on every smaller size, 1 / GOLDEN ** 2
    gives equal paint on every size. The largest copies are spread by the R2
    quasi-random sequence; every smaller level goes into the widest gaps
    left, away from its own copies. Used by Fractal, and by Dense when only
    one or two motifs are selected (their size hierarchy can come from
    nothing but size)."""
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
    if rule == 'ladder':                # a dense layout: no hole wider than the style allows
        before = len(layout.items)
        smallest = base * GOLDEN ** (FRACTAL_LEVELS - 1)
        fill_holes(layout, order, dict(style, filler=smallest, medium=smallest * 1.5), rng,
                   rotation, None, margin_px, hole_factor=1.0, spread=len(order) > 1,
                   limit=max(3, round(counts[-1] * GOLDEN)))
        closed = len(layout.items) - before
    layout.math = dict(rule=rule, ratio=round(GOLDEN, 3), growth=round(growth, 3), sizes=sizes,
                       counts=counts, closed=closed)
    return grown(layout, style)   # Packed: drawn a little larger, overlapping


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
            near = 1.0 / gap_factor()           # Spacing: smaller in the cell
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
        offset = rng.randrange(len(fillers))
        for size in (0.24 * cell, 0.19 * cell, 0.15 * cell):
            plan = [(fillers[(i + offset) % len(fillers)], x % 1.0, y % 1.0)
                    for i, (x, y) in enumerate(points)]
            if all(layout.fits(m.mask(max(3, round(size * GRID)), 0, False, 1), x, y)
                   for m, x, y in plan):
                for m, x, y in plan:
                    layout.add(m, 'filler', x, y, size, 0, False, 0)
                break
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


def add_accents(layout, fillers, points, cell, offset=0):
    """One small motif on every point (all or none, so the rhythm stays)."""
    for size in (0.30 * cell, 0.24 * cell, 0.19 * cell):
        plan = [(fillers[(i + offset) % len(fillers)], x % 1.0, y % 1.0)
                for i, (x, y) in enumerate(points)]
        if all(layout.fits(m.mask(max(3, round(size * GRID)), 0, False, 1), x, y)
               for m, x, y in plan):
            for m, x, y in plan:
                layout.add(m, 'filler', x, y, size, 0, False, 0)
            return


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


LATTICES = ('ogee', 'diamond', 'scale')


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
    spec, cells, nodes, limit = lattice_cells(kind, scale)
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
                       accents=len(nodes) if fillers else 0)
    return layout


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


def band_region(y0, y1):
    ys = (np.arange(GRID) + 0.5) / GRID
    return np.repeat(((ys >= y0) & (ys <= y1))[:, None], GRID, axis=1)


def disc_region(radius):
    ys, xs = (np.mgrid[0:GRID, 0:GRID] + 0.5) / GRID
    return (xs - 0.5) ** 2 + (ys - 0.5) ** 2 <= radius ** 2


def build_border(roles, rng, scale=1.0, rotation='auto'):
    """Border print: a dense band along the bottom edge and a row of small
    motifs above it. Repeats left-right only."""
    layout = build_scatter(roles, 'dense', rng, None, scale, rotation,
                           region=band_region(0.58, 0.97))
    pool = [m for m in roles['filler'] if not m.tuck] or \
        [m for m in roles['medium'] + roles['hero'] if not m.tuck]
    if pool:
        size = STYLES['dense']['filler'] * scale
        n = max(3, round(1.0 / (size * 1.9 * gap_factor())))
        if len(pool) <= n:
            n = max(len(pool), round(n / len(pool)) * len(pool))
        for i in range(n):
            motif = pool[i % len(pool)]
            layout.add(motif, 'filler', (i + 0.5) / n, 0.50,
                       equal_size(motif, 0.7 * size, size * 1.2), 0, i % 2 == 1, 0)
    layout.repeat = 'x'
    return layout


def build_placement(roles, rng, scale=1.0, rotation='auto'):
    """Placement print: one engineered bouquet in the middle (not a repeat)."""
    layout = build_scatter(roles, 'dense', rng, None, scale, rotation,
                           region=disc_region(0.43), centre=True)
    layout.repeat = 'none'
    return layout


# Medallion in a seamless repeat: medallion radius (tile units) and where the
# copies go - 'grid' one per tile (straight rows), 'halfdrop' one in the middle
# and one on the corners (every other column drops by half)
MEDALLION_REPEATS = {'grid': (0.40, [(0.0, 0.0)]),
                     'halfdrop': (0.30, [(0.0, 0.0), (0.5, 0.5)])}


def build_medallion(roles, rng, symmetry, scale=1.0, rotation='auto', repeat='single'):
    """Medallion / mandala: radial symmetry about the centre. 'single': one
    image (not a repeat); 'grid' / 'halfdrop': the medallion repeated seamlessly,
    small motifs fill the gaps between the medallions."""
    if repeat not in MEDALLION_REPEATS:
        layout = build_scatter(roles, 'dense', rng, symmetry, scale, rotation,
                               region=disc_region(0.46), centre=True)
        layout.repeat = 'none'
        return layout
    radius, offsets = MEDALLION_REPEATS[repeat]
    shrink = radius / 0.46                      # motifs scale with the medallion
    medallion = build_scatter(roles, 'dense', rng, symmetry, scale * shrink, rotation,
                              region=disc_region(radius), centre=True)
    layout = Layout('dense')
    style = dict(layout.params)
    style['filler'] = min(style['filler'] * scale * max(shrink, 0.8), 0.62)
    margin_px = max(1, round(style['margin'] * GRID))
    everyone = roles['hero'] + roles['medium'] + roles['filler']
    by_index = {m.index: m for m in everyone}
    count = len(medallion.items)
    for n, (ox, oy) in enumerate(offsets):
        for it in medallion.items:
            motif = by_index[it['motif']]
            layout.add(motif, it['role'], it['x'] + ox, it['y'] + oy,
                       it['size'] / motif.size, it['angle'], it['flip'], margin_px,
                       z=it['z'], tucked=bool(it.get('tucked')),
                       under=[u + n * count for u in it.get('under', [])])
    # the gaps between the medallions: small motifs, the widest gap first
    fillers = [m for m in roles['filler'] if not m.tuck] or \
        [m for m in roles['medium'] + roles['hero'] if not m.tuck]
    if fillers:
        # only between the medallions (never inside one), mirrored about the
        # middle of the tile so the gaps look alike, and kept light
        disc = disc_region(radius + 0.02)
        for ox, oy in offsets:
            layout.blocked |= np.roll(disc, (round(oy * GRID), round(ox * GRID)), (0, 1))
        style['hole'] *= 1.3
        fill_holes(layout, fillers, style, rng, rotation, 'mirror', margin_px, 1.0)
    layout.note = medallion.note
    return layout


# Block layouts: one bouquet (block) built by the program, repeated on a lattice
BLOCK_LATTICES = ('halfdrop', 'brick', 'grid')
BLOCK_ALTERNATES = ('none', 'mirror', 'columns', 'rows', 'checker')
BLOCK_RADIUS = 0.245        # bouquet radius, tile units (2 x 2 blocks per tile)


def build_blocks(roles, rng, lattice, scale=1.0, rotation='auto', alternate=None):
    """One bouquet built by the program (a dense scatter in a disc), repeated
    2 x 2 times on the tile: 'grid' straight, 'halfdrop' every other column
    down by half a block, 'brick' every other row across by half a block.
    alternate: 'mirror' every copy mirrored, 'columns' / 'rows' / 'checker'
    every other column / row / block mirrored, 'none' all alike."""
    alternate = alternate or rng.choice(BLOCK_ALTERNATES)
    k = 2
    shrink = BLOCK_RADIUS / 0.46
    block = build_scatter(roles, 'dense', rng, None, scale * shrink, rotation,
                          region=disc_region(BLOCK_RADIUS), centre=True)
    layout = Layout('dense')
    layout.style = 'blocks'                    # scored as an ordered repeat
    style = dict(layout.params)
    margin_px = max(1, round(style['margin'] * GRID))
    everyone = roles['hero'] + roles['medium'] + roles['filler']
    by_index = {m.index: m for m in everyone}
    if any(m.tuck for m in everyone):
        layout.note = 'ends'                    # mirrored copies do not tuck ends
    for c in range(k):
        for r in range(k):
            cx, cy = (c + 0.5) / k, (r + 0.5) / k
            if lattice == 'halfdrop' and c % 2:
                cy += 0.5 / k
            if lattice == 'brick' and r % 2:
                cx += 0.5 / k
            mirrored = {'mirror': True, 'columns': c % 2 == 1, 'rows': r % 2 == 1,
                        'checker': (c + r) % 2 == 1}.get(alternate, False)
            for it in block.items:
                motif = by_index[it['motif']]
                dx = it['x'] - 0.5
                x = cx - dx if mirrored else cx + dx
                angle = (-it['angle']) % 360 if mirrored else it['angle']
                flip = (not it['flip']) if mirrored else it['flip']
                size = it['size'] / motif.size
                mask = motif.mask(max(3, round(size * GRID)), angle, flip)
                if layout.fits(mask, x, cy + it['y'] - 0.5):
                    layout.add(motif, it['role'], x, cy + it['y'] - 0.5, size, angle, flip,
                               margin_px, z=it['z'])
    fillers = [m for m in roles['filler'] if not m.tuck] or \
        [m for m in roles['medium'] + roles['hero'] if not m.tuck]
    if fillers:                                 # light filling between the blocks
        style['filler'] = min(style['filler'] * scale * 0.8, 0.62)
        fill_holes(layout, fillers, style, rng, rotation, None, margin_px, 1.0)
    layout.math = dict(rule='blocks', lattice=lattice, alternate=alternate, blocks=k * k,
                       copies=len(block.items), radius=BLOCK_RADIUS)
    return layout
