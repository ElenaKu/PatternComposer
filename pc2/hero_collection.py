"""Collections: one hero print + coordinates / blenders in the same palette.
The motif pieces reuse the layout builders; the geometric pieces (argyle,
harlequin, chevron, stripe, gingham, spot) are drawn from palette colours.
"""

import math

import numpy as np
from PIL import Image, ImageDraw

from .colour import lch_to_rgb, rgb_to_lab


# hero layouts, one per collection in turn ("More" gives the next one)
HERO_KINDS = ('ogee', 'dense', 'halfdrop', 'diamond', 'scale', 'airy')
HERO_LABELS = {'ogee': 'ogee lattice', 'dense': 'allover', 'halfdrop': 'half drop',
               'diamond': 'diamond lattice', 'scale': 'scale lattice', 'airy': 'airy'}
# coordinates in turn: geometric / stripe / check piece of every collection
GEO_KINDS = ('argyle', 'harlequin', 'chevron', 'scales', 'honeycomb', 'wave', 'basket',
             'golden dots', 'paisley')
STRIPE_KINDS = ('motif row', 'wide', 'ticking', 'awning')
CHECK_KINDS = ('motif spot', 'silhouette check', 'gingham', 'spot')
BLENDER_KINDS = ('tossed', 'tone on tone')
# the coordinates made of the motifs themselves (the others are drawn shapes)
MOTIF_KINDS = ('motif row', 'motif spot', 'silhouette check', 'tossed', 'tone on tone')
# every coordinate slot and its kinds, in the order "next" goes through them
SLOT_KINDS = {'blender': BLENDER_KINDS, 'geometric': GEO_KINDS, 'stripe': STRIPE_KINDS,
              'check': CHECK_KINDS}
# board order: hero (2 x 2), four 1 x 1 coordinates, trailing (4 x 1)
PIECES = ('hero', 'blender', 'geometric', 'stripe', 'check', 'trailing', 'lines', 'fills')
PIECE_LABELS = {'hero': 'Hero', 'blender': 'Blender', 'geometric': 'Geometric',
                'stripe': 'Stripe', 'check': 'Check', 'trailing': 'Trailing',
                'lines': 'Line art', 'fills': 'Fills only'}
BOARD_UNIT = 600            # px of one board cell in the saved collection board


def melts(motifs, rgb):
    """Worst share of a motif (mostly its rim) that melts into this colour."""
    bg = rgb_to_lab(np.array(rgb, dtype=np.float64))
    return max(0.7 * float(np.mean(np.linalg.norm(m.lab_edge - bg, axis=1) < 20))
               + 0.3 * float(np.mean(np.linalg.norm(m.lab_pixels - bg, axis=1) < 20))
               for m in motifs)


def lab_to_lch(lab):
    return (float(lab[0]), float(math.hypot(lab[1], lab[2])),
            float(math.degrees(math.atan2(lab[2], lab[1])) % 360))


def hue_gap(a, b):
    return abs((a - b + 180) % 360 - 180)


