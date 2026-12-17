"""Botanical: the motifs grow out of one another, like a Jacobean / chintz print.
Every motif has a stem end (found from its shape, or the end the user marked).
Large motifs are spread first, turned along a slow invisible flow; medium ones
grow out from behind them (their stem end hidden under the large motif), small
ones from behind the medium ones and into the gaps; a small motif lies over the
stem end that is still showing. Nothing is drawn by the program.
"""

import math

import numpy as np
from PIL import Image, ImageOps
from scipy import ndimage

from . import config, fast
from .config import GRID, MAX_HIDDEN, ROLE_ORDER
from .layout import Layout, gap_factor
from .structure import shuffled_cycle
from .torus import free_distance, torus_dist, wrap_index


BOT_END = 0.14              # share of a motif's length that is its stem end


def stem_end(motif):
    """Unit vector (x right, y down) from the centre of the upright drawing to its
    stem end: the end the user marked, else the thinnest of eight extremities
    (a little in favour of the bottom, most motifs are drawn upright)."""
    if getattr(motif, '_stem', None) is not None:
        return motif._stem
    if motif.tuck:
        motif._stem = (0.0, 1.0 if motif.tuck == 'bottom' else -1.0)
        return motif._stem
    alpha = np.asarray(motif.small.getchannel('A')) > 40
    ys, xs = np.nonzero(alpha)
    xs, ys = xs - xs.mean(), ys - ys.mean()
    thin = max(2.5, 0.035 * max(alpha.shape))      # a stem is at most this wide
    # how long the shape stays thin from each extremity (share of its length);
    # the bottom wins unless another end is clearly more of a stem
    bias = (1.0, 0.8, 0.5, 0.3, 0.25, 0.3, 0.5, 0.8)
    ends = []
    for k in range(8):
        a = math.pi / 2 + k * math.pi / 4
        dx, dy = math.cos(a), math.sin(a)
        proj = xs * dx + ys * dy
        hi, length = proj.max(), proj.max() - proj.min()
        depth = np.sort(hi - proj)
        run = 0.0
        for d in np.arange(2.0, 0.5 * length, 1.0):
            if np.searchsorted(depth, d) / d > thin:
                break
            run = d
        ends.append((run / length * bias[k], k, dx, dy, hi, run, length))
    best = max(ends)
    if best[0] < 1.5 * ends[0][0] or best[0] < 0.02:
        best = ends[0]
    _, _, dx, dy, hi, run, length = best
    proj = xs * dx + ys * dy
    near = hi - proj <= max(run, 0.06 * length)     # the end itself: its true direction
    vx, vy = float(xs[near].mean()), float(ys[near].mean())
    norm = math.hypot(vx, vy)
    motif._stem = (vx / norm, vy / norm) if norm > 1e-6 else (dx, dy)
    return motif._stem


