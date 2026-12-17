"""Creative Fabrica pack: EPS (through Inkscape) and preview images
"""

import math
import random
import re
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from .config import CF_PREVIEW, CF_PX
from .motifs import fit, remove_flat_background, render_svg_text, strip_backdrop, svg_box
from .polish import in_worker
from .render import png_bytes
from .svg_export import SVG_NS, XLINK_NS


def motif_svg(motif):
    """One SVG motif for the pack, cropped to the drawing (text), or None for a
    PNG motif."""
    if motif.path.suffix.lower() != '.svg':
        return None
    root = ET.fromstring(motif.path.read_text(encoding='utf-8', errors='replace'))
    strip_backdrop(root, motif.layer, motif.ink)
    vx, vy, w, h = svg_box(root)
    # the drawn part (motif.crop is in px of the MASTER_PX render) plus a small margin
    rw, rh = motif.render_size
    x0, y0, x1, y1 = motif.crop
    pad = 0.01 * max(w, h)
    bx, by = vx + x0 * w / rw - pad, vy + y0 * h / rh - pad
    bw, bh = (x1 - x0) * w / rw + 2 * pad, (y1 - y0) * h / rh + 2 * pad
    root.set('viewBox', f'{bx:.6g} {by:.6g} {bw:.6g} {bh:.6g}')
    root.set('width', f'{bw:.6g}')
    root.set('height', f'{bh:.6g}')
    root.attrib.pop('preserveAspectRatio', None)
    ET.register_namespace('', SVG_NS)
    ET.register_namespace('xlink', XLINK_NS)
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding='unicode')


def svg_png(svg):
    """An SVG motif as a transparent 300 dpi PNG file, CF_PX on the longest side.
    Runs in a worker process (the SVG renderer keeps Python busy: threads would
    draw one motif at a time)."""
    return png_bytes(render_svg_text(svg, CF_PX), dpi=(300, 300), compress_level=6)


def motif_png(motif, svg):
    """The motif as a transparent 300 dpi PNG file: the SVG drawn CF_PX on its
    longest side in a worker process, a PNG motif cut out and cropped."""
    if svg is not None:
        return in_worker(svg_png, svg)
    image = Image.open(motif.path).convert('RGBA')
    if np.asarray(image)[..., 3].min() == 255:
        image = remove_flat_background(image)
    box = image.getchannel('A').point(lambda v: 255 if v > 8 else 0).getbbox()
    return png_bytes(image.crop(box) if box else image, dpi=(300, 300), compress_level=6)


def find_inkscape():
    """Path of the Inkscape program (1.x), or None."""
    found = shutil.which('inkscape')
    if found:
        return found
    for base in (r'C:\Program Files\Inkscape', r'C:\Program Files (x86)\Inkscape',
                 '/Applications/Inkscape.app/Contents/MacOS'):
        for name in ('bin/inkscape.com', 'bin/inkscape.exe', 'inkscape'):
            path = Path(base) / name
            if path.is_file():
                return str(path)
    return None


def svgs_to_eps(inkscape, svgs):
    """Every SVG text as EPS (PostScript level 3), all made by one Inkscape run:
    starting Inkscape takes seconds, converting a file a fraction of that. A file
    the list run did not make is made on its own."""
    if not svgs:
        return []
    hide = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    with tempfile.TemporaryDirectory() as folder:
        sources = []
        for i, svg in enumerate(svgs):
            source = Path(folder) / f'f{i}.svg'
            source.write_text(svg, encoding='utf-8')
            sources.append(source)
        if len(sources) > 1:
            for start in range(0, len(sources), 40):    # Windows: short command lines
                part = sources[start:start + 40]
                try:
                    subprocess.run([inkscape, '--export-type=eps', '--export-text-to-path',
                                    *map(str, part)], capture_output=True,
                                   timeout=120 + 60 * len(part), creationflags=hide)
                except subprocess.TimeoutExpired:
                    pass
        out = []
        for source in sources:
            target = source.with_suffix('.eps')
            if not target.is_file():
                subprocess.run([inkscape, str(source), '--export-type=eps',
                                f'--export-filename={target}', '--export-text-to-path'],
                               capture_output=True, timeout=600, creationflags=hide)
            if not target.is_file():
                raise RuntimeError('Inkscape could not make the EPS file (Inkscape 1.0 or'
                                   ' newer is needed).')
            out.append(target.read_bytes())
        return out


