"""Rotation (Auto / Off / Tilt / Free) and the per-motif upright badges."""
import numpy as np
import pytest

import PatternComposer2 as pc
from helpers import ALL_LAYOUTS, all_items, compose, item_mask, stamp, turn

TILT = 12          # Tilt turns a motif by at most this many degrees
ORDERED_STRAIGHT = ('grid', 'fulldrop', 'halfdrop', 'brick', 'stripe', 'lattice')


@pytest.mark.parametrize('style', ALL_LAYOUTS + ('collection',))
def test_rotation_off_turns_nothing(shared, style):
    """Rotation Off: no motif is turned in any layout (Two-way, Mirror,
    Symmetry, Medallion and Tossed included), and Mosaic does not turn the
    whole kaleidoscope either."""
    results, _ = shared.compose(style, rotation='off')
    turned = sorted({turn(it['angle']) for it in all_items(results) if turn(it['angle'])})
    assert not turned, f'{style}: motifs turned by {turned} with Rotation Off'
    for r in results:
        if r.get('tiling'):
            assert r['tiling']['angle'] == 0, f'{style}: tile turned with Rotation Off'


@pytest.mark.parametrize('style', ('dense', 'airy', 'packed', 'spaced', 'oneway', 'border')
                         + ORDERED_STRAIGHT)
def test_rotation_tilt_only_tilts(shared, style):
    results, _ = shared.compose(style, rotation='tilt')
    angles = [turn(it['angle']) for it in all_items(results)]
    assert max(abs(a) for a in angles) <= TILT, f'{style}: {sorted(set(angles))}'


def test_rotation_tilt_two_way(shared):
    """Two-way + Tilt: up or upside down, each only slightly tilted."""
    results, _ = shared.compose('twoway', rotation='tilt')
    for it in all_items(results):
        a = turn(it['angle'])
        assert min(abs(a), 180 - abs(a)) <= TILT, a


@pytest.mark.parametrize('style', ('dense', 'airy', 'spaced'))
def test_rotation_tilt_actually_tilts(shared, style):
    """Tilt is not just Off: some motifs lean."""
    results, _ = shared.compose(style, rotation='tilt')
    assert any(turn(it['angle']) for it in all_items(results))


@pytest.mark.parametrize('style', ('dense', 'airy', 'packed', 'spaced', 'tossed'))
def test_rotation_free_turns_every_way(shared, style):
    results, _ = shared.compose(style, rotation='free')
    angles = {turn(it['angle']) for it in all_items(results)}
    assert len(angles) >= 8 and max(abs(a) for a in angles) > 45, sorted(angles)


@pytest.mark.parametrize('style', ('grid', 'stripe', 'lattice'))
def test_rotation_free_turns_ordered_layouts(shared, style):
    results, _ = shared.compose(style, rotation='free')
    assert max(abs(turn(it['angle'])) for it in all_items(results)) > TILT


def test_rotation_auto_upright_motifs_only_tilt(shared):
    """Auto: motifs that look upright (tulip, star) only tilt; others turn."""
    upright = {m.index for m in shared.composer.motifs if m.upright}
    assert upright, 'test motifs should include an upright one'
    results, _ = shared.compose('dense', rotation='auto')
    items = all_items(results)
    assert all(abs(turn(it['angle'])) <= TILT for it in items if it['motif'] in upright)
    assert any(abs(turn(it['angle'])) > TILT for it in items if it['motif'] not in upright)


@pytest.mark.parametrize('style', ORDERED_STRAIGHT)
def test_rotation_auto_keeps_ordered_layouts_straight(shared, style):
    results, _ = shared.compose(style, rotation='auto')
    assert all(turn(it['angle']) == 0 for it in all_items(results))


def test_one_way_faces_up(shared):
    for rotation in ('auto', 'free', 'off'):
        results, _ = shared.compose('oneway', rotation=rotation)
        assert all(turn(it['angle']) == 0 for it in all_items(results)), rotation


def test_two_way_turns_half_upside_down(shared):
    results, _ = shared.compose('twoway', rotation='auto')
    angles = [abs(turn(it['angle'])) for it in all_items(results)]
    assert set(angles) <= {0.0, 180.0}
    down = angles.count(180.0) / len(angles)
    assert 0.3 < down < 0.7, down