def bot_shape(motif, size_px, angle, flip):
    """Silhouette that keeps thin stems, its stem end, the end's centre offset
    from the mask centre and the direction it grows in (unit vector, y down) -
    for the motif at this size, turned by `angle` (as render_tile turns it)."""
    key = ('bot', motif.px(size_px), angle, flip)
    if key not in motif._tips:
        turned = ('bot-turned', angle, flip)          # the turn is the slow part
        if turned not in motif._tips:
            alpha = motif.small.getchannel('A')
            ex, ey = stem_end(motif)
            if flip:
                alpha = ImageOps.mirror(alpha)
                ex = -ex
            a = np.asarray(alpha) > 40
            ys, xs = np.nonzero(a)
            proj = (xs - xs.mean()) * ex + (ys - ys.mean()) * ey
            lo, hi = proj.min(), proj.max()
            end = np.zeros_like(a)
            keep = proj >= hi - BOT_END * (hi - lo)
            end[ys[keep], xs[keep]] = True
            end = Image.fromarray((end * 255).astype(np.uint8))
            if angle:
                alpha = alpha.rotate(angle, resample=Image.BICUBIC, expand=True)
                end = end.rotate(angle, resample=Image.BILINEAR, expand=True)
            t = math.radians(angle)
            gx, gy = -ex, -ey                 # it grows away from its stem end
            grow = (gx * math.cos(t) + gy * math.sin(t), -gx * math.sin(t) + gy * math.cos(t))
            motif._tips[turned] = (alpha, end, grow)
        alpha, end, grow = motif._tips[turned]
        h, w = motif.mask(size_px, angle, flip).shape
        full = np.asarray(alpha.resize((w, h), Image.BOX)) > 10
        ends = np.asarray(end.resize((w, h), Image.BOX))
        tip = (ends > 40) & full
        if not tip.any():
            tip = np.zeros_like(full)
            tip[np.unravel_index(np.argmax(ends), tip.shape)] = True
        ty, tx = np.nonzero(tip)
        offset = (float(tx.mean()) - w // 2, float(ty.mean()) - h // 2)
        motif._tips[key] = (full | motif.mask(size_px, angle, flip), tip, offset, grow)
    return motif._tips[key]


def bot_angle(motif, direction, rotation):
    """Turn (degrees, as render_tile) that makes the motif grow along `direction`,
    within what the motif and the Rotation option allow."""
    if rotation == 'off' or motif.fixed:
        return 0
    ex, ey = stem_end(motif)
    want = math.degrees(math.atan2(-direction[1], direction[0]))
    have = math.degrees(math.atan2(ey, -ex))           # its growth, y up
    turn = (want - have + 180) % 360 - 180
    limit = 180 if rotation == 'free' else \
        30 if rotation == 'tilt' else 45 if motif.upright else 80
    return int(round(float(np.clip(turn, -limit, limit)) / 5) * 5) % 360


def build_botanical(roles, rng, scale=1.0, rotation='auto'):
    layout = Layout('botanical')
    motifs = list(dict.fromkeys(roles['hero'] + roles['medium'] + roles['filler']))
    # here the large ones are the full, heavy shapes (flowers), the airy ones
    # (fronds, sprigs) grow from them; a motif's size badge still moves it
    ranked = sorted(motifs, key=lambda m: -(m.fill * m.size ** 2))
    n = len(ranked)
    rest = ranked[max(1, math.ceil(n / 3)):] or ranked
    roles = dict(hero=ranked[:max(1, math.ceil(n / 3))], medium=rest, filler=rest)
    hero = 0.36 * scale / math.sqrt(gap_factor())
    sizes = dict(hero=hero, medium=0.66 * hero, filler=0.42 * hero)
    margin = max(1, round(GRID * (0.006 + 0.01 * max(config.spacing, 0.0))))
    # the flow: a slow, seamless swing around "up" the motifs grow along
    p = [rng.uniform(0, 2 * math.pi) for _ in range(3)]
    swing = math.radians(rng.uniform(40, 60))

    def flow(x, y):
        t = 2 * math.pi
        a = math.pi / 2 + swing * (0.6 * math.sin(t * (x + y) + p[0])
                                   + 0.4 * math.sin(t * (2 * x - y) + p[1])
                                   + 0.25 * math.sin(t * (x - 2 * y) + p[2])) / 1.25
        return math.cos(a), -math.sin(a)

    def shape(motif, size, angle, flip):
        return bot_shape(motif, max(3, round(size * GRID)), angle, flip)

    def fits(full, tip, x, y, host):
        index = wrap_index(full, x * GRID, y * GRID)
        owner = layout.owner[index]
        if host is None:
            return not (full & layout.blocked[index]).any()
        mine = owner == host
        if (tip & ~mine).sum() > 0.15 * tip.sum():        # its stem end under the host
            return False
        if (full & mine).sum() > MAX_HIDDEN * full.sum():
            return False
        zone = ndimage.binary_dilation(mine, iterations=margin + 1)
        return not (full & layout.blocked[index] & ~zone).any()

    def add(motif, role, size, x, y, angle, flip, host=None, z=None, cover=None):
        full = shape(motif, size, angle, flip)[0]
        index = wrap_index(full, x * GRID, y * GRID)
        layout.occupied[index] |= full
        owner = layout.owner[index]
        owner[full & ((owner < 0) | (cover is not None))] = len(layout.items)
        layout.owner[index] = owner
        wide = ndimage.binary_dilation(np.pad(full, margin), iterations=margin)
        layout.blocked[wrap_index(wide, x * GRID, y * GRID)] |= wide
        if z is None:
            z = ROLE_ORDER[role] * 10.0 if host is None else layout.items[host]['z'] - 1
        layout.items.append(dict(motif=motif.index, role=role, x=x % 1.0, y=y % 1.0,
                                 size=motif.px(max(3, round(size * GRID))) / GRID,
                                 angle=angle, flip=flip, z=float(z), host=host,
                                 area=float(full.sum()) / GRID ** 2))
        if host is not None:
            layout.items[-1]['under'] = [host]   # its stem end lies under the host
        return len(layout.items) - 1

    def pools(names):
        pool = list(dict.fromkeys(m for n in names for m in roles[n]))
        return shuffled_cycle(pool or motifs, rng)

    hero_pool, mid_pool, small_pool = pools(['hero']), pools(['medium']), pools(['filler'])

    # 1. large motifs, spread evenly (best of a few random spots each)
    fill = float(np.mean([m.fill for m in roles['hero']]))
    count = int(np.clip(round(0.20 / (hero ** 2 * fill)), 2, 14))
    spots = []
    for _ in range(count):
        motif = next(hero_pool)
        for _try in range(4):
            cands = [(rng.random(), rng.random()) for _ in range(24)]
            x, y = max(cands, key=lambda c: min([torus_dist(c[0], c[1], *s) for s in spots]
                                                or [1]) + 0.02 * rng.random())
            size = hero * rng.uniform(0.9, 1.1)
            flip = rng.random() < 0.5
            angle = bot_angle(motif, flow(x, y), rotation)
            full, tip, _, _ = shape(motif, size, angle, flip)
            if fits(full, tip, x, y, None):
                add(motif, 'hero', size, x, y, angle, flip)
                spots.append((x, y))
                break

    def grow_from(host, motif, role, size, tries=28):
        """Put `motif` with its stem end under item `host`, growing outwards."""
        item = layout.items[host]
        mine = layout.owner == host
        # how deep inside the host every cell lies (only 1.5 .. 4.5 is used, so
        # the wrapped distance and a quarter tile of wrapped border agree there)
        depth = fast.torus_edt(~mine) if fast.FAST else None
        if depth is None:
            pad = GRID // 4
            depth = ndimage.distance_transform_edt(np.pad(mine, pad, mode='wrap'))[pad:-pad,
                                                                                    pad:-pad]
        ys, xs = np.nonzero((depth >= 1.5) & (depth <= 4.5))
        if not len(ys):
            return None
        room = free_distance(layout.blocked)
        best = None
        for k in rng.sample(range(len(ys)), min(tries, len(ys))):
            ax, ay = (xs[k] + 0.5) / GRID, (ys[k] + 0.5) / GRID
            ox = (ax - item['x'] + 0.5) % 1.0 - 0.5
            oy = (ay - item['y'] + 0.5) % 1.0 - 0.5
            norm = math.hypot(ox, oy) or 1.0
            fx, fy = flow(ax, ay)
            d = (0.6 * ox / norm + 0.4 * fx, 0.6 * oy / norm + 0.4 * fy)
            norm = math.hypot(*d) or 1.0
            d = (d[0] / norm, d[1] / norm)
            flip = rng.random() < 0.5
            angle = bot_angle(motif, d, rotation)
            full, tip, (tx, ty), grow = shape(motif, size, angle, flip)
            if grow[0] * d[0] + grow[1] * d[1] < 0.3:      # cannot turn that way
                continue
            x = (ax - (tx + 0.5) / GRID) % 1.0
            y = (ay - (ty + 0.5) / GRID) % 1.0
            if not fits(full, tip, x, y, host):
                continue
            cx = int((x + 0.25 * size * grow[0]) * GRID) % GRID
            cy = int((y + 0.25 * size * grow[1]) * GRID) % GRID
            value = room[cy, cx] + 2.0 * rng.random()
            if best is None or value > best[0]:
                best = (value, x, y, angle, flip)
        if best is None:
            return None
        _, x, y, angle, flip = best
        return add(motif, role, size, x, y, angle, flip, host=host)

    # 2. medium motifs grow out from behind the large ones, small ones from those
    heroes = list(range(len(layout.items)))
    mids = []
    for host in heroes:
        for _ in range(4):
            for _try in range(2):
                done = grow_from(host, next(mid_pool), 'medium',
                                 sizes['medium'] * rng.uniform(0.85, 1.15))
                if done is not None:
                    mids.append(done)
                    break
    for host in mids + heroes:
        for _ in range(2 if host in mids else 1):
            grow_from(host, next(small_pool), 'filler',
                      sizes['filler'] * rng.uniform(0.85, 1.2), 18)

    # 3. the gaps: a small motif from behind the nearest one, or on its own
    dead = np.zeros((GRID, GRID), bool)
    for _ in range(60):
        dist = free_distance(layout.blocked | dead)
        gy, gx = np.unravel_index(np.argmax(dist), dist.shape)
        hole = 2 * dist[gy, gx] / GRID
        if hole < 0.62 * sizes['filler']:
            break
        size = float(np.clip(hole * 1.2, 0.8 * sizes['filler'], sizes['medium']))
        role = 'medium' if size > 0.8 * sizes['medium'] else 'filler'
        motif = next(mid_pool if role == 'medium' else small_pool)
        x, y = (gx + 0.5) / GRID, (gy + 0.5) / GRID
        placed = False
        near = layout.owner[wrap_index(np.ones((int(dist[gy, gx] * 2.6) + 3,) * 2, bool),
                                       gx, gy)]
        for host in [h for h in np.unique(near) if h >= 0][:4]:
            if grow_from(host, motif, role, size, 14) is not None:
                placed = True
                break
        if not placed:
            for k in (1.0, 0.85):
                flip = rng.random() < 0.5
                angle = bot_angle(motif, flow(x, y), rotation)
                full, tip, _, _ = shape(motif, size * k, angle, flip)
                if fits(full, tip, x, y, None):
                    add(motif, 'filler', size * k, x, y, angle, flip)
                    placed = True
                    break
        if not placed:
            dead[max(0, gy - 3):gy + 4, max(0, gx - 3):gx + 4] = True

    # 4. a stem end still showing gets a small motif over it (a joint on the stem)
    for i in range(len(layout.items)):
        item = layout.items[i]
        if item.get('under'):
            continue
        motif = next(m for m in motifs if m.index == item['motif'])
        full, tip, (tx, ty), _ = shape(motif, item['size'] / motif.size, item['angle'],
                                       item['flip'])
        bx = item['x'] + (tx + 0.5) / GRID
        by = item['y'] + (ty + 0.5) / GRID
        for k in (1.0, 1.0, 0.8, 0.8, 0.6, 0.6):
            small = next(small_pool)
            size = sizes['filler'] * k * rng.uniform(0.9, 1.1)
            flip = rng.random() < 0.5
            # it branches off sideways, the way a shoot leaves a stem
            gx, gy = shape(motif, item['size'] / motif.size, item['angle'], item['flip'])[3]
            t = math.radians(rng.choice((-55, 55)))
            d = (gx * math.cos(t) + gy * math.sin(t), -gx * math.sin(t) + gy * math.cos(t))
            angle = bot_angle(small, d, rotation)
            sfull, stip, (sx, sy), _ = shape(small, size, angle, flip)
            # its own stem end on the showing end, it grows on from there
            x, y = bx - (sx + 0.5) / GRID, by - (sy + 0.5) / GRID
            index = wrap_index(sfull, x * GRID, y * GRID)
            owner = layout.owner[index]
            mine = owner == i
            zone = ndimage.binary_dilation(mine, iterations=margin + 1)
            if (sfull & layout.blocked[index] & ~zone).any():
                continue
            add(small, 'filler', size, x, y, angle, flip, z=item['z'] + 1, cover=i)
            item['covered'] = True
            break
    for item in layout.items:
        item.pop('host', None)
    return layout
