"""SVG export: the same tile as vectors. An SVG motif is copied in as vectors
(defined once, placed with <use>), a PNG motif as an embedded image. Copies
that cross an edge are repeated on the opposite side and everything is
clipped to the tile, so the repeat is seamless like the PNG.
"""

import html
import io
import math
import re
import xml.etree.ElementTree as ET

import numpy as np
from PIL import Image

from .backgrounds import mesh_background
from .config import MASTER_PX, ROLE_ORDER, TILE_PX, TILINGS
from .motifs import strip_backdrop, svg_box
from .render import bottom_kept, render_result, scale_plan, without_ground
from .strokes import stroke_paths


SVG_NS = 'http://www.w3.org/2000/svg'
XLINK_NS = 'http://www.w3.org/1999/xlink'
XML_NS = 'http://www.w3.org/XML/1998/namespace'
SVG_SKIP = ('metadata', 'title', 'desc', 'script')
SVG_ROOT_SKIP = ('width', 'height', 'viewBox', 'x', 'y', 'version', 'id', 'style',
                 'preserveAspectRatio', 'baseProfile', 'enable-background')
SVG_MESH_PX = 2048          # a mesh background is a smooth image: this is plenty
SVG_DPI = 300               # print size of the SVG = the 300 dpi PNG


INKSCAPE = ' xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape"'


def num(v):
    text = f'{v:.3f}'.rstrip('0').rstrip('.')
    return '0' if text in ('', '-0') else text


def data_uri(image, kind='PNG'):
    import base64
    buffer = io.BytesIO()
    if kind == 'JPEG':
        image.convert('RGB').save(buffer, 'JPEG', quality=92)
    else:
        image.save(buffer, 'PNG', optimize=True)
    return f'data:image/{kind.lower()};base64,' + base64.b64encode(buffer.getvalue()).decode()


def svg_hex(rgb):
    return '#%02x%02x%02x' % tuple(int(v) for v in rgb)


def prefixed_urls(text, prefix):
    return re.sub(r'url\(\s*(["\']?)#([^"\')\s]+)\1\s*\)',
                  lambda m: f'url(#{prefix}{m.group(2)})', text)


def prefixed_css(css, prefix):
    """<style> text: ids and classes in the selectors get the motif's prefix."""
    def rule(m):
        selector = re.sub(r'([.#])(-?[A-Za-z_][\w-]*)',
                          lambda n: n.group(1) + prefix + n.group(2), m.group(1))
        return selector + '{' + prefixed_urls(m.group(2), prefix) + '}'
    css = re.sub(r'/\*.*?\*/', '', css, flags=re.S)
    return re.sub(r'([^{}]*)\{([^{}]*)\}', rule, css)


def clean_svg(element, prefix, ns):
    """Keep SVG content only (no Inkscape / Illustrator extras) and give every
    id and class the motif's prefix, so motifs in one file never clash."""
    for child in list(element):
        tag = child.tag if isinstance(child.tag, str) else ''
        local = tag.split('}')[-1]
        if (tag.split('}')[0][1:] if tag.startswith('{') else '') != ns \
                or local in SVG_SKIP:
            element.remove(child)
            continue
        child.tag = f'{{{SVG_NS}}}{local}'
        clean_svg(child, prefix, ns)
        if local == 'style' and child.text:
            child.text = prefixed_css(child.text, prefix)
    for name in list(element.attrib):
        value = element.attrib[name]
        if name.startswith('{') and not name.startswith(('{' + XLINK_NS, '{' + XML_NS)):
            del element.attrib[name]
        elif name == 'id':
            element.set(name, prefix + value)
        elif name == 'class':
            element.set(name, ' '.join(prefix + c for c in value.split()))
        elif name in ('href', f'{{{XLINK_NS}}}href') and value.startswith('#'):
            element.set(name, '#' + prefix + value[1:])
        elif 'url(' in value:
            element.set(name, prefixed_urls(value, prefix))


