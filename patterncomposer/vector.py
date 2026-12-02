"""Vector side of the engine: SVG motif markup, colours, palettes and the
seamless tile SVG. Used by the editor (Edit step, pattern_ui.py), so the
editor runs on the patterncomposer package: layouts, gap filling and the score
come from the composer (see editor_engine.py), the SVG work from here.

Moved from the old PatternComposer.py, which stays only as the old command
line tool.
"""

import io
import math
import re
import xml.etree.ElementTree as ET

SVG_NS = 'http://www.w3.org/2000/svg'
XLINK_NS = 'http://www.w3.org/1999/xlink'
ET.register_namespace('', SVG_NS)
ET.register_namespace('xlink', XLINK_NS)
for prefix, uri in (('inkscape', 'http://www.inkscape.org/namespaces/inkscape'),
                    ('sodipodi', 'http://sodipodi.sourceforge.net/DTD/sodipodi-0.dtd'),
                    ('rdf', 'http://www.w3.org/1999/02/22-rdf-syntax-ns#'),
                    ('cc', 'http://creativecommons.org/ns#'),
                    ('dc', 'http://purl.org/dc/elements/1.1/')):
    ET.register_namespace(prefix, uri)

TILE_SIZE = 1000            # tile size in SVG units (scales freely - vector)
PREVIEW_TILE_SIZE = 1024    # px per tile in previews
PREVIEW_REPEATS = 3

PALETTES = {
    # name: (background, motif colours)
    'nordic':     ('#f3eee4', ['#1e2a2f', '#47676b', '#9fb7b0', '#c98a5e']),
    'noir':       ('#161412', ['#efe8da', '#b9ae98', '#7a6f5e']),
    'terracotta': ('#f5e9dc', ['#3e4a3d', '#7a3b26', '#c4643d', '#e3a36d']),
    'sage':       ('#eef0e6', ['#2f3e34', '#6b8a6e', '#a9bfa0', '#d9a46c']),
    'navy':       ('#0f2033', ['#6c8ebf', '#e0a96d', '#f1e6d2']),
    'blush':      ('#fbf0ec', ['#5b3a3a', '#b5656b', '#e3a5a0', '#9cae94']),
}
DEFAULT_PALETTES = ('original', 'nordic', 'noir', 'terracotta')

NAMED_COLORS = {
    'black': '#000000', 'white': '#ffffff', 'red': '#ff0000', 'green': '#008000',
    'blue': '#0000ff', 'gray': '#808080', 'grey': '#808080', 'yellow': '#ffff00',
    'orange': '#ffa500', 'purple': '#800080', 'brown': '#a52a2a', 'pink': '#ffc0cb',
    'silver': '#c0c0c0', 'navy': '#000080', 'teal': '#008080', 'olive': '#808000',
    'maroon': '#800000', 'beige': '#f5f5dc', 'ivory': '#fffff0', 'gold': '#ffd700',
}
DRAWABLE = {'path', 'rect', 'circle', 'ellipse', 'line', 'polyline', 'polygon'}
DEF_TAGS = {'linearGradient', 'radialGradient', 'clipPath', 'mask', 'pattern',
            'filter', 'symbol', 'marker'}
SKIP_TAGS = {'title', 'desc', 'metadata', 'namedview', 'style', 'script'}

# --------------------------------------------------------------------------
# Small geometry helpers (2D affine matrices as (a, b, c, d, e, f))
# --------------------------------------------------------------------------
IDENTITY = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)


def mat_mul(m, n):
    a, b, c, d, e, f = m
    a2, b2, c2, d2, e2, f2 = n
    return (a * a2 + c * b2, b * a2 + d * b2, a * c2 + c * d2, b * c2 + d * d2,
            a * e2 + c * f2 + e, b * e2 + d * f2 + f)


def apply(m, x, y):
    a, b, c, d, e, f = m
    return a * x + c * y + e, b * x + d * y + f


