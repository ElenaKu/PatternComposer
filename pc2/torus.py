"""Torus grid helpers
"""

import math

import numpy as np
from scipy import ndimage

from .config import GRID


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
    """Distance (grid cells) from every free cell to the nearest motif, wrapped.
    First with a narrow wrapped border (fast); the result is exact when no
    distance is longer than the border, otherwise again with half the tile."""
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