def svg_to_eps(inkscape, svg):
    """The SVG text as EPS (PostScript level 3) made by Inkscape."""
    return svgs_to_eps(inkscape, [svg])[0]


def numbered_folder(out, prefix='pattern'):
    """A new empty folder out/pattern_NNN (or another prefix), the next number after
    every pattern_NNN already there (any case, folder or file). Synced drives (Google
    Drive for desktop) can say a just-made or invisible folder 'already exists', so an
    existing EMPTY folder is reused and only a folder with files moves on."""
    taken = [int(m.group(1)) for m in (re.fullmatch(prefix + r'_(\d+)(?:\.\w+)?', p.name, re.I)
                                       for p in out.iterdir()) if m]
    number = max(taken, default=0) + 1
    while True:
        folder = out / f'{prefix}_{number:03d}'
        try:
            folder.mkdir(exist_ok=True)
        except FileExistsError:         # a file of that name
            number += 1
            continue
        if not any(folder.iterdir()):
            return folder
        number += 1


# --------------------------------------------------------------------------
# Creative Fabrica pack: preview images
# --------------------------------------------------------------------------
SERIF_FONTS = ('georgia.ttf', 'times.ttf', 'Georgia.ttf', 'Times New Roman.ttf',
               'LiberationSerif-Regular.ttf', 'DejaVuSerif.ttf', 'FreeSerif.ttf')


def serif_font(size):
    for name in SERIF_FONTS:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    for folder in ('/usr/share/fonts/truetype/liberation', '/usr/share/fonts/truetype/dejavu',
                   '/Library/Fonts', '/System/Library/Fonts/Supplemental'):
        for name in SERIF_FONTS:
            try:
                return ImageFont.truetype(str(Path(folder) / name), size)
            except OSError:
                continue
    return ImageFont.load_default(size)


def fit_font(draw, lines, width, height, start, spacing=1.18):
    """The largest serif size at which every line fits the width and all fit the height."""
    size = start
    while size > 10:
        font = serif_font(size)
        widest = max(draw.textlength(line, font=font) for line in lines if line) if any(lines) else 0
        if widest <= width and len(lines) * size * spacing <= height:
            return font, size
        size = int(size * 0.94)
    return serif_font(size), size


