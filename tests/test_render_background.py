"""Seamless tiles, Background Flat / Mesh and My colours."""
from collections import Counter

import numpy as np
import pytest

import PatternComposer2 as pc
from helpers import ALL_LAYOUTS, compose

PX = 192


def shifted(items, dx, dy):
    return [dict(it, x=(it['x'] + dx) % 1.0, y=(it['y'] + dy) % 1.0) for it in items]


def same_but_rounding(a, b):
    """Share of pixels that differ, allowing a 1 px shift (position rounding)."""
    best = None
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            diff = np.abs(np.roll(a, (dy, dx), axis=(0, 1)) - b).max(axis=2)
            best = diff if best is None else np.minimum(best, diff)
    return float((best > 40).mean())


@pytest.mark.parametrize('style', [s for s in ALL_LAYOUTS if s not in ('mosaic', 'medallion')])
def test_motifs_wrap_around_the_edges(shared, style):
    """Seamless: a motif that runs off one edge comes back on the other side.
    Moving every motif by half a tile must give the same tile, rolled by half
    (a border only repeats left-right)."""
    results, _ = shared.compose(style)
    for r in results:
        if r['repeat'] == 'none':
            continue
        dy = 0.5 if r['repeat'] == 'xy' else 0.0
        bg = r['background']
        tile = np.asarray(pc.render_tile(r['items'], shared.by_index, bg, PX), np.int16)
        moved = np.asarray(pc.render_tile(shifted(r['items'], 0.5, dy), shared.by_index,
                                          bg, PX), np.int16)
        rolled = np.roll(tile, (round(dy * PX), PX // 2), axis=(0, 1))
        assert same_but_rounding(rolled, moved) < 0.002, f'{style}: tile is not seamless'


def seam_jump(image, axis):
    """Difference across the wrap seam compared with the biggest difference
    between any two neighbouring rows / columns inside the tile (<= 1: no seam)."""
    a = np.asarray(image, np.float64)
    if axis == 0:
        a = a.transpose(1, 0, 2)
    steps = np.abs(np.diff(a, axis=1)).mean(axis=(0, 2))
    seam = np.abs(a[:, 0] - a[:, -1]).mean()
    return seam / max(steps.max(), 0.5)


@pytest.mark.parametrize('style', ('dense', 'stripe', 'lattice', 'trailing', 'border'))
@pytest.mark.parametrize('bg', ('flat', 'mesh'))
def test_background_and_lines_have_no_seam(shared, style, bg):
    """Mesh gradient and the drawn lines (lattice, vines, ribbons) repeat
    seamlessly too."""
    results, _ = shared.compose(style, bg=bg)
    for r in results:
        if r['repeat'] == 'none':
            continue
        image = pc.render_result(dict(r, items=[]), shared.by_index, PX)
        for axis in ((1,) if r['repeat'] == 'x' else (0, 1)):
            jump = seam_jump(image, axis)
            assert jump < 1.3, f'{style} {r.get("kind")}: seam {jump:.1f}x along axis {axis}'


@pytest.mark.parametrize('name', list(pc.TILINGS))
def test_mosaic_tilings_repeat(name):
    """Mosaic: the folded (mirrored) plane repeats with the tile's period."""
    period_x, period_y, _ = pc.TILINGS[name]
    rng = np.random.default_rng(1)
    x, y = rng.uniform(0, 6, 2000), rng.uniform(0, 6, 2000)
    fx, fy = pc.fold(name, x, y)
    for sx, sy in ((period_x, 0), (0, period_y)):
        gx, gy = pc.fold(name, x + sx, y + sy)
        assert np.allclose(fx, gx, atol=1e-6) and np.allclose(fy, gy, atol=1e-6)


def ground(image):
    """The most common colour of a rendered tile (its background)."""
    pixels = np.asarray(image).reshape(-1, 3)
    return Counter(map(tuple, pixels)).most_common(1)[0][0]


def test_flat_background_is_one_colour_from_the_palette(shared):
    results, _ = shared.compose('airy', bg='flat')
    picked = [rgb for _, rgb in pc.pick_backgrounds(shared.composer.motifs)]
    for r in results:
        assert r['mesh'] is None
        assert tuple(r['background']) in picked
        assert ground(pc.render_result(r, shared.by_index, PX)) == tuple(r['background'])
    assert len({tuple(r['background']) for r in results}) == min(len(picked), len(results))


def test_backgrounds_never_swallow_the_motifs(shared):
    for name, rgb in pc.pick_backgrounds(shared.composer.motifs):
        assert pc.melts(shared.composer.motifs, rgb) < 0.35, name


def test_mesh_background_is_a_gradient(shared):
    results, _ = shared.compose('spaced', bg='mesh')
    for r in results:
        assert isinstance(r['mesh'], int)
        empty = pc.render_result(dict(r, items=[]), shared.by_index, PX)
        colours = len(set(map(tuple, np.asarray(empty).reshape(-1, 3))))
        assert colours > 50, 'mesh looks flat'
        mean = np.asarray(empty, np.float64).reshape(-1, 3).mean(axis=0)
        assert np.abs(mean - r['background']).max() < 60, 'mesh far from its base colour'


def test_mesh_seed_repeats_the_same_picture(shared):
    a = pc.mesh_background((200, 180, 160), 42, 96)
    b = pc.mesh_background((200, 180, 160), 42, 96)
    c = pc.mesh_background((200, 180, 160), 43, 96)
    assert np.array_equal(np.asarray(a), np.asarray(b))
    assert not np.array_equal(np.asarray(a), np.asarray(c))


def test_my_colours_come_first(shared):
    results, _ = shared.compose('airy', colors=['#123456', '#abcdef'])
    assert tuple(results[0]['background']) == (0x12, 0x34, 0x56)
    assert tuple(results[1]['background']) == (0xab, 0xcd, 0xef)
    assert results[0]['background_name'] == 'custom #123456'
    picked = [rgb for _, rgb in pc.pick_backgrounds(shared.composer.motifs)]
    assert tuple(results[2]['background']) == picked[0]
    assert ground(pc.render_result(results[0], shared.by_index, PX)) == (0x12, 0x34, 0x56)


def test_my_colours_with_mesh(shared):
    results, _ = shared.compose('spaced', bg='mesh', colors=['#204060'])
    r = results[0]
    assert tuple(r['background']) == (0x20, 0x40, 0x60) and r['mesh'] is not None
    empty = np.asarray(pc.render_result(dict(r, items=[]), shared.by_index, PX), np.float64)
    assert np.abs(empty.reshape(-1, 3).mean(axis=0) - (0x20, 0x40, 0x60)).max() < 60


def test_mosaic_tile_size_matches_its_tiling(shared):
    results, _ = shared.compose('mosaic')
    for r in results:
        image = pc.render_result(r, shared.by_index, PX)
        assert image.size == pc.tiling_size(r['tiling']['name'], PX)
