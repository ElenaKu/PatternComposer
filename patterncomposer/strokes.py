"""Lines under the motifs: lattice frameworks, vines, ribbons."""

import math

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from .color import lch_to_rgb, rgb_to_lab
from .builders import vine_y


# --------------------------------------------------------------------------
# Lines under the motifs: lattice frameworks, vines, ribbons. They are made of
# periodic curves (or drawn with their 8 neighbours), so they stay seamless.
# --------------------------------------------------------------------------
def stroke_paths(spec):
    """[(points N x 2 in tile units, width as a share of the tile, wrap)]."""
    kind, width = spec['kind'], spec.get('width', 0.0045)
    paths = []
    if kind == 'diamond':
        m = spec['m']
        for k in range(-m - 2, 2 * m + 2):
            c = (k + 0.5) / m
            paths.append((np.array([[-0.1, c + 0.1], [1.1, c - 1.1]]), width, False))
            paths.append((np.array([[-0.1, -0.1 - c], [1.1, 1.1 - c]]), width, False))
    elif kind == 'ogee':
        m, q = spec['m'], spec['q']
        y = np.linspace(-0.05, 1.05, 120 * q + 1)
        for j in range(-1, m + 2):
            for sign in (-1, 1):
                x = (j + sign * 0.5 * np.sin(2 * math.pi * q * y)) / m
                paths.append((np.stack([x, y], axis=1), width, False))
    elif kind == 'scale':
        m = spec['m']
        r = 0.5 / m
        t = np.linspace(0, math.pi, 48)
        for j in range(-2, 2 * m + 2):
            for i in range(-1, m + 2):
                cx, cy = (i + 0.5 * (j % 2)) / m, j * r
                paths.append((np.stack([cx + r * np.cos(t), cy + r * np.sin(t)], axis=1),
                              width, False))
    elif kind == 'lines':
        for y in spec['ys']:
            paths.append((np.array([[-0.1, y], [1.1, y]]), width, True))
    elif kind == 'vine':
        x = np.linspace(-0.05, 1.05, 400)
        for vine in spec['vines']:
            paths.append((np.stack([x, vine_y(vine, x)[0]], axis=1), width, True))
        t = np.linspace(0, 1, 20)[:, None]
        for x0, y0, x1, y1, x2, y2 in spec['branches']:
            a, b, c = np.array([x0, y0]), np.array([x1, y1]), np.array([x2, y2])
            curve = (1 - t) ** 2 * a + 2 * (1 - t) * t * b + t ** 2 * c
            paths.append((curve, width * 0.6, True))
    return paths


def render_strokes(canvas, spec, color):
    """Draw the lines antialiased (2x supersampling, or a soft blur at 4096 px)."""
    tile = canvas.width
    ss = 2 if tile <= 2048 else 1
    size, pad = tile * ss, 8 * ss
    mask = Image.new('L', (size + 2 * pad, size + 2 * pad), 0)
    draw = ImageDraw.Draw(mask)
    for points, width, wrap in stroke_paths(spec):
        w = max(1, round(width * size))
        for ox in ((-1, 0, 1) if wrap else (0,)):
            for oy in ((-1, 0, 1) if wrap else (0,)):
                p = (points + (ox, oy)) * size + pad
                lo, hi = p.min(axis=0) - w, p.max(axis=0) + w
                if hi[0] < 0 or hi[1] < 0 or lo[0] > size + 2 * pad or lo[1] > size + 2 * pad:
                    continue
                draw.line([tuple(v) for v in p], fill=255, width=w, joint='curve')
                if wrap:                        # round ends
                    for ex, ey in (p[0], p[-1]):
                        draw.ellipse((ex - w / 2, ey - w / 2, ex + w / 2, ey + w / 2), fill=255)
    if ss > 1:
        mask = mask.resize((tile + 16, tile + 16), Image.LANCZOS)
    else:
        mask = mask.filter(ImageFilter.GaussianBlur(0.9))
    mask = mask.crop((8, 8, 8 + tile, 8 + tile))
    canvas.paste(Image.new('RGB', canvas.size, tuple(color)), (0, 0), mask)


def stroke_color(background, motifs, kind):
    """Line colour: the hue of the motifs, clearly lighter / darker than the
    background (vines a bit stronger than frameworks)."""
    l0 = float(rgb_to_lab(np.array(background, dtype=np.float64))[0])
    lab = np.concatenate([m.lab_pixels for m in motifs]).mean(axis=0)
    chroma, hue = math.hypot(lab[1], lab[2]), math.degrees(math.atan2(lab[2], lab[1]))
    step = 36 if kind == 'vine' else 26
    lightness = l0 - step if l0 > 50 else l0 + step
    return lch_to_rgb(float(np.clip(lightness, 4, 97)), min(chroma * 0.8, 40), hue)