def svg_spills(text, box):
    """True if the drawing reaches outside its viewBox (that part was never drawn)."""
    try:
        import resvg_py
        root = ET.fromstring(text)
        vx, vy, w, h = box
        pad = 0.5 * max(w, h)
        root.set('viewBox', f'{vx - pad:g} {vy - pad:g} {w + 2 * pad:g} {h + 2 * pad:g}')
        k = 400 / (max(w, h) + 2 * pad)
        root.set('width', str(round((w + 2 * pad) * k)))
        root.set('height', str(round((h + 2 * pad) * k)))
        svg = ET.tostring(root, encoding='unicode')
        try:
            data = resvg_py.svg_to_bytes(svg_string=svg)
        except TypeError:
            data = resvg_py.svg_to_bytes(svg)
        alpha = np.asarray(Image.open(io.BytesIO(bytes(data))).convert('RGBA'))[..., 3].copy()
        x0, y0 = math.floor(pad * k) + 1, math.floor(pad * k) + 1
        alpha[y0:y0 + max(0, round(h * k) - 2), x0:x0 + max(0, round(w * k) - 2)] = 0
        return bool(alpha.max() > 8)
    except Exception:
        return True


def svg_motif(motif, prefix):
    """<g id=prefix> drawing the motif in the frame of its master image
    (0..width, 0..height), the frame the PNG renderer scales and turns."""
    ET.register_namespace('', SVG_NS)
    ET.register_namespace('xlink', XLINK_NS)
    w0, h0 = motif.master.size
    if motif.path.suffix.lower() == '.svg' and not motif.opaque:
        try:
            text = motif.path.read_text(encoding='utf-8', errors='replace')
            root = ET.fromstring(text)
            strip_backdrop(root, motif.layer, motif.ink)
            box = svg_box(root)
            vx, vy, w, h = box
            k = MASTER_PX / max(w, h)
            sx, sy = max(1, round(w * k)) / w, max(1, round(h * k)) / h
            x0, y0 = motif.crop[:2]
            ns = root.tag[1:].split('}')[0] if root.tag.startswith('{') else ''
            clean_svg(root, prefix, ns)
            outer = ET.Element(f'{{{SVG_NS}}}g', id=prefix,
                               transform=f'translate({num(-x0)} {num(-y0)}) '
                                         f'scale({sx:.6g} {sy:.6g}) '
                                         f'translate({num(-vx)} {num(-vy)})')
            inner = ET.SubElement(outer, f'{{{SVG_NS}}}g')
            for name, value in root.attrib.items():
                if name not in SVG_ROOT_SKIP and not name.startswith('{'):
                    inner.set(name, value)
            if root.get('style'):
                inner.set('style', prefixed_urls(root.get('style'), prefix))
            parts = []
            if svg_spills(text, box):
                clip = ET.Element(f'{{{SVG_NS}}}clipPath', id=prefix + 'clip')
                ET.SubElement(clip, f'{{{SVG_NS}}}rect', x=num(vx), y=num(vy),
                              width=num(w), height=num(h))
                parts.append(clip)
                inner.set('clip-path', f'url(#{prefix}clip)')
            inner.extend(list(root))
            parts.append(outer)
            return ''.join(ET.tostring(p, encoding='unicode') for p in parts), True
        except Exception as error:
            print(f'  {motif.name}: SVG not copied as vectors ({error}), embedded as image')
    return (f'<g id="{prefix}"><image width="{w0}" height="{h0}" '
            f'xlink:href="{data_uri(motif.master)}"/></g>'), False


def svg_strokes(spec, color, tile):
    lines = []
    for points, width, wrap in stroke_paths(spec):
        w = width * tile
        for ox in ((-1, 0, 1) if wrap else (0,)):
            for oy in ((-1, 0, 1) if wrap else (0,)):
                p = (points + (ox, oy)) * tile
                lo, hi = p.min(axis=0) - w, p.max(axis=0) + w
                if hi[0] < 0 or hi[1] < 0 or lo[0] > tile or lo[1] > tile:
                    continue
                cap = ' stroke-linecap="round"' if wrap else ''
                lines.append(f'<polyline stroke-width="{num(w)}"{cap} points="'
                             + ' '.join(f'{num(x)},{num(y)}' for x, y in p) + '"/>')
    return (f'<g fill="none" stroke="{svg_hex(color)}" stroke-linejoin="round">'
            + ''.join(lines) + '</g>')


