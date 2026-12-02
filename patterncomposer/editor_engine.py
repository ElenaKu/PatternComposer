"""The editor's layouts, gap filling, roles and score, done by the composer.

The editor (pattern_ui.py) keeps vector motifs (vector.Motif: SVG markup) and
placements (motif, x, y, scale, angle, flip) in tile units (vector.TILE_SIZE),
angle clockwise. The composer works on raster silhouettes (motifs.Motif) with
positions as shares of the tile and angles counter-clockwise. This module
converts between the two, so there is one engine for both.
"""

from pathlib import Path

from .analytics import role_order
from .builders import build_scatter, fill_holes
from .config import GRID
from .layout import Layout
from .motifs import Motif as RasterMotif
from .scoring import score_layout
from .vector import ROLE_NAMES, TILE_SIZE

_raster = {}


def raster(motif):
    """The composer's silhouette of an editor motif (same SVG file), cached."""
    path = Path(motif.path)
    key = (str(path), motif.index)
    if key not in _raster:
        r = RasterMotif(motif.index, path, path.parent)
        r.load()
        r.mode = 'upright' if getattr(motif, 'upright', False) else ''
        _raster[key] = r
    return _raster[key]


def clear():
    _raster.clear()


def longest(motif):
    return max(motif.width, motif.height, 1e-9)


def assign_roles(motifs, root):
    """Role from the parent folder name (hero / medium / filler ...), else by
    the composer's role order (visual weight, contrast, complexity)."""
    root = Path(root)
    for m in motifs:
        parent = Path(m.path).parent
        m.role = ROLE_NAMES.get(parent.name.lower()) if parent != root else None
    rest = [m for m in motifs if not m.role]
    if rest:
        by_raster = {id(raster(m)): m for m in rest}
        ranked = [by_raster[id(r)] for r in role_order([raster(m) for m in rest])]
        n = len(ranked)
        heroes, fillers = max(1, round(0.3 * n)), (round(0.3 * n) if n >= 4 else 0)
        for i, m in enumerate(ranked):
            m.role = 'hero' if i < heroes else 'filler' if i >= n - fillers else 'medium'
    if not any(m.role == 'hero' for m in motifs):
        motifs[0].role = 'hero'


def to_layout(placements, margin_px=1, style='dense'):
    """Editor placements -> composer Layout (motifs keep their own order)."""
    layout = Layout(style)
    for m, x, y, scale, angle, flip in placements:
        r = raster(m)
        size = scale * longest(m) / TILE_SIZE
        layout.add(r, getattr(m, 'role', None) if m.role in ('hero', 'medium', 'filler')
                   else 'medium', x / TILE_SIZE, y / TILE_SIZE, size / r.size,
                   (-angle) % 360, flip < 0, margin_px)
    return layout


def from_items(items, motifs_by_index):
    """Composer items -> editor placements."""
    out = []
    for it in sorted(items, key=lambda it: it.get('z', 0)):
        m = motifs_by_index[it['motif']]
        out.append((m, it['x'] * TILE_SIZE, it['y'] * TILE_SIZE,
                    it['size'] * TILE_SIZE / longest(m), (-it['angle']) % 360,
                    -1 if it['flip'] else 1))
    return out


def fill(placements, fillers, rng, settings):
    """Fillers into the holes of the editor's tile; returns (placements, added)."""
    gap = float(settings.get('gap', 0.012))
    margin_px = max(1, round(gap * GRID))
    layout = to_layout(placements, margin_px)
    before = len(layout.items)
    low = float(settings.get('filler_min', 0.045))
    high = float(settings.get('filler_max_size', 0.11))
    style = dict(layout.params, filler=(low + high) / 2, medium=high, hole=low * 1.2)
    rasters = [raster(m) for m in fillers]
    fill_holes(layout, rasters, style, rng, 'auto', None, margin_px, hole_factor=1.0,
               spread=len(rasters) > 1,
               limit=int(settings.get('filler_max', 8)) * max(1, len(rasters)))
    by_index = {m.index: m for m in fillers}
    added = from_items(layout.items[before:], by_index)
    return list(placements) + added, len(added)


def auto(motifs, settings, rng):
    """One scored layout from the editor's Auto settings: (score, placements,
    detail). Score 0..100, higher is better (the composer's score)."""
    roles = {r: [raster(m) for m in motifs if m.role == r] for r in ('hero', 'medium', 'filler')}
    if not roles['hero']:
        raise ValueError('Mark at least one motif as hero.')
    roles['medium'] = roles['medium'] or roles['hero']
    roles['filler'] = roles['filler'] or roles['medium']
    mean = lambda a, b: (float(settings[a]) + float(settings[b])) / 2
    overrides = dict(hero=mean('hero_min', 'hero_max'), medium=mean('medium_min', 'medium_max'),
                     filler=mean('filler_min', 'filler_max_size'),
                     coverage=float(settings['density']) / 0.8, margin=float(settings['gap']))
    layout = build_scatter(roles, 'dense', rng, overrides=overrides)
    by_index = {m.index: m for m in motifs}
    score, detail = score_layout(layout, {r.index: r for pool in roles.values() for r in pool})
    return score, from_items(layout.items, by_index), detail
