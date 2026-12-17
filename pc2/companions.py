"""Companions matched to the hero: simple patterns picked from the motifs.

Rule: kinship - a companion drawn the way the motifs are drawn, in their
colours and scale.

  family      from the line character of the large motifs (curve 0 ruler-drawn
              .. 1 all curves, body 0 hairline .. 1 solid areas, measured by
              motif_report.shape_numbers): every family has its own curve and
              body (FAMILY_CHARACTER), kinship = 100 * (1 - (CURVE_SHARE *
              |curve difference| + (1 - CURVE_SHARE) * |body difference|)).
              Families under KIN_FLOOR are left out (no tartan check for thin
              curly flowers), the others drawn more often the closer they are.
              (Until Dec 2026 the rule was contrast in shape: round motif ->
              straight lines; TRAIT_TEXT keeps those words for the analysis.)
  colours     the hero pattern's own colours, in its proportions (a colour with
              30 % of the paint in the hero gets 30 % in the stripes)
  scale       the repeat step is 0.618 or 0.382 of the large motif's size
  hand        lines wobble a little and change width (periodic on the tile, so
              still seamless); everything is SVG paths, so still vector

The ground is drawn as SVG in tile units (T x T) inside a group that is
repeated nine times and clipped to the tile.
"""

import io
import math
import random

import numpy as np
from PIL import Image

from .colour import lch_to_rgb, rgb_to_lab
from .analytics import measure

T = 1000.0
GOLDEN = 0.618
# family -> the trait that asks for it (shown under the companion)
FAMILIES = {
    'stripes': 'round', 'check': 'round', 'herringbone': 'round',
    'dots': 'long', 'scales': 'long', 'rings': 'long',
    'rhombuses': 'lacy', 'wide stripes': 'lacy', 'plain stripes': 'lacy',
    'hatching': 'solid', 'thin grid': 'solid', 'speckle': 'solid',
    'waves': 'angular', 'arcs': 'angular', 'soft spots': 'angular',
    'motif dots': 'any',
}
CURVE_SHARE = 0.65          # share of the curve difference in the kinship
KIN_FLOOR = 60              # families less akin than this are not drawn
# family -> (curve 0 straight .. 1 curved, body 0 hairline .. 1 solid areas)
FAMILY_CHARACTER = {
    'stripes': (0.0, 0.55), 'check': (0.0, 0.6), 'herringbone': (0.0, 0.35),
    'dots': (1.0, 0.55), 'scales': (1.0, 0.25), 'rings': (1.0, 0.25),
    'rhombuses': (0.0, 0.9), 'wide stripes': (0.0, 1.0), 'plain stripes': (0.0, 0.8),
    'hatching': (0.0, 0.1), 'thin grid': (0.0, 0.1), 'speckle': (1.0, 0.1),
    'waves': (1.0, 0.3), 'arcs': (1.0, 0.25), 'soft spots': (1.0, 0.85),
}
TRAIT_TEXT = {'round': 'round motif -> straight lines', 'long': 'long, directed motif -> '
              'dots and rings', 'lacy': 'lacy, thin motif -> solid colour areas',
              'solid': 'solid, heavy motif -> fine lines and speckle',
              'angular': 'angular motif -> waves, arcs, soft spots',
              'any': 'an element of the motif itself instead of a dot'}


def lab_to_rgb(lab):
    L, a, b = lab
    return lch_to_rgb(L, math.hypot(a, b), math.degrees(math.atan2(b, a)) % 360)


def hexc(rgb):
    return '#%02x%02x%02x' % tuple(int(v) for v in rgb)


def traits(motifs):
    """Strength 0..1 of every trait, from the large motifs' measurements."""
    stats = [measure(m) for m in motifs]
    mean = lambda k: float(np.mean([s[k] for s in stats]))
    roundness, elong, lacy, fill = mean('roundness'), mean('elongation'), mean('lacy'), \
        mean('fill')
    return dict(round=roundness * (1 - elong), long=elong,
                lacy=min(1.0, lacy * 2.5), solid=max(0.0, (fill - 0.35) * 2) * (1 - lacy),
                angular=1 - roundness)


def hero_colours(result, by_index, limit=4):
    """[(rgb, share)] of the hero pattern's paint, largest first."""
    found = []
    for it in result['items']:
        m = by_index[it['motif']]
        for lab, share in measure(m)['palette']:
            w = share * it.get('area', it['size'] ** 2)
            for f in found:
                if np.linalg.norm(np.array(f[0]) - lab) < 14:
                    f[1] += w
                    break
            else:
                found.append([list(lab), w])
    found.sort(key=lambda f: -f[1])
    found = found[:limit]
    total = sum(f[1] for f in found) or 1
    return [(lab_to_rgb(f[0]), f[1] / total) for f in found]


