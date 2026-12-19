"""Collection, Save PNG / Save collection / Save SVG, motif settings file."""
import io
import json
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np
import pytest
from PIL import Image

import PatternComposer2 as pc
from conftest import make_folder
from helpers import all_items, compose


# --- Collection ---------------------------------------------------------------------

def test_collection_has_every_piece_in_one_palette(composer):
    results, answer = compose(composer, 'collection')
    assert [r['piece'] for r in results] == list(pc.PIECES)
    assert len(answer['palette']) == 5
    assert all(c.startswith('#') and len(c) == 7 for c in answer['palette'])
    assert answer['collection'] in composer.collections
    for r in results:
        assert r['collection'] == answer['collection']
        if r['piece'] in ('hero', 'blender', 'trailing'):
            assert r['items']
        else:
            assert r['geo'] and not r['items']


def test_collection_more_gives_the_next_hero_kind(composer):
    kinds = [compose(composer, 'collection')[0][0]['kind'] for _ in pc.HERO_KINDS]
    assert kinds == [pc.HERO_LABELS[k] for k in pc.HERO_KINDS]


def test_collection_blender_uses_the_simplest_motif(composer):
    results, _ = compose(composer, 'collection')
    simplest = min(composer.motifs, key=lambda m: m.complexity)
    blender = next(r for r in results if r['piece'] == 'blender')
    assert {it['motif'] for it in blender['items']} == {simplest.index}


def test_collection_honours_size_and_background(composer):
    small, _ = compose(composer, 'collection', scale=0.75)
    composer.collection_count = 0
    large, _ = compose(composer, 'collection', scale=1.8, bg='mesh')
    size = lambda rs: np.mean([it['size'] for it in all_items(rs)])
    assert size(large) > 1.3 * size(small)
    for r in large:
        if r['piece'] in ('hero', 'blender', 'trailing'):
            assert r['mesh'] is not None
    assert all(r['mesh'] is None for r in small)


def test_save_collection_writes_every_file(composer):
    _, answer = compose(composer, 'collection')
    folder = composer.save_collection(answer['collection'])
    folder = Path(folder)
    pngs = sorted(p.name for p in folder.glob('0*.png'))
    assert len(pngs) == len(pc.PIECES)
    assert (folder / 'board.png').exists()
    data = json.loads((folder / 'collection.json').read_text(encoding='utf-8'))
    assert [p['piece'] for p in data['pieces']] == list(pc.PIECES)
    for name in pngs:
        assert Image.open(folder / name).size == (pc.TILE_PX, pc.TILE_PX)


# --- Save PNG ------------------------------------------------------------------------

@pytest.mark.parametrize('style', ('dense', 'fulldrop', 'lattice', 'mosaic', 'border',
                                   'medallion'))
def test_save_png_writes_tile_preview_and_layout(composer, style):
    """Tile + 3 x 3 repeat preview (3 x 1 for a border, none for a single
    image) + the layout file."""
    results, answer = compose(composer, style)
    for out in answer['results']:
        result = composer.results[out['id']]
        rows = {'xy': 3, 'x': 1, 'none': 0}[result['repeat']]
        path = composer.save(out['id'])
        path = Path(path)
        tile = Image.open(path)
        if result.get('tiling'):
            assert tile.size == pc.tiling_size(result['tiling']['name'], tile.width)
        else:
            assert tile.size == (pc.TILE_PX, pc.TILE_PX)
        assert round(tile.info['dpi'][0]) == 300
        previews = list((path.parent / 'previews').glob(path.stem + '_3x*.png'))
        if rows:
            sheet = Image.open(previews[0])
            assert sheet.width == 3 * pc.REPEAT_TILE_PX
            assert previews[0].stem.endswith(f'_3x{rows}')
        else:
            assert not previews, 'a single image needs no repeat preview'
        data = json.loads((path.parent / 'layouts' / (path.stem + '.json'))
                          .read_text(encoding='utf-8'))
        assert data['style'] == style and data['repeat'] == result['repeat']
        assert len(data['items']) == len(result['items'])
        assert all(it['file'].endswith('.png') for it in data['items'])


def test_saved_names_do_not_overwrite(composer):
    """Two patterns never overwrite each other's files."""
    _, answer = compose(composer, 'airy')
    first = composer.save(answer['results'][0]['id'])
    second = composer.save(answer['results'][1]['id'])
    assert first != second
    _, answer = compose(composer, 'airy')
    assert composer.save(answer['results'][0]['id']) not in (first, second)


