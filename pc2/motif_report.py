"""Motif analysis page (/analysis): every motif of the folder measured, the
numbers next to its picture - shape, weight, colour - and the companions that
go with it, with the numbers they are picked by. A debugging page: nothing
here changes what Compose does.

Shape (from the motif's silhouette, longest side SMALL_PX):
  straight / curved / corners   share of the outline by how fast it turns.
              Turning is measured per outline pixel as kappa * L (L = longest
              side): below STRAIGHT_TURN the outline is straight (radius over
              L), above CORNER_TURN it is a corner or a tiny detail (radius
              under L / CORNER_TURN), in between a curve.
  curve       curved / (curved + straight): 0 ruler-drawn, 1 all curves
  thickness   typical width of a painted part / L (four times the mean
              distance from the paint to its edge: a band of width w gives w)
  body        thickness on a 0..1 scale (BODY_FULL of L and more = 1)
  symmetry    overlap (IoU) of the silhouette with itself mirrored left-right,
              top-bottom, turned half round

Companions:
  now         what Compose draws today (pc2/companions.py): contrast in shape.
              The family's weight is 0.15 + trait^2; the percentage is its
              share of all weights.
  kinship     the other way round, a proposal to judge by eye: a companion
              drawn the way the motif is drawn. Every family has a curve and a
              body value (FAMILY_CHARACTER); kinship = 100 * (1 - (CURVE_SHARE
              * |curve difference| + (1 - CURVE_SHARE) * |body difference|)).
"""

import math
import random

import numpy as np
from PIL import Image
from scipy import ndimage

from .analytics import measure
from .companions import FAMILIES, Pen, T, TRAIT_TEXT, draw_family_plain, ground_svg, traits
from .colour import lch_to_rgb
from .layout import assign_roles
from .score import HUE_SCHEMES, NEUTRAL_CHROMA

STRAIGHT_TURN = 1.2         # kappa * L below this: straight
CORNER_TURN = 40.0          # kappa * L above this: a corner / tiny detail
BODY_FULL = 0.20            # thickness / L that counts as a full, solid body
CURVE_SHARE = 0.65          # share of the curve difference in the kinship
# family -> (curve 0 straight .. 1 curved, body 0 hairline .. 1 solid areas)
FAMILY_CHARACTER = {
    'stripes': (0.0, 0.55), 'check': (0.0, 0.6), 'herringbone': (0.0, 0.35),
    'dots': (1.0, 0.55), 'scales': (1.0, 0.25), 'rings': (1.0, 0.25),
    'rhombuses': (0.0, 0.9), 'wide stripes': (0.0, 1.0), 'plain stripes': (0.0, 0.8),
    'hatching': (0.0, 0.1), 'thin grid': (0.0, 0.1), 'speckle': (1.0, 0.1),
    'waves': (1.0, 0.3), 'arcs': (1.0, 0.25), 'soft spots': (1.0, 0.85),
}
LEGEND_INK = ('#4a4339', '#8a7f6e', '#b9ae9b')
LEGEND_GROUND = '#f6f1e7'


def outline_turning(alpha, presmooth=1.5, rel=0.012, floor=3.0):
    """(straight, curved, corners) shares of the outline and the mean turning.

    The edge direction is taken from the smoothed structure tensor of the
    alpha channel (as a doubled angle, so both sides of a thin line agree);
    its change along the edge is the curvature kappa."""
    longest = max(alpha.shape)
    pad = 10
    a = np.pad(alpha, pad)
    a = ndimage.gaussian_filter(a, presmooth)
    gy, gx = np.gradient(a)
    sigma = max(floor, rel * longest)
    jxx = ndimage.gaussian_filter(gx * gx, sigma)
    jyy = ndimage.gaussian_filter(gy * gy, sigma)
    jxy = ndimage.gaussian_filter(gx * gy, sigma)
    mag = np.hypot(jxx - jyy, 2 * jxy) + 1e-12
    c, s = (jxx - jyy) / mag, 2 * jxy / mag          # cos / sin of the doubled angle
    # tangent: at right angles to the gradient direction (half the doubled angle)
    theta = 0.5 * np.arctan2(s, c)
    tx, ty = -np.sin(theta), np.cos(theta)
    cy, cx = np.gradient(c)
    sy, sx = np.gradient(s)
    kappa = 0.5 * np.hypot(cx * tx + cy * ty, sx * tx + sy * ty)
    strength = np.hypot(gx, gy)
    edge = strength > 0.25 * strength.max()
    if not edge.any():
        return 0.0, 0.0, 0.0, 0.0
    w = strength[edge]
    turn = kappa[edge] * longest
    total = float(w.sum())
    straight = float(w[turn < STRAIGHT_TURN].sum()) / total
    corners = float(w[turn > CORNER_TURN].sum()) / total
    curved = max(0.0, 1.0 - straight - corners)
    middle = turn[(turn >= STRAIGHT_TURN) & (turn <= CORNER_TURN)]
    return straight, curved, corners, float(np.median(middle)) if len(middle) else 0.0


