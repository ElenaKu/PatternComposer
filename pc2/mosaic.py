"""Mosaic tilings: fold the plane into one mirror cell, sample the source there
"""

import math

import numpy as np
from PIL import Image
from scipy import ndimage

from .config import GRID, MIRROR_FREE, SQRT3, TILINGS
from .score import MOSAIC_WEIGHTS
from .torus import free_distance


def fold(name, x, y):
    """Map tiling coordinates to the fundamental cell: (fx, fy, copy), where copy
    numbers the group element that carried the point there (pieces are dealt by it)."""
    if name in MIRROR_FREE:
        return fold_turns(name, x, y)
    if name in ('mirror', 'square'):
        x, y = np.mod(x, 2.0), np.mod(y, 2.0)
        k = (x > 1).astype(int) + 2 * (y > 1)
        x, y = np.where(x > 1, 2 - x, x), np.where(y > 1, 2 - y, y)
        if name == 'square':
            k = k + 4 * (y > x)
            x, y = np.maximum(x, y), np.minimum(x, y)
        return x, y, k
    if name == 'hexagon':
        x, y = np.mod(x, 1.0), np.mod(y, SQRT3)
        best = np.full(x.shape, np.inf)
        dx, dy = np.zeros_like(x), np.zeros_like(y)
        for cx, cy in HEX_CENTRES:
            d = (x - cx) ** 2 + (y - cy) ** 2
            near = d < best
            best = np.where(near, d, best)
            dx, dy = np.where(near, x - cx, dx), np.where(near, y - cy, dy)
        radius = np.hypot(dx, dy)
        raw = np.mod(np.arctan2(dy, dx), 2 * math.pi)
        k = np.floor(raw / (math.pi / 6)).astype(int)
        theta = np.mod(raw, math.pi / 3)
        theta = np.where(theta > math.pi / 6, math.pi / 3 - theta, theta)
        return radius * np.cos(theta), radius * np.sin(theta), k
    # triangle: reflect across the three sides until the point is inside
    x, y = np.mod(x, 3.0), np.mod(y, SQRT3)
    k = np.zeros(x.shape, int)
    sides = ((0.0, 0.0, 0.0, 1.0), (0.0, 0.0, SQRT3 / 2, -0.5), (1.0, 0.0, -SQRT3 / 2, -0.5))
    for _ in range(14):
        for j, (px, py, nx, ny) in enumerate(sides):
            d = np.minimum((x - px) * nx + (y - py) * ny, 0.0)
            k = k + (d < 0) * (j + 1)
            x, y = x - 2 * d * nx, y - 2 * d * ny
    return x, y, k % 6


# the inner tiling of a mosaic inside a mosaic: a third of the outer cell, of a type
# whose mirror lines contain the outer ones (square lattice in a square one, triangle
# lattice in a hexagonal one), so the outer mirrors cut the inner cells exactly on
# their own mirror lines: no squeezed cells and no doubled motifs (Elena, 8 Dec:
# 0.382 of any other type did not tile cleanly)
INNER_SCALE = 1 / 3
INNER_SCALES = {'triangle': 1 / 2}    # its cell is small already
INNER_OF = {'square': 'mirror', 'mirror': 'square', 'hexagon': 'triangle',
            'triangle': 'hexagon'}

HEX_CENTRES = ((0, 0), (1, 0), (0, SQRT3), (1, SQRT3), (0.5, SQRT3 / 2))


