"""Defect check and repair: the three things a designer looks for by eye.

  rails    motif centres that line up into an accidental line (free layouts
           only: in a grid or a symmetry the lines are the structure)
  holes    the widest empty circle, against what the layout allows
  clumps   the densest spot of the blurred paint, against the mean
  beacon   one motif that catches the eye far more than the others and comes
           once or twice per tile: its copies show the grid of the repeat

Every value is 0 (clean) .. 1.5 (bad); 0.25 and more is shown as a defect.
repair() moves motifs (free layouts) or adds small ones into the holes
(ordered layouts) until the defects are gone or the time is up; the score
may not drop by more than SCORE_SLACK.
"""

import math
import time

import numpy as np

from . import fast
from .config import GRID, ROLE_ORDER, STYLES
from .layout import Layout
from .score import score_layout, visual_weight
from .torus import free_distance, wrap_blur

RAIL_EPS = 0.012            # centres closer than this to a line count as on it
RAIL_LENGTH = 1.0           # the line is checked over one tile length
SHOWN = 0.25                # from this value on a defect is named
REPAIR_SECONDS = 0.5
REPAIR_TRIES = 100          # changes measured per repair (or the seconds, if less)
SCORE_SLACK = 1.5
NAMES = {'rails': 'lines', 'holes': 'holes', 'clumps': 'clumps', 'beacon': 'repeat shows'}


def style_of(result):
    style = result.get('style', 'dense')
    return style if style in STYLES else 'dense'


def build(items, motifs_by_index, template):
    """A Layout like template (style, rule, symmetry, Spacing) with the items
    (sizes as placed, before Packed's grow)."""
    lay = Layout(style_of(dict(style=template.style)))
    lay.style, lay.math, lay.symmetry = template.style, template.math, template.symmetry
    lay.params = template.params
    grow = template.params.get('grow') or 1.0
    margin_px = max(1, round(lay.params['margin'] * GRID))
    for it in items:
        motif = motifs_by_index[it['motif']]
        lay.add(motif, it['role'], it['x'], it['y'], it['size'] / grow / motif.size,
                it['angle'], it['flip'], margin_px, z=it.get('z'))
    return lay


def rails(items):
    """(value, centres on the strongest line, expected by chance, (x, y, angle))."""
    main = [it for it in items if it['role'] != 'filler']
    pts = np.array([(it['x'], it['y']) for it in (main if len(main) >= 6 else items)])
    n = len(pts)
    if n < 4:
        return 0.0, 0, 0.0, None
    if fast.FAST:
        count, i, deg = fast.rails(np.ascontiguousarray(pts), RAIL_EPS, RAIL_LENGTH / 2)
        best = (int(count), (float(pts[i, 0]), float(pts[i, 1]), int(deg)) if i >= 0 else None)
    else:
        best = _rails_slow(pts)
    expected = 2 * RAIL_EPS * RAIL_LENGTH * n
    count = best[0] - 1                         # the others on the line through one
    value = float(np.clip((count - expected - 2 * math.sqrt(expected) - 1) / 3, 0, 1.5)) \
        if count >= 3 else 0.0
    return value, best[0], expected + 1, best[1]


def _rails_slow(pts):
    """rails() search without the compiled code: (count, (x, y, angle))."""
    shifts = np.array([(dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)], float)
    tiled = (pts[None] + shifts[:, None]).reshape(-1, 2)
    best = (0, None)
    for deg in range(0, 180, 2):
        t = math.radians(deg)
        u, v = np.array([math.cos(t), math.sin(t)]), np.array([-math.sin(t), math.cos(t)])
        on = (np.abs(tiled @ v - (pts @ v)[:, None]) < RAIL_EPS) & \
             (np.abs(tiled @ u - (pts @ u)[:, None]) <= RAIL_LENGTH / 2)
        counts = on.sum(1)
        i = int(counts.argmax())
        if counts[i] > best[0]:
            best = (int(counts[i]), (float(pts[i, 0]), float(pts[i, 1]), deg))
    return best


def beacon(items, motifs_by_index):
    """(value, motif name): a motif far more eye-catching than the rest that
    comes only once or twice per tile."""
    kinds = {}
    for it in items:
        kinds.setdefault(it['motif'], []).append(it['area'] if 'area' in it else it['size'] ** 2)
    if not kinds:
        return 0.0, None
    salience = {k: visual_weight(motifs_by_index[k]) * float(np.mean(a)) * len(a) ** 0.25
                for k, a in kinds.items()}
    top = max(salience, key=salience.get)
    if len(kinds[top]) > 2:
        return 0.0, None
    others = [s for k, s in salience.items() if k != top]
    if not others:
        return 0.0, None
    ratio = salience[top] / max(float(np.median(others)), 1e-9)
    value = float(np.clip((ratio - 2.5) / 2.5, 0, 1.5))
    return value, (motifs_by_index[top].name if value else None)


