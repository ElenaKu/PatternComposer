"""The math behind a result, as short text lines shown under its preview."""

from collections import Counter

from .config import KIND_LABELS, LAYOUTS, R2, STYLES, WALLPAPER, WALLPAPER_TEXT
from .mosaic import MOSAIC_WEIGHTS
from .scoring import WEIGHTS

SCATTER = ('dense', 'airy', 'packed', 'spaced', 'tossed', 'oneway', 'twoway', 'symmetry',
           'mirror', 'mosaic')
ROLE_NAMES = (('hero', 'large'), ('medium', 'medium'), ('filler', 'small'))


def _angles(items):
    angles = sorted({((int(round(it['angle'])) + 180) % 360) - 180 for it in items})
    mirrored = sum(1 for it in items if it['flip']) / len(items)
    if angles == [0]:
        text = 'all upright (0°)'
    elif max(abs(a) for a in angles) <= 15:
        text = f'tilt {angles[0]}° to {angles[-1]}°'
    else:
        text = f'{len(angles)} different angles'
    return f'Angles: {text}; mirrored {round(100 * mirrored)}%'


def _sizes(items):
    parts, previous = [], None
    for role, name in ROLE_NAMES:
        sizes = sorted(it['size'] for it in items if it['role'] == role)
        if not sizes:
            continue
        median = sizes[len(sizes) // 2]
        ratio = f' (x{median / previous:.2f})' if previous else ''
        parts.append(f'{name} {median:.2f}{ratio}')
        previous = median
    return 'Sizes (share of the tile side): ' + ', '.join(parts)


def _placement(result):
    style, math_ = result['style'], result.get('math') or {}
    if math_.get('rule') in ('fractal', 'ladder'):
        sizes = ' > '.join(f'{s:.2f}' for s in math_['sizes'])
        counts = ' / '.join(str(c) for c in math_['counts'])
        name = 'Fractal' if math_['rule'] == 'fractal' else 'Golden ladder'
        return (f"{name}: sizes {sizes}, each x{math_['ratio']} (golden ratio); copies {counts} "
                f"(x{math_.get('growth', 2.618)} per size); "
                f'largest by the R2 quasi-random sequence (step {R2[0]:.3f}, {R2[1]:.3f}), '
                'smaller ones into the widest gaps'
                + (f"; {math_['closed']} more of the smallest size close the last holes"
                   if math_.get('closed') else ''))
    kind = result.get('kind')
    if style == 'symmetry' and kind in WALLPAPER:
        return (f'Wallpaper group {kind}: {WALLPAPER_TEXT[kind]}; every placement repeated '
                f'{len(WALLPAPER[kind])} times on the tile; large by best of 60 spots, '
                'medium into the widest gaps, small into the holes, each with all its copies')
    if math_.get('rule') == 'scatter':
        hole = STYLES.get(style, STYLES['dense'])['hole'] * 0.75
        sizes = ('sizes large, x0.618, x0.382 (golden ratio)' if math_['sizes'] == 'golden'
                 else 'sizes large, x0.63, x0.28')
        heroes = ('large on a Fibonacci lattice (x step 0.618, y step 1/n)'
                  if math_['heroes'] == 'golden'
                  else 'large by best of 60 random spots (farthest from the others)')
        small = {'ring': 'small first around every large one, turning by the golden angle '
                         '137.5°',
                 'blue': 'small first by blue noise (no two closer than 1.6 x their size)',
                 'holes': 'small'}[math_['small']]
        return (f'Placement: {sizes}; {heroes}; medium into the widest gaps; {small} '
                f'into every hole wider than {round(100 * hole, 1)}% of the tile')
    if style in SCATTER:
        hole = STYLES.get(style, STYLES['dense'])['hole'] * 0.75
        return ('Placement: large by best of 60 random spots (farthest from the others); '
                'medium into the widest gaps; small into every hole wider than '
                f'{round(100 * hole, 1)}% of the tile, the motif whose nearest copy is farthest')
    rule = math_.get('rule')
    if rule == 'grid':
        kind = {'halfdrop': 'half drop (every other column down by half a step)',
                'brick': 'half brick (every other row across by half a step)',
                'straight': 'full drop (straight rows and columns)',
                'mirror': 'full drop, mirrored in 2 x 2 blocks'}[math_['kind']]
        step = math_['step']
        return (f"Lattice: {kind}; {math_['cells']} x {math_['cells']} cells, step "
                f"{step:.3f} of the tile; {math_['mains']} main motifs in turn, same painted "
                'area each' + (f"; a small motif in every gap ({math_['accents']} kinds)"
                               if math_['accents'] else ''))
    if rule in ('diagonal', 'columns'):
        line = (f"Lattice: {math_['columns']} columns x {math_['rows']} rows, steps "
                f"{1 / math_['columns']:.3f} x {1 / math_['rows']:.3f} of the tile; every "
                f"next column {math_['drop']:.3f} of the tile down")
        if rule == 'diagonal':
            line += f"; motifs turn by {math_['turn']} per column"
        if math_.get('mirror'):
            line += f"; every other {math_['mirror']} mirrored"
        return line + f"; motif size {math_['size']:.2f}"
    if rule == 'blocks':
        lattice = {'halfdrop': 'half drop', 'brick': 'half brick', 'grid': 'straight grid'}
        alternate = {'none': 'all alike', 'mirror': 'all mirrored',
                     'columns': 'every other column mirrored', 'rows': 'every other row mirrored',
                     'checker': 'mirrored in a checker'}
        return (f"Blocks: one bouquet of {math_['copies']} motifs (radius {math_['radius']:.2f}"
                f" of the tile) repeated {math_['blocks']} times on a "
                f"{lattice[math_['lattice']]}, {alternate[math_['alternate']]}; small motifs "
                'in the gaps between the blocks')
    if rule == 'framework':
        return (f"Framework: {math_['kind']}, {math_['m']} across; one motif in each of "
                f"{math_['cells']} cells" + (f", {math_['accents']} accents on the crossings"
                                             if math_['accents'] else ''))
    if rule == 'stripe':
        counts = ' / '.join(str(c) for c in math_['counts'])
        return (f"Stripes: {math_['bands']} bands ({math_['accents']} narrow accent bands); "
                f"motifs per band {counts}; "
                + ('one motif per band' if math_['single'] else 'motifs mixed in every band'))
    return 'Placement: ordered lattice, positions set by the repeat'


def _score(result):
    detail = result.get('detail') or {}
    weights = MOSAIC_WEIGHTS if result.get('tiling') else WEIGHTS
    lost = sorted(((weights.get(k, 0) * v, k) for k, v in detail.items()), reverse=True)
    lost = [f'{name} {points:.1f}' for points, name in lost if points >= 0.5][:4]
    return f"Score {result['score']:.0f} = 100" + ''.join(f' - {part}' for part in lost)


def describe(result, motifs_by_index):
    """Lines of plain text: what was placed, by which rule, and why the score."""
    items = result['items']
    if not items:
        return []
    kind = result.get('kind')
    label = LAYOUTS.get(result['style'], result['style'])
    if kind:
        label += f' / {KIND_LABELS.get(kind, kind)}'
    paint = sum(it['area'] for it in items)
    count = Counter(it['motif'] for it in items)
    top = max(count.values()) / len(items)
    names = ', '.join(f'{motifs_by_index[i].name} x{n}' for i, n in count.most_common())
    return [
        f'{label}: {len(items)} copies, paint {round(100 * paint)}% of the tile',
        f'Motifs: {names}; most frequent {round(100 * top)}%',
        _sizes(items),
        _angles(items),
        _placement(result),
        _score(result),
    ]
