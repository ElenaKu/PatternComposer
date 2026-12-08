"""Mosaic from a picture: the program picks the piece, not the user.

Many pieces (position, size, angle) on every tiling are tried and scored; the
best of each tiling is shown, More gives new pieces. Score for a picture
mosaic (100 minus):
  detail   too little drawing inside the piece (mean lightness gradient)
  colour   too little colour spread (one-colour pieces read as a texture)
  flat     large flat areas (share of pixels with almost no local change)
  axis     a loud spot on a mirror axis or seam: the kaleidoscope "face"
           (how much more the pixels on the cell borders stand out than the rest)
"""

import base64
import functools
import io
import math
import random

import numpy as np
from PIL import Image
from scipy import ndimage

from .colour import rgb_to_lab
from .config import TILINGS
from .mosaic import fold, tile_image, tiling_size

PICTURE_PX = 1536
PICTURE_WEIGHTS = dict(detail=25, colour=20, flat=25, axis=30)
PIECE_SIZES = (0.16, 0.55)      # piece unit, share of the picture side


def load_source(data_url):
    """The picture as a square RGB image (centre crop, at most PICTURE_PX)."""
    data = base64.b64decode(data_url.split(',', 1)[-1])
    image = Image.open(io.BytesIO(data)).convert('RGB')
    side = min(image.size)
    left, top = (image.width - side) // 2, (image.height - side) // 2
    image = image.crop((left, top, left + side, top + side))
    if side > PICTURE_PX:
        image = image.resize((PICTURE_PX, PICTURE_PX), Image.LANCZOS)
    return image


@functools.lru_cache(maxsize=None)
def domain_points(name):
    """Corners of the box the fundamental cell fills (tiling units)."""
    period_x, period_y, _ = TILINGS[name]
    u, v = np.meshgrid(np.linspace(0, period_x, 120, endpoint=False),
                       np.linspace(0, period_y, 120, endpoint=False))
    fx, fy, _ = fold(name, u, v)
    return ((float(fx.min()), float(fy.min())), (float(fx.max()), float(fy.min())),
            (float(fx.min()), float(fy.max())), (float(fx.max()), float(fy.max())))


def random_piece(name, rng, angles):
    """A piece that lies inside the picture: tiling dict with its own unit."""
    unit = rng.uniform(*PIECE_SIZES)
    angle = rng.choice(angles)
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    xs = [(x * c - y * s) * unit for x, y in domain_points(name)]
    ys = [(x * s + y * c) * unit for x, y in domain_points(name)]
    span = max(max(xs) - min(xs), max(ys) - min(ys))
    if span >= 0.98:                    # too large to fit: shrink it
        unit *= 0.9 / span
    return random_piece_fixed(name, rng, angle, unit)


def random_piece_fixed(name, rng, angle, unit):
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    xs = [(x * c - y * s) * unit for x, y in domain_points(name)]
    ys = [(x * s + y * c) * unit for x, y in domain_points(name)]
    ox = rng.uniform(-min(xs) + 0.01, max(-min(xs) + 0.01, 0.99 - max(xs)))
    oy = rng.uniform(-min(ys) + 0.01, max(-min(ys) + 0.01, 0.99 - max(ys)))
    return dict(name=name, ox=ox, oy=oy, angle=angle, unit=unit, picture=True)


def picture_tile(picture, tiling, width):
    """The mosaic tile (width px wide) cut from the picture."""
    period_x, _, _ = TILINGS[tiling['name']]
    res = int(min(4096, max(256, round(width / (period_x * tiling['unit'])))))
    source = picture if picture.width == res else picture.resize((res, res), Image.LANCZOS)
    return tile_image(source, tiling, width)


def score_picture(picture_small, tiling, width=144):
    """(score, detail) of one picture mosaic, measured on a small tile."""
    tile = np.asarray(picture_tile(picture_small, tiling, width).convert('RGB'), np.float64)
    lab = rgb_to_lab(tile)
    L = lab[..., 0]
    gy, gx = np.gradient(L)
    gradient = float(np.hypot(gx, gy).mean())
    spread = float(np.hypot(lab[..., 1].std(), lab[..., 2].std()))
    local = ndimage.generic_filter(L, np.std, size=3, mode='wrap') if width <= 96 else \
        np.sqrt(np.maximum(ndimage.uniform_filter(L ** 2, 3, mode='wrap')
                           - ndimage.uniform_filter(L, 3, mode='wrap') ** 2, 0))
    flat = float((local < 1.5).mean())
    # cell borders: where neighbouring pixels belong to different copies
    w, h = tiling_size(tiling['name'], width)
    period_x, period_y, _ = TILINGS[tiling['name']]
    u = ((np.arange(w) + 0.5) / w * period_x)[None, :] + np.zeros((h, 1))
    v = ((np.arange(h) + 0.5) / h * period_y)[:, None] + np.zeros((1, w))
    copy = fold(tiling['name'], u, v)[2]
    border = (copy != np.roll(copy, -1, 0)) | (copy != np.roll(copy, -1, 1))
    loud = np.linalg.norm(lab - lab.reshape(-1, 3).mean(axis=0), axis=2)
    ratio = float(loud[border].mean() / max(loud.mean(), 1e-6)) if border.any() else 1.0
    bad = dict(detail=np.clip((7.0 - gradient) / 7.0, 0, 1.5),
               colour=np.clip((14.0 - spread) / 14.0, 0, 1.5),
               flat=np.clip((flat - 0.3) / 0.4, 0, 1.5),
               axis=np.clip((ratio - 1.25) / 0.6, 0, 1.5))
    total = 100.0 - sum(PICTURE_WEIGHTS[k] * float(v) for k, v in bad.items())
    return max(0.0, total), {k: round(float(v), 3) for k, v in bad.items()}


def describe_picture(result):
    t = result['tiling']
    d = result.get('detail') or {}
    lost = sorted(((PICTURE_WEIGHTS[k] * v, k) for k, v in d.items()), reverse=True)
    lost = ''.join(f' - {k} {p:.1f}' for p, k in lost if p >= 0.5)
    return [f"Mosaic from your picture ({t['name']}): a piece {t['unit']:.2f} of the picture "
            f"side at ({t['ox']:.2f}, {t['oy']:.2f}), turned {t['angle']}°, picked from "
            f"{result.get('tried', 0)} pieces",
            f"Score {result['score']:.0f} = 100{lost} (detail inside the piece, colour "
            "spread, flat areas, loud spot on a mirror axis / seam)"]


def best_pieces(picture, angles, per_tiling=14, rng=None):
    """[(score, detail, tiling)] best first, the winner of every tiling first."""
    rng = rng or random.Random()
    small = picture.resize((512, 512), Image.LANCZOS)
    groups = []
    for name in TILINGS:
        group = []
        for _ in range(per_tiling):
            tiling = random_piece(name, rng, angles)
            score, detail = score_picture(small, tiling)
            group.append((score, detail, tiling))
        groups.append(sorted(group, key=lambda c: -c[0]))
    order = []
    for place in (0, 1):
        order += sorted((g[place] for g in groups if len(g) > place), key=lambda c: -c[0])
    return order, per_tiling * len(TILINGS)