def svg_geo(spec, tile):
    """The geometric coordinates of a collection as shapes (same as geo_cell)."""
    m, n = spec['m'], spec['n']
    cw, ch = tile / m, tile / n
    rect = lambda x, y, w, h, c: (f'<rect x="{num(x)}" y="{num(y)}" width="{num(w)}" '
                                  f'height="{num(h)}" fill="{svg_hex(c)}"/>')
    kind, out = spec['kind'], []
    if kind == 'stripe':
        bands = spec['bands']
        total = sum(f for f, _ in bands)
        out.append(rect(0, 0, tile, tile, bands[0][1]))
        for j in range(m):
            x = j * cw
            for share, color in bands:
                width = share / total * cw
                if color != bands[0][1]:
                    out.append(rect(x, 0, width, tile, color))
                x += width
    elif kind in ('argyle', 'harlequin'):
        inside, outside = spec['colors'][:2]
        out.append(rect(0, 0, tile, tile, outside))
        for i in range(n):
            for j in range(m):
                cx, cy = (j + 0.5) * cw, (i + 0.5) * ch
                out.append(f'<polygon fill="{svg_hex(inside)}" points="{num(cx)},{num(cy - ch / 2)} '
                           f'{num(cx + cw / 2)},{num(cy)} {num(cx)},{num(cy + ch / 2)} '
                           f'{num(cx - cw / 2)},{num(cy)}"/>')
        if kind == 'argyle':            # long lines along the cell diagonals
            lines = []
            for i in range(-m - 2, n + 2):
                lines.append(f'M{num(-cw)} {num((i - 1) * ch)}L{num((m + 1) * cw)} '
                             f'{num((i + m + 1) * ch)}')
                lines.append(f'M{num((m + 1) * cw)} {num((i - 1) * ch)}L{num(-cw)} '
                             f'{num((i + m + 1) * ch)}')
            out.append(f'<path fill="none" stroke="{svg_hex(spec["line"])}" '
                       f'stroke-width="{num(spec["width"] * cw)}" d="{"".join(lines)}"/>')
    elif kind == 'chevron':
        a, b = spec['colors'][:2]
        out.append(rect(0, 0, tile, tile, b))
        for i in range(-1, n + 1):      # one zigzag band per row: no seams
            top = []
            for j in range(-1, m + 2):
                top += [(j * cw, (i - 0.5) * ch), ((j + 0.5) * cw, i * ch)]
            bottom = [(x, y + 0.5 * ch) for x, y in reversed(top)]
            out.append(f'<polygon fill="{svg_hex(a)}" points="'
                       + ' '.join(f'{num(x)},{num(y)}' for x, y in top + bottom) + '"/>')
    elif kind == 'gingham':
        c0, c1, c2 = spec['colors'][:3]
        out.append(rect(0, 0, tile, tile, c0))
        out += [rect(j * cw, 0, cw / 2, tile, c1) for j in range(m)]
        out += [rect(0, i * ch, tile, ch / 2, c1) for i in range(n)]
        out += [rect(j * cw, i * ch, cw / 2, ch / 2, c2) for i in range(n) for j in range(m)]
    elif kind == 'checker':
        c0, c1 = spec['colors'][:2]
        out.append(rect(0, 0, tile, tile, c0))
        out += [rect(j * cw + (cw / 2 if k == 0 else 0), i * ch + k * ch / 2, cw / 2,
                     ch / 2, c1) for i in range(n) for j in range(m) for k in (0, 1)]
    elif kind == 'golden dots':
        c0 = spec['colors'][0]
        r = spec['radius']
        out.append(rect(0, 0, tile, tile, c0))
        for i in range(n + 1):
            for j in range(m + 1):
                for (ox, oy), k, c in (((0.5, 0.5), 1.0, 1), ((0, 0), 0.618, 2),
                                       ((0.5, 0), 0.382, 3), ((0, 0.5), 0.382, 3)):
                    out.append(f'<ellipse cx="{num((j + ox) * cw)}" cy="{num((i + oy) * ch)}" '
                               f'rx="{num(r * k * cw)}" ry="{num(r * k * ch)}" '
                               f'fill="{svg_hex(spec["colors"][c])}"/>')
    elif kind != 'spot':                # drawn shapes without a vector version yet
        from .hero_collection import render_geo
        image = render_geo(spec, min(tile, 2048))
        out.append(f'<image width="{tile}" height="{tile}" preserveAspectRatio="none" '
                   f'xlink:href="{data_uri(image)}"/>')
    else:                               # spot: half-drop dots
        c0, c1 = spec['colors'][:2]
        r = spec['radius']
        out.append(rect(0, 0, tile, tile, c0))
        dots = [((j + 0.5) * cw, (i + 0.5) * ch) for i in range(n) for j in range(m)]
        dots += [(j * cw, i * ch) for i in range(n + 1) for j in range(m + 1)]
        out.append(f'<g fill="{svg_hex(c1)}">' + ''.join(
            f'<ellipse cx="{num(x)}" cy="{num(y)}" rx="{num(r * cw)}" ry="{num(r * ch)}"/>'
            for x, y in dots) + '</g>')
    return ''.join(out)


