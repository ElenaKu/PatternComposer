"""Torus grid helpers, motif roles and the Layout class."""

import math

import numpy as np
from scipy import ndimage

from . import config
from .config import GRID, MAX_HIDDEN, RADIAL, ROLE_ORDER, STYLES, WALLPAPER


# --------------------------------------------------------------------------
# Torus grid helpers
# --------------------------------------------------------------------------
def wrap_index(mask, cx, cy):
    h, w = mask.shape
    ys = (np.arange(h) + int(round(cy)) - h // 2) % GRID
    xs = (np.arange(w) + int(round(cx)) - w // 2) % GRID
    return np.ix_(ys, xs)


def torus_delta(a, b):
    d = np.abs(np.asarray(a) - np.asarray(b))
    return np.minimum(d, 1.0 - d)


def torus_dist(ax, ay, bx, by):
    dx, dy = abs(ax - bx), abs(ay - by)
    return math.hypot(min(dx, 1 - dx), min(dy, 1 - dy))


def free_distance(occupied):
    """Distance (grid cells) from every free cell to the nearest motif, wrapped."""
    pad = min(occupied.shape) // 2
    padded = np.pad(~occupied, pad, mode='wrap')
    return ndimage.distance_transform_edt(padded)[pad:-pad, pad:-pad]


# --------------------------------------------------------------------------
# Roles
# --------------------------------------------------------------------------
def assign_roles(motifs):
    # most suited for the large role first: visual weight, contrast and
    # complexity (see analytics.role_order)
    from .analytics import role_order
    ranked = role_order(motifs)
    # a motif the user made bigger (its own size badge) moves towards hero,
    # a smaller one towards filler
    place = {m.index: i / max(1, len(ranked) - 1) - 0.25 * math.log2(m.size)
             for i, m in enumerate(ranked)}
    ranked.sort(key=lambda m: place[m.index])
    n = len(ranked)
    heroes = ranked[:max(1, math.ceil(n / 3))]
    fillers = ranked[n - n // 3:] if n >= 3 else []
    mediums = [m for m in ranked if m not in heroes and m not in fillers]
    if not mediums:
        mediums = heroes if n < 3 else fillers
    if not fillers:
        fillers = mediums
    return {'hero': heroes, 'medium': mediums, 'filler': fillers}


ROTATIONS = ('auto', 'off', 'tilt', 'free')


def pick_angle(motif, rng, rotation='auto'):
    """auto: upright motifs only tilt, others turn freely; or force one mode."""
    if rotation in ('off', 'straight') or motif.fixed:
        return 0
    if rotation == 'tilt' or (rotation == 'auto' and motif.upright):
        return rng.choice((-12, -6, 0, 0, 6, 12))
    return rng.randrange(0, 360, 15)


def orbit(symmetry, x, y, angle, flip, size):
    """All copies of one placement under the layout symmetry (whole motifs)."""
    points = [(x, y, angle, flip)]
    dx, dy = x - 0.5, y - 0.5
    if symmetry in WALLPAPER:
        points = []
        for op in WALLPAPER[symmetry]:
            u, v, a, f = op(dx, dy, angle, flip)
            points.append(((0.5 + u) % 1.0, (0.5 + v) % 1.0, a, f))
    elif symmetry in ('halfturn', 'twoway'):
        points = [(x, y, angle, flip), (1 - x, 1 - y, angle + 180, flip)]
    elif symmetry in RADIAL:            # medallion: turns about the tile centre
        turns, mirrored = RADIAL[symmetry]
        points = []
        for k in range(turns):
            t = 2 * math.pi * k / turns
            c, s = math.cos(t), math.sin(t)
            points.append((0.5 + dx * c + dy * s, 0.5 - dx * s + dy * c,
                           angle + 360 * k / turns, flip))
        if mirrored:
            points += [(1 - px, py, -pa, not pf) for px, py, pa, pf in points]
    elif symmetry == 'mirror':
        points = [(x, y, angle, flip), (1 - x, y, -angle, not flip),
                  (x, 1 - y, 180 - angle, not flip), (1 - x, 1 - y, angle + 180, flip)]
    elif symmetry in ('pinwheel', 'rosette'):
        points = [(0.5 + dx, 0.5 + dy, angle, flip), (0.5 + dy, 0.5 - dx, angle + 90, flip),
                  (0.5 - dx, 0.5 - dy, angle + 180, flip),
                  (0.5 - dy, 0.5 + dx, angle + 270, flip)]
        if symmetry == 'rosette':
            points += [(1 - px, py, -pa, not pf) for px, py, pa, pf in points]
    if len(points) == 1:
        return points
    # copies that land on each other (motif on an axis or a centre) become one
    kept = []
    for px, py, pa, pf in points:
        for k in kept:
            ox, oy = (px - k[0] + 0.5) % 1.0 - 0.5, (py - k[1] + 0.5) % 1.0 - 0.5
            if math.hypot(ox, oy) < 0.75 * size:
                k[4].append((ox, oy))
                break
        else:
            kept.append([px, py, pa, pf, [(0.0, 0.0)]])
    return [((px + sum(o[0] for o in offs) / len(offs)) % 1.0,
             (py + sum(o[1] for o in offs) / len(offs)) % 1.0, int(pa) % 360, pf)
            for px, py, pa, pf, offs in kept]


def motif_orbit(motif, symmetry, x, y, angle, flip, size, rotation='auto'):
    """orbit(), but upright-only motifs stay upright in every copy (Two-way
    turns them upside down - that is the point of a two-way layout).
    Rotation Off: no copy is ever turned. A copy that would be turned upside
    down (Two-way, half-turn, mirror) is mirrored left-right instead, so the
    layout keeps its rhythm but every motif faces up."""
    points = orbit(symmetry, x, y, angle, flip, size)
    if rotation == 'off':
        return [(px, py, 0, (not pf) if pa % 360 == 180 else pf)
                for px, py, pa, pf in points]
    if not motif.fixed:
        return points
    if symmetry == 'twoway':
        return [(px, py, 180 if pa % 360 == 180 else 0, pf) for px, py, pa, pf in points]
    return [(px, py, 0, pf) for px, py, pa, pf in points]


def spaced_style(name):
    """Style numbers with the user's Spacing: wider margins, fewer motifs and
    larger allowed holes (or, tight, no margins and a little overlap)."""
    style = dict(STYLES[name])
    g = config.spacing
    if g:
        style['margin'] = max(0.0, style['margin'] + 0.015 * g)
        style['coverage'] *= 0.8 ** g
        style['hole'] *= 1.35 ** g
        if g < 0:
            style['grow'] = style.get('grow', 1.0) * (1.0 - 0.08 * g)
    return style


def gap_factor():
    """Ordered layouts: distance between motifs x this (motif size unchanged)."""
    return 1.18 ** config.spacing


class Layout:
    def __init__(self, style, region=None):
        self.style = style
        self.params = spaced_style(style)       # style with the Spacing applied
        self.symmetry = None
        self.note = None                        # why the layout is not as asked
        self.items = []                         # dicts, positions in tile units
        self.region = region                    # cells motifs may use (None: all)
        self.strokes = None                     # lines drawn under the motifs
        self.repeat = 'xy'                      # 'xy' seamless, 'x' border, 'none'
        self.math = None                        # how it was built (shown under the preview)
        self.occupied = np.zeros((GRID, GRID), bool)
        self.blocked = np.zeros((GRID, GRID), bool) if region is None \
            else ~region                         # occupied + margins
        self.owner = np.full((GRID, GRID), -1, int)   # item index on every cell

    def fits(self, mask, x, y):
        return not (self.blocked[wrap_index(mask, x * GRID, y * GRID)] & mask).any()

    def orbit_fits(self, motif, size_px, points, margin_px):
        if len(points) == 1:
            x, y, angle, flip = points[0]
            return self.fits(motif.mask(size_px, angle, flip), x, y)
        taken = np.zeros_like(self.blocked)
        for x, y, angle, flip in points:
            mask = motif.mask(size_px, angle, flip)
            index = wrap_index(mask, x * GRID, y * GRID)
            if (self.blocked[index] & mask).any() or (taken[index] & mask).any():
                return False
            wide = motif.mask(size_px, angle, flip, margin_px)
            taken[wrap_index(wide, x * GRID, y * GRID)] |= wide
        return True

    def tuck_fits(self, motif, size_px, x, y, flip, margin_px, any_cover=False, above=(),
                  open_end=False):
        """Upright motif whose tucked end lies wholly on motifs already placed.

        Returns the indices of the covering motifs, or None. Covers are tucked
        motifs themselves only with any_cover (a single tucked motif hides its
        stems under its own heads). `above`: items this one will be drawn over;
        it may overlap them, but its own end must not hide under them.
        open_end: the end may stay uncovered for now (returns [] then).
        The hidden part may overlap only the covers, the rest obeys the margins."""
        mask = motif.reach(size_px, flip)
        tip, _ = motif.tip(size_px, flip)
        index = wrap_index(mask, x * GRID, y * GRID)
        owner = self.owner[index]
        under = owner[tip]
        if not len(under) or (under < 0).any():
            if not open_end or (under >= 0).any():
                return None
            under = under[:0]
        hosts = np.unique(under)
        if any(h in above for h in hosts):
            return None
        if not any_cover and any(self.items[h].get('tucked') for h in hosts):
            return None
        allowed = list(hosts) + list(above)
        if margin_px:
            wide = motif.mask(size_px, 0, flip, margin_px)
            near = np.isin(self.owner[wrap_index(wide, x * GRID, y * GRID)], allowed)
            near = ndimage.binary_dilation(near, iterations=margin_px)
            near = near[margin_px:-margin_px, margin_px:-margin_px]
        else:
            near = np.isin(owner, allowed)
        if (mask & self.blocked[index] & ~near).any():
            return None
        if len(hosts) and (mask & np.isin(owner, hosts)).sum() > MAX_HIDDEN * mask.sum():
            return None
        return [int(h) for h in hosts]

    def add_orbit(self, motif, role, points, size, margin_px):
        for x, y, angle, flip in points:
            self.add(motif, role, x, y, size, angle, flip, margin_px)

    def add(self, motif, role, x, y, size, angle, flip, margin_px, z=None, tucked=False,
            under=None):
        size_px = max(3, round(size * GRID))
        mask = motif.mask(size_px, angle, flip)
        if tucked:                      # keep its stem free of later motifs too
            mask = mask | motif.reach(size_px, flip)
        index = wrap_index(mask, x * GRID, y * GRID)
        self.occupied[index] |= mask
        owner = self.owner[index]
        owner[mask] = len(self.items)
        self.owner[index] = owner
        wide = ndimage.binary_dilation(np.pad(mask, margin_px), iterations=margin_px) \
            if margin_px else mask
        self.blocked[wrap_index(wide, x * GRID, y * GRID)] |= wide
        # z: drawing order (higher on top); tucked motifs go under their cover
        self.items.append(dict(motif=motif.index, role=role, x=x % 1.0, y=y % 1.0,
                               size=motif.px(size_px) / GRID, angle=angle, flip=flip,
                               z=float(ROLE_ORDER[role] * 10 if z is None else z),
                               area=float(mask.sum()) / GRID ** 2))
        if tucked:
            self.items[-1]['tucked'] = motif.tuck
            self.items[-1]['under'] = list(under or [])   # items drawn over its end