def shape_numbers(motif):
    alpha = np.asarray(motif.small.getchannel('A'), float) / 255.0
    solid = alpha > 0.5
    longest = max(alpha.shape)
    straight, curved, corners, turning = outline_turning(alpha)
    curve = curved / max(1e-9, curved + straight)
    # mean distance to the edge over the paint: a band of width w gives w / 4
    dist = ndimage.distance_transform_edt(np.pad(solid, 1))[1:-1, 1:-1]
    thickness = 4.0 * float(dist[solid].mean()) / longest if solid.any() else 0.0
    body = float(np.clip(thickness / BODY_FULL, 0, 1))
    iou = lambda p, q: float((p & q).sum()) / max(1, int((p | q).sum()))
    mirror, flip, turn = iou(solid, solid[:, ::-1]), iou(solid, solid[::-1]), \
        iou(solid, solid[::-1, ::-1])
    kinds = [name for name, v in (('left-right', mirror), ('top-bottom', flip),
                                  ('half turn', turn)) if v > 0.8]
    return dict(straight=round(straight, 3), curved=round(curved, 3),
                corners=round(corners, 3), curve=round(curve, 3),
                turning=round(turning, 1), thickness=round(thickness, 4),
                body=round(body, 3),
                symmetry=dict(mirror=round(mirror, 2), flip=round(flip, 2),
                              turn=round(turn, 2)),
                symmetry_word=', '.join(kinds) if kinds else 'none')


def direction_word(stats):
    if stats['elongation'] < 0.25:
        return 'no direction (compact)'
    d = stats['direction']
    return 'upright' if d < 25 else 'lying' if d > 65 else 'diagonal'


def scheme_name(labs, shares):
    """The simplest hue scheme the palette fits (see score.colour_harmony)."""
    labs, shares = np.asarray(labs, float), np.asarray(shares, float)
    chroma = np.hypot(labs[:, 1], labs[:, 2])
    coloured = chroma >= NEUTRAL_CHROMA
    if not coloured.any():
        return 'neutrals only'
    if coloured.sum() == 1:
        return 'one hue + neutrals' if (~coloured).any() else 'monochrome'
    h = (np.degrees(np.arctan2(labs[:, 2], labs[:, 1])) % 360)[coloured]
    w = shares[coloured] / shares[coloured].sum()
    turns = np.arange(0, 360, 5)[:, None]
    for name, sectors in HUE_SCHEMES.items():
        off = np.full((len(turns), len(h)), 180.0)
        for centre, width in sectors:
            d = np.abs((h[None] - turns - centre + 180) % 360 - 180)
            off = np.minimum(off, np.maximum(d - width / 2, 0))
        if float((np.clip(off / 30.0, 0, 1) @ w).min()) < 0.08:
            return name
    return 'many hues'


def colour_numbers(motif, stats):
    labs = np.array([lab for lab, _ in stats['palette']], float)
    shares = np.array([share for _, share in stats['palette']], float)
    chroma = np.hypot(labs[:, 1], labs[:, 2])
    hue = np.degrees(np.arctan2(labs[:, 2], labs[:, 1])) % 360
    lightness = float(labs[:, 0] @ shares)
    mean_chroma = float(chroma @ shares)
    L = motif.lab_pixels[:, 0]
    contrast = float(np.percentile(L, 95) - np.percentile(L, 5)) if len(L) else 0.0
    paint = shares * chroma
    # warm centre: orange (Lab hue 50), cool centre: the opposite (230)
    warmth = float((paint * np.cos(np.radians(hue - 50.0))).sum() / max(paint.sum(), 1e-9))
    if mean_chroma < NEUTRAL_CHROMA:
        temperature = 'neutral'
    else:
        temperature = 'warm' if warmth > 0.25 else 'cool' if warmth < -0.25 else 'mixed'
    words = ['light' if lightness > 70 else 'dark' if lightness < 40 else 'mid-tone',
             'greyed' if mean_chroma < 15 else 'muted' if mean_chroma < 35
             else 'clear' if mean_chroma < 60 else 'vivid',
             'low contrast' if contrast < 20 else 'high contrast' if contrast > 50
             else 'medium contrast']
    palette = []
    for lab, share, c, h in zip(labs, shares, chroma, hue):
        rgb = lch_to_rgb(float(lab[0]), float(c), float(h))
        palette.append(dict(hex='#%02x%02x%02x' % rgb, share=round(float(share), 3),
                            L=round(float(lab[0])), C=round(float(c)), h=round(float(h))))
    return dict(palette=palette, lightness=round(lightness, 1), chroma=round(mean_chroma, 1),
                contrast=round(contrast, 1), warmth=round(warmth, 2),
                temperature=temperature, scheme=scheme_name(labs, shares),
                words=', '.join(words))


def character_words(shape, stats):
    line = 'ruler-straight' if shape['curve'] < 0.3 else 'curved' if shape['curve'] > 0.65 \
        else 'straight and curved'
    body = 'hairline' if shape['body'] < 0.15 else 'thin' if shape['body'] < 0.4 \
        else 'medium' if shape['body'] < 0.7 else 'solid'
    air = 'lacy, airy' if stats['lacy'] > 0.25 else 'closed'
    detail = 'plain' if stats['complexity'] < 0.6 else 'detailed' if stats['complexity'] < 1.6 \
        else 'very detailed'
    return f'{line}, {body}, {air}, {detail}'


