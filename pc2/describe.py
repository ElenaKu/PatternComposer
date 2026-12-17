"""The math behind a result, as short text lines shown under its preview
"""

from collections import Counter

from .defects import describe_defects
from .sprigs import FACING_TEXT, ROSETTE_TEXT, SPRIG_TEXT
from .config import (KALEIDO, KALEIDO_TEXT, KIND_LABELS, LAYOUTS, R2, STYLES, WALLPAPER,
                     WALLPAPER_TEXT)
from .score import MOSAIC_WEIGHTS, WEIGHTS


SCATTER_STYLES = ('dense', 'airy', 'packed', 'spaced', 'tossed', 'oneway', 'twoway', 'symmetry',
                  'mirror', 'mosaic')
ROLE_NAMES = (('hero', 'large'), ('medium', 'medium'), ('filler', 'small'))
SYMMETRY_TEXT = {'pinwheel': 'four quarter-turns about the tile centre (p4)',
                 'halfturn': 'half-turn (p2)', 'mirror': 'two mirrors (pmm)',
                 'rosette': 'quarter-turns and mirrors (p4m)',
                 'twoway': 'every other copy turned upside down'}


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
    rule, kind = math_.get('rule'), result.get('kind')
    if rule in ('fractal', 'ladder'):
        sizes = ' > '.join(f'{s:.2f}' for s in math_['sizes'])
        counts = ' / '.join(str(c) for c in math_['counts'])
        name, paint = (('Fractal', ', equal paint on every size') if rule == 'fractal'
                       else ('Golden ladder', ''))
        return (f"{name}: sizes {sizes}, each x{math_['ratio']} (golden ratio); copies {counts} "
                f"(x{math_['growth']} per size{paint}); "
                f'largest by the R2 quasi-random sequence (step {R2[0]:.3f}, {R2[1]:.3f}), '
                'smaller ones into the widest gaps'
                + (f"; {math_['closed']} more of the smallest size close the last holes"
                   if math_.get('closed') else ''))
    if style == 'mosaic' and kind in KALEIDO:
        group, n = KALEIDO[kind]
        return (f'Mosaic of whole motifs, group {group}: {KALEIDO_TEXT[group]}; '
                f'{n} x {n} cells on the tile, every motif with all its '
                f'{len(WALLPAPER[group]) * n * n} copies, none cut; large by best of 60 '
                'spots, medium into the widest gaps, small into the holes')
    if style == 'symmetry' and kind in WALLPAPER:
        return (f'Wallpaper group {kind}: {WALLPAPER_TEXT[kind]}; every placement repeated '
                f'{len(WALLPAPER[kind])} times on the tile; large by best of 60 spots, '
                'medium into the widest gaps, small into the holes, each with all its copies')
    if rule == 'scatter':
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
    if style == 'symmetry' and kind in SYMMETRY_TEXT:
        return (f'Symmetry: {SYMMETRY_TEXT[kind]}; large by best of 60 spots, medium into '
                'the widest gaps, small into the holes, each with all its copies')
    if result.get('mosaic_ground'):
        g = result['mosaic_ground']
        return (f"Mosaic under the motifs: a {g['tiling']['name']} mosaic of a Dense scatter "
                f"as the ground, tone on tone ({round(100 * TONE)}% of the way from the "
                f"background to the motifs' mean colour, so about {round(100 * TONE)}% of "
                f"their contrast); {g['heroes']} large motifs on the turn centres of the "
                f"tiling, the others in the cells; ground score {g['score']:.0f} counts 20%")
    if style == 'mosaic' and kind:
        tiling = result.get('tiling') or {}
        name = tiling.get('name', kind)
        pieces = len(tiling.get('pieces') or [0])
        how = MOSAIC_TEXT.get(name)
        text = (f'Mosaic ({name}): a piece of a Dense scatter {how}' if how else
                f'Kaleidoscope ({name}): a piece of a Dense scatter mirrored over the plane')
        if tiling.get('inner'):
            text = (f"Mosaic inside a mosaic: {tiling['name']} cells, each holding a "
                    f"{tiling['inner']} mosaic a third of its size, of a Dense scatter")
        text += f", turned {tiling.get('angle', 0)}°"
        if pieces > 1:
            text += (f'; {pieces} pieces of the same scatter with the same density, '
                     'dealt to the cell copies by the group element that makes them, '
                     'so the tile stays exactly periodic')
        seam = (result.get('detail') or {}).get('seam')
        if name in MOSAIC_TEXT or pieces > 1:
            text += (f'; seams through paint {round(50 * (seam or 0))}% '
                     '(a cut motif shows at a seam; picked so seams run in the ground)')
        return text
    if style in SCATTER_STYLES:
        hole = STYLES.get(style, STYLES['dense'])['hole'] * 0.75
        return ('Placement: large by best of 60 random spots (farthest from the others); '
                'medium into the widest gaps; small into every hole wider than '
                f'{round(100 * hole, 1)}% of the tile')
    if rule == 'grid':
        kind = {'halfdrop': 'half drop (every other column down by half a step)',
                'brick': 'half brick (every other row across by half a step)',
                'straight': 'full drop (straight rows and columns)',
                'mirror': 'full drop, mirrored in 2 x 2 blocks'}[math_['kind']]
        return (f"Lattice: {kind}; {math_['cells']} x {math_['cells']} cells, step "
                f"{math_['step']:.3f} of the tile; {math_['mains']} main motifs in turn, same "
                'painted area each' + (f"; a small motif in every gap ({math_['accents']} kinds)"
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
    if rule == 'sprigs':
        return (f"Sprigs: {SPRIG_TEXT[math_['kind']]}; quarter-turns (p4) on "
                f"{math_['cells']} x {math_['cells']} cells, every motif "
                f"{math_['size']:.2f} of a cell, nothing cut")
    if rule == 'rosettes':
        return (f"Rosettes: one motif turned round a point, "
                f"{FACING_TEXT[math_.get('facing', 'out')]}, "
                f"{ROSETTE_TEXT[math_['kind']]}; a single upright "
                + ('copy' if math_['motifs'] == 1 else 'second motif')
                + f" between them, checkerboard of {math_['cells']} x {math_['cells']} cells, "
                f"motif {math_['size']:.2f} of a cell")
    if rule == 'framework':
        return (f"Framework: {math_['kind']}, {math_['m']} across; one motif in each of "
                f"{math_['cells']} cells" + (f", {math_['accents']} accents on the crossings"
                                             if math_['accents'] else ''))
    if rule == 'stripe':
        counts = ' / '.join(str(c) for c in math_['counts'])
        return (f"Stripes: {math_['bands']} bands ({math_['accents']} narrow accent bands); "
                f'motifs per band {counts}; '
                + ('one motif per band' if math_['single'] else 'motifs mixed in every band'))
    if style == 'trailing':
        return 'Trailing: wavy vines (two sine waves each) across the tile, motifs along them'
    if style == 'morris':
        return ('Morris: mirrored in pairs; large motifs on the bends of an invisible meander, '
                'medium along it, small into the gaps')
    if style == 'botanical':
        return 'Botanical: every motif grows out of the stem end of one placed before'
    if style == 'border':
        return 'Border: a band along one edge, repeated left-right' if kind == 'border' \
            else 'Placement: one engineered bouquet, large in the middle'
    if style == 'medallion':
        return f'Medallion: radial symmetry about the centre ({KIND_LABELS.get(kind, kind)})'
    return 'Placement: ordered lattice, positions set by the repeat'


from .hybrid import TONE  # noqa: E402

MOSAIC_TEXT = {
    'p2': 'turned by half-turns, no mirror', 'p4': 'turned by quarter-turns, no mirror',
    'p3': 'turned by third-turns on a hexagonal lattice, no mirror',
    'p6': 'turned by sixth-turns on a hexagonal lattice, no mirror',
    'pg': 'repeated by a glide (shifted half a cell and flipped), no mirror line',
    'pgg': 'repeated by two crossing glides and half-turns, no mirror line'}


def _score(result):
    detail = result.get('detail') or {}
    weights = MOSAIC_WEIGHTS if result.get('tiling') else WEIGHTS
    lost = sorted(((weights.get(k, 1 if k == 'unlike' else 0) * v, k)
                   for k, v in detail.items()), reverse=True)
    lost = [f'{"unlike the reference" if name == "unlike" else name} {points:.1f}' for points, name in lost if points >= 0.5][:4]
    text = f"Score {result['score']:.0f} = 100" + ''.join(f' - {part}' for part in lost)
    if result.get('improved') is not None and round(result['improved']) < round(result['score']):
        text += f" (improved from {result['improved']:.0f})"
    return text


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
    ] + ([result['reference']] if result.get('reference') else []) \
      + ([describe_defects(result['defects'])] if result.get('defects') else [])
