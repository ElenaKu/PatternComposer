"""Torus grid helpers
"""

import hashlib
import math
import threading
from collections import OrderedDict

import numpy as np
from scipy import ndimage

from .config import GRID


def wrap_index(mask, cx, cy):
    """Index of the grid cells under a mask centred on (cx, cy), wrapped around
    the tile edges. A mask that does not cross an edge gets plain slices (a view,
    much faster than the wrapped index; the same cells)."""
    h, w = mask.shape
    y0 = (int(round(cy)) - h // 2) % GRID
    x0 = (int(round(cx)) - w // 2) % GRID
    if y0 + h <= GRID and x0 + w <= GRID:
        return slice(y0, y0 + h), slice(x0, x0 + w)
    ys = (np.arange(h) + y0) % GRID
    xs = (np.arange(w) + x0) % GRID
    return np.ix_(ys, xs)


def torus_delta(a, b):
    d = np.abs(np.asarray(a) - np.asarray(b))
    return np.minimum(d, 1.0 - d)


def torus_dist(ax, ay, bx, by):
    dx, dy = abs(ax - bx), abs(ay - by)
    return math.hypot(min(dx, 1 - dx), min(dy, 1 - dy))


_DISTANCES = OrderedDict()       # the last grids asked for -> their distances
_DISTANCES_LOCK = threading.Lock()


def free_distance(occupied):
    """Distance (grid cells) from every free cell to the nearest motif, wrapped.
    The same grid comes back often (a retry after a miss, Botanical trying one
    host after another), so the last answers are remembered."""
    occupied = np.ascontiguousarray(occupied)
    key = (occupied.shape, occupied.dtype.str,
           hashlib.blake2b(occupied.tobytes(), digest_size=16).digest())
    with _DISTANCES_LOCK:
        known = _DISTANCES.get(key)
        if known is not None:
            _DISTANCES.move_to_end(key)
            return known.copy()
    distance = edt_wrapped(occupied)
    with _DISTANCES_LOCK:
        _DISTANCES[key] = distance.copy()
        if len(_DISTANCES) > 64:
            _DISTANCES.popitem(last=False)
    return distance


def edt_wrapped(occupied):
    """free_distance without the memory: first with a narrow wrapped border
    (fast); the result is exact when no distance is longer than the border,
    otherwise again with half the tile."""
    full = min(occupied.shape) // 2
    for pad in (full // 3, full):
        padded = np.pad(~occupied, pad, mode='wrap')
        distance = ndimage.distance_transform_edt(padded)[pad:-pad, pad:-pad]
        if distance.max() <= pad:
            break
    return distance


_BLUR = {}


def wrap_blur(field, sigma=GRID * 0.11):
    """ndimage.gaussian_filter(field, sigma, mode='wrap') on the square tile grid,
    done with one FFT (the same truncated kernel, so the same numbers, faster)."""
    n = field.shape[0]
    key = (n, sigma)
    if key not in _BLUR:
        radius = int(4.0 * sigma + 0.5)
        x = np.arange(-radius, radius + 1)
        k = np.exp(-0.5 * (x / sigma) ** 2)
        k /= k.sum()
        ring = np.zeros(n)
        np.add.at(ring, x % n, k)
        f = np.fft.rfft(ring)
        _BLUR[key] = np.fft.fft(ring)[:, None] * f[None, :]
    return np.fft.irfft2(np.fft.rfft2(field) * _BLUR[key], s=field.shape)
