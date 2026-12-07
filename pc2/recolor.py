"""Recolouring a motif set with a palette (OKLCH / OKLab).

The old rule mapped every motif colour to one palette colour by lightness
rank: hue was ignored, and 50 shades collapsed onto 3-4 flat colours. Here:

1. every motif colour gets its paint share (rendered pixels, every motif
   counts the same);
2. the colours are split into as many groups as the palette has colours,
   by lightness and hue together;
3. the groups go to the palette colours by lightness rank (light stays
   light), so every palette colour is used;
4. the shades inside a group stay lighter and darker, more and less vivid
   steps around that palette colour;
5. a group that would melt into the background is moved away from it.
"""

import math

import numpy as np

NEUTRAL_C = 0.035           # OKLCH chroma below this: a neutral (black, grey, cream)
MIN_CONTRAST = 0.14         # OKLab lightness distance from the background


def hex_rgb(h):
    h = h.lstrip('#')
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _lin(c):
    c = c / 255.0
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def _gamma(c):
    c = np.clip(c, 0, 1)
    return np.where(c <= 0.0031308, 12.92 * c, 1.055 * c ** (1 / 2.4) - 0.055) * 255


def rgb_to_oklch(rgb):
    r, g, b = _lin(np.asarray(rgb, float))
    l = 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b
    m = 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b
    s = 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b
    l, m, s = np.cbrt(l), np.cbrt(m), np.cbrt(s)
    L = 0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s
    a = 1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s
    bb = 0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s
    return float(L), float(math.hypot(a, bb)), float(math.degrees(math.atan2(bb, a)) % 360)


def oklch_to_hex(L, C, H):
    """OKLCH -> sRGB hex; chroma is reduced until the colour fits in sRGB."""
    for _ in range(24):
        a, b = C * math.cos(math.radians(H)), C * math.sin(math.radians(H))
        l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3
        m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3
        s = (L - 0.0894841775 * a - 1.2914855480 * b) ** 3
        rgb = np.array([4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
                        -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
                        -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s])
        if (rgb >= -0.001).all() and (rgb <= 1.001).all():
            break
        C *= 0.85
    out = _gamma(rgb)
    return '#%02x%02x%02x' % tuple(int(round(v)) for v in out)


def hue_gap(a, b):
    return abs((a - b + 180) % 360 - 180)


def _oklab(lch):
    L, C, H = lch
    return np.array([L, C * math.cos(math.radians(H)), C * math.sin(math.radians(H))])


def colour_groups(colours, shares, k):
    """k groups of motif colours by OKLab distance (lightness counts 1.5x),
    weighted by paint share: k-means from spread-out starts. Returns lists
    of hex, every list one group."""
    lch = {c: rgb_to_oklch(hex_rgb(c)) for c in colours}
    pts = np.array([_oklab(lch[c]) * (1.5, 1, 1) for c in colours])
    w = np.array([max(shares.get(c, 0.0), 1e-4) for c in colours])
    k = max(1, min(k, len(colours)))
    centres = [pts[int(np.argmax(w))]]
    for _ in range(k - 1):
        d = np.min([((pts - c) ** 2).sum(1) for c in centres], axis=0) * np.sqrt(w)
        centres.append(pts[int(np.argmax(d))])
    centres = np.array(centres)
    for _ in range(20):
        label = ((pts[:, None] - centres[None]) ** 2).sum(2).argmin(1)
        for j in range(k):
            if (label == j).any():
                centres[j] = np.average(pts[label == j], axis=0, weights=w[label == j])
    return [[c for c, l in zip(colours, label) if l == j] for j in range(k) if (label == j).any()]