def collection_palette(motifs, backgrounds):
    """Five colours every piece of the collection is made from:
    light (ground of the blenders), tint (ground of the hero, a soft tone of
    the main colour), main, dark and accent - the motifs' own inks."""
    rng = np.random.default_rng(7)
    # every motif counts the same, however large it is drawn
    lab = np.concatenate([m.lab_pixels[rng.choice(len(m.lab_pixels), 1500)]
                          for m in motifs])
    k = min(6, len(lab))
    centres = lab[np.argsort(lab[:, 0])[np.linspace(0, len(lab) - 1, k).astype(int)]]
    for _ in range(14):                                 # small k-means in Lab
        label = np.argmin(((lab[:, None, :] - centres[None]) ** 2).sum(-1), axis=1)
        centres = np.array([lab[label == i].mean(axis=0) if (label == i).any()
                            else centres[i] for i in range(k)])
    weight = np.bincount(label, minlength=k) / len(lab)
    inks = [(w, lab_to_lch(c)) for w, c in zip(weight, centres) if w >= 0.03] \
        or [(1.0, lab_to_lch(lab.mean(axis=0)))]
    middle = [ink for ink in inks if 28 <= ink[1][0] <= 82 and ink[1][1] >= 6] or inks
    # main: the strongest hue family (several greens of a leaf count together)
    family = lambda c: sum(w for w, o in inks if o[1] >= 6 and hue_gap(o[2], c[2]) < 35)
    main = max(middle, key=lambda ink: (family(ink[1]), ink[0]))[1]
    # dark: a deep tone of the main hue family (dark green leaves, not brown berries)
    kin = [ink[1] for ink in inks if hue_gap(ink[1][2], main[2]) < 35] or [main]
    darkest = min(kin, key=lambda c: c[0])
    dark = (max(14.0, min(darkest[0], main[0] - 30)), min(max(darkest[1], 12.0), 28.0),
            main[2])
    others = [ink[1] for ink in inks if ink[1][1] > 18 and hue_gap(ink[1][2], main[2]) > 40]
    if others:
        accent = max(others, key=lambda c: c[1])
    else:                       # one-colour motifs: a deeper, warmer tone of main
        accent = (max(25.0, main[0] - 18), max(main[1], 30.0), (main[2] + 25) % 360)
    # light: a warm cream, unless the motifs melt into it
    light = lch_to_rgb(93, 9, 88)
    if melts(motifs, light) >= 0.35:
        light = backgrounds[0][1]
    # hero ground: a soft tone of the main colour that the motifs still read on
    tint = None
    for l in (74, 66, 82, 58, 88):
        rgb = lch_to_rgb(l, min(main[1] * 0.45, 16), main[2])
        if melts(motifs, rgb) < 0.35:
            tint = rgb
            break
    if tint is None:
        tint = backgrounds[len(backgrounds) // 2][1] if len(backgrounds) > 1 \
            else lch_to_rgb(70, min(main[1] * 0.45, 16), main[2])
    return dict(light=tuple(light), tint=tuple(tint), main=lch_to_rgb(*main),
                dark=lch_to_rgb(*dark), accent=lch_to_rgb(*accent))


def mix(a, b, t):
    return tuple(int(round(x + (y - x) * t)) for x, y in zip(a, b))


def geo_spec(piece, kind, palette, scale=1.0):
    """A geometric coordinate: integer repeats per tile, so it is seamless.
    m: cells across the tile, n: cells down; colours from the palette."""
    p = palette
    s = lambda count: max(2, int(round(count / scale)))
    if kind == 'argyle':                # harlequin diamonds + thin overstripes
        m = s(4)
        return dict(kind=kind, m=m, n=round(m * 1.6), colors=[p['dark'], p['tint']],
                    line=p['light'], width=0.05)
    if kind == 'harlequin':
        m = s(4)
        return dict(kind=kind, m=m, n=round(m * 1.4), colors=[p['main'], p['light']])
    if kind == 'chevron':
        m = s(4)
        return dict(kind=kind, m=m, n=m, colors=[p['main'], p['light']])
    if kind == 'wide':                  # broad stripe + narrow light stripe
        return dict(kind='stripe', m=s(10), n=1, bands=[(0.74, p['main']), (0.26, p['light'])])
    if kind == 'ticking':               # light ground, a dark stripe with pinstripes
        return dict(kind='stripe', m=s(8), n=1,
                    bands=[(0.46, p['light']), (0.08, p['dark']), (0.06, p['light']),
                           (0.26, p['dark']), (0.06, p['light']), (0.08, p['dark'])])
    if kind == 'awning':                # equal stripes + an accent pinstripe
        return dict(kind='stripe', m=s(6), n=1,
                    bands=[(0.44, p['tint']), (0.06, p['light']), (0.44, p['main']),
                           (0.06, p['accent'])])
    if kind == 'gingham':
        m = s(8)
        return dict(kind=kind, m=m, n=m,
                    colors=[p['light'], mix(p['light'], p['main'], 0.5), p['main']])
    if kind == 'checker':               # ground of the silhouette check (2 x 2 squares a cell)
        m = s(3)
        return dict(kind='checker', m=m, n=m, colors=[p['light'], p['main']])
    if kind == 'scales':                # fish scales: outlined circles, lower rows on top
        m = s(6)
        return dict(kind=kind, m=m, n=m, colors=[p['tint'], p['dark']], width=0.07)
    if kind == 'honeycomb':             # hexagon outlines (cells 1 : 1.73)
        m = s(6)
        return dict(kind=kind, m=m, n=max(2, round(m / math.sqrt(3))),
                    colors=[p['light'], p['main']], width=0.07)
    if kind == 'wave':
        m = s(3)
        return dict(kind=kind, m=m, n=s(5), colors=[p['main'], p['light']], amplitude=0.16)
    if kind == 'basket':                # basket weave: 2 x 2 blocks of stripes, turned
        m = s(4)
        return dict(kind=kind, m=m, n=m, colors=[p['tint'], p['main'], p['light']])
    if kind == 'golden dots':           # dots at sizes 1, 0.618, 0.382
        m = s(5)
        return dict(kind=kind, m=m, n=m, colors=[p['light'], p['main'], p['accent'], p['dark']],
                    radius=0.2)
    if kind == 'paisley':               # teardrops (boteh) on a half drop
        m = s(4)
        return dict(kind=kind, m=m, n=m, colors=[p['light'], p['main'], p['accent']])
    m = s(7)                            # spot: half-drop dots
    return dict(kind='spot', m=m, n=m, colors=[p['light'], p['accent']], radius=0.16)


def boteh(points=60):
    """A paisley teardrop with a curled tip, in a unit cell (x, y in 0..1)."""
    out = []
    for i in range(points):
        t = 2 * math.pi * i / points
        x = 0.5 + 0.26 * math.sin(t) * math.sin(t / 2) ** 1.4
        y = 0.62 - 0.40 * math.cos(t) * 0.9
        x += 0.22 * ((0.62 - y) / 0.4) ** 2 if y < 0.62 else 0.0   # the tip curls right
        out.append((x - 0.06, y))
    return out


def geo_cell(spec, cw, ch):
    """One repeat cell as an RGB array (cw x ch px, already antialiased)."""
    ss = 4 if cw * ch < 250000 else 2
    w, h = cw * ss, ch * ss
    u = (np.arange(w, dtype=np.float32) + 0.5) / w
    v = (np.arange(h, dtype=np.float32) + 0.5) / h
    U, V = np.meshgrid(u, v)
    kind = spec['kind']
    if kind == 'stripe':
        edges = np.cumsum([f for f, _ in spec['bands']])
        edges = edges / edges[-1]
        index = np.searchsorted(edges, U, side='right').clip(0, len(edges) - 1)
        colors = [c for _, c in spec['bands']]
    elif kind in ('argyle', 'harlequin'):
        index = ((np.abs(U - 0.5) + np.abs(V - 0.5)) >= 0.5).astype(int)
        colors = list(spec['colors'])
        if kind == 'argyle':            # lines along the cell diagonals
            t, r = np.abs(U - V), np.abs(U + V - 1)
            dt, dr = np.minimum(t, 1 - t), np.minimum(r, 1 - r)
            px = w * h / math.hypot(w, h)
            line = np.minimum(dt, dr) * px < spec['width'] * w / 2
            index = np.where(line, 2, index)
            colors.append(spec['line'])
    elif kind == 'chevron':
        index = (np.floor((V + 0.5 * np.abs(2 * U - 1)) * 2) % 2).astype(int)
        colors = list(spec['colors'])
    elif kind == 'gingham':
        index = (U < 0.5).astype(int) + (V < 0.5).astype(int)
        colors = list(spec['colors'])
    elif kind == 'checker':
        index = ((U < 0.5) ^ (V < 0.5)).astype(int)
        colors = list(spec['colors'])
    elif kind == 'scales':
        index = np.zeros(U.shape, int)
        top = np.full(U.shape, -9.0)
        width = spec['width']
        for cx, cy in ((0.5, 0.0), (0.0, 0.5), (1.0, 0.5), (0.5, 1.0)):
            d = np.hypot(U - cx, (V - cy) * h / w * 1.0)
            inside = (d < 0.5) & (cy > top)
            top = np.where(inside, cy, top)
            index = np.where(inside, (d > 0.5 - width).astype(int), index)
        colors = list(spec['colors'])
    elif kind == 'honeycomb':
        aspect = h / w
        px, py = U, V * aspect
        centres = [(0.5, 0.5), (0, 0), (1, 0), (0, 1), (1, 1), (0.5, -0.5), (0.5, 1.5),
                   (-0.5, 0.5), (1.5, 0.5)]
        ds = np.sort(np.stack([np.hypot(px - cx, py - cy * aspect) for cx, cy in centres]),
                     axis=0)
        index = ((ds[1] - ds[0]) < spec['width']).astype(int)
        colors = list(spec['colors'])
    elif kind == 'wave':
        a = spec['amplitude']
        index = (np.floor((V + a * np.sin(2 * math.pi * U)) * 2) % 2).astype(int)
        colors = list(spec['colors'])
    elif kind == 'basket':
        across = (U < 0.5) == (V < 0.5)
        coord = np.where(across, V, U) % 0.5 * 2
        stripe = np.floor(coord * 3)
        gap = np.abs(coord * 3 - np.round(coord * 3)) < 0.06
        index = np.where(gap, 2, (stripe % 2).astype(int))
        colors = list(spec['colors'])
    elif kind == 'golden dots':
        r = spec['radius']
        index = np.zeros(U.shape, int)
        for (cx, cy), k, c in (((0.5, 0.5), 1.0, 1), ((0.0, 0.0), 0.618, 2),
                               ((1.0, 0.0), 0.618, 2), ((0.0, 1.0), 0.618, 2),
                               ((1.0, 1.0), 0.618, 2), ((0.5, 0.0), 0.382, 3),
                               ((0.5, 1.0), 0.382, 3), ((0.0, 0.5), 0.382, 3),
                               ((1.0, 0.5), 0.382, 3)):
            index = np.where(np.hypot(U - cx, V - cy) < r * k, c, index)
        colors = list(spec['colors'])
    elif kind == 'paisley':
        mask = Image.new('L', (w, h), 0)
        draw = ImageDraw.Draw(mask)
        shape = boteh()
        for ox, oy, flip, value in ((0, 0, False, 1), (0.5, 0.5, True, 2), (-0.5, 0.5, True, 2),
                                    (0.5, -0.5, True, 2), (-0.5, -0.5, True, 2)):
            pts = [((1 - x if flip else x) * 0.7 + 0.15 + ox, y * 0.7 + 0.1 + oy)
                   for x, y in shape]
            draw.polygon([(x * w, y * h) for x, y in pts], fill=value)
        index = np.asarray(mask).astype(int)
        colors = list(spec['colors'])
    else:                               # spot: one dot in the middle, one on the corners
        r = spec['radius']
        d = np.minimum(np.hypot(U - 0.5, V - 0.5),
                       np.hypot(np.minimum(U, 1 - U), np.minimum(V, 1 - V)))
        index = (d < r).astype(int)
        colors = list(spec['colors'])
    rgb = np.array(colors, dtype=np.uint8)[index]
    return np.asarray(Image.fromarray(rgb, 'RGB').resize((cw, ch), Image.BOX))


def render_geo(spec, width):
    m, n = spec['m'], spec['n']
    cw, ch = math.ceil(width / m), math.ceil(width / n)
    if spec['kind'] == 'stripe':        # every row is the same
        ch = max(4, min(ch, 32))
    cell = geo_cell(spec, cw, ch)
    rows = n if spec['kind'] != 'stripe' else math.ceil(width / ch)
    image = Image.fromarray(np.tile(cell, (rows, m, 1)), 'RGB')
    return image.resize((width, width), Image.LANCZOS) if image.size != (width, width) \
        else image


def collection_board(previews, palette, unit=BOARD_UNIT, gap=10):
    """The whole collection on one sheet: hero 2 x 2, four coordinates,
    trailing across the bottom, palette chips below (like a design board)."""
    places = {'hero': (0, 0, 2, 2), 'blender': (2, 0, 1, 1), 'geometric': (3, 0, 1, 1),
              'stripe': (2, 1, 1, 1), 'check': (3, 1, 1, 1), 'trailing': (0, 2, 4, 1),
              'lines': (0, 3, 2, 1), 'fills': (2, 3, 2, 1)}
    chip = unit // 4
    width = 4 * unit + 5 * gap
    board_rows = 4 if 'lines' in previews or 'fills' in previews else 3
    sheet = Image.new('RGB', (width, board_rows * unit + (board_rows + 1) * gap + chip + gap),
                      (250, 248, 244))
    for piece, tile in previews.items():
        c, r, cols, rows = places[piece]
        small = tile.resize((unit, unit), Image.LANCZOS)
        area = Image.new('RGB', (cols * unit + (cols - 1) * gap, rows * unit + (rows - 1) * gap))
        for y in range(0, area.height, unit):
            for x in range(0, area.width, unit):
                area.paste(small, (x, y))
        sheet.paste(area, (gap + c * (unit + gap), gap + r * (unit + gap)))
    draw = ImageDraw.Draw(sheet)
    y = board_rows * unit + (board_rows + 1) * gap
    for i, name in enumerate(('light', 'tint', 'main', 'dark', 'accent')):
        x = gap + i * (chip + gap)
        draw.rounded_rectangle((x, y, x + chip, y + chip), radius=chip // 6,
                               fill=tuple(palette[name]), outline=(205, 199, 189))
    return sheet


# --------------------------------------------------------------------------
# Coordinates made of the motifs themselves
# --------------------------------------------------------------------------
def motif_coordinate(kind, motifs, palette, scale, rng, rotation='auto'):
    """(items, geo spec or None, background rgb) of a motif coordinate:
    'motif spot'        the simplest motif small on a half-drop lattice (not a dot)
    'motif row'         columns of small motifs in the wide band of a stripe
    'silhouette check'  a checker, every square with a silhouette in the other colour
    'tone on tone'      silhouettes of all motifs a shade darker than the ground."""
    from .layout import Layout, assign_roles
    from .scatter import build_scatter
    from .structure import equal_size
    simple = min(motifs, key=lambda m: m.complexity)
    layout = Layout('grid')
    p = palette
    s = lambda count: max(2, int(round(count / scale)))
    if kind == 'motif spot':
        m = s(5)
        for c in range(m):
            for r in range(m):
                y = (r + 0.5 + 0.5 * (c % 2)) / m
                layout.add(simple, 'filler', (c + 0.5) / m, y % 1.0,
                           equal_size(simple, 0.34 / m, 0.55 / m), 0, (c + r) % 2 == 1, 0)
        return layout.items, None, p['light']
    if kind == 'motif row':
        m = s(4)
        spec = dict(kind='stripe', m=m, n=1, bands=[(0.30, p['light']), (0.04, p['main']),
                                                    (0.62, p['tint']), (0.04, p['main'])])
        rows = s(5)
        for j in range(m):
            motif = motifs[j % len(motifs)] if len(motifs) <= 3 else simple
            for i in range(rows):
                y = (i + 0.5 + 0.5 * (j % 2)) / rows
                layout.add(motif, 'filler', (j + 0.66) / m, y % 1.0,
                           equal_size(motif, 0.34 / m, min(0.5 / m, 0.8 / rows)), 0,
                           i % 2 == 1, 0)
        return layout.items, spec, p['light']
    if kind == 'silhouette check':
        spec = geo_spec('check', 'checker', palette, scale)
        m = spec['m']
        cell = 0.5 / m
        for i in range(2 * m):
            for j in range(2 * m):
                dark = (i + j) % 2 == 1
                layout.add(simple, 'filler', (j + 0.5) * cell, (i + 0.5) * cell,
                           equal_size(simple, 0.5 * cell, 0.72 * cell), 0, False, 0)
                layout.items[-1]['tint'] = list(p['light'] if dark else p['main'])
        return layout.items, spec, p['light']
    # tone on tone: an airy scatter of every motif, all one shade darker than the ground
    ground = p['light']
    tone = mix(ground, p['main'], 0.2)
    layout = build_scatter(assign_roles(motifs), 'airy', rng, None, scale, rotation)
    for it in layout.items:
        it['tint'] = list(tone)
    return layout.items, None, ground