def kinship(curve, body):
    """[{family, score 0..100, curve, body}], most akin first."""
    out = []
    for family, (fc, fb) in FAMILY_CHARACTER.items():
        score = 100.0 * (1.0 - (CURVE_SHARE * abs(curve - fc)
                                + (1.0 - CURVE_SHARE) * abs(body - fb)))
        out.append(dict(family=family, score=round(score), curve=fc, body=fb))
    return sorted(out, key=lambda e: -e['score'])


def line_character(motifs):
    """(curve, body) of the motifs: mean of their silhouettes' numbers."""
    from .motif_report import shape_numbers
    found = []
    for m in motifs:
        m.load()
        cached = getattr(m, 'line_character', None)
        if not cached or cached[0] is not m.master:
            shape = shape_numbers(m)
            cached = (m.master, shape['curve'], shape['body'])
            m.line_character = cached
        found.append(cached[1:])
    return (float(np.mean([c for c, _ in found])), float(np.mean([b for _, b in found])))


def kin_weights(curve, body):
    """{family: (score, weight)}: the families akin enough to be drawn (at least
    the four most akin); the weight grows with the kinship."""
    kin = kinship(curve, body)
    kept = [k for k in kin if k['score'] >= KIN_FLOOR]
    if len(kept) < 4:
        kept = kin[:4]
    return {k['family']: (k['score'], (max(1, k['score'] - KIN_FLOOR + 10) / 50.0) ** 2)
            for k in kept}


def pick_families(motifs, count=3, rng=None, recent=()):
    """[(family, kinship score)]: count families drawn at random from those drawn
    the way the large motifs are drawn, a family more likely the more akin it is;
    families shown lately (recent) are left out while others remain, so every
    click and every card gets new ones. Also returns (curve, body)."""
    rng = rng or random.Random()
    curve, body = line_character(motifs)
    pool = kin_weights(curve, body)
    fresh = {f: v for f, v in pool.items() if f not in recent}
    if len(fresh) < count:
        fresh = dict(pool)
    picks = []
    while len(picks) < count and fresh:
        names = list(fresh)
        f = rng.choices(names, [fresh[n][1] for n in names])[0]
        picks.append((f, fresh.pop(f)[0]))
    return picks, (curve, body)


# --------------------------------------------------------------------------
# drawing (all in tile units, periodic on the tile)
# --------------------------------------------------------------------------
class Pen:
    """Hand-drawn lines: a periodic wobble of the centre line and of the width."""

    def __init__(self, rng, wobble=1.0, weight=1.0):
        self.a = 4.0 * wobble
        self.weight = weight            # line width factor (varies per companion)
        self.ph = [rng.uniform(0, 2 * math.pi) for _ in range(4)]

    def off(self, x, y):
        k = 2 * math.pi / T
        return (self.a * math.sin(k * (3 * x + 2 * y) + self.ph[0])
                + 0.6 * self.a * math.sin(k * (7 * y - 5 * x) + self.ph[1]),
                self.a * math.sin(k * (2 * x - 3 * y) + self.ph[2])
                + 0.6 * self.a * math.sin(k * (5 * x + 7 * y) + self.ph[3]))

    def line(self, pts, width, colour, steps=None):
        """A line through pts as a filled outline of varying width."""
        width *= self.weight
        dense = []
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            n = steps or max(2, int(math.hypot(x1 - x0, y1 - y0) / 12))
            dense += [(x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n) for i in range(n)]
        dense.append(pts[-1])
        moved = [(x + self.off(x, y)[0], y + self.off(x, y)[1]) for x, y in dense]
        left, right = [], []
        for i, (x, y) in enumerate(moved):
            ax, ay = moved[max(0, i - 1)]
            bx, by = moved[min(len(moved) - 1, i + 1)]
            dx, dy = bx - ax, by - ay
            d = math.hypot(dx, dy) or 1
            nx, ny = -dy / d, dx / d
            w = width / 2 * (1 + 0.22 * math.sin(2 * math.pi * (x + y) / T * 4 + self.ph[1]))
            left.append((x + nx * w, y + ny * w))
            right.append((x - nx * w, y - ny * w))
        ring = left + right[::-1]
        return (f'<path d="M{" L".join(f"{x:.1f} {y:.1f}" for x, y in ring)}Z" '
                f'fill="{colour}"/>')

    def shape(self, pts, colour):
        """A filled polygon with wobbly edges."""
        dense = []
        for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]):
            n = max(2, int(math.hypot(x1 - x0, y1 - y0) / 12))
            dense += [(x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n) for i in range(n)]
        moved = [(x + self.off(x, y)[0], y + self.off(x, y)[1]) for x, y in dense]
        return (f'<path d="M{" L".join(f"{x:.1f} {y:.1f}" for x, y in moved)}Z" '
                f'fill="{colour}"/>')

    def circle(self, cx, cy, r, colour, ring=None):
        n = max(16, int(r))
        pts = [(cx + r * math.cos(2 * math.pi * i / n), cy + r * math.sin(2 * math.pi * i / n))
               for i in range(n)]
        if ring:
            return self.line(pts + pts[:1], ring, colour)
        return self.shape(pts, colour)