def measure(items, occupied, motifs_by_index, hole_ok, free=True):
    """{'rails', 'holes', 'clumps', 'beacon'} values + the numbers behind them.
    hole_ok: the widest gap the layout allows (its style's hole)."""
    out = {}
    hole = 2 * free_distance(occupied).max() / GRID
    out['holes'] = float(np.clip((hole - hole_ok) / hole_ok, 0, 1.5))
    blur = wrap_blur(occupied.astype(np.float64))
    mean = max(float(blur.mean()), 1e-6)
    peak = float(blur.max()) / mean
    out['clumps'] = float(np.clip((peak - 1.6) / 1.0, 0, 1.5))
    if free:
        out['rails'], on_line, expected, line = rails(items)
    else:
        out['rails'], on_line, expected, line = 0.0, 0, 0.0, None
    out['beacon'], loud = beacon(items, motifs_by_index)
    out['facts'] = dict(hole=round(hole, 3), hole_ok=round(hole_ok, 3), peak=round(peak, 2),
                        on_line=on_line, expected=round(expected, 1), line=line, loud=loud,
                        free=free)
    return out


def total(d):
    return sum(d[k] for k in NAMES)


def describe_defects(d):
    """One line for the math under a result."""
    f = d['facts']
    parts = []
    if f['free']:
        parts.append(f"lines {d['rails']:.2f} (most centres on one line {f['on_line']}, "
                     f"by chance {f['expected']:.1f})")
    parts.append(f"holes {d['holes']:.2f} (widest gap {f['hole']:.3f}, allowed {f['hole_ok']:.3f})")
    parts.append(f"clumps {d['clumps']:.2f} (densest spot x{f['peak']:.2f} the mean)")
    parts.append(f"repeat shows {d['beacon']:.2f}" + (f" ({f['loud']})" if f['loud'] else ''))
    bad = [NAMES[k] for k in NAMES if d[k] >= SHOWN]
    head = 'Defects: ' + (', '.join(bad) if bad else 'none')
    if d.get('repaired'):
        head += f" (fixed {d['repaired']})"
    return head + ' — ' + '; '.join(parts)


