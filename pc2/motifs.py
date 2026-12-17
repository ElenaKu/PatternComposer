"""Motif loading
"""

import io
import math
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps
from scipy import ndimage

from .colour import rgb_to_lab
from .config import MASTER_PX, MAX_MOTIF_PX, OUTPUT_DIR, SMALL_PX, THUMB_PX, TIP_SHARE


def svg_box(root):
    """viewBox of an SVG root as (x, y, w, h); set from width / height if missing."""
    num = lambda v: float(re.findall(r'-?\d*\.?\d+', v or '0')[0]) if re.findall(
        r'-?\d*\.?\d+', v or '') else 0.0
    box = [float(v) for v in re.findall(r'-?\d*\.?\d+(?:[eE][-+]?\d+)?',
                                        root.get('viewBox') or '')]
    if len(box) == 4 and box[2] > 0 and box[3] > 0:
        return tuple(box)
    w, h = num(root.get('width')) or 1000.0, num(root.get('height')) or 1000.0
    root.set('viewBox', f'0 0 {w:g} {h:g}')
    return 0.0, 0.0, w, h


BACKGROUND_NAME = re.compile(r'(?i)(background|backdrop|^bg\b|^bg[_ -]|^back$|фон|подложк)')
SVG_NOT_DRAWN = ('defs', 'title', 'desc', 'metadata', 'style', 'namedview', 'sodipodi:namedview')


LAYER_NAMES = {'outlines': re.compile(r'(?i)(outline|contour|line ?art|^lines?$|^ink|stroke|контур)'),
               'fills': re.compile(r'(?i)(^fills?$|^fill[ _-]?layer|^colou?rs?$|заливк)')}


def strip_backdrop(root, layer=None, ink=None):
    """Remove what is drawn BEHIND the motif: a solid rectangle over the whole canvas
    and a background layer (her SVGs: outline, fills and a background layer). Without
    them the motif is transparent and stays editable vectors in SVG and EPS exports.
    layer='outlines' / 'fills': keep only that layer (line art / fills only)."""
    removed = strip_canvas_rect(root)
    removed = strip_background_layer(root) or removed
    if layer:
        parent, layers = svg_layers(root)
        if layer in layers:
            for name, node in layers.items():
                if name != layer:
                    parent.remove(node)
            if isinstance(ink, str) and ink and layer == 'outlines':
                recolour(layers['outlines'], ink)
    if isinstance(ink, dict):           # a colorway: every colour repainted
        from .recolor import map_colours
        map_colours(root, ink)
    return removed


def recolour(node, ink):
    """Paint every fill and stroke inside node in one colour (the line colour)."""
    node.set('fill', ink)
    for element in node.iter():
        for attr in ('fill', 'stroke'):
            value = (element.get(attr) or '').strip().lower()
            if value and value not in ('none', 'transparent') and not value.startswith('url('):
                element.set(attr, ink)
        style = element.get('style')
        if style:
            element.set('style', re.sub(r'(fill|stroke)\s*:\s*(?!none|url)[^;]+',
                                        lambda m: f'{m.group(1)}:{ink}', style))


def svg_layers(root):
    """(parent, {'outlines': group, 'fills': group}) of the named layers found."""
    parent = root
    for _ in range(3):
        drawn = [c for c in parent if c.tag.split('}')[-1] not in SVG_NOT_DRAWN]
        if len(drawn) == 1 and drawn[0].tag.split('}')[-1] == 'g':
            parent = drawn[0]
        else:
            break
    found = {}
    for child in parent:
        if child.tag.split('}')[-1] != 'g':
            continue
        label = ' '.join(v for k, v in child.attrib.items()
                         if k.split('}')[-1] in ('label', 'id', 'data-name'))
        for name, pattern in LAYER_NAMES.items():
            if name not in found and any(pattern.search(part) for part in label.split()):
                found[name] = child
    return parent, found


def svg_has_layers(path):
    """True when the SVG has both an outline layer and a fills layer."""
    try:
        root = ET.fromstring(Path(path).read_text(encoding='utf-8', errors='replace'))
    except (ET.ParseError, OSError):
        return False
    return len(svg_layers(root)[1]) == 2