def fold_turns(name, x, y):
    """Turns and glides only (no mirror line): p2, p4, p3, p6, pg, pgg."""
    if name in ('p3', 'p6'):
        x, y = np.mod(x, 1.0), np.mod(y, SQRT3)
        best = np.full(x.shape, np.inf)
        dx, dy = np.zeros_like(x), np.zeros_like(y)
        for cx, cy in HEX_CENTRES:
            d = (x - cx) ** 2 + (y - cy) ** 2
            near = d < best
            best = np.where(near, d, best)
            dx, dy = np.where(near, x - cx, dx), np.where(near, y - cy, dy)
        wedge = 2 * math.pi / (3 if name == 'p3' else 6)
        raw = np.mod(np.arctan2(dy, dx), 2 * math.pi)
        k = np.floor(raw / wedge).astype(int)
        theta = raw - k * wedge
        radius = np.hypot(dx, dy)
        return radius * np.cos(theta), radius * np.sin(theta), k
    x, y = np.mod(x, 1.0), np.mod(y, 1.0)
    k = np.zeros(x.shape, int)
    if name == 'p2':                    # upper half = lower half turned about the centre
        up = y >= 0.5
        x, y = np.where(up, 1 - x, x) % 1.0, np.where(up, 1 - y, y)
        return x, y, up.astype(int)
    if name == 'pg':                    # upper half = lower half flipped and shifted
        up = y >= 0.5
        x, y = np.where(up, -x, x) % 1.0, np.where(up, y - 0.5, y)
        return x, y, up.astype(int)
    if name == 'p4':                    # quarter-turns about the cell centre
        dx, dy = x - 0.5, y - 0.5
        for _ in range(3):
            move = (dx >= 0) | (dy >= 0)
            k = k + move
            dx, dy = np.where(move, dy, dx), np.where(move, -dx, dy)
        return dx + 0.5, dy + 0.5, k
    # pgg: base quarter [0, .5)^2; the others by two glides and a half-turn
    qx, qy = x >= 0.5, y >= 0.5
    k = qx.astype(int) + 2 * qy
    nx = np.where(qx & qy, 1 - x, np.where(qy, 0.5 - x, np.where(qx, x - 0.5, x)))
    ny = np.where(qx & qy, 1 - y, np.where(qy, y - 0.5, np.where(qx, 0.5 - y, y)))
    return np.clip(nx, 0, 0.5), np.clip(ny, 0, 0.5), k


def tiling_size(name, width):
    period_x, period_y, _ = TILINGS[name]
    return width, max(1, round(width * period_y / period_x))


_FOLDED = {}                    # small grids (scoring candidates): fold() once


def folded(name, inner, width, height, row0, row1):
    """The fundamental-cell coordinates of output rows row0..row1 (see fold):
    they depend on the tiling only, not on where the piece is cut, so the small
    grids every candidate is scored on are folded once. Read only."""
    key = (name, inner, width, height, row0, row1)
    if key in _FOLDED:
        return _FOLDED[key]
    period_x, period_y, _ = TILINGS[name]
    u = ((np.arange(width, dtype=np.float32) + 0.5) / width * period_x)[None, :]
    v = ((np.arange(row0, row1, dtype=np.float32) + 0.5) / height * period_y)[:, None]
    fx, fy, copy = fold(name, u + 0 * v, v + 0 * u)
    if inner:                           # (older results: the type that fits)
        inner = INNER_OF.get(name, inner)
    if inner:                           # mosaic inside a mosaic: the cell holds a
        k = INNER_SCALES.get(name, INNER_SCALE)     # finer tiling of another type
        gx, gy, inner_copy = fold(inner, fx / k, fy / k)
        fx, fy, copy = gx * k, gy * k, copy * 64 + inner_copy
    if width * (row1 - row0) <= 400 * 400:
        if len(_FOLDED) > 200:
            _FOLDED.clear()
        for a in (fx, fy, copy):
            a.flags.writeable = False
        _FOLDED[key] = (fx, fy, copy)
    return fx, fy, copy


def tiling_coords(tiling, width, height, row0, row1, pieces_too=False):
    """Source coordinates (in source tile units) for output rows row0..row1."""
    period_x, period_y, unit = TILINGS[tiling['name']]
    unit = tiling.get('unit', unit)     # a picture piece has its own size
    fx, fy, copy = folded(tiling['name'], tiling.get('inner'), width, height, row0, row1)
    # pieces: copies of the cell dealt round several pieces of the source by the
    # group element that made them (the orbit), so the tile stays periodic
    pieces = tiling.get('pieces') or [(tiling['ox'], tiling['oy'], tiling['angle'])]
    which = copy % len(pieces)
    sx, sy = np.zeros_like(fx), np.zeros_like(fy)
    for n, (ox, oy, angle) in enumerate(pieces):
        c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        here = which == n
        sx = np.where(here, ox + (fx * c - fy * s) * unit, sx)
        sy = np.where(here, oy + (fx * s + fy * c) * unit, sy)
    return (sx, sy, which) if pieces_too else (sx, sy)


