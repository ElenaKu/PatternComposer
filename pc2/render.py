"""Rendering
"""

import io
import threading
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor

from PIL import Image, ImageChops, ImageOps

from .backgrounds import mesh_background
from .config import ROLE_ORDER, SMALL_PX, TILE_PX, TILINGS
from .hero_collection import render_geo
from .mosaic import tile_image
from .strokes import render_strokes


def render_tile(items, motifs_by_index, background, tile_px, mesh=None, strokes=None,
                stroke_rgb=None):
    if isinstance(background, Image.Image):     # a drawn ground (collection coordinate)
        canvas = background.convert('RGBA' if 'A' in background.mode else 'RGB') \
            .resize((tile_px, tile_px))
    elif background is None:            # motifs only, on a transparent tile
        canvas = Image.new('RGBA', (tile_px, tile_px), (0, 0, 0, 0))
    elif mesh is not None:
        canvas = mesh_background(background, mesh, tile_px)
    else:
        canvas = Image.new('RGB', (tile_px, tile_px), background)
    if strokes:
        render_strokes(canvas, strokes, stroke_rgb or (0, 0, 0))
    if tile_px >= LAYER_MIN_PX:
        # the motifs drawn at full size, several at once (in the worker processes)
        big = {}
        for item in items:
            motif = motifs_by_index[item['motif']]
            target = round(item['size'] * tile_px)
            if target > max(motif.master.size):
                big[(id(motif), target)] = (motif, target)
        if len(big) > 1:
            with ThreadPoolExecutor(min(len(big), 4)) as threads:
                list(threads.map(lambda job: hires_image(*job), big.values()))
    placed = []
    for item in items:
        motif = motifs_by_index[item['motif']]
        target = item['size'] * tile_px
        image = None
        if target > max(motif.master.size):
            # larger than the master (the saved 4096 px tile): draw it at that size
            image = hires_image(motif, round(target))
        if image is None:
            source = motif.small if target <= SMALL_PX else motif.master
            k = target / max(source.size)
            size = (max(1, round(source.width * k)), max(1, round(source.height * k)))
            if target <= SMALL_PX:      # previews: the whole turned copy is remembered
                image = _SCALED.get((id(source), size, tuple(item.get('tint') or ()),
                                     bool(item['flip']), item['angle']),
                                    lambda: turned(scaled(source, size), item), source)
            else:
                image = turned(scaled(source, size), item)
        else:
            image = turned(image, item)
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


class ImageCache:
    """The last images made (least recently used go first, within a size budget).
    A key names its source picture by id() and the entry keeps that picture, so
    the id cannot be reused meanwhile: a reloaded or recoloured motif never gets
    an old drawing. Safe from several threads: one is made at a time per key."""

    def __init__(self, budget):
        self.budget = budget            # bytes
        self.used = 0
        self.items = OrderedDict()      # key -> (image, bytes, pin)
        self.lock = threading.Lock()
        self.making = {}                # key -> lock while it is being made

    def get(self, key, make, pin=None):
        with self.lock:
            if key in self.items:
                self.items.move_to_end(key)
                return self.items[key][0]
            busy = self.making.setdefault(key, threading.Lock())
        with busy:
            with self.lock:
                if key in self.items:
                    return self.items[key][0]
            image = make()
            size = image.width * image.height * 4 if image is not None else 0
            with self.lock:
                self.making.pop(key, None)
                if size <= self.budget // 4:
                    self.items[key] = (image, size, pin)
                    self.used += size
                    while self.used > self.budget:
                        _, (_, gone, _) = self.items.popitem(last=False)
                        self.used -= gone
            return image


# a motif drawn at its full printed size (5000 px tiles: every background of a
# pack has the same motifs) and the scaled copies of the previews
_HIRES = ImageCache(320 << 20)
_SCALED = ImageCache(64 << 20)
# the motifs of a pattern alone on a transparent tile, at export size: every
# background of a pack (Creative Fabrica, collections) lays the same layer on its
# own colour instead of drawing the motifs again
_LAYERS = ImageCache(420 << 20)
LAYER_MIN_PX = 2000                 # previews are quick: drawn as before


def forget_layers():
    """Free the export-size motif layers (about 100 MB each) after an export."""
    with _LAYERS.lock:
        _LAYERS.items.clear()
        _LAYERS.used = 0


def motif_layer(items, motifs_by_index, width):
    """The items drawn on a transparent tile (remembered for the same items)."""
    return _LAYERS.get((id(items), width),
                       lambda: render_tile(items, motifs_by_index, None, width), items)


def hires_image(motif, longest):
    return _HIRES.get((id(motif.master), longest), lambda: motif.hires(longest),
                      motif.master)


def scaled(source, size):
    """source.resize(size, LANCZOS), remembered (the same motif at the same size
    comes back in every candidate, background and colorway)."""
    return _SCALED.get((id(source), size), lambda: source.resize(size, Image.LANCZOS),
                       source)


def turned(image, item):
    """A motif image tinted, mirrored and turned as the item says."""
    if item.get('tint'):            # a one-colour silhouette
        flat = Image.new('RGBA', image.size, tuple(item['tint']) + (255,))
        flat.putalpha(image.getchannel('A'))
        image = flat
    if item['flip']:
        image = ImageOps.mirror(image)
    if item['angle']:
        image = image.rotate(item['angle'], resample=Image.BICUBIC, expand=True)
    return image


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