def svg_fills(element, classes):
    """Fill colours used by an element and everything inside it (lower case), and
    whether anything in it has a visible stroke."""
    fills, stroked = set(), False

    def walk(node, inherited):
        nonlocal stroked
        tag = node.tag.split('}')[-1]
        if tag in SVG_NOT_DRAWN or tag in ('clipPath', 'mask'):
            return
        style = node.get('style') or ''
        props = {}
        for name in (node.get('class') or '').split():
            props.update(classes.get(name, {}))
        props.update({k: node.get(k) for k in ('fill', 'stroke') if node.get(k)})
        props.update({k.strip(): v.strip() for k, v in
                      (part.split(':', 1) for part in style.split(';') if ':' in part)})
        fill = props.get('fill', inherited)
        if (props.get('stroke') or 'none').lower() not in ('none', 'transparent'):
            stroked = True
        if tag in ('path', 'rect', 'circle', 'ellipse', 'polygon', 'polyline', 'line', 'use',
                   'text'):
            fills.add((fill or '#000000').lower())
        for child in node:
            walk(child, fill)

    walk(element, None)
    return fills, stroked


def svg_light(color):
    """True for a white / very light fill colour."""
    color = color.strip().lower()
    if color in ('white', '#fff', '#ffffff'):
        return True
    m = re.fullmatch(r'#([0-9a-f]{6})', color) or re.fullmatch(r'#([0-9a-f]{3})', color)
    if m:
        hx = m.group(1) if len(m.group(1)) == 6 else ''.join(c * 2 for c in m.group(1))
        rgb = tuple(int(hx[i:i + 2], 16) for i in (0, 2, 4))
    else:
        m = re.fullmatch(r'rgb\(\s*(\d+)[ ,]+(\d+)[ ,]+(\d+)\s*\)', color)
        if not m:
            return False
        rgb = tuple(int(v) for v in m.groups())
    return min(rgb) >= 215


def strip_background_layer(root):
    """Remove the background layer: a top-level group named background / bg / фон
    (Inkscape label, id, Illustrator data-name), or else the bottom one of several
    layers when it is a single flat light fill with no strokes (a white silhouette
    behind the fills and outline)."""
    classes = {}
    for node in root.iter():
        if node.tag.split('}')[-1] == 'style' and node.text:
            for names, body in re.findall(r'([^{}]+)\{([^}]*)\}', node.text):
                props = {k.strip(): v.strip() for k, v in
                         (part.split(':', 1) for part in body.split(';') if ':' in part)}
                for name in re.findall(r'\.([\w-]+)', names):
                    classes.setdefault(name, {}).update(props)
    parent = root
    for _ in range(3):      # Illustrator / Inkscape wrap the layers in one group
        drawn = [c for c in parent if c.tag.split('}')[-1] not in SVG_NOT_DRAWN]
        if len(drawn) == 1 and drawn[0].tag.split('}')[-1] == 'g':
            parent = drawn[0]
        else:
            break
    layers = [c for c in parent if c.tag.split('}')[-1] not in SVG_NOT_DRAWN]
    if len(layers) < 2:
        return False
    label = lambda node: ' '.join(v for k, v in node.attrib.items()
                                  if k.split('}')[-1] in ('label', 'id', 'data-name'))
    named = [c for c in layers if BACKGROUND_NAME.search(label(c) or '')]
    if named:
        for c in named:
            parent.remove(c)
        return True
    bottom = layers[0]
    fills, stroked = svg_fills(bottom, classes)
    if len(fills) == 1 and not stroked and svg_light(next(iter(fills))):
        parent.remove(bottom)
        return True
    return False


def strip_canvas_rect(root):
    """Remove a solid rectangle that covers the whole canvas behind the drawing."""
    vx, vy, w, h = svg_box(root)
    size = lambda v, full: full if (v or '').strip() == '100%' else float(
        re.findall(r'-?\d*\.?\d+(?:[eE][-+]?\d+)?', v or '0')[0] or 0)
    for child in list(root):
        tag = child.tag.split('}')[-1]
        if tag in ('defs', 'title', 'desc', 'metadata', 'style'):
            continue
        if tag != 'rect':
            return False
        try:
            x, y = size(child.get('x'), 0), size(child.get('y'), 0)
            cw, ch = size(child.get('width'), w), size(child.get('height'), h)
        except (IndexError, ValueError):
            return False
        style = (child.get('style') or '') + ' ' + (child.get('opacity') or '')
        fill = child.get('fill') or (re.findall(r'fill:\s*([^;]+)', style) or [''])[0]
        covers = (x <= vx + w * 0.005 and y <= vy + h * 0.005 and x + cw >= vx + w * 0.995
                  and y + ch >= vy + h * 0.995)
        if covers and fill.strip().lower() not in ('', 'none', 'transparent') \
                and not child.get('transform') and 'opacity' not in style:
            root.remove(child)
            return True
        return False
    return False