def parse_transform(text):
    matrix = IDENTITY
    if not text:
        return matrix
    for name, args in re.findall(r'(\w+)\s*\(([^)]*)\)', text):
        v = [float(x) for x in re.findall(r'-?\d*\.?\d+(?:[eE][-+]?\d+)?', args)]
        if name == 'matrix' and len(v) == 6:
            m = tuple(v)
        elif name == 'translate':
            m = (1, 0, 0, 1, v[0], v[1] if len(v) > 1 else 0)
        elif name == 'scale':
            m = (v[0], 0, 0, v[1] if len(v) > 1 else v[0], 0, 0)
        elif name == 'rotate':
            r = math.radians(v[0])
            m = (math.cos(r), math.sin(r), -math.sin(r), math.cos(r), 0, 0)
            if len(v) == 3:
                m = mat_mul(mat_mul((1, 0, 0, 1, v[1], v[2]), m),
                            (1, 0, 0, 1, -v[1], -v[2]))
        elif name == 'skewX':
            m = (1, 0, math.tan(math.radians(v[0])), 1, 0, 0)
        elif name == 'skewY':
            m = (1, math.tan(math.radians(v[0])), 0, 1, 0, 0)
        else:
            continue
        matrix = mat_mul(matrix, m)
    return matrix


NUMBER = re.compile(r'-?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?')
PATH_TOKEN = re.compile(r'[MmLlHhVvCcSsQqTtAaZz]|-?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?')
ARG_COUNT = {'M': 2, 'L': 2, 'H': 1, 'V': 1, 'C': 6, 'S': 4, 'Q': 4, 'T': 2,
             'A': 7, 'Z': 0}


def path_points(d):
    """Endpoints and control points of a path (enough for a bounding box)."""
    tokens = PATH_TOKEN.findall(d or '')
    points, x, y, start = [], 0.0, 0.0, (0.0, 0.0)
    command, i = None, 0
    while i < len(tokens):
        if re.match(r'[A-Za-z]', tokens[i]):
            command = tokens[i]
            i += 1
            if command in 'Zz':
                x, y = start
                continue
        if command is None:
            break
        upper = command.upper()
        count = ARG_COUNT[upper]
        if i + count > len(tokens):
            break
        try:
            values = [float(t) for t in tokens[i:i + count]]
        except ValueError:
            break
        i += count
        relative = command.islower()
        if upper == 'H':
            x = values[0] + (x if relative else 0)
            points.append((x, y))
        elif upper == 'V':
            y = values[0] + (y if relative else 0)
            points.append((x, y))
        elif upper == 'A':
            rx, ry = abs(values[0]), abs(values[1])
            nx = values[5] + (x if relative else 0)
            ny = values[6] + (y if relative else 0)
            mx, my = (x + nx) / 2, (y + ny) / 2
            points += [(nx, ny), (mx - rx, my - ry), (mx + rx, my + ry)]
            x, y = nx, ny
        else:
            for k in range(0, count, 2):
                px = values[k] + (x if relative else 0)
                py = values[k + 1] + (y if relative else 0)
                points.append((px, py))
            x, y = points[-1]
            if upper == 'M':
                start = (x, y)
                command = 'l' if relative else 'L'  # extra pairs are lineto
    return points


def element_points(element, tag):
    get = lambda name, default=0.0: float(
        NUMBER.findall(element.get(name, str(default)) or str(default))[0]
        if NUMBER.findall(element.get(name, str(default)) or str(default)) else default)
    if tag == 'path':
        return path_points(element.get('d'))
    if tag == 'rect':
        x, y, w, h = get('x'), get('y'), get('width'), get('height')
        return [(x, y), (x + w, y + h)]
    if tag == 'circle':
        cx, cy, r = get('cx'), get('cy'), get('r')
        return [(cx - r, cy - r), (cx + r, cy + r)]
    if tag == 'ellipse':
        cx, cy, rx, ry = get('cx'), get('cy'), get('rx'), get('ry')
        return [(cx - rx, cy - ry), (cx + rx, cy + ry)]
    if tag == 'line':
        return [(get('x1'), get('y1')), (get('x2'), get('y2'))]
    if tag in ('polyline', 'polygon'):
        values = [float(v) for v in NUMBER.findall(element.get('points', ''))]
        return list(zip(values[0::2], values[1::2]))
    return []


def local_tag(element):
    return element.tag.split('}')[-1] if isinstance(element.tag, str) else ''