def test_tossed_turns_with_auto(shared):
    results, _ = shared.compose('tossed', rotation='auto')
    angles = {turn(it['angle']) for it in all_items(results)}
    assert len(angles) >= 8


# --- per-motif badge: upright only / bottom end hidden / top end hidden -----

UPRIGHT_LAYOUTS = tuple(s for s in ALL_LAYOUTS if s != 'mosaic')  # Mosaic mirrors the tile


@pytest.mark.parametrize('style,mode', [(s, 'upright') for s in UPRIGHT_LAYOUTS]
                         + [(s, 'bottom') for s in ('dense', 'twoway', 'symmetry', 'grid',
                                                    'trailing', 'medallion')]
                         + [(s, 'top') for s in ('airy', 'mirror', 'border')])
def test_marked_motif_never_turns(composer, motifs, style, mode):
    """A motif marked upright (also with a hidden end) stays upright with
    Rotation Free in every layout; only Two-way may stand it on its head."""
    leaf = motifs['leaf']                  # a motif that would normally turn
    composer.set_mode(leaf.index, mode)
    results, _ = compose(composer, style, rotation='free')
    mine = [it for it in all_items(results) if it['motif'] == leaf.index]
    assert mine, f'{style}: the marked motif was left out'
    allowed = {0.0, 180.0} if style == 'twoway' else {0.0}
    angles = {abs(turn(it['angle'])) for it in mine}
    assert angles <= allowed, f'{style}: marked motif turned by {sorted(angles)}'


def tucked_items(results, motif):
    for r in results:
        for it in r['items']:
            if it['motif'] == motif.index:
                yield r['items'], it


def test_tucked_end_lies_under_another_motif(composer, motifs):
    """Bottom end hidden: the motif's end really lies on the motifs listed as
    its covers, and it is drawn below them."""
    leaf = motifs['leaf']
    composer.set_mode(leaf.index, 'bottom')
    results, answer = compose(composer, 'dense')
    found = 0
    for items, it in tucked_items(results, leaf):
        found += 1
        assert it.get('tucked') == 'bottom'
        assert it['under'], 'tucked motif with nothing over its end'
        for host in it['under']:
            assert items[host]['z'] > it['z'], 'cover drawn below the tucked end'
        # the end's cells must lie on the covers' silhouettes
        size_px = max(3, round(it['size'] * pc.GRID / leaf.size))
        tip, _ = leaf.tip(size_px, it['flip'])
        end = np.zeros((pc.GRID, pc.GRID), bool)
        stamp(end, tip, it)
        cover = np.zeros_like(end)
        for host in it['under']:
            stamp(cover, item_mask(items[host], composer.by_index), items[host])
        assert (end & cover).sum() >= 0.6 * end.sum(), 'end not hidden'
    assert found, 'no tucked motif placed'
    assert not answer['warning']


@pytest.mark.xfail(reason='known bug: a big motif (hero) with a hidden end is left out '
                          'of most results without any warning', strict=False)
@pytest.mark.parametrize('name', ('tulip', 'rose'))
@pytest.mark.parametrize('mode', ('bottom', 'top'))
def test_marked_motif_is_not_dropped_silently(composer, motifs, name, mode):
    """A motif with a hidden end appears in every result, or the user is told
    why it could not be placed."""
    motif = motifs[name]
    composer.set_mode(motif.index, mode)
    results, answer = compose(composer, 'dense')
    missing = sum(1 for r in results if all(it['motif'] != motif.index for it in r['items']))
    assert missing == 0 or answer['warning'], \
        f'{name} ({mode} end hidden) missing from {missing} of {len(results)} results, no warning'


def test_only_tucked_motifs_still_make_a_pattern(composer, motifs):
    tulip = motifs['tulip']
    composer.set_mode(tulip.index, 'bottom')
    results, _ = compose(composer, 'dense', names={'tulip'})
    assert all(len(r['items']) >= 4 for r in results)


@pytest.mark.parametrize('style', ('grid', 'stripe', 'lattice', 'trailing'))
def test_ordered_layouts_warn_that_ends_show(composer, motifs, style):
    composer.set_mode(motifs['tulip'].index, 'bottom')
    _, answer = compose(composer, style)
    assert 'does not hide' in answer['warning']