def render_svg(path, longest, region=None, layer=None, ink=None):
    """Render an SVG file to an RGBA image with the given longest side.

    region=(x0, y0, x1, y1, scale): render only that part of the longest-side
    render, `scale` times larger (crisp motifs at their final printed size)."""
    return render_svg_text(Path(path).read_text(encoding='utf-8', errors='replace'),
                           longest, region, layer, ink)


def render_svg_text(text, longest, region=None, layer=None, ink=None):
    """render_svg for SVG text."""
    try:
        import resvg_py
    except ImportError:
        raise RuntimeError('SVG motifs need: pip install resvg-py')
    root = ET.fromstring(text)
    strip_backdrop(root, layer, ink)
    vx, vy, w, h = svg_box(root)
    k = longest / max(w, h)
    width, height = max(1, round(w * k)), max(1, round(h * k))
    if region:
        x0, y0, x1, y1, scale = region
        ux, uy = w / width, h / height          # user units per render px
        root.set('viewBox', f'{vx + x0 * ux:.6g} {vy + y0 * uy:.6g} '
                            f'{(x1 - x0) * ux:.6g} {(y1 - y0) * uy:.6g}')
        root.set('preserveAspectRatio', 'none')
        width, height = max(1, round((x1 - x0) * scale)), max(1, round((y1 - y0) * scale))
    root.set('width', str(width))
    root.set('height', str(height))
    ET.register_namespace('', 'http://www.w3.org/2000/svg')
    ET.register_namespace('xlink', 'http://www.w3.org/1999/xlink')
    svg = ET.tostring(root, encoding='unicode')
    try:
        # without text the system fonts are not needed: loading them takes a
        # while on Windows, for every motif drawn
        data = resvg_py.svg_to_bytes(svg_string=svg, skip_system_fonts='<text' not in svg)
    except TypeError:               # an older resvg-py
        try:
            data = resvg_py.svg_to_bytes(svg_string=svg)
        except TypeError:
            data = resvg_py.svg_to_bytes(svg)
    return Image.open(io.BytesIO(bytes(data))).convert('RGBA')


def remove_flat_background(image):
    """Opaque image: make the flat backdrop connected to the border transparent.

    The anti-aliased ring between the drawing and the backdrop is a mix of the two
    colours; left opaque it shows as a light (or dark) fringe on another background.
    Those pixels get a partial alpha and the colour of the drawing next to them."""
    data = np.asarray(image).copy()
    rgb = data[..., :3].astype(np.int32)
    border = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]])
    backdrop = np.median(border, axis=0)
    if np.mean(np.abs(border - backdrop).sum(axis=1) < 40) < 0.9:
        return image                      # border is not a flat colour: keep
    close = np.abs(rgb - backdrop).sum(axis=-1) < 40
    labels, _ = ndimage.label(close)
    edge = np.unique(np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]]))
    removed = np.isin(labels, edge[edge > 0])
    data[removed, 3] = 0
    # unmix the ring: colour = a * drawing + (1 - a) * backdrop
    ring = ndimage.binary_dilation(removed, iterations=2) & ~removed
    inner = ~(removed | ring)
    if ring.any() and inner.any():
        _, (iy, ix) = ndimage.distance_transform_edt(~inner, return_indices=True)
        ry, rx = np.nonzero(ring)
        fg = rgb[iy[ry, rx], ix[ry, rx]].astype(np.float64)
        diff = fg - backdrop
        norm = (diff * diff).sum(axis=1)
        mix = ((rgb[ry, rx] - backdrop) * diff).sum(axis=1) / np.maximum(norm, 1.0)
        a = np.where(norm > 900, np.clip(mix, 0.0, 1.0), 1.0)
        data[ry, rx, 3] = np.round(a * 255).astype(np.uint8)
        data[ry, rx, :3] = fg.astype(np.uint8)
    return Image.fromarray(data, 'RGBA')