def svg_body(result, motifs_by_index, tile, prefix, defs, vector):
    """The drawing of one pattern (its defs go into defs): (body, width, height)."""
    if result.get('layers'):            # several patterns merged (nested in a merge too)
        return svg_layers(result, motifs_by_index, tile, prefix, defs, vector), tile, tile
    body = []
    width = height = tile
    if result.get('geo') and not result.get('items'):
        body.append(svg_geo(result['geo'], tile))
    elif result.get('tiling'):
        # mosaic: mirrored pieces of a sampled source, kept as one image
        period_x, _, unit = TILINGS[result['tiling']['name']]
        image = render_result(result, motifs_by_index,
                              min(TILE_PX, round(TILE_PX * period_x * unit)))
        width, height = image.size
        body.append(f'<image width="{width}" height="{height}" '
                    f'xlink:href="{data_uri(image)}"/>')
    else:
        if result.get('mosaic_ground'):     # a toned mosaic under the motifs (raster)
            from .hybrid import ground_image
            ground = ground_image(result['mosaic_ground'], motifs_by_index,
                                  result['background'], min(tile, 2048))
            body.append(f'<image width="{tile}" height="{tile}" preserveAspectRatio="none" '
                        f'xlink:href="{data_uri(ground)}"/>')
        elif result.get('vector_ground'):     # a drawn companion
            from .companions import ground_body
            body.append(ground_body(result['vector_ground'], result['ground_hex'], tile, prefix))
        elif result.get('geo'):         # a drawn ground with motifs on it
            body.append(svg_geo(result['geo'], tile))
        elif result['background'] is None:
            pass                        # motifs only: transparent
        elif result.get('mesh') is not None:
            mesh = mesh_background(result['background'], result['mesh'], SVG_MESH_PX)
            body.append(f'<image width="{tile}" height="{tile}" preserveAspectRatio="none" '
                        f'xlink:href="{data_uri(mesh, "JPEG")}"/>')
        else:
            body.append(f'<rect width="{tile}" height="{tile}" '
                        f'fill="{svg_hex(result["background"])}"/>')
        if result.get('strokes'):
            body.append(svg_strokes(result['strokes'], result.get('stroke_color') or (0, 0, 0),
                                    tile))
        items = result['items']
        order = sorted(range(len(items)),
                       key=lambda i: items[i].get('z', ROLE_ORDER[items[i]['role']] * 10))
        # a tucked end: the PNG cuts away what its covers paint over; here it is
        # drawn just before the first of them, so they lie on top of it
        for i in [i for i in order if items[i].get('under')]:
            first = min(order.index(j) for j in items[i]['under'])
            if order.index(i) > first:
                order.remove(i)
                order.insert(first, i)
        ids = {}
        uses = []
        for i in order:
            item = items[i]
            motif = motifs_by_index[item['motif']]
            if motif.index not in ids:
                ids[motif.index] = f'{prefix}m{motif.index}_'
                text, is_vector = svg_motif(motif, ids[motif.index])
                defs.append(text)
                vector[0 if is_vector else 1] += 1
            w0, h0 = motif.master.size
            s = item['size'] * tile / max(w0, h0)
            angle = math.radians(item['angle'])
            c, sn = abs(math.cos(angle)), abs(math.sin(angle))
            hw, hh = (c * w0 + sn * h0) * s / 2, (sn * w0 + c * h0) * s / 2
            for dx in (-tile, 0, tile):
                for dy in (-tile, 0, tile):
                    x, y = item['x'] * tile + dx, item['y'] * tile + dy
                    if x + hw <= 0 or y + hh <= 0 or x - hw >= tile or y - hh >= tile:
                        continue
                    turn = f' rotate({num(-item["angle"])})' if item['angle'] else ''
                    tint = item.get('tint')
                    if tint:                # a one-colour silhouette
                        fid = prefix + 'tint' + svg_hex(tint)[1:]
                        if fid not in ids:
                            ids[fid] = fid
                            defs.append(f'<filter id="{fid}"><feFlood flood-color="'
                                        f'{svg_hex(tint)}"/><feComposite in2="SourceAlpha" '
                                        'operator="in"/></filter>')
                        tint = f' filter="url(#{fid})"'
                    uses.append((y if item.get('zy') else 0, x if item.get('zy') else 0,
                                 len(uses), f'<use xlink:href="#{ids[motif.index]}"{tint or ""} transform="'
                                f'translate({num(x)} {num(y)}){turn} '
                                f'scale({"-" if item["flip"] else ""}{s:.6g} {s:.6g}) '
                                f'translate({num(-w0 / 2)} {num(-h0 / 2)})"/>'))
        # Diagonal (zy): every copy in order of its height, lower on top
        body.extend(u[3] for u in sorted(uses))
    return body, width, height