def repair(items, motifs_by_index, rng, template, free=True, seconds=REPAIR_SECONDS,
           tries=REPAIR_TRIES):
    """(items, defects, score, what was fixed): motifs moved (free layouts) or
    small motifs added in the holes (ordered layouts) while the defects go down."""
    grow = template.params.get('grow') or 1.0
    hole_ok = template.params['hole']
    original = items
    lay = build(items, motifs_by_index, template)
    start_score = score_layout(lay, motifs_by_index)[0]
    d = measure(items, lay.occupied, motifs_by_index, hole_ok, free)
    before = {k: d[k] for k in NAMES}
    if max(before.values()) < SHOWN:
        return items, d, start_score, ''
    margin_px = max(1, round(lay.params['margin'] * GRID))
    best = (total(d), items, d, start_score)
    smalls = [it for it in items if it['role'] == 'filler'] or \
        sorted(items, key=lambda it: it['size'])[:3]
    started = time.time()

    def fits(base, it):
        motif = motifs_by_index[it['motif']]
        mask = motif.mask(max(3, round(it['size'] / grow / motif.size * GRID)),
                          it['angle'], it['flip'])
        return base.fits(mask, it['x'], it['y'])

    tried = 0
    while tried < tries and time.time() - started < seconds:
        cur_total, cur, cur_d, _ = best
        new = None
        if free:
            move = rng.choice(('rail', 'level', 'nudge') if cur_d['rails'] >= SHOWN
                              else ('level', 'level', 'nudge', 'beacon'))
            k = rng.randrange(len(cur))
            if move == 'rail' and cur_d['facts']['line']:
                x0, y0, deg = cur_d['facts']['line']
                t = math.radians(deg)
                v = (-math.sin(t), math.cos(t))
                counted = [i for i, it in enumerate(cur) if it['role'] != 'filler']
                counted = counted if len(counted) >= 6 else list(range(len(cur)))
                on = [i for i in counted
                      if abs(((cur[i]['x'] - x0 + 0.5) % 1 - 0.5) * v[0]
                             + ((cur[i]['y'] - y0 + 0.5) % 1 - 0.5) * v[1]) < RAIL_EPS * 1.5]
                k = rng.choice(on) if on else k
                rest = cur[:k] + cur[k + 1:]
                base = build(rest, motifs_by_index, template)
                off = [i for i in counted if i not in on and i != k
                       and cur[i]['role'] == cur[k]['role'] and cur[i]['motif'] != cur[k]['motif']]
                if off and rng.random() < 0.4:      # trade places with a motif off the line
                    j = rng.choice(off)
                    rest2 = [x for i, x in enumerate(cur) if i not in (j, k)]
                    base2 = build(rest2, motifs_by_index, template)
                    a_ = dict(cur[k], x=cur[j]['x'], y=cur[j]['y'])
                    b_ = dict(cur[j], x=cur[k]['x'], y=cur[k]['y'])
                    if fits(base2, a_):
                        base2.add(motifs_by_index[a_['motif']], a_['role'], a_['x'], a_['y'],
                                  a_['size'] / grow / motifs_by_index[a_['motif']].size,
                                  a_['angle'], a_['flip'], margin_px, z=a_.get('z'))
                        if fits(base2, b_):
                            new = rest2 + [a_, b_]
                else:
                    for size in (0.015, 0.025, 0.04, 0.06):
                        step = rng.choice((-1, 1)) * size
                        cand = dict(cur[k], x=(cur[k]['x'] + step * v[0]) % 1,
                                    y=(cur[k]['y'] + step * v[1]) % 1)
                        if fits(base, cand):
                            new = rest + [cand]
                            break
                cand = None
            elif move == 'level':
                blur = wrap_blur(build(cur, motifs_by_index, template)
                                 .occupied.astype(np.float64))
                at = [blur[int(it['y'] * GRID) % GRID, int(it['x'] * GRID) % GRID] for it in cur]
                k = rng.choices(range(len(cur)), [a ** 3 + 1e-9 for a in at])[0]
                rest = cur[:k] + cur[k + 1:]
                room = free_distance(build(rest, motifs_by_index, template).blocked)
                y, x = np.unravel_index(np.argmax(room), room.shape)
                cand = dict(cur[k], x=(x + 0.5) / GRID, y=(y + 0.5) / GRID)
            elif move == 'beacon' and cur_d['beacon'] >= SHOWN:
                loud = max(cur, key=lambda it: visual_weight(motifs_by_index[it['motif']])
                           * it['size'])
                k = cur.index(loud)
                cand = dict(loud, size=loud['size'] * 0.85)
            else:
                step = rng.choice((0.01, 0.02, 0.04))
                cand = dict(cur[k], x=(cur[k]['x'] + rng.gauss(0, step)) % 1,
                            y=(cur[k]['y'] + rng.gauss(0, step)) % 1)
            if cand is not None:
                rest = cur[:k] + cur[k + 1:]
                base = build(rest, motifs_by_index, template)
                if fits(base, cand):
                    new = rest + [cand]
        else:
            if cur_d['holes'] < SHOWN:
                break
            base = build(cur, motifs_by_index, template)
            room = free_distance(base.blocked)
            y, x = np.unravel_index(np.argmax(room), room.shape)
            pick = rng.choice(smalls)
            motif = motifs_by_index[pick['motif']]
            cand = dict(pick, x=(x + 0.5) / GRID, y=(y + 0.5) / GRID, role='filler',
                        z=float(ROLE_ORDER['filler'] * 10))
            cand.pop('tucked', None)
            cand.pop('under', None)
            for _ in range(3):
                if fits(base, cand):
                    new = cur + [cand]
                    break
                cand['size'] *= 0.85
            if new is None:
                break
        if new is None:
            continue
        lay = build(new, motifs_by_index, template)
        d = measure(new, lay.occupied, motifs_by_index, hole_ok, free)
        tried += 1
        if total(d) < cur_total - 1e-6:
            value = score_layout(lay, motifs_by_index)[0]
            if value >= start_score - SCORE_SLACK:
                best = (total(d), new, d, value)
    _, items, d, value = best
    if items is original:
        return items, d, start_score, ''
    fixed = [NAMES[k] for k in NAMES if before[k] >= SHOWN and d[k] < SHOWN]
    d['repaired'] = ', '.join(fixed)
    # the layout's own numbers for every item (area, owner...) come from a rebuild
    lay = build(items, motifs_by_index, template)
    for it, new_it in zip(items, lay.items):
        new_it['size'] = it['size']
        for key in ('z', 'tucked', 'under', 'zy'):
            if key in it:
                new_it[key] = it[key]
    return lay.items, d, value, d['repaired']


def defect_mode(layout, tiling=None):
    """'free' (motifs may move), 'fill' (ordered: small motifs into the holes),
    'measure' (only measured) or None (nothing to check) for a layout."""
    from .improve import improvable
    if layout is None or tiling is not None or len(layout.items) < 2:
        return None
    if layout.region is not None or layout.repeat != 'xy':
        return None                     # Border, Medallion single: placed designs
    if improvable(layout) or (
            layout.style == 'reference' and (layout.math or {}).get('rule') == 'scatter'
            and layout.symmetry is None and layout.strokes is None
            and not any(it.get('tucked') for it in layout.items)):
        return 'free'
    if layout.strokes is None and not any(it.get('tucked') for it in layout.items) \
            and layout.symmetry is None:
        return 'fill'
    return 'measure'


def defect_layout(items, motifs_by_index, layout):
    """The items in a fresh Layout like layout (for the score's detail)."""
    return build(items, motifs_by_index, layout)
