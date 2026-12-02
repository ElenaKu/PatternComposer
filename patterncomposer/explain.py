"""The math behind a result, as short text lines shown under its preview."""

from collections import Counter

from .config import KIND_LABELS, LAYOUTS, R2, STYLES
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
    if style in SCATTER:
        hole = STYLES.get(style, STYLES['dense'])['hole'] * 0.75
        return ('Placement: large by best of 60 random spots (farthest from the others); '
                'medium into the widest gaps; small into every hole wider than '
                f'{round(100 * hole, 1)}% of the tile, the motif whose nearest copy is farthest')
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