# --------------------------------------------------------------------------
# Colours
# --------------------------------------------------------------------------
def normalize_color(value):
    value = value.strip().lower()
    if value.startswith('#') and len(value) == 4:
        return '#' + ''.join(ch * 2 for ch in value[1:])
    if re.fullmatch(r'#[0-9a-f]{6}', value):
        return value
    match = re.fullmatch(r'rgb\(\s*([\d.]+%?)\s*,\s*([\d.]+%?)\s*,\s*([\d.]+%?)\s*\)', value)
    if match:
        channels = []
        for part in match.groups():
            number = float(part.rstrip('%'))
            channels.append(round(number * 2.55) if part.endswith('%') else round(number))
        return '#{:02x}{:02x}{:02x}'.format(*[max(0, min(255, c)) for c in channels])
    return NAMED_COLORS.get(value)


def lightness(hex_color):
    r, g, b = [int(hex_color[i:i + 2], 16) / 255.0 for i in (1, 3, 5)]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in (r, g, b)]
    y = 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]
    return 116.0 * (y ** (1 / 3) if y > 0.008856 else 7.787 * y + 16 / 116) - 16.0


COLOR_PROPERTIES = ('fill', 'stroke', 'stop-color', 'color')


def normalize_element_colors(element, found):
    """Rewrite colour attributes/styles as #rrggbb and collect them."""
    for name in COLOR_PROPERTIES:
        value = element.get(name)
        if value:
            color = normalize_color(value)
            if color:
                element.set(name, color)
                found.add(color)
    style = element.get('style')
    if style:
        parts = []
        for declaration in style.split(';'):
            if ':' in declaration:
                key, value = declaration.split(':', 1)
                key = key.strip()
                if key in COLOR_PROPERTIES:
                    color = normalize_color(value)
                    if color:
                        value = color
                        found.add(color)
                parts.append(f'{key}:{value.strip()}')
        element.set('style', ';'.join(parts))


COLOR_IN_MARKUP = re.compile(
    r'((?:fill|stroke|stop-color|color)\s*(?:=\s*"|:)\s*)(#[0-9a-f]{6})')


def recolor_markup(markup, mapping):
    return COLOR_IN_MARKUP.sub(
        lambda m: m.group(1) + mapping.get(m.group(2), m.group(2)), markup)