def near(a, b, limit=20):
    """Two hex colours too close to tell apart on each other (CIE Lab distance)."""
    la, lb = (rgb_to_lab(np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)], float))
              for h in (a, b))
    return float(np.linalg.norm(la - lb)) < limit


def bands(shares, period):
    """Band widths for one period, in proportion to the colour shares."""
    return [s * period for s in shares]


def draw_family(family, colours, shares, step, rng, ground):
    """SVG markup (tile units) of one family. colours: hex, largest share first.
    Each call varies the hand: wobble, line weight, direction (turned a quarter or
    flipped, which keeps the tile seamless) and the colour order."""
    pen = Pen(rng, rng.uniform(0.6, 1.6), rng.uniform(0.7, 1.5))
    markup = draw_family_plain(family, colours, shares, step, rng, ground, pen)
    turn = rng.choice(('', '', 'matrix(0 1 1 0 0 0)', f'matrix(-1 0 0 1 {T:g} 0)'))
    return f'<g transform="{turn}">{markup}</g>' if turn else markup


def draw_family_plain(family, colours, shares, step, rng, ground, pen):
    m = max(2, int(round(T / step)))
    s = T / m
    if family not in ('stripes', 'wide stripes', 'plain stripes'):
        colours = [x for x in colours if not near(x, ground)] or colours
    c = colours + colours[:1] * 4
    out = []
    if family in ('stripes', 'wide stripes'):
        widths = bands(shares, s * (3 if family == 'wide stripes' else 2))
        period = sum(widths)
        reps = int(round(T / period))
        x = 0.0
        for _ in range(reps):
            for w, col in zip(widths, c):
                if col != ground:
                    if family == 'stripes':
                        out.append(pen.line([(x + w / 2, -20), (x + w / 2, T + 20)], w * 0.86, col))
                    else:
                        out.append(pen.shape([(x, -20), (x + w, -20), (x + w, T + 20),
                                              (x, T + 20)], col))
                x += w * T / (period * reps)
    elif family == 'check':
        for k in range(m):
            for col, w in ((c[0], s * 0.22), (c[1], s * 0.08)):
                x = k * s + (s / 2 if col == c[1] else 0)
                out.append(pen.line([(x, -20), (x, T + 20)], w, col).replace(
                    '/>', ' fill-opacity="0.45"/>'))
                out.append(pen.line([(-20, x), (T + 20, x)], w, col).replace(
                    '/>', ' fill-opacity="0.45"/>'))
    elif family == 'herringbone':
        h = s / 2
        for col_i in range(m * 2):
            x0 = col_i * s / 2
            for r in range(m * 2):
                y = r * h
                d = 1 if col_i % 2 else -1
                out.append(pen.line([(x0 + 0.08 * s, y + (h if d > 0 else 0)),
                                     (x0 + 0.42 * s, y + (0 if d > 0 else h))],
                                    s * 0.09, c[r % 2]))
    elif family in ('dots', 'soft spots'):
        r = s * (0.17 if family == 'dots' else 0.26)
        for i in range(m):
            for j in range(m):
                cx, cy = (i + 0.5) * s, (j + 0.5 + 0.5 * (i % 2)) * s
                col = c[(i + j) % max(1, min(3, len(colours)))]
                if family == 'soft spots':
                    k = rng.uniform(0.8, 1.15)
                    out.append(pen.circle(cx, cy % T, r * k, col).replace(
                        '/>', ' fill-opacity="0.7"/>'))
                else:
                    out.append(pen.circle(cx, cy % T, r, col))
    elif family == 'rings':
        for i in range(m):
            for j in range(m):
                cx, cy = (i + 0.5) * s, (j + 0.5 * (i % 2)) * s
                out.append(pen.circle(cx, cy % T, s * 0.3, c[(i + j) % 2], ring=s * 0.06))
    elif family == 'scales':
        for j in range(m * 2 + 1):
            for i in range(m + 1):
                cx = (i + 0.5 * (j % 2)) * s
                cy = j * s / 2
                pts = [(cx + s / 2 * math.cos(math.pi * t / 16),
                        cy + s / 2 * math.sin(math.pi * t / 16)) for t in range(17)]
                out.append(pen.line(pts, s * 0.07, c[j % 2]))
    elif family == 'rhombuses':
        for i in range(m):
            for j in range(m):
                cx, cy = (i + 0.5) * s, (j + 0.5) * s
                h = s * 0.41
                pts = [(cx, cy - h), (cx + h, cy), (cx, cy + h), (cx - h, cy)]
                out.append(pen.shape(pts, c[(i + 2 * j) % 3]))
    elif family == 'plain stripes':     # even horizontal bands: ground and one colour
        for k in range(m):
            y = k * s
            out.append(pen.shape([(-20, y), (T + 20, y), (T + 20, y + s / 2),
                                  (-20, y + s / 2)], c[1] if c[0] == ground else c[0]))
    elif family == 'hatching':
        gap = s / 2
        n = int(round(2 * T / gap))
        for k in range(-n, n):
            x = k * T / int(round(T / gap))
            out.append(pen.line([(x, -20), (x + T + 40, T + 20)], s * 0.035, c[0]))
    elif family == 'thin grid':
        for k in range(m):
            out.append(pen.line([(k * s, -20), (k * s, T + 20)], s * 0.03, c[0]))
            out.append(pen.line([(-20, k * s), (T + 20, k * s)], s * 0.03, c[0]))
    elif family == 'speckle':
        count = int(m * m * 6)
        for _ in range(count):
            out.append(pen.circle(rng.uniform(0, T), rng.uniform(0, T),
                                  s * rng.uniform(0.025, 0.05), c[rng.randrange(min(3, len(colours)))]))
    elif family == 'waves':
        for j in range(m):
            y0 = (j + 0.5) * s
            pts = [(x, y0 + s * 0.18 * math.sin(2 * math.pi * x / T * m)) for x in
                   np.linspace(-20, T + 20, 4 * m * 6)]
            out.append(pen.line(pts, s * 0.08, c[j % 3]))
    elif family == 'arcs':
        for i in range(m):
            for j in range(m):
                x0, y0 = i * s, j * s
                turn = rng.random() < 0.5
                for cx, cy, a0 in (((x0, y0, 0), (x0 + s, y0 + s, 180)) if turn else
                                   ((x0 + s, y0, 90), (x0, y0 + s, 270))):
                    pts = [(cx + s / 2 * math.cos(math.radians(a0 + t * 90 / 12)),
                            cy + s / 2 * math.sin(math.radians(a0 + t * 90 / 12)))
                           for t in range(13)]
                    out.append(pen.line(pts, s * 0.07, c[0]))
    return '\n'.join(out)