def png_bytes(image, **options):
    """An image as PNG file bytes (options: dpi, compress_level)."""
    buffer = io.BytesIO()
    image.save(buffer, 'PNG', **options)
    return buffer.getvalue()


def ground_only(result):
    """A drawn geometric coordinate with no motifs: all ground, nothing to lift off."""
    return bool(result.get('geo')) and not result.get('items')


def bottom_kept(result):
    """Is the first layer of a merge drawn whole, with its own ground (its mesh,
    drawn coordinate...)? Yes while the merge keeps that ground's colour."""
    first, background = result['layers'][0], result.get('background')
    if ground_only(first):
        return True
    own = first.get('background')
    return background is not None and own is not None and not isinstance(own, Image.Image) \
        and tuple(own) == tuple(background)


def without_ground(result):
    """The same pattern with its ground taken away (a layer of a merge)."""
    if result.get('vector_ground'):
        return dict(result, ground_hex='none')
    return dict(result, background=None, mesh=None, geo=None, mosaic_ground=None)


def render_layers(result, motifs_by_index, width):
    """A merge: the background colour, then every layer without its own ground,
    the first at the bottom (see bottom_kept)."""
    layers, background = result['layers'], result.get('background')
    if bottom_kept(result):
        canvas = render_result(layers[0], motifs_by_index, width).convert('RGBA')
        layers = layers[1:]
    else:
        canvas = Image.new('RGBA', (width, width),
                           tuple(background) + (255,) if background else (0, 0, 0, 0))
    for layer in layers:
        image = render_result(without_ground(layer), motifs_by_index, width).convert('RGBA')
        if image.size != canvas.size:
            image = image.resize(canvas.size, Image.LANCZOS)
        canvas.alpha_composite(image)
    return canvas if background is None and not bottom_kept(result) else canvas.convert('RGB')


def render_result(result, motifs_by_index, width):
    if result.get('layers'):            # several patterns merged, one over another
        return render_layers(result, motifs_by_index, width)
    if result.get('vector_ground'):     # a drawn companion (pc2/companions.py)
        from .companions import render_ground
        ground = render_ground(result['vector_ground'], result['ground_hex'], width)
        if not result.get('items'):
            return ground
        return render_tile(result['items'], motifs_by_index, ground, width)
    if result.get('mosaic_ground'):     # a toned mosaic under the motifs
        from .hybrid import ground_image
        ground = ground_image(result['mosaic_ground'], motifs_by_index,
                              result.get('background'), width)
        return render_tile(result['items'], motifs_by_index, ground, width)
    if result.get('geo'):
        ground = render_geo(result['geo'], width)
        if not result.get('items'):
            return ground
        return render_tile(result['items'], motifs_by_index, ground, width)
    tiling = result.get('tiling')
    if not tiling and width >= LAYER_MIN_PX and result.get('items') \
            and result.get('mesh') is None:
        background = result['background']
        if background is None and not result.get('strokes'):
            return motif_layer(result['items'], motifs_by_index, width).copy()
        if isinstance(background, (tuple, list)):
            layer = motif_layer(result['items'], motifs_by_index, width)
            canvas = Image.new('RGB', (width, width), tuple(background))
            if result.get('strokes'):
                render_strokes(canvas, result['strokes'], result.get('stroke_color') or (0, 0, 0))
            canvas.paste(layer, (0, 0), layer)
            return canvas
    if not tiling:
        return render_tile(result['items'], motifs_by_index, result['background'], width,
                           result.get('mesh'), result.get('strokes'),
                           result.get('stroke_color'))
    if tiling.get('picture'):           # a mosaic cut from the user's picture
        from .picture_mosaic import picture_tile
        return picture_tile(result['picture_image'], tiling, width)
    period_x, _, unit = TILINGS[tiling['name']]
    res = min(TILE_PX, round(width / (period_x * unit)))
    source = render_tile(result['items'], motifs_by_index, result['background'], res,
                         result.get('mesh'))
    return tile_image(source, tiling, width)


EXPORT_SCALES = (1 / 3, 0.5, 1.0, 2.0)    # Save at another scale (zoom bar)


def scale_suffix(scale):
    return '' if scale == 1 else f'_{round(scale * 100)}pct'


def scale_plan(result, scale):
    """(copies per side, print size factor): a smaller scale repeats the tile
    n x n in the same print size (motifs 1/n); a single image or a border just
    gets smaller; a larger scale makes the print bigger."""
    if scale < 1 and result.get('repeat', 'xy') == 'xy':
        return max(1, round(1 / scale)), 1.0
    return 1, scale


def render_scaled(result, motifs_by_index, width, scale=1.0):
    """The tile as a PNG at another scale (see scale_plan)."""
    copies, size = scale_plan(result, scale)
    if copies == 1:
        return render_result(result, motifs_by_index, max(64, round(width * size)))
    one = render_result(result, motifs_by_index, max(64, round(width / copies)))
    sheet = Image.new(one.mode, (one.width * copies, one.height * copies))
    for r in range(copies):
        for c in range(copies):
            sheet.paste(one, (c * one.width, r * one.height))
    return sheet
