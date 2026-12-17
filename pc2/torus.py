"""Torus grid helpers
"""

import hashlib
import math
import threading
from collections import OrderedDict

import numpy as np
from scipy import ndimage

from . import fast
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
    distance = fast.torus_edt(occupied) if fast.FAST else grown_distance(occupied)
    if distance is None:
        distance = edt_wrapped(occupied)
    if occupied.dtype == bool and occupied.shape == (GRID, GRID):
        _RECENT.last = (occupied.copy(), distance.copy())
    with _DISTANCES_LOCK:
        _DISTANCES[key] = distance.copy()
        if len(_DISTANCES) > 64:
            _DISTANCES.popitem(last=False)
    return distance


_RECENT = threading.local()     # per thread: the last grid and its distances


def circular_span(hits):
    """(start, length) of the shortest wrapped run of grid rows (or columns)
    holding every True of hits."""
    at = np.nonzero(hits)[0]
    gaps = np.diff(np.append(at, at[0] + len(hits)))
    widest = int(np.argmax(gaps))
    start = int(at[(widest + 1) % len(at)])
    return start, len(hits) - int(gaps[widest]) + 1


def grown_distance(occupied):
    """The distances of a grid that only grew since the last one of this thread
    (a motif added, a hole given up), worked out near the new cells only.

    Distances only shrink when cells are added: new = min(old, distance to the
    added cells). A cell farther than R = the longest old distance from every
    added cell keeps its old value, so the distance to the added cells is only
    needed in their box grown by R, where no wrap-around path can be shorter
    than R (box + 3R within the tile). Same numbers as edt_wrapped (the distance
    is the root of the same whole squared cell steps); None when it does not apply."""
    last = getattr(_RECENT, 'last', None)
    if last is None or occupied.dtype != bool or occupied.shape != (GRID, GRID):
        return None
    before, distance = last
    if (before & ~occupied).any():
        return None                     # not a grown grid
    added = occupied & ~before
    if not added.any():
        return distance.copy()
    reach = int(math.ceil(float(distance.max()))) + 1
    y0, height = circular_span(added.any(axis=1))
    x0, width = circular_span(added.any(axis=0))
    if height + 3 * reach > GRID or width + 3 * reach > GRID:
        return None
    ys = (np.arange(-reach, height + reach) + y0) % GRID
    xs = (np.arange(-reach, width + reach) + x0) % GRID
    window = np.ix_(ys, xs)
    near = ndimage.distance_transform_edt(~added[window])
    distance = distance.copy()
    distance[window] = np.minimum(distance[window], near)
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


def wrap_blur_std(field, sigma=GRID * 0.11):
    """wrap_blur(field).std() without going back from the frequencies: by
    Parseval the spread of the blurred grid is the power of its non-zero
    frequencies (one FFT instead of two; equal to rounding)."""
    n = field.shape[0]
    if (n, sigma) not in _BLUR:
        wrap_blur(np.zeros((n, n)), sigma)
    spectrum = np.fft.rfft2(field) * _BLUR[(n, sigma)]
    power = spectrum.real ** 2 + spectrum.imag ** 2
    power[0, 0] = 0.0                       # the mean
    # the half spectrum: every column but the first (and the last, n even) twice
    last = power.shape[1] - (1 if n % 2 == 0 else 0)
    total = power[:, 0].sum() + 2 * power[:, 1:last].sum() + power[:, last:].sum()
    return math.sqrt(total) / field.size
