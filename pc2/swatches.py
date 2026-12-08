"""Palettes read from a picture of colour swatches, such as a screenshot of
Adobe Color (color.adobe.com/explore): every strip of flat colour blocks side
by side becomes one palette, its blocks left to right.

How: pixels whose 5 x 5 neighbourhood hardly changes (JPEG noise allowed) are
flat; flat pixels of one colour form blocks; blocks that are almost
rectangles, of the same height and touching side by side form a strip; a strip
of 3 to 10 blocks is a palette. The page background (a flat area touching the
picture edge) and small flat bits (letters, icons) are left out. A picture
without strips (a photo) gives one palette of its main colours instead.
"""

import base64
import io

import numpy as np
from PIL import Image
from scipy import ndimage

from .colour import rgb_to_lab
from .recolor import image_palette

MAX_PX = 1000
FLAT = 14               # largest change (0..255, any channel) inside 5 x 5 flat pixels
EDGE = 12               # colour step between neighbours that splits two blocks


def hexc(rgb):
    return '#%02x%02x%02x' % tuple(int(round(v)) for v in rgb)


def load(data_url):
    data = base64.b64decode(data_url.split(',', 1)[-1])
    image = Image.open(io.BytesIO(data)).convert('RGB')
    if max(image.size) > MAX_PX:
        k = MAX_PX / max(image.size)
        image = image.resize((round(image.width * k), round(image.height * k)), Image.LANCZOS)
    return image


def blocks(image):
    """[(x0, y0, x1, y1, area, rgb)] of the flat, nearly rectangular blocks."""
    px = np.asarray(image, np.int16)
    h, w = px.shape[:2]
    spread = (ndimage.maximum_filter(px, size=(5, 5, 1))
              - ndimage.minimum_filter(px, size=(5, 5, 1))).max(axis=2)
    flat = spread <= FLAT
    step_x = np.abs(np.diff(px, axis=1)).max(axis=2) > EDGE
    step_y = np.abs(np.diff(px, axis=0)).max(axis=2) > EDGE
    flat[:, 1:] &= ~step_x
    flat[1:, :] &= ~step_y
    labels, count = ndimage.label(flat)
    out = []
    for n, box in enumerate(ndimage.find_objects(labels), 1):
        if box is None:
            continue
        y0, y1, x0, x1 = box[0].start, box[0].stop, box[1].start, box[1].stop
        region = labels[box] == n
        area = int(region.sum())
        if area < 0.0015 * w * h or (y1 - y0) < 8 or (x1 - x0) < 6:
            continue                    # letters, icons, lines
        if (x1 - x0) > 0.6 * w and (y1 - y0) > 0.6 * h:
            continue                    # the page background (it surrounds the rest)
        if area < 0.8 * (y1 - y0) * (x1 - x0):
            continue                    # not a block (the flat flesh of a photo)
        rgb = px[box][region].mean(axis=0)
        out.append((x0, y0, x1, y1, area, rgb))
    return out


def strips(found, width):
    """Blocks side by side, of one height: [[block, ...]] left to right."""
    parent = list(range(len(found)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    gap = 6 + 0.015 * width
    for i, a in enumerate(found):
        for j, b in enumerate(found):
            if j <= i:
                continue
            ha, hb = a[3] - a[1], b[3] - b[1]
            overlap = min(a[3], b[3]) - max(a[1], b[1])
            near = min(abs(b[0] - a[2]), abs(a[0] - b[2])) <= gap
            if near and overlap >= 0.8 * min(ha, hb) and min(ha, hb) >= 0.75 * max(ha, hb):
                parent[root(j)] = root(i)
    groups = {}
    for i in range(len(found)):
        groups.setdefault(root(i), []).append(found[i])
    out = [sorted(g, key=lambda b: b[0]) for g in groups.values() if 3 <= len(g) <= 10]
    return sorted(out, key=lambda g: (round(g[0][1] / 40), g[0][0]))


def lightness(rgb):
    r, g, b = (v / 255 for v in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def as_entry(colours, name):
    """A colorway palette: one end of the strip (lightest or darkest) is the
    ground, the rest the motif colours, light to dark (the page can change both)."""
    ordered = sorted(colours, key=lightness, reverse=True)
    # the ground: the lightest, or the darkest when that one is calmer (a vivid
    # light green makes a poor ground, a near-black does well)
    chroma = lambda c: float(np.hypot(*rgb_to_lab(np.array(c, float))[1:]))
    bg = ordered[-1] if chroma(ordered[-1]) + 10 < chroma(ordered[0]) else ordered[0]
    rest = [c for c in ordered if c is not bg] or [bg]
    return dict(name=name, kind='palette', on=True, bg=hexc(bg),
                colors=[hexc(c) for c in rest][:8], strip=[hexc(c) for c in colours])


def palettes(data_url, name='picture'):
    """Every swatch strip of the picture as a colorway palette."""
    image = load(data_url)
    found = strips(blocks(image), image.width)
    out = []
    for n, strip in enumerate(found[:24], 1):
        label = name if len(found) == 1 else f'{name} {n}'
        out.append(as_entry([b[5] for b in strip], label))
    if not out:                         # a photo: its main colours
        main = image_palette(image, 6)
        out.append(as_entry([tuple(int(f['hex'][i:i + 2], 16) for i in (1, 3, 5))
                             for f in main], name))
        out[0]['photo'] = True
    return out
