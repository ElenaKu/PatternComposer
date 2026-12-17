"""Adobe Stock set: one white artboard, the tiles side by side with soft shadows
"""

import math
import re

import numpy as np

from .colour import rgb_to_lab
from .creative_fabrica import svgs_to_eps
from .svg_export import SVG_NS, XLINK_NS, num, svg_hex, svg_motif


STOCK_MP = 24e6             # artboard area: Adobe Stock wants 15-65 MP for vectors
STOCK_GAP, STOCK_MARGIN = 0.14, 0.20    # share of the tile side
STOCK_CATEGORY = 8          # Adobe Stock category 8 = Graphic Resources
STOCK_AI_WORDS = ('qwen', 'seed', 'flux', 'sdxl', 'midjourney', 'dalle', 'dall-e',
                  'stable', 'diffusion', 'firefly', 'comfy', 'leonardo', 'ideogram')
STOCK_SKIP_WORDS = set(STOCK_AI_WORDS) | {
    'lineart', 'svg', 'png', 'eps', 'jpg', 'motif', 'motifs', 'final', 'copy', 'img',
    'image', 'images', 'untitled', 'new', 'old', 'test', 'output', 'outputs', 'the',
    'and', 'with', 'for', 'vector', 'vectors', 'layer', 'layers', 'pattern', 'patterns',
    'set', 'clean', 'traced', 'trace', 'export', 'file', 'files', 'drive', 'my',
    'desktop', 'downloads', 'documents', 'users', 'user', 'pop', 'misc', 'other'}
STOCK_STYLE_WORDS = {
    'dense': ['allover'], 'airy': ['airy', 'scattered'], 'packed': ['allover', 'packed'],
    'spaced': ['minimal', 'scattered'], 'tossed': ['tossed', 'scattered'],
    'oneway': ['directional'], 'twoway': ['two way'], 'grid': ['geometric', 'repeat'],
    'halfdrop': ['half drop'], 'fulldrop': ['repeat'], 'brick': ['repeat'],
    'mirror': ['symmetric'], 'diagonal': ['diagonal'], 'columns': ['vertical'],
    'symmetry': ['symmetric', 'ornament'], 'mosaic': ['kaleidoscope', 'geometric'],
    'stripe': ['stripe'], 'lattice': ['lattice', 'ogee'], 'trailing': ['trailing', 'vine'],
    'morris': ['william morris style', 'vintage'], 'botanical': ['botanical', 'jacobean'],
    'border': ['border'], 'medallion': ['mandala', 'medallion'], 'blender': ['ditsy']}
STOCK_FLORAL = {'flower', 'flowers', 'floral', 'rose', 'roses', 'peony', 'peonies', 'tulip',
                'tulips', 'daisy', 'daisies', 'lily', 'lilies', 'leaf', 'leaves', 'botanical',
                'blossom', 'bloom', 'poppy', 'poppies', 'orchid', 'allium', 'alliums',
                'hibiscus', 'magnolia', 'sunflower', 'lotus', 'fern', 'palm', 'tropical',
                'garden', 'wildflower', 'wildflowers', 'herb', 'herbs', 'plant', 'plants'}


