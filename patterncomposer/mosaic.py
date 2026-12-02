"""Mosaic (kaleidoscope) tilings."""

import math

import numpy as np
from PIL import Image
from scipy import ndimage

from .config import GRID, SQRT3, TILE_PX, TILINGS
from .layout import free_distance
from .collection import render_geo
from .render import render_tile


# --------------------------------------------------------------------------
# Mosaic tilings: fold the plane into one mirror cell, sample the source there
# --------------------------------------------------------------------------
def fold(name, x, y):
    """Map tiling coordinates to the fundamental (mirror) cell."""
    if name in ('mirror', 'square'):
        x, y = np.mod(x, 2.0), np.mod(y, 2.0)
        x, y = np.where(x > 1, 2 - x, x), np.where(y > 1, 2 - y, y)
        if name == 'square':
            x, y = np.maximum(x, y), np.minimum(x, y)
        return x, y
    if name == 'hexagon':
        x, y = np.mod(x, 1.0), np.mod(y, SQRT3)
        best = np.full(x.shape, np.inf)
        dx, dy = np.zeros_like(x), np.zeros_like(y)
        for cx, cy in ((0, 0), (1, 0), (0, SQRT3), (1, SQRT3), (0.5, SQRT3 / 2)):
            d = (x - cx) ** 2 + (y - cy) ** 2
            near = d < best
            best = np.where(near, d, best)
            dx, dy = np.where(near, x - cx, dx), np.where(near, y - cy, dy)
        radius = np.hypot(dx, dy)
        theta = np.mod(np.arctan2(dy, dx), math.pi / 3)
        theta = np.where(theta > math.pi / 6, math.pi / 3 - theta, theta)
        return radius * np.cos(theta), radius * np.sin(theta)
    # triangle: reflect across the three sides until the point is inside
    x, y = np.mod(x, 3.0), np.mod(y, SQRT3)
    sides = ((0.0, 0.0, 0.0, 1.0), (0.0, 0.0, SQRT3 / 2, -0.5), (1.0, 0.0, -SQRT3 / 2, -0.5))
    for _ in range(14):
        for px, py, nx, ny in sides:
            d = np.minimum((x - px) * nx + (y - py) * ny, 0.0)
            x, y = x - 2 * d * nx, y - 2 * d * ny
    return x, y


def tiling_size(name, width):
    period_x, period_y, _ = TILINGS[name]
    return width, max(1, round(width * period_y / period_x))


def tiling_coords(tiling, width, height, row0, row1):
    """Source coordinates (in source tile units) for output rows row0..row1."""
    period_x, period_y, unit = TILINGS[tiling['name']]
    u = ((np.arange(width, dtype=np.float32) + 0.5) / width * period_x)[None, :]
    v = ((np.arange(row0, row1, dtype=np.float32) + 0.5) / height * period_y)[:, None]
    fx, fy = fold(tiling['name'], u + 0 * v, v + 0 * u)
    c, s = math.cos(math.radians(tiling['angle'])), math.sin(math.radians(tiling['angle']))
    return (tiling['ox'] + (fx * c - fy * s) * unit,
            tiling['oy'] + (fx * s + fy * c) * unit)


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


def tile_mask(occupied, tiling):
    period_x, _, unit = TILINGS[tiling['name']]
    width, height = tiling_size(tiling['name'], max(8, round(GRID * period_x * unit)))
    sx, sy = tiling_coords(tiling, width, height, 0, height)
    return occupied[np.floor(sy * GRID).astype(int) % GRID,
                    np.floor(sx * GRID).astype(int) % GRID]


MOSAIC_WEIGHTS = dict(slivers=40, holes=25, density=20, coverage=15)


def score_mosaic(mask):
    """Mirrors cut motifs: reject slivers, holes and uneven density."""
    coverage = max(float(mask.mean()), 1e-6)
    hole = 2 * free_distance(mask).max() / GRID
    blur = ndimage.gaussian_filter(mask.astype(np.float64), GRID * 0.11, mode='wrap')
    labels, count = ndimage.label(np.tile(mask, (2, 2)))
    slivers = 0.0
    if count:
        sizes = ndimage.sum(np.ones_like(labels), labels, range(1, count + 1))
        edge = set(np.unique(np.concatenate([labels[0], labels[-1], labels[:, 0],
                                             labels[:, -1]])))
        inner = [sizes[i] for i in range(count) if (i + 1) not in edge]
        if inner:
            slivers = float(np.mean(np.array(inner) < 28))
    bad = dict(slivers=np.clip(slivers / 0.35, 0, 1.5),
               holes=np.clip((hole - 0.12) / 0.12, 0, 1.5),
               density=np.clip(blur.std() / coverage / 0.36, 0, 1.5),
               coverage=np.clip(abs(coverage - 0.5) / 0.3, 0, 1.5))
    total = 100.0 - sum(MOSAIC_WEIGHTS[k] * float(v) for k, v in bad.items())
    return max(0.0, total), {k: round(float(v), 3) for k, v in bad.items()}


def render_result(result, motifs_by_index, width):
    if result.get('geo'):
        ground = render_geo(result['geo'], width)
        if not result.get('items'):
            return ground
        return render_tile(result['items'], motifs_by_index, ground, width)
    tiling = result.get('tiling')
    if not tiling:
        return render_tile(result['items'], motifs_by_index, result['background'], width,
                           result.get('mesh'), result.get('strokes'),
                           result.get('stroke_color'))
    period_x, _, unit = TILINGS[tiling['name']]
    res = min(TILE_PX, round(width / (period_x * unit)))
    source = render_tile(result['items'], motifs_by_index, result['background'], res,
                         result.get('mesh'))
    return tile_image(source, tiling, width)