def palette_mapping(motif_colors, palette_colors):
    """Map motif colours to palette colours by lightness rank."""
    source = sorted(motif_colors, key=lightness)
    target = sorted(palette_colors, key=lightness)
    if not source:
        return {}
    if len(source) == 1:
        return {source[0]: target[len(target) // 2]}
    return {color: target[round(i * (len(target) - 1) / (len(source) - 1))]
            for i, color in enumerate(source)}


# --------------------------------------------------------------------------
# Motif loading
# --------------------------------------------------------------------------
class Motif:
    def __init__(self, index, name, defs_markup, body_markup, bbox, colors):
        self.index = index
        self.name = name
        self.defs_markup = defs_markup      # gradients, clipPaths... (prefixed)
        self.body_markup = body_markup      # drawing elements
        self.bbox = bbox                    # (x0, y0, x1, y1) in motif units
        self.colors = colors

    @property
    def width(self):
        return self.bbox[2] - self.bbox[0]

    @property
    def height(self):
        return self.bbox[3] - self.bbox[1]


def collect_bbox(element, matrix, points, removed):
    tag = local_tag(element)
    if element in removed or tag in SKIP_TAGS or tag in DEF_TAGS or tag == 'defs':
        return
    matrix = mat_mul(matrix, parse_transform(element.get('transform')))
    if tag in DRAWABLE:
        points.extend(apply(matrix, x, y) for x, y in element_points(element, tag))
    for child in element:
        collect_bbox(child, matrix, points, removed)


def first_drawables(element, matrix, limit, result):
    for child in element:
        if len(result) >= limit:
            return
        tag = local_tag(child)
        if tag in SKIP_TAGS or tag in DEF_TAGS or tag == 'defs':
            continue
        child_matrix = mat_mul(matrix, parse_transform(child.get('transform')))
        if tag in DRAWABLE:
            result.append((child, child_matrix))
        else:
            first_drawables(child, child_matrix, limit, result)


def find_background(root, canvas):
    """A light shape covering (almost) the whole motif canvas is a background."""
    x0, y0, x1, y1 = canvas
    canvas_area = max(1e-9, (x1 - x0) * (y1 - y0))
    candidates = []
    first_drawables(root, IDENTITY, 3, candidates)
    removed = set()
    for element, matrix in candidates:
        points = [apply(matrix, x, y) for x, y in element_points(element, local_tag(element))]
        if not points:
            continue
        xs, ys = [p[0] for p in points], [p[1] for p in points]
        area = (max(xs) - min(xs)) * (max(ys) - min(ys))
        fill = element.get('fill') or ''
        style_fill = re.search(r'fill:\s*(#[0-9a-f]{6})', element.get('style') or '')
        color = normalize_color(style_fill.group(1) if style_fill else fill) if (style_fill or fill) else None
        if area >= 0.97 * canvas_area and color and lightness(color) >= 90:
            removed.add(element)
    return removed


def motif_canvas(root):
    view_box = root.get('viewBox') or root.get('viewbox')
    if view_box:
        values = [float(v) for v in NUMBER.findall(view_box)]
        if len(values) == 4:
            return values[0], values[1], values[0] + values[2], values[1] + values[3]
    width = NUMBER.findall(root.get('width', '0') or '0')
    height = NUMBER.findall(root.get('height', '0') or '0')
    return 0.0, 0.0, float(width[0]) if width else 0.0, float(height[0]) if height else 0.0


KEEP_NAMESPACES = (SVG_NS, XLINK_NS)


def strip_editor_data(root):
    """Drop editor-only data (Inkscape, Sodipodi, RDF metadata ...).

    Those elements and attributes live in their own XML namespaces. Once a
    motif is pasted into the composed SVG their namespace declarations are
    gone, and resvg refuses the file ("unknown namespace prefix 'inkscape'").
    Nothing in them is needed for drawing, so keep only SVG and xlink.
    """
    def foreign(name):
        return name.startswith('{') and name[1:].split('}', 1)[0] not in KEEP_NAMESPACES

    for element in list(root.iter()):
        for child in list(element):
            if not isinstance(child.tag, str) or foreign(child.tag):
                element.remove(child)
        for key in [k for k in element.attrib if foreign(k)]:
            del element.attrib[key]


def load_motif(path, index, keep_background):
    tree = ET.parse(path)
    root = tree.getroot()
    strip_editor_data(root)
    canvas = motif_canvas(root)
    prefix = f'm{index}_'

    # Prefix every id and every reference so motifs never clash.
    ids = {el.get('id') for el in root.iter() if el.get('id')}
    for element in root.iter():
        if element.get('id'):
            element.set('id', prefix + element.get('id'))
        for key, value in list(element.attrib.items()):
            if 'url(#' in value:
                value = re.sub(r'url\(#([^)]+)\)',
                               lambda m: f'url(#{prefix}{m.group(1)})'
                               if m.group(1) in ids else m.group(0), value)
                element.set(key, value)
            if key.endswith('href') and value.startswith('#') and value[1:] in ids:
                element.set(key, '#' + prefix + value[1:])

    colors = set()
    for element in root.iter():
        normalize_element_colors(element, colors)

    removed = set() if keep_background else find_background(root, canvas)

    points = []
    collect_bbox(root, IDENTITY, points, removed)
    if not points:
        raise ValueError('no drawable shapes found')
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    bbox = (min(xs), min(ys), max(xs), max(ys))

    defs, body = [], []
    for child in list(root):
        tag = local_tag(child)
        if tag in SKIP_TAGS or child in removed:
            continue
        if tag == 'defs':
            defs.extend(ET.tostring(c, encoding='unicode') for c in child)
        elif tag in DEF_TAGS:
            defs.append(ET.tostring(child, encoding='unicode'))
        else:
            for element in list(child.iter()):
                for sub in list(element):
                    if sub in removed:
                        element.remove(sub)
            body.append(ET.tostring(child, encoding='unicode'))

    clean = lambda text: re.sub(r'\sxmlns(:\w+)?="[^"]*"', '', text)
    used_colors = set()
    body_markup = clean('\n'.join(body))
    for match in COLOR_IN_MARKUP.finditer(body_markup + '\n'.join(defs)):
        used_colors.add(match.group(2))
    return Motif(index, path.stem, clean('\n'.join(defs)), body_markup, bbox,
                 sorted(used_colors or colors))

def instance_matrix(motif, x, y, scale, angle, flip):
    cx = (motif.bbox[0] + motif.bbox[2]) / 2
    cy = (motif.bbox[1] + motif.bbox[3]) / 2
    r = math.radians(angle)
    m = (1, 0, 0, 1, x, y)
    m = mat_mul(m, (math.cos(r), math.sin(r), -math.sin(r), math.cos(r), 0, 0))
    m = mat_mul(m, (scale * flip, 0, 0, scale, 0, 0))
    return mat_mul(m, (1, 0, 0, 1, -cx, -cy))


def tile_dims(tile):
    return (tile, tile) if isinstance(tile, (int, float)) else tuple(tile)


def with_edge_copies(placements, tile):
    """Add wrapped copies of every instance that crosses the tile edge."""
    tw, th = tile_dims(tile)
    result, copies = [], 0
    for motif, x, y, scale, angle, flip in placements:
        m = instance_matrix(motif, x, y, scale, angle, flip)
        x0, y0, x1, y1 = motif.bbox
        corners = [apply(m, px, py) for px, py in ((x0, y0), (x1, y0), (x0, y1), (x1, y1))]
        bx0, bx1 = min(c[0] for c in corners), max(c[0] for c in corners)
        by0, by1 = min(c[1] for c in corners), max(c[1] for c in corners)
        shifts_x = [0.0] + ([tw] if bx0 < 0 else []) + ([-tw] if bx1 > tw else [])
        shifts_y = [0.0] + ([th] if by0 < 0 else []) + ([-th] if by1 > th else [])
        for sx in shifts_x:
            for sy in shifts_y:
                result.append((motif, mat_mul((1, 0, 0, 1, sx, sy), m)))
                copies += bool(sx or sy)
    return result, copies


# --------------------------------------------------------------------------
# SVG output
# --------------------------------------------------------------------------
def fmt_matrix(m):
    return 'matrix({})'.format(' '.join(f'{v:.6g}' for v in m))


def motif_defs(motifs, mapping):
    parts = []
    for motif in motifs:
        if motif.defs_markup:
            parts.append(recolor_markup(motif.defs_markup, mapping))
        parts.append(f'<g id="motif{motif.index}">\n'
                     f'{recolor_markup(motif.body_markup, mapping)}\n</g>')
    return '\n'.join(parts)


def build_tile_svg(instances, motifs, mapping, background, tile, name):
    tw, th = tile_dims(tile)
    uses = '\n'.join(
        f'<use href="#motif{motif.index}" xlink:href="#motif{motif.index}" '
        f'transform="{fmt_matrix(m)}"/>' for motif, m in instances)
    return (
        f'<svg xmlns="{SVG_NS}" xmlns:xlink="{XLINK_NS}" width="{tw:g}" '
        f'height="{th:g}" viewBox="0 0 {tw:g} {th:g}">\n<title>{name}</title>\n'
        f'<defs>\n{motif_defs(motifs, mapping)}\n'
        f'<clipPath id="tile-clip"><rect width="{tw:g}" height="{th:g}"/></clipPath>\n'
        f'</defs>\n<g clip-path="url(#tile-clip)">\n'
        f'<rect width="{tw:g}" height="{th:g}" fill="{background}"/>\n{uses}\n</g>\n</svg>\n')


def build_swatch_svg(instances, motifs, mapping, background, tile, name):
    """Unclipped, motifs inlined: drag into Illustrator's Swatches panel."""
    tw, th = tile_dims(tile)
    defs = '\n'.join(recolor_markup(m.defs_markup, mapping) for m in motifs if m.defs_markup)
    bodies = {m.index: recolor_markup(m.body_markup, mapping) for m in motifs}
    groups = '\n'.join(f'<g transform="{fmt_matrix(m)}">\n{bodies[motif.index]}\n</g>'
                       for motif, m in instances)
    return (
        f'<svg xmlns="{SVG_NS}" xmlns:xlink="{XLINK_NS}" width="{tw:g}" '
        f'height="{th:g}" viewBox="0 0 {tw:g} {th:g}">\n<title>{name} swatch</title>\n'
        + (f'<defs>\n{defs}\n</defs>\n' if defs else '') +
        f'<rect id="pattern-bounds" width="{tw:g}" height="{th:g}" fill="none" stroke="none"/>\n'
        f'<rect width="{tw:g}" height="{th:g}" fill="{background}"/>\n{groups}\n</svg>\n')


def build_preview_svg(tile_svg, tile):
    """3 x 3 repeat of the tile, each tile shown at PREVIEW_TILE_SIZE px."""
    inner = re.search(r'<svg[^>]*>(.*)</svg>', tile_svg, re.S).group(1)
    inner = re.sub(r'<title>.*?</title>', '', inner, flags=re.S)
    tw, th = tile_dims(tile)
    k = PREVIEW_TILE_SIZE / max(tw, th)
    n = PREVIEW_REPEATS
    uses = '\n'.join(
        f'<use href="#tile" xlink:href="#tile" x="{c * tw:g}" y="{r * th:g}"/>'
        for r in range(n) for c in range(n))
    return (
        f'<svg xmlns="{SVG_NS}" xmlns:xlink="{XLINK_NS}" width="{round(tw * k * n)}" '
        f'height="{round(th * k * n)}" viewBox="0 0 {tw * n:g} {th * n:g}">\n'
        f'<defs><g id="tile">{inner}</g></defs>\n{uses}\n</svg>\n')


def render_rgba(svg_text):
    """Render SVG to an RGBA PIL image (transparent background) or None."""
    try:
        import resvg_py
        from PIL import Image
    except ImportError:
        return None
    try:
        data = resvg_py.svg_to_bytes(svg_string=svg_text)
    except TypeError:
        data = resvg_py.svg_to_bytes(svg_text)
    return Image.open(io.BytesIO(bytes(data))).convert('RGBA')


def render_png(svg_text, path):
    try:
        import resvg_py
    except ImportError:
        return False
    try:
        data = resvg_py.svg_to_bytes(svg_string=svg_text)
    except TypeError:
        data = resvg_py.svg_to_bytes(svg_text)
    path.write_bytes(bytes(data))
    return True


ROLE_NAMES = {'hero': 'hero', 'main': 'hero', 'large': 'hero', 'big': 'hero',
              'medium': 'medium', 'secondary': 'medium', 'mid': 'medium',
              'filler': 'filler', 'fillers': 'filler', 'small': 'filler', 'accent': 'filler'}
UPRIGHT_WORDS = ('crane', 'heron', 'pine', 'tree', 'bottle', 'standing', 'snowman',
                 'owl', 'bear', 'house', 'vase', 'cup', 'mug', 'stem', 'grass', 'cattail')
OUTPUT_DIRS = {'composed_patterns', 'layout_brief'}

def ensure_dir(path):
    """mkdir that also works on Google Drive (spurious FileExistsError)."""
    try:
        path.mkdir(parents=True, exist_ok=True)
    except FileExistsError:
        if path.is_file():
            raise


def safe_name(text):
    return re.sub(r'[^\w-]+', '_', text, flags=re.UNICODE).strip('_') or 'pattern'


def choose_palettes(requested, motifs, background):
    all_colors = sorted({c for m in motifs for c in m.colors})
    result = []
    for name in requested:
        if name == 'original':
            if background:
                bg = background
            else:
                mean_l = sum(lightness(c) for c in all_colors) / max(1, len(all_colors))
                bg = '#1f1d1a' if mean_l > 62 else '#f6f1e7'
            result.append(('original', bg, {}))
        elif name in PALETTES:
            bg, colors = PALETTES[name]
            result.append((name, bg, palette_mapping(all_colors, colors)))
        else:
            print(f'Unknown palette "{name}" skipped. Known: original, '
                  + ', '.join(PALETTES))
    return result