def stock_grid(count):
    """(columns, rows) for count tiles: every row full, the grid closest to 3:2
    (wider than tall); a prime count above 5 has no such grid and keeps a shorter
    last row."""
    if count <= 5:
        return count, 1
    grids = [(count // r, r) for r in range(2, count) if count % r == 0 and count // r >= r]
    if grids:
        return min(grids, key=lambda g: abs(math.log(g[0] / g[1] / 1.5)))
    cols = math.ceil(count / 2) if count <= 8 else math.ceil(math.sqrt(count * 1.5))
    return cols, math.ceil(count / cols)


def stock_layout(count):
    """(tile side, [(x, y) of each tile], (width, height)) of the artboard:
    the same number of tiles in every row (15 = 5x3, 20 = 5x4, 12 = 4x3), up to 5
    in one row; only a prime count (7, 11, 13...) has a shorter, centred last row."""
    cols, rows = stock_grid(count)
    a = cols + (cols - 1) * STOCK_GAP + 2 * STOCK_MARGIN
    b = rows + (rows - 1) * STOCK_GAP + 2 * STOCK_MARGIN
    tile = int(math.sqrt(STOCK_MP / (a * b)))
    step, margin = round(tile * (1 + STOCK_GAP)), round(tile * STOCK_MARGIN)
    width = 2 * margin + cols * tile + (cols - 1) * (step - tile)
    height = 2 * margin + rows * tile + (rows - 1) * (step - tile)
    places = []
    for i in range(count):
        r, c = divmod(i, cols)
        in_row = min(cols, count - r * cols)
        x0 = (width - (in_row * tile + (in_row - 1) * (step - tile))) // 2
        places.append((x0 + c * step, margin + r * step))
    return tile, places, (width, height)


def stock_shadow_svg(x, y, tile, steps=18):
    """A soft drop shadow made of opaque grey rounded rectangles (no blur filter,
    no transparency: both would turn into pictures in the EPS)."""
    spread, dx, dy = tile * 0.035, tile * 0.012, tile * 0.02
    rects = []
    for k in range(steps):
        t = (k + 1) / steps                 # 0 outside .. 1 at the tile's edge
        grow = spread * (1 - t)
        grey = round(255 - 70 * t ** 2.2)
        rects.append(f'<rect x="{num(x + dx - grow)}" y="{num(y + dy - grow)}" '
                     f'width="{num(tile + 2 * grow)}" height="{num(tile + 2 * grow)}" '
                     f'rx="{num(grow)}" fill="{svg_hex((grey, grey, grey))}"/>')
    return '<g>' + ''.join(rects) + '</g>'


USE_RE = re.compile(r'<use xlink:href="#m(\d+)_" transform="([^"]*)"/>')


def svg_matrix(transform):
    """An SVG transform list (translate / rotate / scale) as a 2x3 matrix (a b c d e f)."""
    m = np.eye(3)
    for name, args in re.findall(r'(\w+)\(([^)]*)\)', transform):
        v = [float(t) for t in re.split(r'[\s,]+', args.strip())]
        if name == 'translate':
            t = np.array([[1, 0, v[0]], [0, 1, v[1] if len(v) > 1 else 0], [0, 0, 1]])
        elif name == 'scale':
            t = np.diag([v[0], v[1] if len(v) > 1 else v[0], 1])
        elif name == 'rotate':
            r = math.radians(v[0])
            t = np.array([[math.cos(r), -math.sin(r), 0], [math.sin(r), math.cos(r), 0],
                          [0, 0, 1]])
        else:
            raise ValueError(f'transform {name}')
        m = m @ t
    return m


def stock_tile(svg, prefix, x, y, tile, motifs_by_index, keep_uses=True):
    """A tile SVG document as a group placed at x, y, tile wide (ids prefixed so
    tiles never clash) + its vector motif copies [(motif index, 3x3 matrix in
    artboard units)] taken OUT of the group (unless keep_uses) for the EPS."""
    start = svg.index('<svg')
    head_end = svg.index('>', start) + 1
    box = re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', svg[start:head_end])
    body = svg[head_end:svg.rindex('</svg>')]
    k = tile / float(box.group(1))
    place = np.array([[k, 0, x], [0, k, y], [0, 0, 1]])
    uses = []

    def take(m):
        motif = motifs_by_index[int(m.group(1))]
        if keep_uses or not motif.vector:
            return m.group(0)
        uses.append((motif.index, place @ svg_matrix(m.group(2))))
        return ''
    body = USE_RE.sub(take, body)
    body = re.sub(r'\bid="', f'id="{prefix}', body)
    body = re.sub(r'(href=")#', rf'\1#{prefix}', body)
    body = re.sub(r'url\(\s*(["\']?)#', rf'url(\1#{prefix}', body)
    return f'<g transform="translate({x} {y}) scale({k:.8g})">{body}</g>', uses, k


def eps_body(eps):
    """The drawing of a cairo (Inkscape) EPS: the lines between page setup and showpage."""
    text = eps.decode('latin-1')
    return text[text.index('%%EndPageSetup') + 15:text.rindex('showpage')]


def ps_procedures(name, body, tokens=40000):
    """Body as a procedure /name, split into parts of at most ~tokens tokens
    (a PostScript array holds 65535 at most); the operand stack carries across."""
    parts, current, count, depth = [], [], 0, 0
    for line in body.splitlines():
        current.append(line)
        count += len(line.split())
        depth += line.count('{') - line.count('}')
        if count >= tokens and depth == 0:
            parts.append('\n'.join(current))
            current, count = [], 0
    if current:
        parts.append('\n'.join(current))
    out = [f'/{name}_{i} {{\n{part}\n}} def' for i, part in enumerate(parts)]
    out.append(f'/{name} {{ ' + ' '.join(f'{name}_{i}' for i in range(len(parts))) + ' } def')
    return '\n'.join(out)


def stock_eps(inkscape, svg, height, copies, motifs_by_index):
    """The artboard as EPS: Inkscape draws everything but the vector motifs, each
    motif is made once by Inkscape and kept as a procedure, every copy calls it
    under its own matrix, clipped to its tile."""
    used = sorted({i for _, uses in copies for i, _ in uses})
    ones = []
    for i in used:
        motif = motifs_by_index[i]
        w0, h0 = motif.master.size
        group = svg_motif(motif, f'm{i}_')[0]
        one = (f'<?xml version="1.0" encoding="UTF-8"?>\n<svg xmlns="{SVG_NS}" '
               f'xmlns:xlink="{XLINK_NS}" version="1.1" width="{w0}pt" height="{h0}pt" '
               f'viewBox="0 0 {w0} {h0}"><defs>{group}</defs><use xlink:href="#m{i}_"/></svg>')
        ones.append((i, h0, one))
    # the artboard and every motif in one Inkscape run (starting it takes seconds)
    made = svgs_to_eps(inkscape, [svg] + [one for _, _, one in ones])
    base = made[0].decode('latin-1')
    # the body flips y itself (1 0 0 -1 0 h0 cm): undo that, copies are placed
    # in SVG units (y down)
    procs = [ps_procedures(f'PCm{i}', f'1 0 0 -1 0 {h0} cm\n' + eps_body(eps))
             for (i, h0, _), eps in zip(ones, made[1:])]
    calls = [f'q 1 0 0 -1 0 {height} cm']
    for (x, y, tile), uses in copies:
        if not uses:
            continue
        calls.append(f'q {x} {y} {tile} {tile} re W n')
        for i, m in uses:
            calls.append('q ' + ' '.join(f'{v:.6g}' for v in (m[0, 0], m[1, 0], m[0, 1],
                                                              m[1, 1], m[0, 2], m[1, 2]))
                         + f' cm PCm{i} Q')
        calls.append('Q')
    calls.append('Q')
    setup = base.index('%%BeginSetup') + len('%%BeginSetup')
    end = base.rindex('showpage')
    text = (base[:setup] + '\n' + '\n'.join(procs) + base[setup:end] + '\n'.join(calls)
            + '\n' + base[end:])
    return text.encode('latin-1')


def color_word(rgb):
    """A plain English colour name for titles and keywords."""
    lab = rgb_to_lab(np.array(rgb, dtype=np.float64))
    lightness, a, b = (float(v) for v in np.ravel(lab)[:3])
    chroma = math.hypot(a, b)
    hue = math.degrees(math.atan2(b, a)) % 360
    if chroma < 7:
        return 'white' if lightness > 93 else 'black' if lightness < 18 else \
            'light gray' if lightness > 70 else 'dark gray' if lightness < 40 else 'gray'
    if 40 <= hue < 105:     # yellows, golds, beiges, browns
        if lightness > 88 and chroma < 30:
            return 'cream'
        if lightness > 72 and chroma < 32:
            return 'beige'
        if lightness < 45:
            return 'brown' if hue < 80 else 'olive'
        return 'yellow' if hue >= 95 or chroma >= 75 else 'gold' if lightness > 55 else 'mustard'
    if hue < 40 or hue >= 345:
        if lightness > 75:
            return 'blush pink' if chroma < 25 else 'pink'
        if lightness < 35:
            return 'burgundy' if hue < 25 or hue >= 345 else 'brown'
        if 25 <= hue < 40:
            return 'terracotta' if chroma < 50 else 'orange'
        return 'red' if chroma > 45 else 'rose'
    if hue < 165:
        if lightness > 80:
            return 'mint' if hue > 140 else 'pale green'
        if lightness < 35:
            return 'dark green'
        return 'sage green' if chroma < 25 else 'olive' if hue < 120 else 'green'
    if hue < 230:
        if lightness > 80:
            return 'pale blue' if hue > 200 else 'mint'
        if lightness < 35:
            return 'teal' if hue < 210 else 'navy'
        return 'teal' if hue < 210 else 'blue'
    if hue < 290:
        if lightness < 30:
            return 'navy'
        return 'light blue' if lightness > 78 else 'blue'
    if lightness > 78:
        return 'lavender'
    return 'plum' if lightness < 35 else 'purple' if hue < 320 else 'magenta'


def stock_metadata(base, motifs, backgrounds):
    """(title of 70 characters at most, keywords (most important first, 49 at most),
    whether the motifs look AI-made) for the Adobe Stock CSV."""
    words = []
    for m in motifs:
        text = f'{m.group} {m.name}'.lower()
        for word in re.split(r'[^a-z]+', text):
            if len(word) > 2 and word not in STOCK_SKIP_WORDS and not re.fullmatch(
                    r'v\d*|seed\w*|x+', word):
                words.append(word)
    subject = list(dict.fromkeys(words))[:6]
    ai = any(w in f'{m.group} {m.name}'.lower() for m in motifs for w in STOCK_AI_WORDS)
    grounds = list(dict.fromkeys(color_word(c) for c in backgrounds))
    inks = []
    for m in motifs:
        pixels = getattr(m, 'lab_pixels', None)
        if pixels is None or not len(pixels):
            continue
        chroma = np.hypot(pixels[:, 1], pixels[:, 2])
        main = pixels[chroma > 10] if (chroma > 10).mean() > 0.15 else pixels
        lab = np.median(main, axis=0)
        inks.append(color_word(lab_to_rgb_safe(lab)))
    colors = list(dict.fromkeys(grounds + inks))
    floral = bool(STOCK_FLORAL & set(subject)) or base.get('style') in ('botanical', 'morris')
    style = STOCK_STYLE_WORDS.get(base.get('style'), [])
    head = ' '.join(subject[:2]).capitalize() if subject else ('Floral' if floral else 'Decorative')
    title = f'{head} seamless pattern set'
    # as many background colours as fit ('on cream, navy and sage green backgrounds')
    for k in range(len(grounds), 0, -1):
        some = grounds[:k]
        extra = (f'on {", ".join(some[:-1])} and {some[-1]} backgrounds' if k > 1
                 else f'on {some[0]} background')
        if k < len(grounds) and len(grounds) > 2:
            extra = f'in {len(grounds)} colors'
        if len(f'{title}, {extra} vector') <= 70:
            title = f'{title}, {extra}' if extra.startswith('on') else f'{title} {extra}'
            break
    if style and len(f'{title}, {style[0]} vector') <= 70:
        title = f'{title}, {style[0]}'
    if len(title + ' vector') <= 70:
        title += ' vector'
    keywords = ['seamless', 'pattern', 'seamless pattern', 'vector', 'set'] + subject
    if floral:
        keywords += ['floral', 'flower', 'botanical', 'leaves', 'nature', 'garden']
    keywords += style + colors + [
        'background', 'textile', 'fabric', 'wallpaper', 'print', 'repeat', 'design',
        'decorative', 'ornament', 'surface design', 'wrapping paper', 'illustration',
        'graphic', 'texture', 'tile', 'collection', 'trendy', 'modern', 'elegant',
        'abstract', 'fashion', 'cover', 'card', 'scrapbook', 'packaging', 'interior',
        'home decor', 'backdrop', 'endless', 'swatch', 'art', 'drawing']
    keywords = [k for k in dict.fromkeys(k.strip() for k in keywords) if k][:49]
    return title, keywords, ai


def lab_to_rgb_safe(lab):
    """Lab -> sRGB (0..255) without a library."""
    L, a, b = (float(v) for v in lab)
    fy = (L + 16) / 116
    fx, fz = fy + a / 500, fy - b / 200
    f = lambda t: t ** 3 if t ** 3 > 0.008856 else (t - 16 / 116) / 7.787
    x, y, z = 0.95047 * f(fx), f(fy), 1.08883 * f(fz)
    r = 3.2406 * x - 1.5372 * y - 0.4986 * z
    g = -0.9689 * x + 1.8758 * y + 0.0415 * z
    bl = 0.0557 * x - 0.2040 * y + 1.0570 * z
    gamma = lambda c: 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055
    return tuple(int(min(255, max(0, round(gamma(c) * 255)))) for c in (r, g, bl))


def xml_text(text):
    return (str(text).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
            .replace('"', '&quot;'))


def stock_xmp(title, keywords):
    """An XMP packet (UTF-8) with the title and the keywords, as Illustrator and
    exiftool write it: Adobe Stock reads them when the file is uploaded."""
    alt = f'<rdf:Alt><rdf:li xml:lang="x-default">{xml_text(title)}</rdf:li></rdf:Alt>'
    bag = ''.join(f'<rdf:li>{xml_text(k)}</rdf:li>' for k in keywords)
    return ('<?xpacket begin="\ufeff" id="W5M0MpCehiHzreSzNTczkc9d"?>\n'
            '<x:xmpmeta xmlns:x="adobe:ns:meta/">\n'
            '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">\n'
            '<rdf:Description rdf:about="" xmlns:dc="http://purl.org/dc/elements/1.1/">\n'
            f'<dc:title>{alt}</dc:title>\n<dc:description>{alt}</dc:description>\n'
            f'<dc:subject><rdf:Bag>{bag}</rdf:Bag></dc:subject>\n'
            '</rdf:Description>\n</rdf:RDF>\n</x:xmpmeta>\n'
            + (' ' * 99 + '\n') * 10 + '<?xpacket end="w"?>').encode('utf-8')


def eps_with_metadata(eps, title, keywords):
    """The EPS with the title and keywords inside it (an XMP packet after the prolog,
    wrapped so that PostScript reads it as data), so the one EPS file is the whole
    Adobe Stock upload: no JPEG or CSV next to it."""
    packet = stock_xmp(title, keywords)
    code = (b'%begin_xml_code\n'
            b'/pdfmark where {pop true} {false} ifelse\n'
            b'/currentdistillerparams where {pop currentdistillerparams\n'
            b'/CoreDistVersion get 5000 ge } {false} ifelse\n'
            b'and not {userdict /pdfmark /cleartomark load put} if\n'
            b'[/NamespacePush pdfmark\n'
            b'[/_objdef {pc_metadata_stream} /type /stream /OBJ pdfmark\n'
            b'[{pc_metadata_stream} 2 dict begin /Type /Metadata def\n'
            b'  /Subtype /XML def currentdict end /PUT pdfmark\n'
            + f'/MetadataString {len(packet)} string def\n'.encode() +
            b'/TempString 100 string def\n'
            b'/ConsumeMetadata {\n'
            b'currentfile TempString readline pop pop\n'
            b'currentfile MetadataString readstring pop pop\n'
            b'} bind def\n'
            b'ConsumeMetadata\n'
            + f'%begin_xml_packet: {len(packet)}\n'.encode() + packet +
            b'\n%end_xml_packet\n'
            b'[{pc_metadata_stream} MetadataString /PUT pdfmark\n'
            b'[/Document 1 dict begin\n'
            b'  /Metadata {pc_metadata_stream} def currentdict end /BDC pdfmark\n'
            b'[/NamespacePop pdfmark\n'
            b'%end_xml_code\n')
    ascii_title = title.encode('ascii', 'replace').decode().replace('\n', ' ')
    eps = re.sub(rb'^%%Title:[^\n]*\n', b'', eps, count=1, flags=re.M)
    end = eps.index(b'%%EndComments')
    eps = (eps[:end] + f'%%Title: {ascii_title}\n'.encode() + b'%ADO_ContainsXMP: MainFirst\n'
           + eps[end:])
    prolog = eps.find(b'%%EndProlog')
    at = eps.index(b'\n', prolog if prolog >= 0 else eps.index(b'%%EndComments')) + 1
    return eps[:at] + code + eps[at:]


def svg_with_metadata(svg, title, keywords):
    """The SVG with a <title> and the same XMP (dc:title, dc:subject) in <metadata>."""
    xmp = stock_xmp(title, keywords).decode('utf-8')
    rdf = xmp[xmp.index('<rdf:RDF'):xmp.index('</rdf:RDF>') + 10]
    at = svg.index('>', svg.index('<svg')) + 1
    return (svg[:at] + f'\n<title>{xml_text(title)}</title>\n<metadata>{rdf}</metadata>'
            + svg[at:])


def write_stock_csv(path, filename, title, keywords):
    """Adobe Stock CSV upload (Filename, Title, Keywords, Category, Releases), UTF-8:
    one row per set; a row for the same file name is replaced."""
    import csv
    rows = []
    if path.is_file():
        with open(path, newline='', encoding='utf-8-sig') as f:
            rows = [r for r in csv.reader(f)][1:]
    rows = [r for r in rows if r and r[0] != filename]
    rows.append([filename, title, ', '.join(keywords), str(STOCK_CATEGORY), ''])
    with open(path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(['Filename', 'Title', 'Keywords', 'Category', 'Releases'])
        writer.writerows(sorted(rows))