def tile_image(source, tiling, width):
    """Build the seamless mosaic tile from a seamless square source image."""
    width, height = tiling_size(tiling['name'], width)
    pixels = np.asarray(source)
    res = pixels.shape[0]
    bands = pixels.shape[2]
    out = np.empty((height, width, bands), np.uint8)
    for row0 in range(0, height, 256):
        row1 = min(height, row0 + 256)
        sx, sy = tiling_coords(tiling, width, height, row0, row1)
        coords = [sy * res - 0.5, sx * res - 0.5]
        for ch in range(bands):
            out[row0:row1, :, ch] = ndimage.map_coordinates(
                pixels[..., ch], coords, order=1, mode='grid-wrap')
    return Image.fromarray(out, 'RGBA' if bands == 4 else 'RGB')


def tile_mask(occupied, tiling, seams=False):
    """The paint of the mosaic tile (GRID scale); with seams also the share of the
    seam length that cuts through paint (0 = every seam runs in empty ground) and
    the share of the tile taken by the most frequent piece."""
    period_x, _, unit = TILINGS[tiling['name']]
    width, height = tiling_size(tiling['name'], max(8, round(GRID * period_x * unit)))
    sx, sy, which = tiling_coords(tiling, width, height, 0, height, True)
    mask = occupied[np.floor(sy * GRID).astype(int) % GRID,
                    np.floor(sx * GRID).astype(int) % GRID]
    if not seams:
        return mask
    top = float(np.bincount(which.ravel()).max() / which.size)
    return mask, seam_paint(mask, sx, sy, unit / (width / period_x)), top


def seam_paint(mask, sx, sy, step):
    """A seam is where neighbouring pixels sample far-apart points of the source
    (a mirror never makes one: its two sides sample the same points)."""
    cut, paint = 0, 0
    for axis in (0, 1):
        dx = np.abs(np.diff(sx, axis=axis, append=np.take(sx, [0], axis=axis)))
        dy = np.abs(np.diff(sy, axis=axis, append=np.take(sy, [0], axis=axis)))
        dx, dy = dx % 1.0, dy % 1.0
        dx, dy = np.minimum(dx, 1 - dx), np.minimum(dy, 1 - dy)
        jump = np.hypot(dx, dy) > 4 * step
        other = np.roll(mask, -1, axis=axis)
        cut += int(jump.sum())
        paint += int((jump & (mask | other)).sum())
    return paint / cut if cut else 0.0


def sliver_share(mask):
    """Share of the closed paint pieces that are tiny (a cut tip of a motif)."""
    labels, count = ndimage.label(np.tile(mask, (2, 2)))
    if not count:
        return 0.0
    sizes = ndimage.sum(np.ones_like(labels), labels, range(1, count + 1))
    edge = set(np.unique(np.concatenate([labels[0], labels[-1], labels[:, 0],
                                         labels[:, -1]])))
    inner = [sizes[i] for i in range(count) if (i + 1) not in edge]
    return float(np.mean(np.array(inner) < 28)) if inner else 0.0


def score_mosaic(mask, seam=0.0, top=1.0, fill=0.5, own=0.0):
    """Mirrors cut motifs: reject slivers, holes and uneven density."""
    coverage = max(float(mask.mean()), 1e-6)
    hole = 2 * free_distance(mask).max() / GRID
    blur = ndimage.gaussian_filter(mask.astype(np.float64), GRID * 0.11, mode='wrap')
    # only the slivers the cut makes count: the motifs' own small parts (an eye, a
    # loose leaf) are in the source too (own = sliver share of the source)
    slivers = max(0.0, sliver_share(mask) - own)
    bad = dict(slivers=np.clip(slivers / 0.35, 0, 1.5),
               holes=np.clip((hole - 0.12) / 0.12, 0, 1.5),
               density=np.clip(blur.std() / coverage / 0.36, 0, 1.5),
               coverage=np.clip(abs(coverage - fill) / 0.3, 0, 1.5),
               # seams through paint show as cut motifs (mirror-free tilings)
               seam=np.clip(seam / 0.5, 0, 1.5),
               # share of the tile covered by the most frequent piece (one piece: 1)
               repeats=np.clip((top - 0.5) / 0.5, 0, 1))
    total = 100.0 - sum(MOSAIC_WEIGHTS[k] * float(v) for k, v in bad.items())
    return max(0.0, total), {k: round(float(v), 3) for k, v in bad.items()}
