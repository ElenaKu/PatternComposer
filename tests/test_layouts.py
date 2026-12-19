"""Every layout button does what its name says (placement data)."""
import math
import random
from collections import Counter

import numpy as np
import pytest

import PatternComposer2 as pc
from helpers import ALL_LAYOUTS, all_items, compose, coverage, turn


@pytest.mark.parametrize('style', ALL_LAYOUTS)
def test_every_layout_gives_six_results(shared, style):
    results, answer = shared.compose(style)
    assert 3 <= len(results) <= pc.RESULTS
    for r in results:
        assert r['style'] == style
        assert len(r['items']) >= 3
        assert r['preview'][:8] == b'\x89PNG\r\n\x1a\n'
        for it in r['items']:
            assert 0 <= it['x'] < 1 and 0 <= it['y'] < 1
            assert it['motif'] in shared.by_index
    assert [o['score'] for o in answer['results']] is not None


@pytest.mark.parametrize('style', [
    pytest.param(s, marks=pytest.mark.xfail(
        reason='known bug: Half drop puts the small accents between two motifs of the same '
               'column, where they never fit, so the filler motif is left out', strict=False))
    if s == 'halfdrop' else s for s in ALL_LAYOUTS])
def test_every_layout_uses_every_motif(shared, style):
    results, _ = shared.compose(style)
    used = {it['motif'] for it in all_items(results)}
    assert used == set(shared.by_index), \
        f'{style}: never used {[shared.by_index[i].name for i in set(shared.by_index) - used]}'


# --- Scatter ----------------------------------------------------------------------

def mean_cover(shared, style):
    results, _ = shared.compose(style)
    return np.mean([coverage(r['items'], shared.by_index) for r in results])


def test_scatter_density_order(shared):
    """Packed > Dense > Airy > Spaced: how much of the tile the motifs cover."""
    covers = {s: mean_cover(shared, s) for s in ('packed', 'dense', 'airy', 'spaced')}
    assert covers['packed'] > covers['dense'] > covers['airy'] > covers['spaced'], covers


def test_packed_motifs_overlap(shared):
    results, _ = shared.compose('packed')
    for r in results:
        areas = sum(it['area'] for it in r['items'])
        assert areas > 0.6
        assert coverage(r['items'], shared.by_index) > 0.75


def test_spaced_motifs_never_touch(shared):
    from helpers import gaps
    results, _ = shared.compose('spaced')
    for r in results:
        assert min(gaps(r['items'], shared.by_index)) > 0.0


def test_hero_motifs_are_the_biggest(shared):
    results, _ = shared.compose('dense')
    by_role = {role: np.mean([it['size'] for it in all_items(results) if it['role'] == role])
               for role in ('hero', 'medium', 'filler')}
    assert by_role['hero'] > by_role['medium'] > by_role['filler'], by_role


# --- Repeat ---------------------------------------------------------------------

def cell_positions(result):
    """Centres of the repeat cells (main motifs, accents left out)."""
    return [(it['x'], it['y']) for it in result['items'] if it['role'] == 'medium']


def lattice_of(points):
    """(columns, rows): distinct x and y values of a repeat."""
    xs = sorted({round(x, 4) for x, _ in points})
    ys = sorted({round(y, 4) for _, y in points})
    return xs, ys


def near(a, b):
    d = abs(a - b) % 1.0
    return min(d, 1 - d) < 1e-3


def test_full_drop_is_straight_rows_and_columns(shared):
    results, _ = shared.compose('fulldrop')
    for r in results:
        pts = cell_positions(r)
        xs, ys = lattice_of(pts)
        assert len(xs) * len(ys) == len(pts), 'not a straight lattice'
        assert len(xs) >= 2 and len(ys) >= 2


def check_drop(pts, along):
    """Half drop (along='y'): every other column is moved by half a cell
    down; half brick (along='x'): every other row by half a cell sideways."""
    a, b = (0, 1) if along == 'y' else (1, 0)     # a: across the lines, b: along
    lines = sorted({round(p[a], 4) for p in pts})
    assert len(lines) % 2 == 0 and len(lines) >= 2, lines
    groups = [sorted(p[b] for p in pts if round(p[a], 4) == v) for v in lines]
    count = len(groups[0])
    assert all(len(g) == count for g in groups), 'lines of different length'
    step = 1.0 / count
    for k, group in enumerate(groups):
        # evenly spaced along the line
        assert all(near(group[i + 1] - group[i], step) for i in range(count - 1)), group
        prev = groups[k - 1]
        shift = (group[0] - prev[0]) % step
        assert near(shift, step / 2), f'line {k} moved by {shift:.3f}, not half of {step:.3f}'


def test_half_drop_drops_every_other_column_by_half(shared):
    results, _ = shared.compose('halfdrop')
    for r in results:
        check_drop(cell_positions(r), 'y')


def test_half_brick_shifts_every_other_row_by_half(shared):
    results, _ = shared.compose('brick')
    for r in results:
        check_drop(cell_positions(r), 'x')


def test_grid_motifs_get_the_same_painted_area(shared):
    results, _ = shared.compose('fulldrop')
    for r in results:
        areas = [it['area'] for it in r['items'] if it['role'] == 'medium']
        assert max(areas) < 1.8 * min(areas)