def defringe(image, reach=4):
    """Give edge pixels the colour of the solid drawing next to them.

    Background removers keep the old backdrop mixed into the colour of the
    semi-transparent outline pixels (grey-white for a black outline cut from
    white paper). On a dark pattern background those pixels show as a speckled
    light halo. Pixels within `reach` px of the solid motif take the nearest
    solid colour (alpha is kept, so the edge stays smooth); fully transparent
    pixels take it too, so no resampling can pull the old matte back in.
    The outermost opaque pixel row is often contaminated as well, so colours
    are taken from one pixel further inside."""
    data = np.asarray(image).copy()
    alpha = data[..., 3]
    solid = alpha >= 250
    core = solid & ~ndimage.binary_dilation(~solid)
    if not core.any() or solid.all():
        return image
    dist, (iy, ix) = ndimage.distance_transform_edt(~core, return_indices=True)
    # only the outer edge: soft pixels inside the drawing (seams between colour
    # areas) keep their own colour, else colour boundaries turn into pixel steps
    outside = ndimage.binary_dilation(alpha <= 8, iterations=reach + 1)
    fix = ~core & (((dist <= reach) & outside) | (alpha == 0))
    data[fix, :3] = data[iy[fix], ix[fix], :3]
    return Image.fromarray(data, 'RGBA')


def close_seams(image):
    """SVG drawn as separate colour areas that only touch: each area is
    anti-aliased on its own, so the line where two meet is left partly
    transparent and the pattern background shows through as dark, stepped
    seams. Seam pixels (not next to the transparent outside) become opaque;
    their colour is already the smooth mix of the two areas."""
    data = np.asarray(image).copy()
    alpha = data[..., 3]
    seam = (alpha < 255) & (alpha > 8) & \
        ~ndimage.binary_dilation(alpha <= 8, iterations=2)
    if not seam.any():
        return image
    data[seam, 3] = 255
    return Image.fromarray(data, 'RGBA')


def fit(image, longest):
    k = longest / max(image.size)
    if k >= 1:
        return image
    return image.resize((max(1, round(image.width * k)), max(1, round(image.height * k))),
                        Image.LANCZOS)


