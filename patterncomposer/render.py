"""Rendering a layout to a seamless PNG tile."""

from PIL import Image, ImageChops, ImageOps

from .config import ROLE_ORDER, SMALL_PX
from .backgrounds import mesh_background
from .strokes import render_strokes


# --------------------------------------------------------------------------
# Rendering
# --------------------------------------------------------------------------
def render_tile(items, motifs_by_index, background, tile_px, mesh=None, strokes=None,
                stroke_rgb=None):
    if isinstance(background, Image.Image):     # a drawn ground (collection coordinate)
        canvas = background.convert('RGB').resize((tile_px, tile_px))
    elif background is None:            # motifs only, on a transparent tile
        canvas = Image.new('RGBA', (tile_px, tile_px), (0, 0, 0, 0))
    elif mesh is not None:
        canvas = mesh_background(background, mesh, tile_px)
    else:
        canvas = Image.new('RGB', (tile_px, tile_px), background)
    if strokes:
        render_strokes(canvas, strokes, stroke_rgb or (0, 0, 0))
    placed = []
    hires = {}                          # (motif, size) -> drawn at that size
    for item in items:
        motif = motifs_by_index[item['motif']]
        target = item['size'] * tile_px
        image = None
        if target > max(motif.master.size):
            # larger than the master (the saved 4096 px tile): draw it at that size
            key = (item['motif'], round(target))
            if key not in hires:
                hires[key] = motif.hires(round(target))
            image = hires[key]
        if image is None:
            source = motif.small if target <= SMALL_PX else motif.master
            k = target / max(source.size)
            image = source.resize((max(1, round(source.width * k)),
                                   max(1, round(source.height * k))), Image.LANCZOS)
        if item.get('tint'):            # a one-colour silhouette
            flat = Image.new('RGBA', image.size, tuple(item['tint']) + (255,))
            flat.putalpha(image.getchannel('A'))
            image = flat
        if item['flip']:
            image = ImageOps.mirror(image)
        if item['angle']:
            image = image.rotate(item['angle'], resample=Image.BICUBIC, expand=True)
        x0 = round(item['x'] * tile_px - image.width / 2)
        y0 = round(item['y'] * tile_px - image.height / 2)
        placed.append((image, x0, y0))
    if items and all(it.get('zy') for it in items):
        # Diagonal: lower motifs on top, copy by copy (also across the edges)
        copies = []
        for i, (image, x0, y0) in enumerate(placed):
            for dx in (-tile_px, 0, tile_px):
                for dy in (-tile_px, 0, tile_px):
                    x, y = x0 + dx, y0 + dy
                    if x < tile_px and y < tile_px and x + image.width > 0 \
                            and y + image.height > 0:
                        copies.append((y + image.height / 2, x, image, y))
        for _, x, image, y in sorted(copies, key=lambda c: (c[0], c[1])):
            put(canvas, image, x, y)
        return canvas
    for i in sorted(range(len(items)),
                    key=lambda i: items[i].get('z', ROLE_ORDER[items[i]['role']] * 10)):
        image, x0, y0 = placed[i]
        if items[i].get('under'):
            # a tucked end: cut away everything its covers paint over, so it lies
            # under them whatever the drawing order (stems may hide in a ring)
            cover = Image.new('L', image.size, 0)
            for j in items[i]['under']:
                other, ox, oy = placed[j]
                alpha = other.getchannel('A')
                for dx in (-tile_px, 0, tile_px):
                    for dy in (-tile_px, 0, tile_px):
                        px, py = ox + dx - x0, oy + dy - y0
                        if px < image.width and py < image.height \
                                and px + other.width > 0 and py + other.height > 0:
                            layer = Image.new('L', image.size, 0)
                            layer.paste(alpha, (px, py))
                            cover = ImageChops.lighter(cover, layer)
            image = image.copy()
            image.putalpha(ImageChops.multiply(image.getchannel('A'),
                                               ImageChops.invert(cover)))
        for dx in (-tile_px, 0, tile_px):
            for dy in (-tile_px, 0, tile_px):
                x, y = x0 + dx, y0 + dy
                if x < tile_px and y < tile_px and x + image.width > 0 and y + image.height > 0:
                    put(canvas, image, x, y)
    return canvas


def put(canvas, image, x, y):
    """Paste a motif; on a transparent tile blend the alpha properly too."""
    if canvas.mode != 'RGBA':
        canvas.paste(image, (x, y), image)
        return
    if image.mode != 'RGBA':
        image = image.convert('RGBA')
    l, t = max(0, -x), max(0, -y)
    r, b = min(image.width, canvas.width - x), min(image.height, canvas.height - y)
    if r > l and b > t:
        canvas.alpha_composite(image, (x + l, y + t), (l, t, r, b))