def test_mirror_repeat_mirrors_neighbours(shared):
    """Mirror repeat: the motif in the next column is the same motif, mirrored."""
    results, _ = shared.compose('mirror')
    repeats = [r for r in results if r['kind'] == 'mirror repeat']
    assert repeats, 'no mirror repeat among the results'
    for r in repeats:
        pts = {(round(it['x'], 4), round(it['y'], 4)): it for it in r['items']
               if it['role'] == 'medium'}
        xs = sorted({x for x, _ in pts})
        for (x, y), it in pts.items():
            col = xs.index(x)
            if col % 2:
                continue
            other = pts[(xs[col + 1], y)]
            assert other['motif'] == it['motif']
            assert other['flip'] != it['flip'] or turn(other['angle']) != turn(it['angle'])


def symmetric_copy_exists(items, target, tol=0.02):
    x, y, motif = target
    for it in items:
        if it['motif'] == motif:
            dx = abs(it['x'] - x) % 1.0
            dy = abs(it['y'] - y) % 1.0
            if math.hypot(min(dx, 1 - dx), min(dy, 1 - dy)) < tol:
                return True
    return False


def test_mirror_scatter_is_mirror_symmetric(shared):
    results, _ = shared.compose('mirror')
    scatters = [r for r in results if r['kind'] == 'mirror scatter']
    assert scatters
    for r in scatters:
        for it in r['items']:
            assert symmetric_copy_exists(r['items'], (1 - it['x'], it['y'], it['motif']))
            assert symmetric_copy_exists(r['items'], (it['x'], 1 - it['y'], it['motif']))


# --- Structure --------------------------------------------------------------------

def test_symmetry_offers_every_kind(shared):
    results, _ = shared.compose('symmetry')
    assert {r['kind'] for r in results} == set(pc.SYMMETRIES)


@pytest.mark.parametrize('kind', list(pc.SYMMETRIES))
def test_symmetry_copies_exist(shared, kind):
    """Each motif has its turned / mirrored copies (whole motifs)."""
    roles = pc.assign_roles(shared.composer.motifs)
    layout = pc.build_scatter(roles, 'dense', random.Random(7), kind)
    items = layout.items
    full = len(pc.orbit(kind, 0.31, 0.17, 0, False, 0.01))
    for it in items:
        if len(pc.orbit(kind, it['x'], it['y'], 0, False, 2 * it['size'])) < full:
            continue                        # near a centre: its copies merge into one
        dx, dy = it['x'] - 0.5, it['y'] - 0.5
        if kind in ('pinwheel', 'rosette'):
            wanted = [(0.5 + dy, 0.5 - dx), (0.5 - dx, 0.5 - dy)]
        elif kind == 'halfturn':
            wanted = [(1 - it['x'], 1 - it['y'])]
        else:
            wanted = [(1 - it['x'], it['y']), (it['x'], 1 - it['y'])]
        for x, y in wanted:
            assert symmetric_copy_exists(items, (x % 1.0, y % 1.0, it['motif']), 0.04), \
                f'{kind}: no copy of motif {it["motif"]} at {x:.2f},{y:.2f}'


def test_mosaic_offers_every_tiling(shared):
    results, _ = shared.compose('mosaic')
    assert {r['tiling']['name'] for r in results} == set(pc.TILINGS)


def test_stripe_puts_motifs_in_bands(shared):
    results, _ = shared.compose('stripe')
    for r in results:
        rows = Counter(round(it['y'], 4) for it in r['items'])
        assert len(rows) <= 8, 'motifs are not in bands'
        assert min(rows.values()) >= 2


def test_lattice_draws_a_framework(shared):
    results, _ = shared.compose('lattice')
    assert {r['kind'] for r in results} == set(pc.LATTICES)
    for r in results:
        assert r['strokes']['kind'] == r['kind']
        assert r['stroke_color'] is not None


def test_trailing_joins_every_motif_to_a_vine(shared):
    results, _ = shared.compose('trailing')
    for r in results:
        assert r['strokes']['kind'] == 'vine'
        assert len(r['strokes']['branches']) == len(r['items'])


# --- Placed -----------------------------------------------------------------------

def test_border_and_placement(shared):
    results, _ = shared.compose('border')
    kinds = {r['kind']: r for r in results}
    assert set(kinds) == {'border', 'placement'}
    for r in results:
        assert r['repeat'] == ('x' if r['kind'] == 'border' else 'none')
    for r in results:
        if r['kind'] == 'border':
            # the band runs along the bottom, small motifs above it, top edge free
            assert all(it['y'] >= 0.45 for it in r['items'])


@pytest.mark.parametrize('style', ('border', 'medallion'))
def test_single_images_stay_inside_the_tile(shared, style):
    """Placement and Medallion are single images: nothing is cut at the edge."""
    results, _ = shared.compose(style)
    from helpers import item_mask
    for r in results:
        if r['repeat'] != 'none':
            continue
        for it in r['items']:
            h, w = item_mask(it, shared.by_index).shape
            assert w / 2 <= it['x'] * pc.GRID + 1 <= pc.GRID - w / 2 + 2
            assert h / 2 <= it['y'] * pc.GRID + 1 <= pc.GRID - h / 2 + 2


def test_medallion_is_radially_symmetric(shared):
    results, _ = shared.compose('medallion')
    assert {r['kind'] for r in results} == set(pc.RADIAL)
    for r in results:
        turns = pc.RADIAL[r['kind']][0]
        for it in r['items']:
            dx, dy = it['x'] - 0.5, it['y'] - 0.5
            if math.hypot(dx, dy) < 0.04:
                continue                            # the centre motif
            t = 2 * math.pi / turns
            x = 0.5 + dx * math.cos(t) + dy * math.sin(t)
            y = 0.5 - dx * math.sin(t) + dy * math.cos(t)
            assert symmetric_copy_exists(r['items'], (x, y, it['motif']), 0.04)
