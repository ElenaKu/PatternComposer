"""Mosaic under the motifs: a toned-down mosaic as the ground layer and the
motifs composed over it, the large ones on the nodes of the tiling.

  ground   a mosaic of a Dense scatter (any square tiling, mirrored or not),
           painted tone on tone: every pixel of its paint gets one colour,
           TONE of the way from the background to the motifs' mean colour, so
           its contrast is about TONE of the motifs' own contrast
  skeleton the large motifs sit on the turn centres of the tiling (cell corners
           and centres), medium and small ones fill the cells
"""

import numpy as np
from PIL import Image

from .config import GRID, TILINGS
from .layout import Layout, pick_angle
from .mosaic import tile_image
from .render import render_tile
from .scatter import fill_holes

HYBRID_TILINGS = ('mirror', 'square', 'p2', 'p4', 'pg', 'pgg')     # square tiles only
TONE = 0.22


def nodes(name):
    """Turn centres of the tiling in tile units: where the large motifs go."""
    period = TILINGS[name][0]
    cell = 1.0 / period            # one tiling unit
    points = []
    for i in range(int(period)):
        for j in range(int(period)):
            points.append((i * cell, j * cell))
            if name in ('square', 'p4', 'p2', 'mirror'):
                points.append(((i + 0.5) * cell, (j + 0.5) * cell))
    if name in ('pg', 'pgg'):      # glides have no turn centre of order 4: cell centres
        points = [((x + 0.25) % 1.0, (y + 0.25) % 1.0) for x, y in points] + \
                 [((x + 0.75) % 1.0, (y + 0.75) % 1.0) for x, y in points]
    return points


def build_skeleton(roles, name, rng, scale=1.0, rotation='auto'):
    """Large motifs on the nodes, the rest into the cells (widest hole first)."""
    layout = Layout('airy')
    style = dict(layout.params)
    for role in ('hero', 'medium', 'filler'):
        style[role] = min(style[role] * scale, 0.62)
    margin_px = 1
    heroes = roles['hero'] or roles['medium'] or roles['filler']
    points = nodes(name)
    size = min(style['hero'], 0.62 / max(1.0, len(points) ** 0.5))
    for n, (x, y) in enumerate(points):
        motif = heroes[n % len(heroes)]
        for shrink in (1.0, 0.85, 0.7):
            px = max(3, round(size * shrink * GRID))
            angle, flip = pick_angle(motif, rng, rotation), rng.random() < 0.5
            if layout.fits(motif.mask(px, angle, flip, margin_px), x, y):
                layout.add(motif, 'hero', x, y, size * shrink, angle, flip, margin_px)
                break
    small = list(dict.fromkeys(roles['medium'] + roles['filler'])) or heroes
    fill_holes(layout, small, style, rng, rotation, margin_px=margin_px, spread=True)
    layout.note = None
    return layout


def mix(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def ground_image(ground, motifs_by_index, background, width):
    """The toned mosaic ground (RGB on a background, RGBA without one)."""
    source = render_tile(ground['items'], motifs_by_index, None, min(1024, width))
    mosaic = tile_image(source, ground['tiling'], width)
    alpha = np.asarray(mosaic.split()[-1], np.float32) / 255.0
    ink = tuple(ground['ink'])
    if background is None:
        out = np.zeros((width, width, 4), np.uint8)
        out[..., :3] = ink
        out[..., 3] = np.round(alpha * 255 * TONE).astype(np.uint8)
        return Image.fromarray(out, 'RGBA')
    tone = np.array(mix(background, ink, TONE), np.float32)
    base = np.array(background, np.float32)
    out = base + (tone - base) * alpha[..., None]
    return Image.fromarray(np.round(out).astype(np.uint8), 'RGB')