def companions_now(t):
    """What Compose picks today: every family with its trait and its share of
    the weights (pc2/companions.pick_families)."""
    pool = {f: k for f, k in FAMILIES.items() if f != 'motif dots'}
    weights = {f: 0.15 + t[k] ** 2 for f, k in pool.items()}
    total = sum(weights.values())
    return sorted((dict(family=f, trait=pool[f], chance=round(100 * w / total, 1))
                   for f, w in weights.items()), key=lambda e: -e['chance'])


def kinship(curve, body):
    out = []
    for family, (fc, fb) in FAMILY_CHARACTER.items():
        score = 100.0 * (1.0 - (CURVE_SHARE * abs(curve - fc)
                                + (1.0 - CURVE_SHARE) * abs(body - fb)))
        out.append(dict(family=family, score=round(score), curve=fc, body=fb))
    return sorted(out, key=lambda e: -e['score'])


def report(motif):
    """Everything the page shows about one motif (kept as motif.report)."""
    motif.load()
    if getattr(motif, 'report', None) and motif.report.get('of') is motif.master:
        return motif.report['row']
    stats = measure(motif)
    shape = shape_numbers(motif)
    t = traits([motif])
    row = dict(
        id=motif.index, name=motif.name, group=motif.group,
        kind='SVG' if motif.path.suffix.lower() == '.svg' else 'PNG',
        paths=motif.paths, native=round(float(motif.native), 2),
        upright=bool(motif.upright),
        character=character_words(shape, stats),
        shape=dict(shape, fill=stats['fill'], lacy=stats['lacy'],
                   roundness=stats['roundness'], complexity=stats['complexity'],
                   elongation=stats['elongation'], direction=stats['direction'],
                   direction_word=direction_word(stats)),
        weight=dict(weight=stats['weight'], contrast=stats['contrast']),
        colour=colour_numbers(motif, stats),
        traits={k: round(float(v), 2) for k, v in t.items()},
        now=companions_now(t),
        kin=kinship(shape['curve'], shape['body']),
    )
    motif.report = dict(of=motif.master, row=row)
    return row


def rows(composer, indices):
    out = []
    for i in indices:
        motif = composer.by_index.get(i)
        if motif is None:
            continue
        try:
            out.append(report(motif))
        except Exception as error:
            out.append(dict(id=i, name=motif.name, group=motif.group, error=str(error)))
    return dict(rows=out)


def group_summary(composer, group):
    """A folder as a set: role and rank of every motif, the mean character of
    its large motifs (companions are picked from those) and their companions."""
    motifs = []
    for m in composer.motifs:
        if m.group == group and getattr(m, 'source', m.index) == m.index:
            try:
                report(m)
                motifs.append(m)
            except Exception:
                pass
    if not motifs:
        return dict(group=group, roles={})
    roles = assign_roles(motifs)
    role_of = {m.index: role for role in ('filler', 'medium', 'hero') for m in roles[role]}
    # rank: the order Compose gives the roles in (large first)
    order = list(dict.fromkeys(roles['hero'] + roles['medium'] + roles['filler']))
    large = roles['hero']
    curve = float(np.mean([m.report['row']['shape']['curve'] for m in large]))
    body = float(np.mean([m.report['row']['shape']['body'] for m in large]))
    t = traits(large)
    return dict(group=group, count=len(motifs),
                roles={m.index: dict(role=role_of[m.index], rank=order.index(m) + 1)
                       for m in motifs},
                large=[m.index for m in large], curve=round(curve, 2), body=round(body, 2),
                traits={k: round(float(v), 2) for k, v in t.items()},
                now=companions_now(t), kin=kinship(curve, body))


def legend():
    """Every companion family drawn once, as small SVG pictures (the browser
    draws them), with its trait rule and its character."""
    out = []
    for family, trait in FAMILIES.items():
        if family == 'motif dots':
            continue
        rng = random.Random(7)
        hexes = list(LEGEND_INK)
        shares = [0.5, 0.3, 0.2]
        if family in ('stripes', 'wide stripes', 'plain stripes'):
            hexes, shares = [LEGEND_GROUND] + hexes, [0.3, 0.35, 0.2, 0.15]
        markup = draw_family_plain(family, hexes, shares, 0.25 * T, rng, LEGEND_GROUND,
                                   Pen(rng, 1.0, 1.0))
        fc, fb = FAMILY_CHARACTER[family]
        out.append(dict(family=family, trait=trait, rule=TRAIT_TEXT[trait], curve=fc,
                        body=fb, svg=ground_svg(markup, LEGEND_GROUND, 120)))
    return dict(families=out, constants=dict(straight=STRAIGHT_TURN, corner=CORNER_TURN,
                                             body=BODY_FULL, curve_share=CURVE_SHARE))


def analysis(composer, data):
    if data.get('legend'):
        return legend()
    if 'group' in data:
        return group_summary(composer, str(data['group']))
    return rows(composer, [int(i) for i in data.get('ids', [])][:8])