# --- Motif settings (badges are remembered) -------------------------------------------

def test_badges_are_remembered(composer, motifs):
    composer.set_mode(motifs['tulip'].index, 'bottom')
    composer.set_size(motifs['star'].index, 1.45)
    composer.set_mode(motifs['leaf'].index, 'upright')
    composer.set_size(motifs['leaf'].index, 0.7)
    again = {m.name: m for m in pc.Composer(composer.root).motifs}
    assert again['tulip'].mode == 'bottom' and again['tulip'].size == 1.0
    assert again['star'].mode == '' and again['star'].size == 1.45
    assert again['leaf'].mode == 'upright' and again['leaf'].size == 0.7
    assert again['rose'].mode == '' and again['rose'].size == 1.0


def test_unknown_badge_is_refused(composer, motifs):
    with pytest.raises(ValueError):
        composer.set_mode(motifs['tulip'].index, 'sideways')


def test_broken_settings_file_is_ignored(tmp_path):
    folder = make_folder(tmp_path / 'm', names={'dot.png'})
    (folder / pc.OUTPUT_DIR).mkdir()
    (folder / pc.OUTPUT_DIR / pc.SETTINGS_FILE).write_text('{not json', encoding='utf-8')
    comp = pc.Composer(folder)
    assert comp.motifs[0].mode == '' and comp.motifs[0].size == 1.0


def test_saved_patterns_are_not_read_as_motifs(composer):
    _, answer = compose(composer, 'airy')
    composer.save(answer['results'][0]['id'])
    assert len(pc.Composer(composer.root).motifs) == len(composer.motifs)


# --- SVG motifs and Save SVG ------------------------------------------------------------

def has_resvg():
    try:
        import resvg_py  # noqa: F401
        return True
    except ImportError:
        return False


needs_resvg = pytest.mark.skipif(not has_resvg(), reason='pip install resvg-py')


@needs_resvg
def test_svg_motif_is_used(tmp_path):
    folder = make_folder(tmp_path / 'm', names={'rose.png', 'dot.png'}, svg=True)
    comp = pc.Composer(folder)
    bud = next(m for m in comp.motifs if m.path.suffix == '.svg')
    results, _ = compose(comp, 'dense')
    assert any(it['motif'] == bud.index for it in all_items(results))
    assert bud.master.mode == 'RGBA' and bud.master.getextrema()[3][0] == 0


needs_svg_export = pytest.mark.skipif(not hasattr(pc, 'render_svg_result'),
                                      reason='Save SVG is not in this version yet')


def svg_to_image(text):
    """Rasterise at the viewBox size (the file itself is sized in mm for print)."""
    import re
    import resvg_py
    box = re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', text)
    text = re.sub(r'(<svg[^>]*?) width="[^"]+" height="[^"]+"',
                  lambda m: f'{m.group(1)} width="{box.group(1)}" height="{box.group(2)}"',
                  text, count=1)
    try:
        data = resvg_py.svg_to_bytes(svg_string=text)
    except TypeError:
        data = resvg_py.svg_to_bytes(text)
    return Image.open(io.BytesIO(bytes(data))).convert('RGB')


@needs_svg_export
@needs_resvg
@pytest.mark.parametrize('style', ('dense', 'grid', 'lattice', 'trailing', 'border',
                                   'medallion', 'mosaic', 'collection'))
def test_save_svg_looks_like_the_png(tmp_path, style):
    folder = make_folder(tmp_path / 'm', svg=True)
    comp = pc.Composer(folder)
    results, answer = compose(comp, style)
    for out in answer['results'][:2] if style != 'collection' else answer['results']:
        result = comp.results[out['id']]
        text, _counts = pc.render_svg_result(result, comp.by_index, 192)
        root = ET.fromstring(text)
        assert root.tag.endswith('svg')
        svg = svg_to_image(text)
        png = pc.render_result(result, comp.by_index, svg.width).convert('RGB')
        assert png.size == svg.size
        diff = np.abs(np.asarray(png, np.int16) - np.asarray(svg, np.int16)).mean()
        assert diff < 12, f'{style}: SVG differs from PNG by {diff:.1f}'


@needs_svg_export
def test_save_svg_writes_a_file(composer):
    _, answer = compose(composer, 'dense')
    path = composer.save_svg(answer['results'][0]['id']).split(' (')[0]
    text = open(path, encoding='utf-8').read()
    ET.fromstring(text)