def family_mapping(colours, shares, palette, background=None):
    """{motif colour: new colour}.

    The motif colours are split into as many groups as the palette has
    colours (by OKLab: lightness and hue); the groups go to the palette
    colours by lightness rank, so the drawing keeps its light-to-dark
    structure and every palette colour is used. Inside a group the shades
    stay lighter / darker, more / less vivid steps around its palette colour
    instead of all collapsing onto it. A group too close to the background
    is moved away from it in lightness."""
    if not colours or not palette:
        return {}
    lch = {c: rgb_to_oklch(hex_rgb(c)) for c in colours}
    groups = colour_groups(colours, shares, len(palette))
    info = []
    for g in groups:
        w = np.array([max(shares.get(c, 0.0), 1e-4) for c in g])
        lab = np.average([_oklab(lch[c]) for c in g], axis=0, weights=w)
        info.append(dict(members=g, L=float(lab[0]), C=float(math.hypot(lab[1], lab[2])),
                         H=math.degrees(math.atan2(lab[2], lab[1])) % 360))
    plch = {c: rgb_to_oklch(hex_rgb(c)) for c in palette}
    by_light = sorted(palette, key=lambda c: plch[c][0])
    order = sorted(range(len(info)), key=lambda i: info[i]['L'])
    n, m = len(info), len(by_light)
    bg = rgb_to_oklch(hex_rgb(background)) if background else None
    mapping = {}
    for rank, i in enumerate(order):
        f = info[i]
        target = by_light[round(rank * (m - 1) / max(n - 1, 1))] if n > 1 else by_light[m // 2]
        tL, tC, tH = plch[target]
        shift = 0.0
        if bg is not None and abs(tL - bg[0]) < MIN_CONTRAST:
            shift = (MIN_CONTRAST - abs(tL - bg[0])) * (1 if tL >= bg[0] else -1)
            if not 0.05 < tL + shift < 0.97:
                shift = -shift * 2
        for c in f['members']:
            L, C, H = lch[c]
            nL = float(np.clip(tL + shift + 0.7 * (L - f['L']), 0.04, 0.98))
            if tC < NEUTRAL_C:
                nC = tC
            else:
                nC = float(np.clip(tC * math.sqrt(max(C, 0.005) / max(f['C'], 0.02)), 0, tC * 1.3))
            dh = (H - f['H'] + 180) % 360 - 180 if C >= NEUTRAL_C else 0.0
            mapping[c] = oklch_to_hex(nL, nC, (tH + 0.15 * dh) % 360)
    return mapping


def colour_shares(motifs, render, normalize):
    """Paint share of every colour over the motifs (each motif counts the
    same): the motif is rendered small and every pixel goes to the nearest of
    its own colours. render(motif) -> RGBA PIL image or None."""
    totals = {}
    for m in motifs:
        cached = getattr(m, '_shares', None)
        if cached is None:
            cached = {}
            own = [c for c in (normalize(x) for x in m.colors) if c]
            image = render(m) if own else None
            if image is not None:
                px = np.asarray(image.convert('RGBA'), float).reshape(-1, 4)
                px = px[px[:, 3] > 128][:, :3]
                if len(px):
                    ref = np.array([hex_rgb(c) for c in own], float)
                    near = ((px[:, None] - ref[None]) ** 2).sum(-1).argmin(1)
                    counts = np.bincount(near, minlength=len(own)) / len(px)
                    cached = {c: float(v) for c, v in zip(own, counts)}
            if not cached and own:
                cached = {c: 1.0 / len(own) for c in own}
            m._shares = cached
        for c, v in cached.items():
            totals[c] = totals.get(c, 0.0) + v
    total = sum(totals.values()) or 1.0
    return {c: v / total for c, v in totals.items()}


def image_palette(image, count=6):
    """5-7 main colours of a picture with their shares and roles: the largest
    is the background (60), the next ones main colours (30), the last a small
    vivid one the accent (10)."""
    image = image.convert('RGB')
    image.thumbnail((240, 240))
    from PIL import Image
    quant = image.quantize(colors=count + 10, method=Image.Quantize.FASTOCTREE)
    pal = quant.getpalette()
    groups = []
    for n, index in sorted(quant.getcolors(), reverse=True):
        rgb = tuple(pal[index * 3:index * 3 + 3])
        lch = rgb_to_oklch(rgb)
        for g in groups:
            gl = g['lch']
            if abs(gl[0] - lch[0]) < 0.06 and (hue_gap(gl[2], lch[2]) < 18 or
                                              max(gl[1], lch[1]) < NEUTRAL_C) \
                    and abs(gl[1] - lch[1]) < 0.05:
                g['count'] += n
                break
        else:
            groups.append(dict(rgb=rgb, count=n, lch=lch))
    groups.sort(key=lambda g: -g['count'])
    every = sum(g['count'] for g in groups) or 1
    # edge pixels and noise: tiny dull groups go, a tiny vivid spot stays (accent)
    groups = [g for g in groups if g['count'] / every >= 0.015
              or (g['lch'][1] >= 0.1 and g['count'] / every >= 0.002)][:count]
    total = sum(g['count'] for g in groups) or 1
    out = []
    for i, g in enumerate(groups):
        out.append(dict(hex='#%02x%02x%02x' % g['rgb'], share=round(g['count'] / total, 3),
                        role='background' if i == 0 else 'main'))
    vivid = [o for o in out[1:] if rgb_to_oklch(hex_rgb(o['hex']))[1] >= 0.06]
    if vivid:
        small = min(vivid, key=lambda o: o['share'] - rgb_to_oklch(hex_rgb(o['hex']))[1])
        small['role'] = 'accent'
    return out


# --------------------------------------------------------------------------
# SVG colours (PatternComposer 2 colorways)
# --------------------------------------------------------------------------
import re  # noqa: E402

COLOUR_ATTRS = ('fill', 'stroke', 'stop-color', 'flood-color')
_STYLE_COLOUR = re.compile(r'(fill|stroke|stop-color|flood-color)\s*:\s*([^;]+)')


def normalize(value):
    """'#abc' / '#aabbcc' / 'rgb(1, 2, 3)' -> '#aabbcc'; anything else None."""
    value = (value or '').strip().lower()
    if re.fullmatch(r'#[0-9a-f]{3}', value):
        return '#' + ''.join(ch * 2 for ch in value[1:])
    if re.fullmatch(r'#[0-9a-f]{6}', value):
        return value
    match = re.fullmatch(r'rgb\(\s*([\d.]+%?)\s*,\s*([\d.]+%?)\s*,\s*([\d.]+%?)\s*\)', value)
    if match:
        channels = [round(float(p.rstrip('%')) * (2.55 if p.endswith('%') else 1))
                    for p in match.groups()]
        return '#%02x%02x%02x' % tuple(max(0, min(255, c)) for c in channels)
    return {'black': '#000000', 'white': '#ffffff'}.get(value)


def svg_colours(root):
    """Every colour painted in an SVG tree (attributes and style)."""
    found = set()
    for element in root.iter():
        for attr in COLOUR_ATTRS:
            c = normalize(element.get(attr))
            if c:
                found.add(c)
        for _, value in _STYLE_COLOUR.findall(element.get('style') or ''):
            c = normalize(value)
            if c:
                found.add(c)
    return sorted(found)


def map_colours(root, mapping):
    """Repaint an SVG tree: every colour found in mapping gets its new colour."""
    def swap(value):
        c = normalize(value)
        return mapping.get(c, value) if c else value
    for element in root.iter():
        for attr in COLOUR_ATTRS:
            if element.get(attr):
                element.set(attr, swap(element.get(attr)))
        style = element.get('style')
        if style:
            element.set('style', _STYLE_COLOUR.sub(
                lambda m: f'{m.group(1)}:{swap(m.group(2))}', style))


def pixel_shares(image, colours):
    """Paint share of each of the colours in an RGBA picture (nearest colour)."""
    px = np.asarray(image.convert('RGBA'), float).reshape(-1, 4)
    px = px[px[:, 3] > 128][:, :3]
    if not len(px) or not colours:
        return {c: 1.0 / max(len(colours), 1) for c in colours}
    ref = np.array([hex_rgb(c) for c in colours], float)
    near = ((px[:, None] - ref[None]) ** 2).sum(-1).argmin(1)
    counts = np.bincount(near, minlength=len(colours)) / len(px)
    return {c: float(v) for c, v in zip(colours, counts)}


def shifted(colours, shares, hue=0.0, chroma=1.0, invert=False):
    """{colour: new colour} keeping every shade: hues turned by `hue` degrees,
    chroma times `chroma`, lightness turned upside down with invert. Returns
    (mapping, background): a background in the main hue, light (dark when
    inverted)."""
    mapping = {}
    for c in colours:
        L, C, H = rgb_to_oklch(hex_rgb(c))
        if invert:
            L = 1.02 - L
        mapping[c] = oklch_to_hex(float(np.clip(L, 0.04, 0.98)), C * chroma, (H + hue) % 360)
    vivid = [c for c in colours if rgb_to_oklch(hex_rgb(c))[1] >= NEUTRAL_C]
    main = max(vivid or colours, key=lambda c: shares.get(c, 0.0))
    _, _, H = rgb_to_oklch(hex_rgb(main))
    background = oklch_to_hex(0.20 if invert else 0.955, 0.03 if invert else 0.022,
                              (H + hue) % 360)
    return mapping, background
