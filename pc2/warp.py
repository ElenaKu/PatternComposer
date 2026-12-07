"""Warped lattice: formulas laid over a finished pattern (no AI models).

Seamless warps (the tile still repeats):
  wave     x' = x + a sin(2 pi n y),  y' = y + a sin(2 pi n x); whole periods per
           tile, so the edges still meet
  spiral   inside the disc |z| < R around the tile centre every point turns by
           k ln(r / R): a log-spiral; at r = R the turn is 0, so the tile
           edge is untouched
  droste   inside the disc the ring s R < r < R is repeated inwards, each copy s
           times smaller: r' = R s^frac(log_s(r / R)) (the picture inside itself)

Single picture (not a repeat, saved without the seamless claim):
  disc     a hyperbolic {p, q} kaleidoscope in the Poincare disc (Escher's Circle
           Limit): every point is reflected into one triangle with angles pi/p,
           pi/q, pi/2 (the real axis, the line at angle pi/p and a circle
           orthogonal to the unit circle) and the pattern is sampled there
"""

import math

import numpy as np
from PIL import Image
from scipy import ndimage

WARPS = {
    'wave': dict(a=0.035, n=2),
    'spiral': dict(k=0.9),
    'droste': dict(s=0.42),
}
DISC = dict(p=6, q=4)


def warp_coords(kind, w, h, params):
    """Source pixel coordinates (rows, cols) for every output pixel."""
    y, x = np.mgrid[0:h, 0:w].astype(np.float64)
    if kind == 'wave':
        a, n = params['a'], params['n']
        sx = x + a * w * np.sin(2 * math.pi * n * y / h)
        sy = y + a * h * np.sin(2 * math.pi * n * x / w)
        return sy, sx
    cx, cy, R = w / 2, h / 2, 0.5 * min(w, h) * 0.98
    dx, dy = x - cx, y - cy
    r = np.hypot(dx, dy)
    inside = (r < R) & (r > 0.5)
    if kind == 'spiral':
        turn = np.where(inside, params['k'] * np.log(np.maximum(r, 0.5) / R), 0.0)
        c, s = np.cos(turn), np.sin(turn)
        return cy + dx * s + dy * c, cx + dx * c - dy * s
    # droste
    s = params['s']
    t = np.log(np.maximum(r, 0.5) / R) / math.log(s)        # 0 at R, 1 at s R
    scale = np.where(inside, s ** (t - np.floor(t)) * R / np.maximum(r, 0.5), 1.0)
    return cy + dy * scale, cx + dx * scale


def warp_image(image, warp):
    """The tile with a warp laid over it (sampled seamlessly, wrapping)."""
    pixels = np.asarray(image)
    h, w = pixels.shape[:2]
    rows, cols = warp_coords(warp['kind'], w, h, warp['params'])
    out = np.empty_like(pixels)
    for ch in range(pixels.shape[2]):
        out[..., ch] = ndimage.map_coordinates(pixels[..., ch], [rows, cols], order=1,
                                               mode='grid-wrap')
    return Image.fromarray(out, image.mode)


def disc_circle(p, q):
    """Centre (on the real axis) and radius of the third side of the triangle."""
    a, b = math.pi / p, math.pi / q
    c = math.cos(b) / math.sqrt(math.cos(b) ** 2 - math.sin(a) ** 2)
    return c, math.sqrt(c * c - 1)


def disc_image(tile, width, p=6, q=4, piece=0.3, background=(250, 248, 244)):
    """A hyperbolic {p, q} kaleidoscope of the tile, as one round picture."""
    a = math.pi / p
    c, r = disc_circle(p, q)
    y, x = np.mgrid[0:width, 0:width].astype(np.float64)
    zx, zy = (x + 0.5) / width * 2 - 1, (y + 0.5) / width * 2 - 1
    inside = zx ** 2 + zy ** 2 < 0.995
    ca, sa = math.cos(2 * a), math.sin(2 * a)
    for _ in range(60):
        zy = np.abs(zy)                                 # mirror: the real axis
        over = zy * math.cos(a) - zx * math.sin(a) > 0  # beyond the line at pi / p
        zx, zy = np.where(over, zx * ca + zy * sa, zx), np.where(over, zx * sa - zy * ca, zy)
        d2 = (zx - c) ** 2 + zy ** 2
        inv = d2 < r * r                                # inside the circle: invert
        k = np.where(inv, r * r / np.maximum(d2, 1e-12), 1.0)
        zx, zy = np.where(inv, c + (zx - c) * k, zx), np.where(inv, zy * k, zy)
    # the triangle spans about [0, 1 - (c - r)] on the real axis: sample the tile
    span = max(1e-6, c - r)
    if 'A' in tile.mode:                # transparent: on the background
        flat = Image.new('RGB', tile.size, background)
        flat.paste(tile, mask=tile.split()[-1])
        tile = flat
    pixels = np.asarray(tile.convert('RGB'))
    res = pixels.shape[0]
    rows, cols = (zy / span * piece) * res, (zx / span * piece) * res
    out = np.empty((width, width, 3), np.uint8)
    for ch in range(3):
        out[..., ch] = ndimage.map_coordinates(pixels[..., ch], [rows, cols], order=1,
                                               mode='grid-wrap')
    out[~inside] = background
    return Image.fromarray(out, 'RGB')


def formula(warp):
    p = warp['params']
    if warp['kind'] == 'wave':
        return (f"wave: x' = x + {p['a']} sin(2π·{p['n']}y), y' = y + {p['a']} "
                f"sin(2π·{p['n']}x); whole periods per tile, still seamless")
    if warp['kind'] == 'spiral':
        return (f"spiral: inside the disc every point turns by {p['k']}·ln(r/R); "
                "0 at the disc edge, so the tile edge is untouched, still seamless")
    if warp['kind'] == 'droste':
        return (f"droste: r' = R·{p['s']}^frac(log_{p['s']}(r/R)), the ring repeated "
                f"inwards, each copy {p['s']} the size; outside the disc untouched, still "
                "seamless")
    return (f"disc: hyperbolic {{{p['p']},{p['q']}}} kaleidoscope in the Poincaré disc, "
            f"triangle angles π/{p['p']}, π/{p['q']}, π/2; one picture, "
            "NOT seamless")