def ground_svg(markup, ground, px=None):
    """A whole SVG document of a ground (nine copies, clipped to the tile)."""
    size = f' width="{px}" height="{px}"' if px else ''
    uses = ''.join(f'<use xlink:href="#cg" transform="translate({dx} {dy})"/>'
                   for dx in (-T, 0, T) for dy in (-T, 0, T) if dx or dy)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/'
            f'xlink"{size} viewBox="0 0 {T:g} {T:g}"><defs><clipPath id="ct"><rect width="'
            f'{T:g}" height="{T:g}"/></clipPath></defs><g clip-path="url(#ct)"><rect width="'
            f'{T:g}" height="{T:g}" fill="{ground}"/><g id="cg">{markup}</g>{uses}</g></svg>')


def ground_body(markup, ground, tile, prefix=''):
    """The ground inside another SVG (tile px units), for Save SVG; prefix keeps
    its id apart from others in one document (several layers)."""
    k = tile / T
    uses = ''.join(f'<use xlink:href="#{prefix}pc_cg" transform="translate({dx} {dy})"/>'
                   for dx in (-T, 0, T) for dy in (-T, 0, T) if dx or dy)
    return (f'<g transform="scale({k:g})"><rect width="{T:g}" height="{T:g}" '
            f'fill="{ground}"/><g id="{prefix}pc_cg">{markup}</g>{uses}</g>')


def render_ground(markup, ground, width):
    import resvg_py
    svg = ground_svg(markup, ground, width)
    try:
        data = resvg_py.svg_to_bytes(svg_string=svg)
    except TypeError:
        data = resvg_py.svg_to_bytes(svg)
    # ground 'none': only the drawing, on a transparent tile (a layer of a merge)
    return Image.open(io.BytesIO(bytes(data))).convert('RGBA' if ground == 'none' else 'RGB')


