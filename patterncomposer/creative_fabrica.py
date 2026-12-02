"""Creative Fabrica pack: preview images."""

import math
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from .config import CF_PREVIEW, CF_PX
from .motifs import fit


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


def cf_cover(swatches, colors, title, formats, size=CF_PREVIEW):
    """Preview 1: the patterns in a 3 x 2 grid, a white band with the title, a round badge
    with the file formats."""
    width, height = size
    canvas = Image.new('RGBA', size, (255, 255, 255, 255))
    cols, rows = 3, 2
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


def cf_contents(swatches, colors, motifs, count, formats, size=CF_PREVIEW):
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
    lines = [f'{count} seamless', 'pattern' + ('s' if count != 1 else ''), '']
    for fmt in formats:
        lines.append(f'{count} {fmt} file' + ('s' if count != 1 else ''))
        if fmt == 'JPG':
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