class Motif:
    def __init__(self, index, path, root):
        self.index = index
        self.path = path
        self.name = path.stem
        relative = path.parent.relative_to(root)
        self.group = '' if str(relative) == '.' else relative.as_posix()
        self.key = path.relative_to(root).as_posix()
        self.mode = ''
        self.size = 1.0                 # per-motif size factor (MOTIF_SIZES)
        self.loaded = False
        self.layer = None               # 'outlines' / 'fills': only that SVG layer
        self.ink = None                 # '#rrggbb': outlines drawn in this colour
        self.source = index             # the motif in the list a layer motif is made from
        self._layered = None

    @property
    def layered(self):
        """An SVG drawn in an outlines layer and a fills layer (+ background)."""
        if self._layered is None:
            self._layered = self.path.suffix.lower() == '.svg' and svg_has_layers(self.path)
        return self._layered

    @property
    def fixed(self):
        """Never rotated (the user marked it upright-only)."""
        return self.mode in ('upright', 'bottom', 'top')

    @property
    def tuck(self):
        """'bottom' / 'top': that end must hide under another motif."""
        return self.mode if self.mode in ('bottom', 'top') else None

    def svg_colours(self):
        """The colours painted in the motif's SVG (its own layer only), cached."""
        if getattr(self, '_colours', None) is None:
            from .recolor import svg_colours
            self._colours = []
            if self.path.suffix.lower() == '.svg':
                root = ET.fromstring(self.path.read_text(encoding='utf-8', errors='replace'))
                strip_backdrop(root, self.layer)
                self._colours = svg_colours(root)
        return self._colours

    def thumbnail(self, longest=160):
        """The small picture of the motif list. A loaded motif gives its own copy;
        otherwise the file is drawn small, without the measuring of load(), so a
        large folder shows its motifs at once (they used to wait, one by one, for
        the full load and for a running Compose, and the result previews waited
        behind them in the browser's queue)."""
        if self.loaded:
            return fit(self.small, longest)
        if self.path.suffix.lower() == '.svg':
            image = render_svg(self.path, longest * 3, layer=self.layer, ink=self.ink)
        else:
            image = Image.open(self.path).convert('RGBA')
            image.thumbnail((longest * 3, longest * 3), Image.LANCZOS)
        if np.asarray(image)[..., 3].min() == 255:
            image = remove_flat_background(image)
        box = image.getchannel('A').point(lambda v: 255 if v > 8 else 0).getbbox()
        return fit(image.crop(box) if box else image, longest)

    def load(self):
        if self.loaded:
            return
        self.stats = None               # a recoloured twin is measured afresh
        if self.path.suffix.lower() == '.svg':
            image = render_svg(self.path, MASTER_PX, layer=self.layer, ink=self.ink)
        else:
            image = Image.open(self.path).convert('RGBA')
        # an opaque drawing gets its backdrop cut away: only the pixels are right then,
        # so the SVG export embeds it as an image instead of copying the vector
        self.opaque = bool(np.asarray(image)[..., 3].min() == 255)
        # a transparent SVG is drawn clean by resvg: no matte to clean off its edge
        self.vector = self.path.suffix.lower() == '.svg' and not self.opaque
        if self.opaque:
            image = remove_flat_background(image)
        elif self.path.suffix.lower() == '.svg':
            image = close_seams(image)
        box = image.getchannel('A').point(lambda v: 255 if v > 8 else 0).getbbox()
        if box is None:
            raise ValueError('image is empty')
        self.crop = box                 # the drawn part, in render (SVG) / file (PNG) px
        self.render_size = image.size
        # native scale: how big the motif was drawn on its own canvas (side of the
        # drawn box / side of the canvas). Every motif is later stretched to
        # MASTER_PX, so this is the only trace of "a big scene" vs "a small sprig"
        # when the motifs of a set come from canvases of one size.
        bw, bh = box[2] - box[0], box[3] - box[1]
        self.native = math.sqrt(bw * bh / float(image.size[0] * image.size[1]))
        self.paths = None               # SVG only: how many shapes it is drawn with
        if self.path.suffix.lower() == '.svg':
            self.paths = self.path.read_text(encoding='utf-8', errors='replace').count('<path')
        image = fit(image.crop(box), MASTER_PX)
        if not self.vector:
            image = defringe(image)
        self.master = image
        self.small = fit(image, SMALL_PX)
        thumb = fit(image, THUMB_PX)
        pixels = np.asarray(thumb).astype(np.float64)
        alpha = pixels[..., 3] / 255.0
        solid = alpha > 0.5
        self.alpha_thumb = thumb.getchannel('A')
        self.aspect = image.width / image.height
        # share of the bounding square (longest side squared) that is painted
        self.fill = float(alpha.sum()) / (max(thumb.size) ** 2)
        colors = pixels[..., :3][solid] if solid.any() else pixels[..., :3].reshape(-1, 3)
        self.lab_pixels = rgb_to_lab(colors)
        self.lab = self.lab_pixels.mean(axis=0)
        # visual complexity: detail drawn inside the silhouette (a plain dot has
        # none) plus how far the outline is from a simple blob
        inside = ndimage.binary_erosion(solid, iterations=2)
        ring = solid & ~inside               # the rim decides if a motif reads on a bg
        self.lab_edge = rgb_to_lab(pixels[..., :3][ring]) if ring.any() else self.lab_pixels
        edges = sum(np.hypot(*np.gradient(pixels[..., ch])) for ch in range(3)) / 3.0
        detail = float((edges * inside).sum() / 255.0 / max(thumb.size))
        outline = float((solid & ~ndimage.binary_erosion(solid)).sum())
        lobes = outline ** 2 / (4 * math.pi * max(1.0, float(solid.sum()))) - 1.0
        self.complexity = detail + 0.6 * max(0.0, lobes)
        # upright test (heuristic): left-right mirror symmetry clearly better than
        # top-bottom, or a compact shape whose outline runs along the x / y axes
        iou = lambda a, b: (a & b).sum() / max(1, (a | b).sum())
        symmetric = iou(solid, solid[:, ::-1]) - iou(solid, solid[::-1]) > 0.07
        gy, gx = np.gradient(alpha)
        strength = np.hypot(gx, gy)
        angle = np.degrees(np.arctan2(gy, gx)) % 90.0
        axis_share = float(strength[(angle < 9) | (angle > 81)].sum() / max(strength.sum(), 1e-9))
        boxy = axis_share > 0.38 and 0.6 < self.aspect < 1.7
        self.upright = bool(symmetric or boxy)
        self._rotated = {}
        self._masks = {}
        self._tips = {}
        self.loaded = True

    def hires(self, longest):
        """The motif drawn at its final size (longest side of the master frame),
        for the saved full-size tile: an SVG is rendered straight at that size,
        a PNG is scaled down from its original file. Upscaling the 1400 px master
        made edges soft and stair-stepped. Same frame (and centre) as master."""
        from .polish import in_worker      # (polish needs this module)
        w0, h0 = self.master.size
        scale = longest / max(w0, h0)
        if self.path.suffix.lower() == '.svg':
            x0, y0, x1, y1 = self.crop
            if self.opaque:
                # the backdrop is cut away as at load: render a little of it around
                # the drawing so the border is the flat backdrop colour again
                pad = 6
                px0, py0 = max(0, x0 - pad), max(0, y0 - pad)
                px1, py1 = min(self.render_size[0], x1 + pad), min(self.render_size[1], y1 + pad)
                image = in_worker(render_svg, self.path, MASTER_PX,
                                  (px0, py0, px1, py1, scale), self.layer, self.ink)
                image = remove_flat_background(image)
                image = image.crop(tuple(round(v * scale) for v in
                                         (x0 - px0, y0 - py0, x1 - px0, y1 - py0)))
            else:
                image = close_seams(in_worker(render_svg, self.path, MASTER_PX,
                                              (x0, y0, x1, y1, scale), self.layer, self.ink))
        else:
            x0, y0, x1, y1 = self.crop
            if max(x1 - x0, y1 - y0) <= max(w0, h0):
                return None             # the master already has all the file has
            image = Image.open(self.path).convert('RGBA')
            if self.opaque:
                image = remove_flat_background(image)
            image = image.crop(self.crop)
        size = (max(1, round(w0 * scale)), max(1, round(h0 * scale)))
        if image.size != size:
            image = image.resize(size, Image.LANCZOS)
        return image if self.vector else defringe(image)

    def px(self, size_px):
        """Grid size this motif is really drawn at: layout builders ask for a
        size, the motif's own size factor scales it."""
        return int(min(max(round(size_px * self.size), 3), MAX_MOTIF_PX))   # np.clip, faster

    def mask(self, size_px, angle, flip, margin_px=0):
        """Boolean silhouette on the layout grid (cached). size_px: the size the
        layout asks for (scaled by the motif's own size factor, see px)."""
        size_px = self.px(size_px)
        key = (size_px, angle, flip, margin_px)
        if key not in self._masks:
            rkey = (angle, flip)
            if rkey not in self._rotated:
                base = ImageOps.mirror(self.alpha_thumb) if flip else self.alpha_thumb
                self._rotated[rkey] = base.rotate(angle, resample=Image.BICUBIC, expand=True)
            rotated = self._rotated[rkey]
            k = size_px / max(self.alpha_thumb.size)
            small = rotated.resize((max(1, round(rotated.width * k)),
                                    max(1, round(rotated.height * k))), Image.BILINEAR)
            mask = np.asarray(small) > 90
            if margin_px:
                mask = ndimage.binary_dilation(np.pad(mask, margin_px), iterations=margin_px)
            self._masks[key] = mask
        return self._masks[key]

    def reach(self, size_px, flip):
        """Upright silhouette that keeps thin parts (stems), same shape as mask().

        mask() drops lines thinner than a grid cell; a tucked stem must not."""
        key = ('reach', self.px(size_px), flip)
        if key not in self._tips:
            h, w = self.mask(size_px, 0, flip).shape
            alpha = self.small.getchannel('A')
            if flip:
                alpha = ImageOps.mirror(alpha)
            self._tips[key] = np.asarray(alpha.resize((w, h), Image.BOX)) > 10
        return self._tips[key]

    def tip(self, size_px, flip):
        """Upright silhouette cut to its tucked end + the end's centre offset."""
        key = (self.px(size_px), flip, self.tuck)
        if key not in self._tips:
            mask = self.reach(size_px, flip)
            rows = np.nonzero(mask.any(axis=1))[0]
            band = max(2, round(TIP_SHARE * len(rows)))
            keep = rows[-band:] if self.tuck == 'bottom' else rows[:band]
            tip = np.zeros_like(mask)
            tip[keep] = mask[keep]
            ys, xs = np.nonzero(tip)
            h, w = mask.shape
            offset = (xs.mean() - w // 2, ys.mean() - h // 2)
            self._tips[key] = (tip, offset)
        return self._tips[key]


def scan_folder(root):
    paths = sorted(p for p in root.rglob('*')
                   if p.is_file() and p.suffix.lower() in ('.svg', '.png')
                   and OUTPUT_DIR not in p.relative_to(root).parts)
    return [Motif(i, p, root) for i, p in enumerate(paths)]
