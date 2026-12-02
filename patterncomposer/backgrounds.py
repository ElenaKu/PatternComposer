"""Backgrounds: colours from the motif palette and mesh gradients."""

import math

import numpy as np
from PIL import Image
from scipy import ndimage

from .color import lch_to_rgb, rgb_to_lab


# --------------------------------------------------------------------------
# Backgrounds from the motif palette
# --------------------------------------------------------------------------
def pick_backgrounds(motifs):
    lab = np.concatenate([m.lab_pixels for m in motifs])
    lightness = lab[:, 0]
    chroma = np.hypot(lab[:, 1], lab[:, 2])
    hue = math.degrees(math.atan2((np.sin(np.arctan2(lab[:, 2], lab[:, 1])) * chroma).sum(),
                                  (np.cos(np.arctan2(lab[:, 2], lab[:, 1])) * chroma).sum()))
    colourful = chroma.mean() > 8
    options = [
        ('light', (95.5, 5 if colourful else 2, hue if colourful else 85)),
        ('cream', (91.0, 11, 85)),
        ('muted', (80.0, 17, hue + 180) if colourful else (82.0, 8, 250)),
        ('mid', (62.0, 20, hue + 180) if colourful else (62.0, 8, 250)),
        ('deep', (30.0, 22, hue + 180) if colourful else (30.0, 10, 250)),
        ('dark', (15.0, 9, hue if colourful else 270)),
    ]
    ranked = []
    for name, (l, c, h) in options:
        rgb = lch_to_rgb(l, c, h)
        bg = rgb_to_lab(np.array(rgb, dtype=np.float64))
        # per motif: how much of its rim (mostly) and body melts into this colour
        lost = [0.7 * float(np.mean(np.linalg.norm(m.lab_edge - bg, axis=1) < 20))
                + 0.3 * float(np.mean(np.linalg.norm(m.lab_pixels - bg, axis=1) < 20))
                for m in motifs]
        ranked.append((max(lost), l, name, rgb))
    good = [r for r in ranked if r[0] < 0.35] or [min(ranked)]
    good.sort(key=lambda r: -r[1])          # light -> dark
    if len(good) > 3:                       # keep the widest range of moods
        good = [good[0], good[len(good) // 2], good[-1]]
    return [(name, rgb) for _, _, name, rgb in good]


def _wcag_lum(rgb):
    c = np.asarray(rgb, dtype=np.float64) / 255.0
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return c @ np.array([0.2126, 0.7152, 0.0722])


def _lab_to_rgb(lab):
    return lch_to_rgb(float(lab[0]), float(math.hypot(lab[1], lab[2])),
                      math.degrees(math.atan2(lab[2], lab[1])))


def suggest_backgrounds(motifs, count=5):
    """3-5 background colours worked out from the motifs' colours (Suggest button).

    k-means finds the main colours; candidates come from lightness contrast, a
    muted complementary hue, analogous / split-complementary / triadic hues and
    the motifs' own secondary colours made very pale or very dark. Each is scored
    by WCAG contrast and delta E against the motif colours; near-twins are dropped
    and at least one light and one dark colour is kept.
    """
    lab = np.concatenate([m.lab_pixels for m in motifs])
    if len(lab) > 8000:
        lab = lab[np.random.default_rng(0).choice(len(lab), 8000, replace=False)]
    k = min(5, len(np.unique(lab.round(0), axis=0)))
    centers = lab[np.random.default_rng(1).choice(len(lab), k, replace=False)]
    for _ in range(12):
        label = ((lab[:, None] - centers[None]) ** 2).sum(-1).argmin(1)
        centers = np.array([lab[label == i].mean(0) if (label == i).any() else centers[i]
                            for i in range(k)])
    label = ((lab[:, None] - centers[None]) ** 2).sum(-1).argmin(1)
    weight = np.bincount(label, minlength=k) / len(lab)
    order = weight.argsort()[::-1]
    centers, weight = centers[order], weight[order]
    chroma = np.hypot(centers[:, 1], centers[:, 2])
    hues = np.degrees(np.arctan2(centers[:, 2], centers[:, 1])) % 360
    main = next((i for i in range(k) if chroma[i] > 8), 0)
    hue = float(hues[main])
    light = float((centers[:, 0] * weight).sum()) < 62   # motifs mostly mid / dark
    l_bg, l_alt = (95.0, 20.0) if light else (20.0, 95.0)

    cands = [('Contrast', l_bg, 3, hue), ('Complementary', l_bg, 7, hue + 180),
             ('Complementary', l_alt, 8, hue + 180),
             ('Analogous', l_bg, 6, hue + 30), ('Analogous', l_bg, 6, hue - 30),
             ('Split-complementary', l_bg, 7, hue + 150), ('Split-complementary', l_bg, 7, hue + 210),
             ('Triadic', l_bg, 7, hue + 120), ('Triadic', l_bg, 7, hue + 240)]
    for i in range(1, k):   # the motifs' own secondary colours, much paler or darker
        for l in (l_bg, l_alt):
            cands.append(('From motifs', l, min(chroma[i] * 0.4, 8 if l > 60 else 14), hues[i]))

    motif_lum = np.array([_wcag_lum(_lab_to_rgb(c)) for c in centers])
    scored = []
    for name, l, c, h in cands:
        rgb = lch_to_rgb(l, c, h)
        bl = rgb_to_lab(np.array(rgb, dtype=np.float64))
        de = np.linalg.norm(centers - bl, axis=1)
        lb = _wcag_lum(rgb)
        wc = (np.maximum(lb, motif_lum) + 0.05) / (np.minimum(lb, motif_lum) + 0.05)
        score = (weight * np.minimum(wc, 7)).sum() + 0.6 * min(wc.min(), 4.5) \
            + 0.03 * (weight * np.minimum(de, 60)).sum() + 0.02 * min(de.min(), 30)
        scored.append((score, name, rgb, bl, float((weight * wc).sum())))
    scored.sort(key=lambda s: -s[0])
    out = []
    for s in scored:
        if all(np.linalg.norm(s[3] - o[3]) > 5 for o in out):
            out.append(s)
        if len(out) == count:
            break
    if len({o[3][0] > 60 for o in out}) == 1 and len(out) > 2:
        other = next((s for s in scored if (s[3][0] > 60) != (out[0][3][0] > 60)), None)
        if other:
            out[-1] = other
    return [dict(name=name, hex='#%02x%02x%02x' % rgb, contrast=round(wc, 1))
            for _, name, rgb, _, wc in out]


# --------------------------------------------------------------------------
# Mesh gradient background: soft blobs around the chosen background colour,
# placed on a torus so the gradient repeats seamlessly with the motifs
# --------------------------------------------------------------------------
MESH_FIELD_STEP = 16        # field is evaluated at 1/16 size, then upsampled
MESH_BASE_WEIGHT = 0.2      # how strongly the base tone shows between blobs
MESH_SPREAD = 20            # lightness swing of the deep / light blobs (Lab L)


def mesh_scene(background, seed):
    """Base tone (the background colour) plus a few rotated, elongated blobs."""
    rng = np.random.default_rng(seed)
    # work in CIE LCh so the swing looks equally strong on light and dark colours
    l0, a0, b0 = rgb_to_lab(np.array(background, dtype=np.float64))
    c0, h0 = math.hypot(a0, b0), math.degrees(math.atan2(b0, a0))
    spread = MESH_SPREAD
    mid = float(np.clip(l0, 5 + spread, 97 - spread))   # very light / dark: one side
    shift = rng.uniform(12, 25) * rng.choice([-1, 1])

    def tone(lightness, chroma, hue):
        return np.array(lch_to_rgb(lightness, chroma, hue), np.float32)

    blobs = []
    count = int(rng.integers(4, 7))
    for k in range(count):
        if k % 2 == 0:      # deep tone
            color = tone(mid - spread * rng.uniform(0.85, 1.0), c0 * 1.15 + 4, h0)
        else:               # light tone
            color = tone(mid + spread * rng.uniform(0.85, 1.0), c0 * 0.85 + 2, h0 + shift)
        major = rng.uniform(0.22, 0.42)
        # spread the blob centres over the tile, so no seed ends up flat
        cx, cy = (k + rng.uniform(0.2, 0.8)) / count, rng.random()
        blobs.append(dict(cx=cx, cy=cy, major=major,
                          minor=major * rng.uniform(0.4, 0.8), angle=rng.uniform(0, math.pi),
                          amp=rng.uniform(0.8, 1.0), color=color))
    return np.array(background, np.float32), blobs


def mesh_field(scene, x, y):
    """Colour field on the unit torus: every blob also counts from the 8 copies
    of the tile around it, so the field and its slope match across the edges."""
    base, blobs = scene
    wsum = np.full(x.shape, MESH_BASE_WEIGHT, np.float32)
    acc = wsum[..., None] * base
    for b in blobs:
        ca, sa = math.cos(b['angle']), math.sin(b['angle'])
        w = np.zeros(x.shape, np.float32)
        for ox in (-1, 0, 1):
            for oy in (-1, 0, 1):
                dx, dy = x - b['cx'] + ox, y - b['cy'] + oy
                u = (dx * ca + dy * sa) / b['major']
                v = (-dx * sa + dy * ca) / b['minor']
                w += np.exp(-0.5 * (u * u + v * v)).astype(np.float32)
        w *= b['amp']
        wsum += w
        acc += w[..., None] * b['color']
    return acc / wsum[..., None]


def mesh_background(background, seed, tile_px):
    scene = mesh_scene(background, seed)
    small = max(8, math.ceil(tile_px / MESH_FIELD_STEP))
    px, py = np.meshgrid((np.arange(small, dtype=np.float32) + 0.5) / small,
                         (np.arange(small, dtype=np.float32) + 0.5) / small)
    field = mesh_field(scene, px, py)
    rng = np.random.default_rng(seed + 1)
    out = np.empty((tile_px, tile_px, 3), np.uint8)
    for ch in range(3):
        full = ndimage.zoom(field[..., ch], tile_px / small, order=3,
                            mode='grid-wrap', grid_mode=True)[:tile_px, :tile_px]
        # dither before rounding to avoid 8-bit banding on long gradients
        noise = rng.random(full.shape, dtype=np.float32) - 0.5
        out[..., ch] = np.clip(np.rint(full + noise), 0, 255)
    return Image.fromarray(out, 'RGB')