def checkerboard(size, cell=64, light=(255, 255, 255), dark=(214, 214, 214)):
    """The grey and white squares that show transparency (preview only)."""
    board = Image.new('RGBA', size, light + (255,))
    draw = ImageDraw.Draw(board)
    for y in range(0, size[1], cell):
        for x in range((y // cell) % 2 * cell, size[0], cell * 2):
            draw.rectangle((x, y, x + cell - 1, y + cell - 1), fill=dark + (255,))
    return board


def luminance(rgb):
    return (0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]) / 255


def cf_ink(colors):
    """Text colour: the darkest pack colour if it reads on white, else a warm black."""
    dark = min(colors, key=luminance) if colors else (38, 34, 29)
    return tuple(dark) if luminance(dark) < 0.42 else (38, 34, 29)


def shadowed(canvas, image, xy, blur=14, offset=8):
    shadow = Image.new('RGBA', (image.width + blur * 4, image.height + blur * 4), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rectangle((blur * 2, blur * 2, blur * 2 + image.width,
                                      blur * 2 + image.height), fill=(0, 0, 0, 90))
    shadow = shadow.filter(ImageFilter.GaussianBlur(blur))
    canvas.alpha_composite(shadow, (xy[0] - blur * 2 + offset, xy[1] - blur * 2 + offset))
    canvas.alpha_composite(image.convert('RGBA'), xy)


def varied(swatches, count):
    """count of the swatches that differ most from each other (colour and layout:
    a small grey-and-colour thumbnail each), in their pack order; all of them when
    there are no more than count."""
    if len(swatches) <= count:
        return list(swatches)
    import numpy as np
    looks = [np.asarray(s.convert('RGB').resize((8, 8), Image.BILINEAR), np.float64).ravel()
             for s in swatches]
    chosen = [0]
    while len(chosen) < count:
        far = max((i for i in range(len(looks)) if i not in chosen),
                  key=lambda i: min(np.linalg.norm(looks[i] - looks[j]) for j in chosen))
        chosen.append(far)
    return [swatches[i] for i in sorted(chosen)]


def cf_cover(swatches, colors, title, formats, size=CF_PREVIEW, keep_order=False):
    """Preview 1: the patterns in a 3 x 2 grid, a white band with the title, a round badge
    with the file formats."""
    width, height = size
    canvas = Image.new('RGBA', size, (255, 255, 255, 255))
    if len(swatches) == 1:
        # one background: the pattern itself fills the picture (about two repeats
        # across, seamless), the same band and badge on top
        canvas.paste(repeated(swatches[0], size, width // 2).convert('RGBA'), (0, 0))
        return cover_band(canvas, colors, title, formats)
    cols, rows = 3, 2
    if keep_order:  # one background: the main pattern first, then its companions
        swatches = swatches[:cols * rows]
    else:
        swatches = varied(swatches, cols * rows)
    cell = (width // cols, height // rows)
    for i in range(cols * rows):
        tile = swatches[i % len(swatches)]
        # a closer look than the whole repeat, like a fabric swatch
        w, h = tile.size
        tile = tile.crop((round(w * 0.2), round(h * 0.2), round(w * 0.8), round(h * 0.8)))
        side = max(cell)
        tile = ImageOps.fit(tile, (side, side), Image.LANCZOS)
        tile = tile.crop(((side - cell[0]) // 2, (side - cell[1]) // 2,
                          (side - cell[0]) // 2 + cell[0], (side - cell[1]) // 2 + cell[1]))
        canvas.paste(tile.convert('RGBA'), ((i % cols) * cell[0], (i // cols) * cell[1]))
    return cover_band(canvas, colors, title, formats)


def repeated(tile, size, side):
    """The seamless tile scaled to side px wide and repeated over size, centred."""
    tile = tile.convert('RGB').resize((side, max(1, round(side * tile.height / tile.width))),
                                      Image.LANCZOS)
    width, height = size
    out = Image.new('RGB', size)
    x0 = (width // 2 - side // 2) % side - side
    y0 = (height // 2 - tile.height // 2) % tile.height - tile.height
    for y in range(y0, height, tile.height):
        for x in range(x0, width, side):
            out.paste(tile, (x, y))
    return out


def cover_band(canvas, colors, title, formats):
    """The white title band and the round formats badge of preview 1."""
    size = canvas.size
    width, height = size
    ink = cf_ink(colors)
    band_h = round(height * 0.24)
    top = (height - band_h) // 2
    shade = Image.new('RGBA', size, (0, 0, 0, 0))
    ImageDraw.Draw(shade).rectangle((0, top + 6, width, top + band_h + 6), fill=(0, 0, 0, 70))
    canvas.alpha_composite(shade.filter(ImageFilter.GaussianBlur(10)))
    draw = ImageDraw.Draw(canvas)
    draw.rectangle((0, top, width, top + band_h), fill=(255, 255, 255, 245))
    radius = round(height * 0.2)
    cx, cy = width - radius - round(width * 0.04), height // 2
    text_w = cx - radius - round(width * 0.09)
    font, fs = fit_font(draw, [title], text_w, band_h * 0.55, band_h)
    draw.text((round(width * 0.05), top + band_h / 2), title, font=font, fill=ink, anchor='lm')
    # badge: a white disc, a ring of dots in the pack colours, the formats inside
    disc = Image.new('RGBA', size, (0, 0, 0, 0))
    ImageDraw.Draw(disc).ellipse((cx - radius, cy - radius + 8, cx + radius, cy + radius + 8),
                                 fill=(0, 0, 0, 80))
    canvas.alpha_composite(disc.filter(ImageFilter.GaussianBlur(12)))
    draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), fill=(255, 255, 255, 255))
    rng = random.Random(7)
    dots = list(colors) or [ink]
    for ring, count in ((0.86, 34), (0.76, 26)):
        for k in range(count):
            a = 2 * math.pi * (k + rng.random() * 0.4) / count
            r = radius * (ring + rng.uniform(-0.03, 0.03))
            d = radius * rng.uniform(0.025, 0.045)
            x, yy = cx + r * math.cos(a), cy + r * math.sin(a)
            draw.ellipse((x - d, yy - d, x + d, yy + d), fill=tuple(dots[rng.randrange(len(dots))]))
    badge, bs = fit_font(draw, formats, radius * 1.05, radius * 1.15, radius // 2, 1.05)
    y0 = cy - len(formats) * bs * 1.05 / 2 + bs * 1.05 / 2
    for i, fmt in enumerate(formats):
        draw.text((cx, y0 + i * bs * 1.05), fmt, font=badge, fill=ink, anchor='mm')
    return canvas.convert('RGB')


def cf_contents(swatches, colors, motifs, count, formats, motif_count=0, size=CF_PREVIEW):
    """Preview 2: small swatches of every pattern on the left, what is in the pack on
    the right, a column of the motifs as decoration."""
    width, height = size
    canvas = Image.new('RGBA', size, (255, 255, 255, 255))
    draw = ImageDraw.Draw(canvas)
    ink = cf_ink(colors)
    pad = round(height * 0.06)
    n = len(swatches)
    cols = 1 if n <= 2 else 2 if n <= 6 else 3
    rows = math.ceil(n / cols)
    gap = round(height * 0.035)
    area_w = width * 0.44 - pad
    side = int(min((area_w - gap * (cols - 1)) / cols, (height - 2 * pad - gap * (rows - 1)) / rows))
    x0 = pad + int((area_w - (side * cols + gap * (cols - 1))) / 2)
    y0 = (height - (side * rows + gap * (rows - 1))) // 2
    for i, tile in enumerate(swatches):
        shadowed(canvas, ImageOps.fit(tile, (side, side), Image.LANCZOS),
                 (x0 + (i % cols) * (side + gap), y0 + (i // cols) * (side + gap)))
    # text
    # + the same pattern on a transparent background: one more SVG and PNG
    lines = [f'{count} seamless', 'pattern' + ('s' if count != 1 else ''),
             '+ 1 transparent'] + ([f'+ {motif_count} motif' + ('s' if motif_count != 1 else '')]
                                   if motif_count else []) + ['']
    for fmt in formats:
        lines.append(f'{count + 1} {fmt} files')
        if fmt == 'PNG':
            lines += [f'({CF_PX}x{CF_PX} px,', '300 dpi)']
        lines.append('')
    lines = lines[:-1]
    text_x = round(width * 0.47)
    text_w = width * 0.31
    font, fs = fit_font(draw, lines, text_w, height - 2 * pad, round(height * 0.085))
    step = fs * 1.18
    y = (height - len(lines) * step) / 2
    for line in lines:
        draw.text((text_x, y), line, font=font, fill=ink)
        y += step
    # decoration: the motifs in a column on the right, dots in the pack colours around
    col_x, col_w = round(width * 0.8), round(width * 0.19)
    rng = random.Random(11)
    shown = motifs[:4]
    if shown:
        slot = (height - pad) / len(shown)
        for i, motif in enumerate(shown):
            image = motif.master.rotate(rng.uniform(-14, 14), expand=True, resample=Image.BICUBIC)
            image = fit(image, int(min(col_w, slot * 0.92)))
            k = min(col_w / image.width, slot * 0.92 / image.height)
            if k < 1:
                image = image.resize((max(1, int(image.width * k)), max(1, int(image.height * k))),
                                     Image.LANCZOS)
            cx = col_x + col_w // 2 + rng.randint(-col_w // 10, col_w // 10)
            cy = int(pad / 2 + slot * (i + 0.5))
            canvas.alpha_composite(image, (cx - image.width // 2, cy - image.height // 2))
    dots = list(colors) or [ink]
    placed = 0
    for _ in range(400):
        if placed == 14:
            break
        d = height * rng.uniform(0.006, 0.011)
        x = rng.uniform(width * 0.77, width - d * 2)
        yy = rng.uniform(d * 2, height - d * 2)
        # only on the white, never on a motif
        if any(min(canvas.getpixel((int(x + dx), int(yy + dy)))[:3]) < 245
               for dx in (-2 * d, 0, 2 * d) for dy in (-2 * d, 0, 2 * d)):
            continue
        placed += 1
        draw.ellipse((x - d, yy - d, x + d, yy + d), fill=tuple(dots[rng.randrange(len(dots))]))
    return canvas.convert('RGB')
