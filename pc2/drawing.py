"""Layers and drawing (the separate editor page draw.html, opened with Draw).

The composed motifs are one layer; the user's own layers go above or below
it and hold vector strokes and shapes drawn on a seamless tile: every stroke is
drawn nine times (shifted by a tile each way) and clipped to the tile, so what
crosses an edge comes back on the opposite side. Saved as an SVG (strokes stay
paths, motifs stay vectors) + a PNG rendered from that SVG, and the drawing as
JSON next to them so it can be opened again.

Drawing units: the editor tile is DRAW_T x DRAW_T; the saved SVG scales that to
TILE_PX.
"""

import io
import json
import re
import time

from PIL import Image

from .config import OUTPUT_DIR, TILE_PX
from .svg_export import render_svg_result

DRAW_T = 1000
PATH_D = re.compile(r'^[MLHVCSQTAZmlhvcsqtaz0-9eE.,\s+-]{1,200000}$')
HEX = re.compile(r'^#[0-9a-fA-F]{6}$')
MAX_LAYERS = 12


def clean_layers(layers):
    """The drawing as sent by the page, checked: layers of paths."""
    out = []
    for layer in (layers or [])[:MAX_LAYERS]:
        kind = layer.get('kind') if layer.get('kind') in ('motifs', 'ground') else 'draw'
        paths = []
        for p in (layer.get('paths') or [])[:5000] if kind == 'draw' else []:
            d = str(p.get('d', ''))
            if not PATH_D.match(d):
                continue
            stroke = p.get('stroke') if HEX.match(str(p.get('stroke', ''))) else None
            fill = p.get('fill') if HEX.match(str(p.get('fill', ''))) else None
            paths.append(dict(d=d, stroke=stroke, fill=fill,
                              width=max(0.2, min(200.0, float(p.get('width', 4)))),
                              opacity=max(0.05, min(1.0, float(p.get('opacity', 1))))))
        out.append(dict(kind=kind, name=str(layer.get('name', ''))[:40],
                        visible=bool(layer.get('visible', True)), paths=paths))
    return out


def path_markup(p):
    style = (f'fill="{p["fill"] or "none"}" stroke="{p["stroke"] or "none"}" '
             f'stroke-width="{p["width"]:g}" stroke-linecap="round" stroke-linejoin="round"')
    if p['opacity'] < 1:
        style += f' opacity="{p["opacity"]:g}"'
    return f'<path d="{p["d"]}" {style}/>'


def layer_markup(layer, number):
    """One drawn layer: every path nine times (seamless), in drawing units."""
    if not layer['visible'] or not layer['paths']:
        return ''
    gid = f'pc_draw{number}'
    inner = '\n'.join(path_markup(p) for p in layer['paths'])
    k = TILE_PX / DRAW_T
    shifts = ''.join(f'<use xlink:href="#{gid}" transform="translate({dx} {dy})"/>'
                     for dx in (-DRAW_T, 0, DRAW_T) for dy in (-DRAW_T, 0, DRAW_T)
                     if dx or dy)
    name = re.sub(r'[^\w -]', '', layer['name']) or f'Layer {number}'
    return (f'<g inkscape:groupmode="layer" inkscape:label="{name}" '
            f'transform="scale({k:g})"><g id="{gid}">{inner}</g>{shifts}</g>')


class DrawingMixin:
    def drawing_svg(self, key, background, layers):
        """The whole drawing as an SVG document (text)."""
        full = self.results[key]
        result = dict(full, background=None, mesh=None, mosaic_ground=None)
        svg = render_svg_result(result, self.by_index)[0]
        start = svg.index('<g id="pc_one" clip-path="url(#pc_tile)">\n') + \
            len('<g id="pc_one" clip-path="url(#pc_tile)">\n')
        end = svg.rindex('\n</g>')
        motifs = svg[start:end]
        parts = []
        if background and HEX.match(background):
            parts.append(f'<rect width="{TILE_PX}" height="{TILE_PX}" fill="{background}"/>')
        for n, layer in enumerate(layers, 1):
            if layer['kind'] == 'ground':     # the toned mosaic under the motifs
                if layer['visible'] and full.get('mosaic_ground'):
                    from .hybrid import ground_image
                    from .svg_export import data_uri
                    image = ground_image(full['mosaic_ground'], self.by_index, None, 2048)
                    parts.append('<g inkscape:groupmode="layer" inkscape:label="Mosaic">'
                                 f'<image width="{TILE_PX}" height="{TILE_PX}" '
                                 'preserveAspectRatio="none" '
                                 f'xlink:href="{data_uri(image)}"/></g>')
            elif layer['kind'] == 'motifs':
                if layer['visible']:
                    parts.append('<g inkscape:groupmode="layer" inkscape:label="Motifs">'
                                 + motifs + '</g>')
            else:
                parts.append(layer_markup(layer, n))
        svg = svg[:start] + '\n'.join(p for p in parts if p) + svg[end:]
        return svg.replace('<svg xmlns=', '<svg xmlns:inkscape='
                           '"http://www.inkscape.org/namespaces/inkscape" xmlns=', 1)

    def save_drawing(self, key, background, layers):
        """SVG + PNG + the drawing (JSON) in composed_patterns/drawn."""
        layers = clean_layers(layers)
        started = time.time()
        svg = self.drawing_svg(key, background, layers)
        out = self.root / OUTPUT_DIR / 'drawn'
        out.mkdir(parents=True, exist_ok=True)
        stem = self.file_name(dict(self.results[key], background=None)) + '_drawn'
        number = 1
        while (out / f'{stem}_{number:02d}.svg').exists():
            number += 1
        name = f'{stem}_{number:02d}'
        (out / f'{name}.svg').write_text(svg, encoding='utf-8')
        (out / f'{name}.json').write_text(json.dumps(dict(background=background,
                                                          layers=layers)), encoding='utf-8')
        try:
            import resvg_py
            sized = re.sub(r'width="[\d.]+mm" height="[\d.]+mm"',
                           f'width="{TILE_PX}" height="{TILE_PX}"', svg, count=1)
            try:
                data = resvg_py.svg_to_bytes(svg_string=sized)
            except TypeError:
                data = resvg_py.svg_to_bytes(sized)
            image = Image.open(io.BytesIO(bytes(data)))
            image.save(out / f'{name}.png', dpi=(300, 300))
        except Exception as error:          # the SVG is the main file
            print(f'  drawing PNG not made: {error}')
        print(f'  saved drawing {out / name}.svg in {time.time() - started:.1f}s')
        return str(out / f'{name}.svg')

    def drawing_tile(self, key, px=1200, layer='motifs'):
        """A composed layer for the editor, larger than a preview: the motifs only,
        or (layer 'ground') the toned mosaic under them."""
        from .render import png_bytes, render_result
        result = self.results[key]
        cache = result.setdefault('_draw_tile', {})
        if (px, layer) not in cache:
            if layer == 'ground' and result.get('mosaic_ground'):
                from .hybrid import ground_image
                image = ground_image(result['mosaic_ground'], self.by_index, None, px)
            else:
                image = render_result(dict(result, background=None, mesh=None,
                                           mosaic_ground=None), self.by_index, px)
            cache[(px, layer)] = png_bytes(image)
        return cache[(px, layer)]