def svg_layers(result, motifs_by_index, tile, prefix, defs, vector):
    """A merge: the background, then every pattern without its own ground, each
    one an Inkscape / Illustrator layer named after it."""
    layers, background = result['layers'], result.get('background')
    names = result.get('layer_names') or []
    body = []
    group = lambda i, name, inside: (
        f'<g id="{prefix}layer{i}" inkscape:groupmode="layer" inkscape:label="'
        f'{html.escape(name, quote=True)}">\n' + '\n'.join(inside) + '\n</g>')
    kept = bottom_kept(result)
    if background is not None and not kept:
        body.append(group(0, 'background', [f'<rect width="{tile}" height="{tile}" '
                                            f'fill="{svg_hex(background)}"/>']))
    for i, layer in enumerate(layers, 1):
        own = layer if i == 1 and kept else without_ground(layer)
        inside, _, _ = svg_body(own, motifs_by_index, tile, f'{prefix}L{i}_', defs, vector)
        name = names[i - 1] if i - 1 < len(names) else f'layer {i}'
        body.append(group(i, f'{i} {name}', inside))
    return body


def render_svg_result(result, motifs_by_index, tile=TILE_PX, scale=1.0, prefix=''):
    """The tile as an SVG document (text) + how many motifs stayed vectors.
    scale: see scale_plan (the tile repeated n x n, or a larger print).
    prefix: put before every id, so two renders can share one document."""
    defs, vector = [], [0, 0]
    body, width, height = svg_body(result, motifs_by_index, tile, prefix, defs, vector)
    copies, size = scale_plan(result, scale)
    mm = lambda px: num(px / SVG_DPI * 25.4 * size)
    content = '<g id="pc_one" clip-path="url(#pc_tile)">\n' + '\n'.join(body) + '\n</g>'
    content += ''.join(f'\n<use xlink:href="#pc_one" transform="translate({c * width} {r * height})"/>'
                       for r in range(copies) for c in range(copies) if r or c)
    full_w, full_h = width * copies, height * copies
    svg = (f'<?xml version="1.0" encoding="UTF-8"?>\n'
           f'<svg xmlns="{SVG_NS}" xmlns:xlink="{XLINK_NS}"{INKSCAPE if result.get("layers") else ""} version="1.1" '
           f'width="{mm(width)}mm" height="{mm(height)}mm" viewBox="0 0 {full_w} {full_h}">\n'
           f'<defs><clipPath id="pc_tile"><rect width="{width}" height="{height}"/></clipPath>\n'
           + '\n'.join(defs) + '</defs>\n' + content + '\n</svg>\n')
    return svg, vector