def motif_element(motif, colour, step, lattice='half drop', rng=None):
    """Items: the motif's silhouette instead of a dot, on a half drop, in straight
    rows (every other one flipped) or tossed (turned every way, same lattice)."""
    from .layout import Layout
    from .structure import equal_size
    rng = rng or random.Random()
    layout = Layout('grid')
    m = max(2, int(round(1 / step)))
    for c in range(m):
        for r in range(m):
            drop = 0.5 * (c % 2) if lattice != 'rows' else 0.0
            y = (r + 0.5 + drop) / m
            angle = rng.choice((0, 45, 90, 135, 180, 225, 270, 315)) \
                if lattice == 'tossed' else 0
            layout.add(motif, 'filler', (c + 0.5) / m, y % 1.0,
                       equal_size(motif, 0.5 / m, 0.72 / m), angle, (c + r) % 2 == 1, 0)
            layout.items[-1]['tint'] = list(colour)
    return layout.items


def companions(result, by_index, motifs, ground, rng=None, recent=(), only=None):
    """[(family, rule text, result fields)]: three drawn companions of a hero
    result and one made of a motif's silhouette. only: just one companion of that
    family, drawn anew (a new hand, scale and colour order)."""
    rng = rng or random.Random()
    sizes = sorted((it['size'] for it in result['items']), reverse=True)
    big = sizes[:max(1, len(sizes) // 4)]
    hero_size = float(np.median(big))
    large = [by_index[i] for i in dict.fromkeys(
        it['motif'] for it in result['items'] if it['size'] >= big[-1])]
    large = [by_index.get(getattr(m, 'source', m.index), m) for m in large] or motifs
    families, (curve, body) = pick_families(large, 3, rng, recent)
    if only:
        scores = {k['family']: k['score'] for k in kinship(curve, body)}
        families = [(only, scores[only])] if only in scores else []
    colours = hero_colours(result, by_index)
    ground_hex = hexc(ground)
    out = []
    for n, (family, score) in enumerate(families):
        ratio = rng.choice((GOLDEN, GOLDEN ** 2))
        step = max(0.06, min(0.5, hero_size * ratio)) * T
        mixed = colours[:1] + rng.sample(colours[1:], len(colours) - 1)
        hexes = [hexc(rgb) for rgb, _ in mixed]
        shares = [share for _, share in mixed]
        if family in ('stripes', 'wide stripes', 'plain stripes'):
            hexes, shares = [ground_hex] + hexes, [max(0.2, shares[0])] + shares
            shares = [v / sum(shares) for v in shares]
        markup = draw_family(family, hexes, shares, step, rng, ground_hex)
        rule = (f"{family}: drawn like the motifs (curve {curve:.2f}, line body {body:.2f}; "
                f"kinship {score}); colours in the "
                f"hero's shares " + ', '.join(f'{h} {round(100 * v)}%'
                                             for h, v in zip(hexes, shares))
                + f"; step {step / T:.3f} = {ratio:.3f} x large motif {hero_size:.3f}")
        out.append((family, rule, dict(items=[], vector_ground=markup, ground_hex=ground_hex)))
    if only and only != 'motif element':
        return out
    # the motif element: a motif in turn (simplest first), a colour that shows
    # (any motif of the pattern, so a small leaf or bud can be the element too)
    every = list(dict.fromkeys(large + [by_index.get(getattr(m, 'source', m.index), m)
                                        for m in motifs]))
    allowed = sorted(every, key=lambda m: (measure(m)['roundness'] > 0.85, m.complexity))
    simple = allowed[rng.randrange(min(len(allowed), 3))]
    ratio = rng.choice((GOLDEN, GOLDEN ** 2))
    step = max(0.08, min(0.5, hero_size * ratio))
    far = [rgb for rgb, _ in colours if not near(hexc(rgb), ground_hex)] or \
        [rgb for rgb, _ in colours] or [(90, 90, 90)]
    colour = rng.choice(far[:3])
    lattice = rng.choice(('half drop', 'tossed', 'rows'))
    items = motif_element(simple, colour, step, lattice, rng)
    out.append(('motif element', f"motif element: {TRAIT_TEXT['any']} ({simple.name}, "
                f"{lattice}); colour {hexc(colour)} from the hero; step {step:.3f} = "
                f"{ratio:.3f} x large motif {hero_size:.3f}", dict(items=items)))
    return out
