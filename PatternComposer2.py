#!/usr/bin/env python3
"""
PatternComposer 2 - seamless PNG patterns from a folder of motifs (SVG + PNG).

You pick motifs in the browser, choose a layout and press
"Compose". The program builds many layouts, scores every one of them against
surface-pattern design rules and shows only the best six.

What is decided automatically:
  * motif roles (hero / medium / filler) from visual complexity
  * motif sizes, rotation (upright motifs only tilt), mirroring
    (two optional overrides: Size S/M/L/XL and Rotation Auto/Off/Tilt/Free)

Per motif (corner badge on its thumbnail, remembered in
composed_patterns/motif_settings.json):
  * upright only - the motif is never turned, whatever Rotation says
  * bottom / top end hidden - upright, and that end (e.g. a cut stem) is
    always placed under another motif, which is drawn on top of it.
    Dense, Airy and Symmetry styles; Grid keeps such motifs upright only,
    Mosaic mirrors the whole tile and cannot keep them upright.
  * placement on a torus - every layout is seamless by construction
  * real-silhouette collisions, gap filling with small motifs
  * background colours taken from the motif palette, contrast-checked;
    Background "Mesh" turns that colour into a soft seamless mesh gradient
  * Suggest (next to My colours): 3-5 backgrounds worked out from the selected
    motifs' colours (contrast, complementary, harmonies, the motifs' own colours);
    click one to put it first in My colours and compose with it
  * quality score: holes, stripes ("tracking"), density, repeats of the same
    motif side by side, colour balance, hero spacing, size hierarchy

Layouts (the buttons on the left):
  Scatter    Dense, Airy, Packed (allover, motifs overlap), Spaced (sparse),
             Tossed (turned every way), One-way (directional), Two-way (up/down)
  Repeat     Grid (picked by score), Full drop, Half drop, Half brick, Mirror,
             Diagonal (selected motifs in turn, upright, dense diagonal rows: the lower motif
             covers the stem of the one above; sliders Density and Drop),
             Columns (motifs in turn in vertical chains, head on the stem end above,
             half drop; mirror every other motif or every other column)
  Structure  Symmetry, Mosaic, Stripe, Lattice (ogee / diamond / scale
             framework), Trailing (vines join the motifs), Morris (Packed laid out
             like a Morris print: mirrored in pairs, large motifs on the bends of an
             invisible meander, medium ones along it, small ones in the gaps; Wave),
             Botanical (the motifs grow out of one another: every stem end hides
             behind a neighbour, turned along a slow flow, flowers first)
  Placed     Border (band along one edge, repeats left-right) / placement
             (one bouquet), Medallion (radial mandala: a single image, or Repeat
             Grid / Half drop: repeated seamlessly, small motifs in the gaps)
  Collection hero print + coordinates in one palette taken from the motifs:
             Hero (all motifs; ogee / allover / half drop / diamond / scale /
             airy in turn), Blender (the simplest motif tossed sparsely),
             Geometric (argyle / harlequin / chevron), Stripe (wide / ticking /
             awning), Check (gingham / spot), Trailing (smaller motifs on vines),
             shown together on a collection board. "More" gives the next one.
Ordered layouts (Grid, Stripe, Lattice, Trailing) keep marked motifs upright
but do not hide their ends.

Styles in detail: Symmetry keeps every motif
whole and repeats it by turns and mirrors (pinwheel, half-turn, mirror,
rosette). Mosaic works like Repper: a piece of a
scattered layout is mirrored over the plane (mirror, square, hexagon and
triangle kaleidoscopes); the best piece for every tiling is picked by score.
Hexagon and triangle tiles are rectangular, not square - that is correct.

Output (click a result, then "Save PNG"):
  <folder>/composed_patterns/<name>.png              4096 px tile, 300 DPI
  <folder>/composed_patterns/previews/<name>_3x3.png 3 x 3 repeat (3 x 1 for a
                                                     border, none for a single image)
  <folder>/composed_patterns/layouts/<name>.json     layout (re-render later)
"Save SVG": <folder>/composed_patterns/<name>.svg    the same seamless tile as SVG
     (same print size). SVG motifs stay vectors (defined once, placed as clones /
     symbols), PNG motifs and Mesh backgrounds are embedded images, Mosaic is
     one embedded image (its mirrors cut through the motifs).
  "Creative Fabrica" (opened pattern): <folder>/composed_patterns/creative_fabrica/pattern_NNN/
      two 3:2 preview JPGs + pattern_NNN.zip with an SVG, an EPS (needs Inkscape) and a 5000 px PNG per background
      and on a transparent background
  "Adobe Stock" (opened pattern): <folder>/composed_patterns/adobe_stock/pattern_NNN/
      pattern_NNN.eps (the first 3 backgrounds side by side on white, soft shadows, vector) +
      pattern_NNN.jpg (the same picture); adobe_stock/adobe_stock.csv: title + keywords
  Star on a pattern = My collection (kept in composed_patterns/my_collection.json);
  "Export without background": <folder>/composed_patterns/my_collections/collection_NNN/
      pattern_001.png (5000 px, transparent) + .svg (+ .eps with Inkscape) ..., collection.json
  Zoom bar: Scale 33% / 50% (the tile repeated 3x3 / 2x2, smaller motifs) / 100% /
      200% (twice the size) for Save PNG and Save SVG: <name>_50pct.png ...
  My collection: a click opens the pattern on the backgrounds; "Export with
      backgrounds" adds pattern_001_<colour>.png/.svg for every My colour
  "Auto" (next to Compose): every layout by itself, the best pattern of each, for
      the selected motifs, for up to 5 best motif sets of the folder (Fit), or for
      every motif of the folder alone; one group per run, "Export with backgrounds":
      <folder>/composed_patterns/auto/<group>_NNN/pattern_001.png/.svg + _<colour>
  "Save collection": <folder>/composed_patterns/collections/<name>_collection_NNN/
     01_hero_*.png/.svg ... 06_trailing.png/.svg (4096 px tiles), board.png,
     collection.json

Install:
    pip install pillow numpy scipy resvg-py      (resvg-py only for SVG motifs)
    Inkscape 1.x (inkscape.org) only for the EPS files of the Creative Fabrica pack

Usage:
    python PatternComposer2.py                     (the last folder, or pick one)
    python PatternComposer2.py D:\\motifs\\nordic_flora
    python PatternComposer2.py D:\\motifs\\nordic_flora --port 8762

The folder line at the top of the page (folder icon + name) opens a folder
dialog: the motifs of the chosen folder replace the current ones, results are
saved into its composed_patterns. The last folder is remembered in
~/.patterncomposer2.json and opened when the program starts without a folder.

Website (every visitor uploads their own motifs and downloads the files):
    python PatternComposer2.py --site              (port 7860, or $PORT)
    See SITE.md for putting it online.
"""

import base64
import copy
from collections import Counter
import io
import itertools
import json
import math
import os
import random
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
import zipfile
import xml.etree.ElementTree as ET
from html import escape as html_escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps
from scipy import ndimage

# --------------------------------------------------------------------------
# Constants (not user settings - tuned once)
# --------------------------------------------------------------------------
TILE_PX = 4096              # final tile size
PREVIEW_PX = 640            # tile size of the on-screen previews
REPEAT_TILE_PX = 1024       # per-tile size in the saved 3 x 3 preview
MASTER_PX = 1400            # longest side of a motif kept in memory
SMALL_PX = 360              # motif copy used for fast previews
THUMB_PX = 96               # alpha thumbnail used for layout masks
GRID = 160                  # layout grid resolution (cells per tile side)
CANDIDATES = 40             # layouts built per "Compose"
RESULTS = 6                 # layouts shown
OUTPUT_DIR = 'composed_patterns'
CF_PX = 5000                # Creative Fabrica pack: PNG / SVG tile size (300 dpi)
CF_PREVIEW = (2400, 1600)   # Creative Fabrica preview images: 3:2 (they ask 3:2, 1200x800 or more)
PORT = 8788

# size = longest motif side as a share of the tile side
STYLES = {
    'dense': dict(coverage=0.56, hero=0.30, medium=0.19, filler=0.085,
                  margin=0.010, hole=0.085),
    'airy': dict(coverage=0.33, hero=0.25, medium=0.155, filler=0.07,
                 margin=0.028, hole=0.15),
    'grid': dict(coverage=0.40, hero=0.0, medium=0.0, filler=0.0,
                 margin=0.0, hole=0.16),
    'diagonal': dict(coverage=0.60, hero=0.0, medium=0.0, filler=0.0,
                     margin=0.0, hole=0.16),
    # allover / packed: drawn 18 % larger than placed, so motifs overlap a little
    'packed': dict(coverage=0.60, hero=0.30, medium=0.19, filler=0.085,
                   margin=0.0, hole=0.07, grow=1.18),
    'spaced': dict(coverage=0.20, hero=0.22, medium=0.14, filler=0.065,
                   margin=0.05, hole=0.30),
    # ordered layouts (scored like Grid: no penalty for rows and lines)
    'stripe': dict(coverage=0.36, hero=0.0, medium=0.0, filler=0.0,
                   margin=0.0, hole=0.30),
    'lattice': dict(coverage=0.32, hero=0.0, medium=0.0, filler=0.0,
                    margin=0.0, hole=0.26),
    'trailing': dict(coverage=0.30, hero=0.0, medium=0.0, filler=0.0,
                     margin=0.0, hole=0.28),
    # botanical: motifs grow out of one another, an even, airy cover
    'botanical': dict(coverage=0.50, hero=0.0, medium=0.0, filler=0.0,
                      margin=0.006, hole=0.10),
    # collection blender: one small motif tossed sparsely, all about the same size
    'blender': dict(coverage=0.13, hero=0.10, medium=0.095, filler=0.085,
                    margin=0.06, hole=0.30),
    # fractal: every motif at several sizes, each one GOLDEN times the one before
    'fractal': dict(coverage=0.50, hero=0.34, medium=0.21, filler=0.13,
                    margin=0.012, hole=0.11),
}
ORDERED = ('grid', 'stripe', 'lattice', 'trailing', 'diagonal')
# every layout in the browser: key -> label (the key is also the saved file's style)
LAYOUTS = {
    'dense': 'Dense', 'airy': 'Airy', 'packed': 'Packed', 'spaced': 'Spaced',
    'tossed': 'Tossed', 'oneway': 'One-way', 'twoway': 'Two-way', 'fractal': 'Fractal',
    'grid': 'Grid', 'fulldrop': 'Full drop', 'halfdrop': 'Half drop',
    'brick': 'Half brick', 'mirror': 'Mirror', 'diagonal': 'Diagonal',
    'columns': 'Columns', 'symmetry': 'Symmetry',
    'mosaic': 'Mosaic', 'stripe': 'Stripe', 'lattice': 'Lattice',
    'trailing': 'Trailing', 'morris': 'Morris', 'botanical': 'Botanical', 'border': 'Border', 'medallion': 'Medallion',
}
SQRT3 = math.sqrt(3.0)
# golden ratio: the size step of the Fractal layout
GOLDEN = (math.sqrt(5.0) - 1.0) / 2.0          # 0.618
# fillers never outnumber the other motifs by more than 1 / GOLDEN; one motif
# should not be more than REPEAT_SHARE of all copies on a tile (see the score)
FILLER_LIMIT = 1.0 / GOLDEN                    # 1.618
REPEAT_SHARE = 1.0 - GOLDEN                    # 0.382
FRACTAL_LEVELS = 4
# R2 quasi-random sequence: point i = i * R2 (mod 1). The 2-D relative of the
# golden-ratio sequence (built on the plastic number 1.3247): points fill the
# tile evenly, without clumps, holes or rows.
R2 = (0.7548776662466927, 0.5698402909980532)
# Mosaic (kaleidoscope) tilings, Repper-style: a piece of a scattered layout is
# mirrored over the plane. name: (period x, period y, source size per unit)
TILINGS = {
    'mirror': (2.0, 2.0, 0.5),          # two mirrors (pmm), 4 reflections
    'square': (2.0, 2.0, 0.5),          # square kaleidoscope (p4m), 8 reflections
    'hexagon': (1.0, SQRT3, 0.72),      # hexagon kaleidoscope (p6m), 12 reflections
    'triangle': (3.0, SQRT3, 0.42),     # triangle kaleidoscope (p3m1), 6 reflections
}
# Symmetry layouts: whole motifs (never cut) repeated by turns / mirrors.
# name: hero and medium size factor (more copies -> smaller motifs)
SYMMETRIES = {
    'pinwheel': 0.80,       # four quarter-turns about the tile centre (p4)
    'halfturn': 1.00,       # half-turn (p2)
    'mirror': 0.80,         # two mirrors, motifs flipped not cut (pmm)
    'rosette': 0.62,        # quarter-turns + mirrors (p4m)
}
# The 12 wallpaper groups that fit a square tile, for the Symmetry layout:
# name -> the copies of one placement, as (x, y, angle, mirrored) maps of the
# offset from the tile centre (u, v) = (x - 0.5, y - 0.5), the motif angle a
# and its mirroring f. The tile is one lattice cell; positions wrap around.
# (The 5 hexagonal groups p3, p3m1, p31m, p6, p6m need a hexagonal cell,
# which a square tile cannot repeat; Mosaic has p6m and p3m1 as tilings.)
_I = lambda u, v, a, f: (u, v, a, f)
_R2 = lambda u, v, a, f: (-u, -v, a + 180, f)                 # half-turn
_R4 = lambda u, v, a, f: (v, -u, a + 90, f)                   # quarter-turn
_MX = lambda u, v, a, f: (-u, v, -a, not f)                   # mirror, vertical axis
_MY = lambda u, v, a, f: (u, -v, 180 - a, not f)              # mirror, horizontal axis
_GY = lambda u, v, a, f: (-u, v + 0.5, -a, not f)             # glide along y
_GX = lambda u, v, a, f: (u + 0.5, -v, 180 - a, not f)        # glide along x
_C = lambda u, v, a, f: (u + 0.5, v + 0.5, a, f)              # centring
_MA = lambda u, v, a, f: (0.5 - v, 0.5 - u, 270 - a, not f)   # mirror x + y = 1/2


def _then(g, h):
    return lambda u, v, a, f: g(*h(u, v, a, f))


_P4 = [_I, _R4, _then(_R4, _R4), _then(_R4, _then(_R4, _R4))]
WALLPAPER = {
    'p1': [_I],
    'p2': [_I, _R2],
    'pm': [_I, _MX],
    'pg': [_I, _GY],
    'cm': [_I, _MX, _C, _then(_C, _MX)],
    'pmm': [_I, _MX, _MY, _R2],
    'pmg': [_I, _MX, _GX, _then(_MX, _GX)],
    'pgg': [_I, _R2, _then(_C, _MY), _then(_C, _MX)],
    'cmm': [_I, _MX, _MY, _R2, _C, _then(_C, _MX), _then(_C, _MY), _then(_C, _R2)],
    'p4': _P4,
    'p4m': _P4 + [_then(r, _MX) for r in _P4],
    'p4g': _P4 + [_then(r, _MA) for r in _P4],
}
WALLPAPER_SIZE = {1: 1.0, 2: 1.0, 4: 0.8, 8: 0.62}
WALLPAPER_TEXT = {
    'p1': 'shifts only', 'p2': 'half-turns', 'pm': 'mirrors in one direction',
    'pg': 'glide mirrors (mirror + half a step)', 'cm': 'mirrors, every other row shifted',
    'pmm': 'mirrors both ways', 'pmg': 'mirrors one way, glides the other way',
    'pgg': 'glides both ways', 'cmm': 'mirrors both ways, centred',
    'p4': 'quarter-turns (pinwheel)', 'p4m': 'quarter-turns + mirrors (rosette)',
    'p4g': 'quarter-turns + mirrors between the turn centres',
}
WALLPAPER_SHOWN = 6         # Symmetry: groups tried per Compose (More: the next ones)
# radial (medallion) symmetries about the tile centre: name -> (turns, mirrored)
RADIAL = {'radial6': (6, False), 'mandala6': (6, True), 'mandala8': (8, True)}
# size factor of every symmetry (Symmetry style ones above + the others)
SYMMETRY_SIZE = dict(SYMMETRIES, twoway=1.0, radial6=0.62, mandala6=0.50, mandala8=0.42)
SYMMETRY_SIZE.update({k: WALLPAPER_SIZE[len(v)] for k, v in WALLPAPER.items()})
KIND_LABELS = {'radial6': 'radial 6', 'mandala6': 'mandala 6', 'mandala8': 'mandala 8'}
ROLE_ORDER = {'filler': 0, 'medium': 1, 'hero': 2}
# per-motif setting (chosen in the browser, kept in motif_settings.json):
#   ''        turns as the Rotation option says
#   'upright' never turned (mirrored left-right at most)
#   'bottom'  upright + the bottom end (a cut stem) is tucked under another motif
#   'top'     upright + the top end is tucked under another motif
MOTIF_MODES = ('', 'upright', 'bottom', 'top')
# per-motif size factor (the badge at the bottom of a motif in the browser),
# on top of the global Size; kept in motif_settings.json too
MOTIF_SIZES = (0.5, 0.7, 0.85, 1.0, 1.2, 1.45, 1.75, 2.1)
MAX_MOTIF_PX = int(0.9 * GRID)  # a motif never gets wider than 90 % of the tile
# spacing between motifs (Spacing slider): -1 tight ... 0 as the layout is ... 3 wide.
# Set by Composer.compose / collection for one run (they hold the lock).
SPACING_RANGE = (-1.0, 3.0)
spacing = 0.0
# Diagonal layout (sliders shown with it): Density -2 airy ... 0 ... 2 packed,
# Drop = how far every next column moves down, as a share of the vertical step
DENSITY_RANGE = (-2.0, 2.0)
DROP_RANGE = (0.15, 0.85)
SETTINGS_FILE = 'motif_settings.json'
# My collection: patterns marked with the star while composing (their recipes, so
# they survive a restart), exported together into my_collections/collection_NNN
MARKS_FILE = 'my_collection.json'
TIP_SHARE = 0.12            # height share of the end that must be hidden
MAX_HIDDEN = 0.40           # a tucked motif may hide at most this share of itself


# --------------------------------------------------------------------------
# Colour helpers (sRGB <-> CIE Lab, numpy)
# --------------------------------------------------------------------------
def rgb_to_lab(rgb):
    rgb = np.asarray(rgb, dtype=np.float64) / 255.0
    lin = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    m = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722],
                  [0.0193, 0.1192, 0.9505]])
    xyz = lin @ m.T / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]),
                     200 * (f[..., 1] - f[..., 2])], axis=-1)


def lch_to_rgb(l, c, h_deg):
    a, b = c * math.cos(math.radians(h_deg)), c * math.sin(math.radians(h_deg))
    fy = (l + 16) / 116
    f = np.array([fy + a / 500, fy, fy - b / 200])
    xyz = np.where(f ** 3 > 0.008856, f ** 3, (f - 16 / 116) / 7.787)
    xyz = xyz * np.array([0.95047, 1.0, 1.08883])
    m = np.array([[3.2406, -1.5372, -0.4986], [-0.9689, 1.8758, 0.0415],
                  [0.0557, -0.2040, 1.0570]])
    lin = np.clip(m @ xyz, 0, 1)
    srgb = np.where(lin <= 0.0031308, lin * 12.92, 1.055 * lin ** (1 / 2.4) - 0.055)
    return tuple(int(round(v * 255)) for v in np.clip(srgb, 0, 1))


# --------------------------------------------------------------------------
# Motif loading
# --------------------------------------------------------------------------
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
            if ink and layer == 'outlines':
                recolour(layers['outlines'], ink)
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
    try:
        import resvg_py
    except ImportError:
        raise RuntimeError('SVG motifs need: pip install resvg-py')
    text = Path(path).read_text(encoding='utf-8', errors='replace')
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

    def load(self):
        if self.loaded:
            return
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
                image = render_svg(self.path, MASTER_PX, (px0, py0, px1, py1, scale),
                                   self.layer, self.ink)
                image = remove_flat_background(image)
                image = image.crop(tuple(round(v * scale) for v in
                                         (x0 - px0, y0 - py0, x1 - px0, y1 - py0)))
            else:
                image = close_seams(render_svg(self.path, MASTER_PX, (x0, y0, x1, y1, scale),
                                               self.layer, self.ink))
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
        return int(np.clip(round(size_px * self.size), 3, MAX_MOTIF_PX))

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


# --------------------------------------------------------------------------
# Torus grid helpers
# --------------------------------------------------------------------------
def wrap_index(mask, cx, cy):
    h, w = mask.shape
    ys = (np.arange(h) + int(round(cy)) - h // 2) % GRID
    xs = (np.arange(w) + int(round(cx)) - w // 2) % GRID
    return np.ix_(ys, xs)


def torus_delta(a, b):
    d = np.abs(np.asarray(a) - np.asarray(b))
    return np.minimum(d, 1.0 - d)


def torus_dist(ax, ay, bx, by):
    dx, dy = abs(ax - bx), abs(ay - by)
    return math.hypot(min(dx, 1 - dx), min(dy, 1 - dy))


def free_distance(occupied):
    """Distance (grid cells) from every free cell to the nearest motif, wrapped.
    First with a narrow wrapped border (fast); the result is exact when no
    distance is longer than the border, otherwise again with half the tile."""
    full = min(occupied.shape) // 2
    for pad in (full // 3, full):
        padded = np.pad(~occupied, pad, mode='wrap')
        distance = ndimage.distance_transform_edt(padded)[pad:-pad, pad:-pad]
        if distance.max() <= pad:
            break
    return distance


_BLUR = {}


def wrap_blur(field, sigma=GRID * 0.11):
    """ndimage.gaussian_filter(field, sigma, mode='wrap') on the square tile grid,
    done with one FFT (the same truncated kernel, so the same numbers, faster)."""
    n = field.shape[0]
    key = (n, sigma)
    if key not in _BLUR:
        radius = int(4.0 * sigma + 0.5)
        x = np.arange(-radius, radius + 1)
        k = np.exp(-0.5 * (x / sigma) ** 2)
        k /= k.sum()
        ring = np.zeros(n)
        np.add.at(ring, x % n, k)
        f = np.fft.rfft(ring)
        _BLUR[key] = np.fft.fft(ring)[:, None] * f[None, :]
    return np.fft.irfft2(np.fft.rfft2(field) * _BLUR[key], s=field.shape)


# --------------------------------------------------------------------------
# Roles
# --------------------------------------------------------------------------
def assign_roles(motifs):
    ranked = sorted(motifs, key=lambda m: -m.complexity)
    # a motif the user made bigger (its own size badge) moves towards hero,
    # a smaller one towards filler
    place = {m.index: i / max(1, len(ranked) - 1) - 0.25 * math.log2(m.size)
             for i, m in enumerate(ranked)}
    ranked.sort(key=lambda m: place[m.index])
    n = len(ranked)
    heroes = ranked[:max(1, math.ceil(n / 3))]
    fillers = ranked[n - n // 3:] if n >= 3 else []
    mediums = [m for m in ranked if m not in heroes and m not in fillers]
    if not mediums:
        mediums = heroes if n < 3 else fillers
    if not fillers:
        fillers = mediums
    return {'hero': heroes, 'medium': mediums, 'filler': fillers}


ROTATIONS = ('auto', 'off', 'tilt', 'free')


def pick_angle(motif, rng, rotation='auto'):
    """auto: upright motifs only tilt, others turn freely; or force one mode."""
    if rotation in ('off', 'straight') or motif.fixed:
        return 0
    if rotation == 'tilt' or (rotation == 'auto' and motif.upright):
        return rng.choice((-12, -6, 0, 0, 6, 12))
    return rng.randrange(0, 360, 15)


def orbit(symmetry, x, y, angle, flip, size):
    """All copies of one placement under the layout symmetry (whole motifs)."""
    points = [(x, y, angle, flip)]
    dx, dy = x - 0.5, y - 0.5
    if symmetry in WALLPAPER:
        points = []
        for op in WALLPAPER[symmetry]:
            u, v, a, f = op(dx, dy, angle, flip)
            points.append(((0.5 + u) % 1.0, (0.5 + v) % 1.0, a, f))
    elif symmetry in ('halfturn', 'twoway'):
        points = [(x, y, angle, flip), (1 - x, 1 - y, angle + 180, flip)]
    elif symmetry in RADIAL:            # medallion: turns about the tile centre
        turns, mirrored = RADIAL[symmetry]
        points = []
        for k in range(turns):
            t = 2 * math.pi * k / turns
            c, s = math.cos(t), math.sin(t)
            points.append((0.5 + dx * c + dy * s, 0.5 - dx * s + dy * c,
                           angle + 360 * k / turns, flip))
        if mirrored:
            points += [(1 - px, py, -pa, not pf) for px, py, pa, pf in points]
    elif symmetry == 'mirror':
        points = [(x, y, angle, flip), (1 - x, y, -angle, not flip),
                  (x, 1 - y, 180 - angle, not flip), (1 - x, 1 - y, angle + 180, flip)]
    elif symmetry in ('pinwheel', 'rosette'):
        points = [(0.5 + dx, 0.5 + dy, angle, flip), (0.5 + dy, 0.5 - dx, angle + 90, flip),
                  (0.5 - dx, 0.5 - dy, angle + 180, flip),
                  (0.5 - dy, 0.5 + dx, angle + 270, flip)]
        if symmetry == 'rosette':
            points += [(1 - px, py, -pa, not pf) for px, py, pa, pf in points]
    if len(points) == 1:
        return points
    # copies that land on each other (motif on an axis or a centre) become one
    kept = []
    for px, py, pa, pf in points:
        for k in kept:
            ox, oy = (px - k[0] + 0.5) % 1.0 - 0.5, (py - k[1] + 0.5) % 1.0 - 0.5
            if math.hypot(ox, oy) < 0.75 * size:
                k[4].append((ox, oy))
                break
        else:
            kept.append([px, py, pa, pf, [(0.0, 0.0)]])
    return [((px + sum(o[0] for o in offs) / len(offs)) % 1.0,
             (py + sum(o[1] for o in offs) / len(offs)) % 1.0, int(pa) % 360, pf)
            for px, py, pa, pf, offs in kept]


def motif_orbit(motif, symmetry, x, y, angle, flip, size, rotation='auto'):
    """orbit(), but upright-only motifs stay upright in every copy (Two-way
    turns them upside down - that is the point of a two-way layout).
    Rotation Off: no copy is ever turned. A copy that would be turned upside
    down (Two-way, half-turn, mirror) is mirrored left-right instead, so the
    layout keeps its rhythm but every motif faces up."""
    points = orbit(symmetry, x, y, angle, flip, size)
    if rotation == 'off':
        return [(px, py, 0, (not pf) if pa % 360 == 180 else pf)
                for px, py, pa, pf in points]
    if not motif.fixed:
        return points
    if symmetry == 'twoway':
        return [(px, py, 180 if pa % 360 == 180 else 0, pf) for px, py, pa, pf in points]
    return [(px, py, 0, pf) for px, py, pa, pf in points]


def spaced_style(name):
    """Style numbers with the user's Spacing: wider margins, fewer motifs and
    larger allowed holes (or, tight, no margins and a little overlap)."""
    style = dict(STYLES[name])
    g = spacing
    if g:
        style['margin'] = max(0.0, style['margin'] + 0.015 * g)
        style['coverage'] *= 0.8 ** g
        style['hole'] *= 1.35 ** g
        if g < 0:
            style['grow'] = style.get('grow', 1.0) * (1.0 - 0.08 * g)
    return style


def gap_factor():
    """Ordered layouts: distance between motifs x this (motif size unchanged)."""
    return 1.18 ** spacing


_WIDE = {}                      # motif masks grown by the margin (cache)


class Layout:
    def __init__(self, style, region=None):
        self.style = style
        self.params = spaced_style(style)       # style with the Spacing applied
        self.symmetry = None
        self.note = None                        # why the layout is not as asked
        self.items = []                         # dicts, positions in tile units
        self.region = region                    # cells motifs may use (None: all)
        self.strokes = None                     # lines drawn under the motifs
        self.repeat = 'xy'                      # 'xy' seamless, 'x' border, 'none'
        self.math = None                        # how it was built (shown under the preview)
        self.occupied = np.zeros((GRID, GRID), bool)
        self.blocked = np.zeros((GRID, GRID), bool) if region is None \
            else ~region                         # occupied + margins
        self.owner = np.full((GRID, GRID), -1, int)   # item index on every cell

    def fits(self, mask, x, y):
        return not (self.blocked[wrap_index(mask, x * GRID, y * GRID)] & mask).any()

    def orbit_fits(self, motif, size_px, points, margin_px):
        if len(points) == 1:
            x, y, angle, flip = points[0]
            return self.fits(motif.mask(size_px, angle, flip), x, y)
        taken = np.zeros_like(self.blocked)
        for x, y, angle, flip in points:
            mask = motif.mask(size_px, angle, flip)
            index = wrap_index(mask, x * GRID, y * GRID)
            if (self.blocked[index] & mask).any() or (taken[index] & mask).any():
                return False
            wide = motif.mask(size_px, angle, flip, margin_px)
            taken[wrap_index(wide, x * GRID, y * GRID)] |= wide
        return True

    def tuck_fits(self, motif, size_px, x, y, flip, margin_px, any_cover=False, above=(),
                  open_end=False):
        """Upright motif whose tucked end lies wholly on motifs already placed.

        Returns the indices of the covering motifs, or None. Covers are tucked
        motifs themselves only with any_cover (a single tucked motif hides its
        stems under its own heads). `above`: items this one will be drawn over;
        it may overlap them, but its own end must not hide under them.
        open_end: the end may stay uncovered for now (returns [] then).
        The hidden part may overlap only the covers, the rest obeys the margins."""
        mask = motif.reach(size_px, flip)
        tip, _ = motif.tip(size_px, flip)
        index = wrap_index(mask, x * GRID, y * GRID)
        owner = self.owner[index]
        under = owner[tip]
        if not len(under) or (under < 0).any():
            if not open_end or (under >= 0).any():
                return None
            under = under[:0]
        hosts = np.unique(under)
        if any(h in above for h in hosts):
            return None
        if not any_cover and any(self.items[h].get('tucked') for h in hosts):
            return None
        allowed = list(hosts) + list(above)
        if margin_px:
            wide = motif.mask(size_px, 0, flip, margin_px)
            near = np.isin(self.owner[wrap_index(wide, x * GRID, y * GRID)], allowed)
            near = ndimage.binary_dilation(near, iterations=margin_px)
            near = near[margin_px:-margin_px, margin_px:-margin_px]
        else:
            near = np.isin(owner, allowed)
        if (mask & self.blocked[index] & ~near).any():
            return None
        if len(hosts) and (mask & np.isin(owner, hosts)).sum() > MAX_HIDDEN * mask.sum():
            return None
        return [int(h) for h in hosts]

    def add_orbit(self, motif, role, points, size, margin_px):
        for x, y, angle, flip in points:
            self.add(motif, role, x, y, size, angle, flip, margin_px)

    def add(self, motif, role, x, y, size, angle, flip, margin_px, z=None, tucked=False,
            under=None):
        size_px = max(3, round(size * GRID))
        mask = motif.mask(size_px, angle, flip)
        if tucked:                      # keep its stem free of later motifs too
            mask = mask | motif.reach(size_px, flip)
        index = wrap_index(mask, x * GRID, y * GRID)
        self.occupied[index] |= mask
        owner = self.owner[index]
        owner[mask] = len(self.items)
        self.owner[index] = owner
        key = (id(motif), motif.px(size_px), angle, flip, margin_px, tucked)
        cached = _WIDE.get(key)
        if cached is None:
            if len(_WIDE) > 20000:
                _WIDE.clear()
            # the motif is kept with its mask, so its id is never reused meanwhile
            cached = _WIDE[key] = (motif, ndimage.binary_dilation(
                np.pad(mask, margin_px), iterations=margin_px) if margin_px else mask)
        wide = cached[1]
        self.blocked[wrap_index(wide, x * GRID, y * GRID)] |= wide
        # z: drawing order (higher on top); tucked motifs go under their cover
        self.items.append(dict(motif=motif.index, role=role, x=x % 1.0, y=y % 1.0,
                               size=motif.px(size_px) / GRID, angle=angle, flip=flip,
                               z=float(ROLE_ORDER[role] * 10 if z is None else z),
                               area=float(mask.sum()) / GRID ** 2))
        if tucked:
            self.items[-1]['tucked'] = motif.tuck
            self.items[-1]['under'] = list(under or [])   # items drawn over its end


# --------------------------------------------------------------------------
# Layout builders
# --------------------------------------------------------------------------
GOLDEN_ANGLE = 137.50776      # degrees: 360 x (1 - 0.618), the sunflower angle
# Plain scatters (Dense, Airy, Packed, Spaced ...) try several placement rules;
# every candidate draws one of each, the score picks the winners and the rule
# is shown under the result. key -> choices
SCATTER_RULES = dict(
    sizes=('classic', 'golden'),            # golden: large, x 0.618, x 0.382
    heroes=('spread', 'golden'),            # golden: Fibonacci lattice
    small=('holes', 'ring', 'blue'),        # ring: golden angle; blue: blue noise
)


def build_scatter(roles, style_name, rng, symmetry=None, scale=1.0, rotation='auto',
                  region=None, centre=False):
    """region: cells the motifs must stay in (Border, Medallion); centre: the
    first hero goes in the middle of the tile."""
    layout = Layout(style_name, region)
    style = dict(layout.params)
    layout.symmetry = symmetry
    copies = len(orbit(symmetry, 0.31, 0.17, 0, False, 0.01))
    area = 1.0 if region is None else float(region.mean())
    if symmetry:
        style['hero'] *= SYMMETRY_SIZE[symmetry]
        style['medium'] *= SYMMETRY_SIZE[symmetry]
    plain = symmetry is None and region is None and not centre and not any(
        m.tuck for pool in roles.values() for m in pool)
    rules = {k: rng.choice(v) for k, v in SCATTER_RULES.items()} if plain else None
    if rules and rules['sizes'] == 'golden':   # large, large x 0.618, large x 0.382
        style['medium'] = style['hero'] * GOLDEN
        style['filler'] = style['hero'] * GOLDEN ** 2
    for role in ('hero', 'medium', 'filler'):          # user size: S / M / L / XL
        style[role] = min(style[role] * scale, 0.62)
    margin_px = max(1, round(style['margin'] * GRID))
    jitter = lambda: rng.uniform(0.88, 1.12)

    def cycle(pool):
        order = pool[:]
        rng.shuffle(order)
        i = 0
        while True:
            yield order[i % len(order)]
            i += 1
            if i % len(order) == 0:
                rng.shuffle(order)

    def same_motif_gap(motif, x, y):
        gaps = [torus_dist(x, y, it['x'], it['y']) for it in layout.items
                if it['motif'] == motif.index]
        return min(gaps) if gaps else 1.0

    # motifs with a tucked end wait until there is something to hide it under;
    # if nothing else was picked they are placed normally (upright)
    everyone = list(dict.fromkeys(roles['hero'] + roles['medium'] + roles['filler']))
    tucked = [m for m in everyone if m.tuck]
    # only tucked motifs picked (e.g. alliums alone): stems hide under the heads
    # of the same motifs; a few seeds go first and get covered at the end
    alone = len(tucked) == len(everyone)
    if alone:
        tucked = []
    free = lambda pool: [m for m in pool if m not in tucked]

    # 1. heroes: best-candidate sampling -> even spread, no rows / columns
    heroes = roles['hero']
    hero_area = np.mean([m.fill for m in heroes]) * style['hero'] ** 2
    hero_count = int(np.clip(round(0.5 * style['coverage'] * area / hero_area / copies),
                             2 if copies == 1 else 1, 7))
    hero_free = free(heroes)
    source = cycle(hero_free) if hero_free else None
    todo = round(hero_count * len(hero_free) / len(heroes))
    if centre and hero_free:
        motif = next(source)
        size = style['hero'] * 1.15
        for _try in range(8):
            angle, flip = pick_angle(motif, rng, rotation), rng.random() < 0.5
            points = motif_orbit(motif, symmetry, 0.5, 0.5, angle, flip, size, rotation)
            if layout.orbit_fits(motif, round(size * GRID), points, margin_px):
                layout.add_orbit(motif, 'hero', points, size, margin_px)
                todo -= 1
                break
            size *= 0.9
    if rules and rules['heroes'] == 'golden':
        golden_heroes(layout, source, todo, style, rng, rotation, margin_px, jitter)
        todo = 0
    for _ in range(todo):
        motif = next(source)
        size = style['hero'] * jitter()
        best = None
        for _try in range(60):
            x, y = rng.random(), rng.random()
            angle, flip = pick_angle(motif, rng, rotation), rng.random() < 0.5
            points = motif_orbit(motif, symmetry, x, y, angle, flip, size, rotation)
            if not layout.orbit_fits(motif, round(size * GRID), points, margin_px):
                continue
            others = [it for it in layout.items if it['role'] == 'hero']
            spread = min([torus_dist(x, y, o['x'], o['y']) for o in others] or [1.0])
            aligned = min([min(torus_delta(x, o['x']), torus_delta(y, o['y']))
                           for o in others] or [1.0])
            value = spread + 0.8 * min(aligned, 0.12) + 0.3 * same_motif_gap(motif, x, y)
            if best is None or value > best[0]:
                best = (value, points)
        if best:
            layout.add_orbit(motif, 'hero', best[1], size, margin_px)

    # 2. mediums: drop into the widest gaps, away from copies of themselves
    mediums = roles['medium']
    medium_area = np.mean([m.fill for m in mediums]) * style['medium'] ** 2
    medium_count = int(np.clip(round(0.35 * style['coverage'] * area / medium_area / copies),
                               3 if copies == 1 else 1, 18))
    if alone:
        seeds = len(layout.items)
        done = build_alone(layout, roles, style, rng, margin_px, hero_count, medium_count,
                           copies, jitter, same_motif_gap)
        if done is not None:
            return grown(done, style)
        # no end could be hidden (e.g. the top end of a flower on a stem): never
        # an empty tile - lay the motifs out the usual way, upright
        layout = rebuild(layout, list(range(seeds)), {m.index: m for m in everyone},
                         margin_px, plain=True)
        layout.note = 'untucked'
    medium_free = free(mediums)
    # fillers the user made bigger get some copies here, in the wide gaps (the
    # holes left for fillers are too small for them)
    big = [m for m in free(roles['filler']) if m.size > 1.05 and m not in medium_free]
    pool = medium_free + big
    source = cycle(pool) if pool else None
    for _ in range(round(medium_count * len(pool) / len(mediums))):
        motif = next(source)
        size = style['filler' if motif in big else 'medium'] * jitter()
        for shrink in (1.0, 0.85):
            size_px = round(size * shrink * GRID)
            distance = free_distance(layout.blocked)
            ys, xs = np.nonzero(distance >= 0.33 * size_px)
            if not len(ys):
                continue
            weights = distance[ys, xs] ** 2
            picks = rng.choices(range(len(ys)), weights=weights.tolist(), k=24)
            best = None
            for p in picks:
                x, y = (xs[p] + 0.5) / GRID, (ys[p] + 0.5) / GRID
                angle, flip = pick_angle(motif, rng, rotation), rng.random() < 0.5
                points = motif_orbit(motif, symmetry, x, y, angle, flip, size * shrink, rotation)
                if not layout.orbit_fits(motif, size_px, points, margin_px):
                    continue
                value = min(same_motif_gap(motif, x, y), 0.45) \
                    + 0.5 * distance[ys[p], xs[p]] / GRID
                if best is None or value > best[0]:
                    best = (value, points)
            if best:
                layout.add_orbit(motif, 'medium', best[1], size * shrink, margin_px)
                break

    # 3. tucked motifs: the end (a cut stem) goes under a motif placed already,
    #    and is drawn below it; a motif that finds no cover is left out. They are
    #    placed one by one, also in Symmetry (turned copies would not stay upright)
    if tucked:
        plan = tuck_plan(tucked, roles, hero_count, medium_count, copies)
        tuck_pass(layout, plan, style, rng, margin_px, jitter, same_motif_gap, False)

    # 4. fillers: close every hole wider than the style allows
    #    One small motif must not take over the tile: with fewer than three
    #    filler motifs the mediums (then the heroes) join them at filler size,
    #    every hole gets the motif whose nearest copy is farthest away, and the
    #    fillers never outnumber the other motifs by more than the golden ratio.
    fillers = free(roles['filler']) or free(roles['medium']) or free(roles['hero'])
    pool = list(fillers)
    for more in (free(roles['medium']), free(roles['hero'])):
        if len(pool) < 3:
            pool += [m for m in more if m not in pool]
    if len(pool) < 2:                   # a single motif: nothing to balance
        fill_holes(layout, fillers, style, rng, rotation, symmetry, margin_px)
        if rules:
            layout.math = dict(rule='scatter', **dict(rules, small='holes'))
        return grown(layout, style)
    limit = max(6, round(FILLER_LIMIT * len(layout.items)))
    start = len(layout.items)
    if rules and rules['small'] == 'ring':
        golden_ring(layout, pool, style, rng, rotation, margin_px, limit)
    elif rules and rules['small'] == 'blue':
        blue_noise(layout, pool, style, rng, rotation, margin_px, limit)
    fill_holes(layout, pool, style, rng, rotation, symmetry, margin_px, spread=True,
               limit=limit - (len(layout.items) - start))
    if rules:
        layout.math = dict(rule='scatter', **rules)
    return grown(layout, style)


def golden_heroes(layout, source, count, style, rng, rotation, margin_px, jitter):
    """Large motifs on a Fibonacci lattice: copy i at x = i x 0.618, y = (i + 0.5) / n
    (shifted at random). The golden step never lines two copies up in a row or a
    column and spreads them evenly. A copy that does not fit looks close by."""
    ox, oy = rng.random(), rng.random()
    for i in range(count):
        motif = next(source)
        size = style['hero'] * jitter()
        bx, by = ox + i * GOLDEN, oy + (i + 0.5) / count
        for _try in range(12):
            reach = 0.0 if _try < 3 else 0.06
            x = (bx + rng.uniform(-reach, reach)) % 1.0
            y = (by + rng.uniform(-reach, reach)) % 1.0
            angle, flip = pick_angle(motif, rng, rotation), rng.random() < 0.5
            if layout.fits(motif.mask(round(size * GRID), angle, flip), x, y):
                layout.add(motif, 'hero', x, y, size, angle, flip, margin_px)
                break


def least_used(pool, used, rng):
    return min(pool, key=lambda m: used[m.index] + rng.uniform(0, 0.5))


def golden_ring(layout, pool, style, rng, rotation, margin_px, limit):
    """Small motifs around every large one, turning by the golden angle (137.5
    degrees, like seeds in a sunflower), every next one a little farther out."""
    used = {m.index: sum(it['motif'] == m.index for it in layout.items) for m in pool}
    placed = 0
    heroes = [it for it in layout.items if it['role'] == 'hero']
    size = style['filler']
    for hero in heroes:
        base = math.sqrt(hero['area'] / math.pi) + 0.6 * size
        turn = rng.uniform(0, 360)
        for k in range(5):
            if placed >= limit:
                return
            a = math.radians(turn + k * GOLDEN_ANGLE)
            r = base + 0.35 * size * math.sqrt(k)
            x = (hero['x'] + r * math.cos(a)) % 1.0
            y = (hero['y'] + r * math.sin(a)) % 1.0
            motif = least_used(pool, used, rng)
            s = size * rng.uniform(0.9, 1.1)
            angle, flip = pick_angle(motif, rng, rotation), rng.random() < 0.5
            if layout.fits(motif.mask(round(s * GRID), angle, flip), x, y):
                layout.add(motif, 'filler', x, y, s, angle, flip, margin_px)
                used[motif.index] += 1
                placed += 1


def blue_noise(layout, pool, style, rng, rotation, margin_px, limit):
    """Small motifs by blue noise (Poisson disc): random spots, but no two small
    motifs closer than 1.6 x their size, so they never clump."""
    used = {m.index: sum(it['motif'] == m.index for it in layout.items) for m in pool}
    size = style['filler']
    gap = 1.6 * size
    spots = []
    for _dart in range(300):
        if len(spots) >= limit:
            return
        x, y = rng.random(), rng.random()
        if any(torus_dist(x, y, a, b) < gap for a, b in spots):
            continue
        motif = least_used(pool, used, rng)
        s = size * rng.uniform(0.9, 1.1)
        angle, flip = pick_angle(motif, rng, rotation), rng.random() < 0.5
        if layout.fits(motif.mask(round(s * GRID), angle, flip), x, y):
            layout.add(motif, 'filler', x, y, s, angle, flip, margin_px)
            used[motif.index] += 1
            spots.append((x, y))


def build_fractal(motifs, rng, scale=1.0, rotation='auto'):
    """Fractal: equal paint on every size, so every level has
    1 / GOLDEN ** 2 = 2.6 times the copies of the level above."""
    return build_ladder(motifs, 'fractal', rng, scale, rotation, 1.0 / GOLDEN ** 2, 'fractal')


def build_ladder(motifs, style_name, rng, scale=1.0, rotation='auto', growth=1.0 / GOLDEN,
                 rule='ladder'):
    """Every motif at FRACTAL_LEVELS sizes, each GOLDEN (0.618) times the one
    before - self-similar, like a fractal. Every level has `growth` times the
    copies of the level above: 1 / GOLDEN = 1.618 gives Fibonacci-like counts
    (5, 8, 13, 21) with less paint on every smaller size, 1 / GOLDEN ** 2
    gives equal paint on every size (Fractal). The largest copies are spread
    by the R2 quasi-random sequence; every smaller level goes into the widest
    gaps left, away from its own copies. Used by Fractal, and by Dense, Airy,
    Packed and Spaced when only one or two motifs are selected (their size
    hierarchy can come from nothing but size)."""
    layout = Layout(style_name)
    style = layout.params
    margin_px = max(1, round(style['margin'] * GRID))
    base = min(style['hero'] * scale, 0.62)
    order = motifs[:]
    rng.shuffle(order)
    fill = float(np.mean([m.fill for m in motifs]))
    share = sum((growth * GOLDEN ** 2) ** k for k in range(FRACTAL_LEVELS))
    first = max(2, round(style['coverage'] / share / (fill * base ** 2)))
    ox, oy = rng.random(), rng.random()
    turn, sizes, counts = 0, [], []

    def same_motif_gap(motif, x, y):
        gaps = [torus_dist(x, y, it['x'], it['y']) for it in layout.items
                if it['motif'] == motif.index]
        return min(gaps) if gaps else 1.0

    for level in range(FRACTAL_LEVELS):
        size = base * GOLDEN ** level
        size_px = round(size * GRID)
        role = ('hero', 'medium', 'filler')[min(level, 2)]
        placed = 0
        for i in range(round(first * growth ** level)):
            motif = order[turn % len(order)]
            turn += 1
            best = None
            if level == 0:
                x, y = (ox + (i + 1) * R2[0]) % 1.0, (oy + (i + 1) * R2[1]) % 1.0
                for _try in range(6):
                    angle, flip = pick_angle(motif, rng, rotation), rng.random() < 0.5
                    points = motif_orbit(motif, None, x, y, angle, flip, size, rotation)
                    if layout.orbit_fits(motif, size_px, points, margin_px):
                        best = (0.0, points)
                        break
            else:
                distance = free_distance(layout.blocked)
                ys, xs = np.nonzero(distance >= 0.33 * size_px)
                if not len(ys):
                    break
                weights = distance[ys, xs] ** 2
                for p in rng.choices(range(len(ys)), weights=weights.tolist(), k=24):
                    x, y = (xs[p] + 0.5) / GRID, (ys[p] + 0.5) / GRID
                    angle, flip = pick_angle(motif, rng, rotation), rng.random() < 0.5
                    points = motif_orbit(motif, None, x, y, angle, flip, size, rotation)
                    if not layout.orbit_fits(motif, size_px, points, margin_px):
                        continue
                    value = min(same_motif_gap(motif, x, y), 0.45) \
                        + 0.5 * distance[ys[p], xs[p]] / GRID
                    if best is None or value > best[0]:
                        best = (value, points)
            if best:
                layout.add_orbit(motif, role, best[1], size, margin_px)
                placed += 1
        sizes.append(round(size, 3))
        counts.append(placed)
    closed = 0
    if rule == 'ladder':                # a scatter: no hole wider than the style allows
        before = len(layout.items)
        smallest = base * GOLDEN ** (FRACTAL_LEVELS - 1)
        fill_holes(layout, order, dict(style, filler=smallest, medium=smallest * 1.5), rng,
                   rotation, None, margin_px, hole_factor=1.0, spread=len(order) > 1,
                   limit=max(3, round(counts[-1] * GOLDEN)))
        closed = len(layout.items) - before
    layout.math = dict(rule=rule, ratio=round(GOLDEN, 3), growth=round(growth, 3),
                       sizes=sizes, counts=counts, closed=closed)
    return grown(layout, style)         # Packed: drawn a little larger, overlapping


def grown(layout, style):
    """Packed: motifs are drawn larger than placed, so they overlap a little
    (tucked motifs keep their size, their end stays under the cover)."""
    if style.get('grow'):
        for item in layout.items:
            if not item.get('tucked'):
                item['size'] *= style['grow']
    return layout


def tuck_plan(motifs, roles, hero_count, medium_count, copies, boost=1.0):
    plan = []
    for motif in motifs:
        role = next(r for r in ('hero', 'medium', 'filler') if motif in roles[r])
        if role == 'hero':
            count = hero_count / len(roles['hero'])
        else:
            count = medium_count / len(roles['medium']) * (1.0 if role == 'medium' else 1.5)
        plan += [(motif, role)] * max(1, round(count * copies * boost))
    return plan


def tuck_pass(layout, plan, style, rng, margin_px, jitter, same_motif_gap, any_cover):
    """Place motifs so their end lies on motifs already there (see tuck_fits)."""
    rng.shuffle(plan)
    depth = room = None
    misses = {}
    for motif, role in plan:
        if misses.get(motif.index, 0) >= 2:               # no cover left for it
            continue
        if depth is None or any_cover:                    # covers grow with any_cover
            depth = free_distance(~layout.occupied)       # how deep inside a motif
            room = free_distance(layout.blocked)
        size = style[role] * jitter()
        size_px = max(3, round(size * GRID))
        band = max(2, round(TIP_SHARE * size_px))
        ys, xs = np.nonzero((depth >= 1.5) & (depth <= band + 2))
        if not len(ys):
            continue
        best, found = None, 0
        for p in rng.sample(range(len(ys)), min(40, len(ys))):
            if found >= 6:
                break
            flip = rng.random() < 0.5
            _, (ox, oy) = motif.tip(size_px, flip)
            x = ((xs[p] + 0.5 - ox) / GRID) % 1.0
            y = ((ys[p] + 0.5 - oy) / GRID) % 1.0
            hosts = layout.tuck_fits(motif, size_px, x, y, flip, margin_px, any_cover)
            if hosts is None:
                continue
            found += 1
            cy, cx = int(y * GRID) % GRID, int(x * GRID) % GRID
            value = min(same_motif_gap(motif, x, y), 0.45) \
                + 0.5 * room[cy, cx] / GRID + 0.05 * rng.random()
            if best is None or value > best[0]:
                best = (value, x, y, flip, hosts)
        if not best:
            misses[motif.index] = misses.get(motif.index, 0) + 1
        else:
            _, x, y, flip, hosts = best
            z = min(layout.items[h]['z'] for h in hosts) - 0.5
            layout.add(motif, role, x, y, size, 0, flip, margin_px, z=z, tucked=True,
                       under=hosts)


def cover_end(layout, prev, motifs, style, rng, margin_px):
    """Put a motif over the uncovered end of item `prev` (its head on the stem).

    Prefers a motif whose own end lands on a head already there (the chain
    closes); otherwise its end stays open. Returns (index, closed) or None."""
    item = layout.items[prev]
    pmotif = next(m for m in motifs if m.index == item['motif'])
    p_px = round(item['size'] / pmotif.size * GRID)
    tip, _ = pmotif.tip(p_px, item['flip'])
    tipmap = np.zeros((GRID, GRID), bool)
    index = wrap_index(tip, item['x'] * GRID, item['y'] * GRID)
    sub = tipmap[index]
    sub |= tip
    tipmap[index] = sub
    need = tipmap.sum()
    ty, tx = np.nonzero(tip)
    h0, w0 = tip.shape
    tx = item['x'] * GRID + tx.mean() - w0 // 2
    ty = item['y'] * GRID + ty.mean() - h0 // 2
    p_area = pmotif.reach(p_px, item['flip']).sum()
    fallback = None
    for _try in range(70):
        motif = rng.choice(motifs)
        role = rng.choice(('hero', 'medium', 'medium', 'filler'))
        size = style[role] * rng.uniform(0.85, 1.15)
        size_px = max(3, round(size * GRID))
        flip = rng.random() < 0.5
        mask = motif.mask(size_px, 0, flip)
        rows = np.nonzero(mask.any(axis=1))[0]
        if not len(rows):
            continue
        head = np.zeros_like(mask)                        # cover with the top part
        top = rows[:max(1, int(0.55 * len(rows)))]
        head[top] = ndimage.binary_erosion(mask, iterations=1)[top]
        hy, hx = np.nonzero(head)
        if not len(hy):
            continue
        h, w = mask.shape
        # the end goes near a side of the head, so chains zigzag, not stack
        side = np.abs(hx - w / 2) + 0.5
        k = rng.choices(range(len(hy)), weights=(side ** 2).tolist())[0]
        x = ((tx + 0.5 - (hx[k] - w // 2)) / GRID) % 1.0
        y = ((ty + 0.5 - (hy[k] - h // 2)) / GRID) % 1.0
        if tipmap[wrap_index(mask, x * GRID, y * GRID)][mask].sum() < need:
            continue
        reach = motif.reach(size_px, flip)
        if ((layout.owner[wrap_index(reach, x * GRID, y * GRID)] == prev)
                & reach).sum() > MAX_HIDDEN * p_area:
            continue
        hosts = layout.tuck_fits(motif, size_px, x, y, flip, margin_px, True,
                                 above=(prev,), open_end=fallback is None)
        if hosts is None:
            continue
        if hosts:
            fallback = (motif, role, x, y, size, flip, hosts)
            break
        fallback = (motif, role, x, y, size, flip, [])
    if fallback is None:
        return None
    motif, role, x, y, size, flip, hosts = fallback
    layout.add(motif, role, x, y, size, 0, flip, margin_px, z=item['z'] + 0.5,
               tucked=True, under=hosts)
    item['under'] = [len(layout.items) - 1]
    return len(layout.items) - 1, bool(hosts)


def rebuild(layout, keep, by_index, margin_px, plain=False):
    """Layout with only the items in `keep` (indices into layout.items).
    plain: forget the tucked ends (items placed the usual way)."""
    fresh = Layout(layout.style, layout.region)
    fresh.symmetry = layout.symmetry
    new_index = {old: new for new, old in enumerate(keep)}
    for old in keep:
        it = layout.items[old]
        motif = by_index[it['motif']]
        fresh.add(motif, it['role'], it['x'], it['y'], it['size'] / motif.size,
                  it['angle'], it['flip'], margin_px, z=it['z'],
                  tucked=bool(it.get('tucked')) and not plain,
                  under=[] if plain else
                  [new_index[u] for u in it.get('under', []) if u in new_index])
    return fresh


def build_alone(layout, roles, style, rng, margin_px, hero_count, medium_count, copies,
                jitter, same_motif_gap):
    """Only tucked motifs picked (e.g. alliums alone): every end hides under a
    head of the same motifs. Chains grow from a few seeds - each new motif puts
    its head over the last open end - until an end lands on a head already
    there; on the torus that can be the chain's own start. Then more motifs
    hide their ends under the heads, and chains that never closed are dropped."""
    motifs = list(dict.fromkeys(roles['hero'] + roles['medium'] + roles['filler']))
    by_index = {m.index: m for m in motifs}
    seeds = list(range(len(layout.items)))                # the heroes placed so far
    for seed in seeds:
        layout.items[seed]['tucked'] = by_index[layout.items[seed]['motif']].tuck
        layout.items[seed]['under'] = []
        end = seed
        for _link in range(14):
            step = cover_end(layout, end, motifs, style, rng, margin_px)
            if step is None:
                break
            end, closed = step
            if closed:
                break
    plan = tuck_plan(motifs, roles, hero_count, medium_count, copies, 1.2)
    tuck_pass(layout, plan, style, rng, margin_px, jitter, lambda m, x, y: 0.45, True)
    # drop every open end, and everything hidden under a dropped motif
    dropped = {i for i, it in enumerate(layout.items) if not it.get('under')}
    while True:
        more = {i for i, it in enumerate(layout.items) if i not in dropped
                and any(u in dropped for u in it.get('under', []))}
        if not more:
            break
        dropped |= more
    keep = [i for i in range(len(layout.items)) if i not in dropped]
    if len(keep) < len(layout.items):
        layout = rebuild(layout, keep, by_index, margin_px)
    # close the holes with smaller ones
    small = dict(style, hero=style['medium'], medium=style['filler'] * 1.3)
    fill = [(m, r) for m in motifs for r in ('medium', 'filler')] \
        * max(4, round(medium_count * copies))
    tuck_pass(layout, fill, small, rng, margin_px, jitter, lambda m, x, y: 0.45, True)
    if len(layout.items) < max(4, len(seeds)):
        return None                       # hardly anything could be tucked
    return layout


def build_grid(roles, rng, scale=1.0, rotation='auto', kind=None):
    """Ordered repeat: half-drop (preferred), brick or straight lattice.
    kind: force one ('straight' = full drop, 'halfdrop', 'brick') or 'mirror' -
    a full drop where every motif is mirrored in the next column (and turned
    upside down in the next row, unless it is marked upright)."""
    layout = Layout('grid')
    if any(m.tuck for m in roles['hero'] + roles['medium'] + roles['filler']):
        layout.note = 'ends'                    # the lattice does not tuck ends
    mains = list(dict.fromkeys(roles['hero'] + roles['medium']))
    fillers = [m for m in roles['filler'] if m not in mains]
    mirrored = kind == 'mirror'
    vertical = mirrored and rng.random() < 0.6
    if mirrored:
        kind = 'straight'
    kind = kind or rng.choices(('halfdrop', 'brick', 'straight'), weights=(5, 3, 2))[0]
    # equal visual weight: same painted area for every motif; the lattice gets
    # fewer, larger cells when the user asks for bigger motifs
    wanted = 0.125 * scale
    fitting = [n for n in (2, 4, 6, 8) if 0.36 <= wanted * n <= 0.74]
    cells = rng.choice(fitting) if fitting else (2 if wanted > 0.2 else 8)
    cell = 1.0 / cells
    target_area = wanted ** 2
    turning = rotation in ('tilt', 'free')             # grid stays straight on auto
    limit = (0.70 if turning else 0.90) * cell
    order = []
    while len(order) < cells * cells:
        block = mains[:]
        rng.shuffle(block)
        order += block
    mirror = rng.random() < 0.5
    k = 0
    for row in range(cells):
        for col in range(cells):
            x, y = (col + 0.5) * cell, (row + 0.5) * cell
            if kind == 'halfdrop' and col % 2:
                y += cell / 2
            if kind == 'brick' and row % 2:
                x += cell / 2
            if mirrored:                    # one motif per 2 x 2 block, mirrored
                motif = order[(row // 2) * (cells // 2) + col // 2]
                down = vertical and row % 2 == 1 and not motif.fixed and rotation != 'off'
                flip, angle = (col % 2 == 1) != down, 180 if down else 0
            else:
                motif = order[k]
                k += 1
                flip = mirror and (row + col) % 2 == 1
                angle = pick_angle(motif, rng, rotation) if turning else 0
            near = 1.0 / gap_factor()           # Spacing: smaller in the cell
            size = min(math.sqrt(target_area / max(motif.fill, 0.05)) * near,
                       limit * max(1.0, near))
            layout.add(motif, 'medium', x % 1.0, y % 1.0, size, angle, flip, 1)
    if fillers:
        # one small motif in every gap of the lattice - all of them or none
        points = []
        for row in range(cells):
            for col in range(cells):
                if kind == 'halfdrop':
                    points.append(((col + 0.5) * cell, row * cell + (cell / 2 if col % 2 else 0)))
                elif kind == 'brick':
                    points.append((col * cell + (cell / 2 if row % 2 else 0), (row + 0.5) * cell))
                else:
                    points.append((col * cell, row * cell))
        offset = rng.randrange(len(fillers))
        for size in (0.24 * cell, 0.19 * cell, 0.15 * cell):
            plan = [(fillers[(i + offset) % len(fillers)], x % 1.0, y % 1.0)
                    for i, (x, y) in enumerate(points)]
            if all(layout.fits(m.mask(max(3, round(size * GRID)), 0, False, 1), x, y)
                   for m, x, y in plan):
                for m, x, y in plan:
                    layout.add(m, 'filler', x, y, size, 0, False, 0)
                break
    layout.math = dict(rule='grid', kind='mirror' if mirrored else kind, cells=cells,
                       step=round(cell, 3), mains=len(mains), accents=len(fillers))
    return layout


def build_diagonal(motifs, scale=1.0, density=0.0, drop=0.4, choice=0, mirror=None):
    """Upright motifs, all the same size, on a slanted half-drop lattice: n
    columns, m motifs in every column, each next column moved down by `drop`
    of a step, so the motifs run in diagonal rows from top left to bottom
    right. Dense: the columns are narrower than the motifs and the steps
    shorter, so the head of the lower motif lies over the stem of the one
    above (items carry zy: every copy is drawn in order of its height on the
    plane, lower on top, which stays right across the tile edges too).

    Several motifs take turns: motif (row + a * column) % count - with a = 1
    neighbours down a column and along a diagonal row differ; a = 0 (each
    diagonal row one motif) only where a mixed turn would not close up.

    Seamless by construction: drop is rounded to j / n, so after n columns
    the shift is j whole steps; n and m are picked so that the turns of the
    motifs (and of the mirroring) close up too. choice: 0 = the (n, m)
    closest to what the sliders ask, 1, 2 ... the next closest.

    mirror (the Columns layout): vertical chains instead - each motif's head
    meets the end of the stem above, neighbour columns drop by half a step -
    with every other motif ('motif') or every other column ('column') mirrored."""
    if not isinstance(motifs, (list, tuple)):
        motifs = [motifs]
    count = len(motifs)
    layout = Layout('diagonal')
    boxes, heads = [], []
    for motif in motifs:
        w0, h0 = motif.master.size
        boxes.append((w0 / max(w0, h0), h0 / max(w0, h0)))   # motif box per unit size
        # the head: rows at least half as wide as the widest row (a flower
        # without its stem); the step down is the head + a third of the rest
        widths = (np.asarray(motif.alpha_thumb) > 90).sum(axis=1)
        rows = np.nonzero(widths >= 0.5 * widths.max())[0]
        heads.append((rows[-1] - rows[0] + 1) / len(widths))
    wn = sum(w for w, _ in boxes) / count
    hn = sum(h for _, h in boxes) / count
    head = sum(heads) / count
    factor = sum(m.size for m in motifs) / count       # the motifs' own size badges
    tight = 1.15 ** density
    kx, ky = 0.87 / tight, (head + 0.35 * (1.0 - head)) / tight   # step / motif side
    if mirror:
        drop = 0.5
        kx, ky = 0.87 / tight, 0.92 / tight ** 0.5      # chains: closer columns mostly
        longest_k = 1.2                                 # fewer, larger chains
    else:
        longest_k = 1.0
    longest = 0.38 * longest_k * scale * factor
    nt, mt = 1.0 / (kx * wn * longest), 1.0 / (ky * hn * longest)

    def turn(n, m, j):
        """Step `a` of the motifs' turn that repeats across the tile edges
        (mirrors too), or None. Mixed turns (a != 0) first."""
        if mirror and (n % 2 or j * 2 != n):
            return None                        # an exact half drop
        if mirror == 'motif' and (m % 2 or j % 2):
            return None
        if count == 1:
            return 1
        if m % count:
            return None
        return next((a for a in list(range(1, count)) + [0] if (n * a - j) % count == 0),
                    None)

    options = []
    for n in range(2, math.ceil(nt) + 4 * max(2, count)):
        for m in range(2, math.ceil(mt) + 4 * max(2, count)):
            j = max(1, min(n - 1, round(drop * n)))
            a = turn(n, m, j)
            if a is None:
                continue
            # one size for both directions: the geometric best fit
            size = min(math.sqrt((1.0 / n) / (kx * wn) * (1.0 / m) / (ky * hn)), 0.9)
            ex = math.log((1.0 / n) / (kx * wn * size))
            ey = math.log((1.0 / m) / (ky * hn * size))
            es = math.log(size / longest)
            ed = 4 * (j / n - drop)                     # drop moved to close the turns
            err = ex * ex + ey * ey + 2 * es * es + ed * ed + (0.15 if a == 0 else 0)
            options.append((err, n, m, j, a, size))
    options.sort()
    _, n, m, j, a, size = options[min(choice, len(options) - 1)]
    s = j / n
    for c in range(n):
        for r in range(m):
            motif = motifs[(r + a * c) % count]
            x = (c + 0.5) / n
            y = ((r + 0.5 + c * s) / m) % 1.0
            flip = {'motif': r % 2 == 1, 'column': c % 2 == 1}.get(mirror, False)
            own = size * motif.size / factor
            layout.add(motif, 'medium', x, y, own / motif.size, 0, flip, 0)
            layout.items[-1]['size'] = min(own, 0.9)
            layout.items[-1]['zy'] = True
    layout.math = dict(rule='columns' if mirror else 'diagonal', columns=n, rows=m,
                       drop=round(s, 3), turn=a, mirror=mirror, size=round(size, 3))
    return layout


def main_pools(roles):
    """Motifs for the cells of an ordered layout + separate small accents."""
    mains = list(dict.fromkeys(roles['hero'] + roles['medium']))
    fillers = [m for m in roles['filler'] if m not in mains]
    return mains, fillers


def shuffled_cycle(pool, rng):
    order = []
    while True:
        if not order:
            order = pool[:]
            rng.shuffle(order)
        yield order.pop()


def equal_size(motif, wanted, limit):
    """Same painted area for every motif (a dot is drawn larger than a leaf)."""
    return min(math.sqrt(wanted ** 2 / max(motif.fill, 0.05)), limit)


def add_accents(layout, fillers, points, cell, offset=0):
    """One small motif on every point (all or none, so the rhythm stays)."""
    for size in (0.30 * cell, 0.24 * cell, 0.19 * cell):
        plan = [(fillers[(i + offset) % len(fillers)], x % 1.0, y % 1.0)
                for i, (x, y) in enumerate(points)]
        if all(layout.fits(m.mask(max(3, round(size * GRID)), 0, False, 1), x, y)
               for m, x, y in plan):
            for m, x, y in plan:
                layout.add(m, 'filler', x, y, size, 0, False, 0)
            return


def build_stripe(roles, rng, scale=1.0, rotation='auto'):
    """Stripe: motifs in horizontal bands, small accents in narrow bands between."""
    layout = Layout('stripe')
    if any(m.tuck for pool in roles.values() for m in pool):
        layout.note = 'ends'
    mains, fillers = main_pools(roles)
    pairs = max(1, round(2.2 / scale))
    bands = []                                  # (centre y, height, accent?)
    if fillers:
        for p in range(pairs):
            y0, h = p / pairs, 1.0 / pairs
            bands += [(y0 + 0.34 * h, 0.68 * h, False), (y0 + 0.84 * h, 0.32 * h, True)]
    else:
        count = 2 * pairs
        bands = [((b + 0.5) / count, 1.0 / count, False) for b in range(count)]
    shift = rng.random()
    turning = rotation in ('tilt', 'free')
    single = rng.random() < 0.5                 # one motif per band, or all mixed
    source = shuffled_cycle(mains, rng)
    accent = shuffled_cycle(fillers, rng) if fillers else None
    lines, counts = [], []
    for b, (yc, h, is_accent) in enumerate(bands):
        cap = (0.72 if is_accent else 0.86) * h * (0.8 if turning else 1.0)
        n = max(1, round(1.0 / (cap * (1.7 if is_accent else 1.15) * gap_factor())))
        if is_accent:
            order = [next(accent) for _ in range(n)]
        elif single:
            order = [next(source)] * n
        else:
            if len(mains) <= n:                 # whole runs of the motif sequence
                n = max(len(mains), round(n / len(mains)) * len(mains))
            order = [next(source) for _ in range(n)]
        cap = min(cap, 0.92 / n)
        offset = rng.random() / n
        y = (yc + shift) % 1.0
        flip_all = rng.random() < 0.5
        for i in range(n):
            motif = order[i]
            size = equal_size(motif, (0.42 if is_accent else 0.62) * h
                              / math.sqrt(gap_factor()), cap)
            angle = pick_angle(motif, rng, rotation) if turning else 0
            flip = flip_all != (i % 2 == 1) if single else rng.random() < 0.5
            layout.add(motif, 'filler' if is_accent else 'medium',
                       ((i + 0.5) / n + offset) % 1.0, y, size, angle, flip, 1)
        if is_accent:
            lines += [(yc - h / 2 + shift) % 1.0, (yc + h / 2 + shift) % 1.0]
        counts.append(n)
    if lines and rng.random() < 0.5:             # ribbons: thin lines along the accents
        layout.strokes = dict(kind='lines', ys=lines, width=0.0035)
    layout.math = dict(rule='stripe', bands=len(bands), accents=sum(b[2] for b in bands),
                       counts=counts, single=single)
    return layout


LATTICES = ('ogee', 'diamond', 'scale')


def lattice_cells(kind, scale):
    """Framework geometry: (stroke spec, cell centres, crossing points, cell size)."""
    if kind == 'diamond':
        m = max(1, round(2.1 / scale))
        cells = [(i / m, j / m) for i in range(m) for j in range(m)] \
            + [((i + 0.5) / m, (j + 0.5) / m) for i in range(m) for j in range(m)]
        nodes = [((i + 0.5) / m, j / m) for i in range(m) for j in range(m)] \
            + [(i / m, (j + 0.5) / m) for i in range(m) for j in range(m)]
        return dict(kind=kind, m=m, width=0.0045), cells, nodes, 0.52 / m
    if kind == 'ogee':
        m = max(2, round(3.2 / scale))
        q = max(1, round(m / 2.6))
        cells = [(k / m, (0.25 + 0.5 * j) / q) for k in range(m) for j in range(2 * q)] \
            + [((k + 0.5) / m, 0.5 * j / q) for k in range(m) for j in range(2 * q)]
        nodes = [(k / m, 0.5 * j / q) for k in range(m) for j in range(2 * q)] \
            + [((k + 0.5) / m, (0.25 + 0.5 * j) / q) for k in range(m) for j in range(2 * q)]
        return dict(kind=kind, m=m, q=q, width=0.0045), cells, nodes, \
            0.62 * min(1.0 / m, 0.5 / q)
    m = max(2, round(3.1 / scale))                 # scale: rows of fish scales
    r = 0.5 / m
    cells, nodes = [], []
    for j in range(2 * m):
        for i in range(m):
            cx = (i + 0.5 * (j % 2)) / m
            cells.append((cx, j * r + 0.22 * r))
            nodes.append((cx, (j + 1) * r))
    return dict(kind=kind, m=m, width=0.004), cells, nodes, 1.15 * r


def build_lattice(roles, rng, kind, scale=1.0, rotation='auto'):
    """Ogee / diamond / scale: a drawn framework, one motif inside every cell
    and small accents on the crossings."""
    layout = Layout('lattice')
    if any(m.tuck for pool in roles.values() for m in pool):
        layout.note = 'ends'
    mains, fillers = main_pools(roles)
    spec, cells, nodes, limit = lattice_cells(kind, scale)
    turning = rotation in ('tilt', 'free')
    if turning:
        limit *= 0.85
    source = shuffled_cycle(mains, rng)
    mirror = rng.random() < 0.5
    for k, (x, y) in enumerate(cells):
        motif = next(source)
        size = equal_size(motif, 0.78 * limit / gap_factor(), limit)
        angle = pick_angle(motif, rng, rotation) if turning else 0
        layout.add(motif, 'medium', x % 1.0, y % 1.0, size, angle, mirror and k % 2 == 1, 1)
    if fillers:
        add_accents(layout, fillers, nodes, limit, rng.randrange(len(fillers)))
    layout.strokes = spec
    layout.math = dict(rule='framework', kind=kind, m=spec['m'], cells=len(cells),
                       accents=len(nodes) if fillers else 0)
    return layout


def vine_y(vine, x):
    """A seamless wavy vine: y and slope at x (x may be any number)."""
    y0, a1, k1, p1, a2, k2, p2 = vine
    t1, t2 = 2 * math.pi * k1 * x + p1, 2 * math.pi * k2 * x + p2
    return (y0 + a1 * np.sin(t1) + a2 * np.sin(t2),
            a1 * 2 * math.pi * k1 * np.cos(t1) + a2 * 2 * math.pi * k2 * np.cos(t2))


def build_trailing(roles, rng, scale=1.0, rotation='auto'):
    """Trailing / meander: wavy vines cross the tile; every motif sits on a
    short stem growing from a vine. Upright motifs grow upwards."""
    layout = Layout('trailing')
    if any(m.tuck for pool in roles.values() for m in pool):
        layout.note = 'ends'
    mains, fillers = main_pools(roles)
    fillers = fillers or mains
    count = max(1, round(2.3 / scale))
    gap = 1.0 / count
    shift = rng.random()
    vines = []
    for v in range(count):
        k1 = rng.choice((1, 2))
        vines.append([(v + 0.5) * gap + shift, rng.uniform(0.15, 0.21) * gap, k1,
                      rng.uniform(0, 2 * math.pi), rng.uniform(0.03, 0.07) * gap,
                      k1 + rng.choice((1, 2)), rng.uniform(0, 2 * math.pi)])
    base = float(np.clip(0.2 * scale, 0.3 * gap, 0.5 * gap))
    branches = []
    main_source, small_source = shuffled_cycle(mains, rng), shuffled_cycle(fillers, rng)

    def grow(vine, x, motif, size, role, side):
        y, slope = vine_y(vine, x)
        norm = math.hypot(1.0, slope)
        tx, ty = 1.0 / norm, slope / norm
        turns = not motif.fixed and rotation != 'off'
        tilt_only = rotation == 'tilt' or (rotation == 'auto' and motif.upright)
        if not turns or tilt_only:
            side = -1                               # upright motifs grow upwards
        ux, uy = slope / norm * -side, -1.0 / norm * -side   # away from the vine
        for shrink in (1.0, 0.85, 0.72):
            s = size * shrink
            lateral = rng.uniform(-0.3, 0.3)
            length = math.hypot(1.0, lateral)
            nx, ny = (ux + tx * lateral) / length, (uy + ty * lateral) / length
            angle = 0
            if turns:
                angle = math.degrees(math.atan2(-nx, -ny))
                if tilt_only:
                    angle = float(np.clip(angle, -20, 20))
                angle = int(round(angle / 5.0) * 5) % 360
            flip = rng.random() < 0.5
            mask = motif.mask(max(3, round(s * GRID)), angle, flip)
            ys, xs = np.nonzero(mask)
            h, w = mask.shape
            rx, ry = (xs - w // 2) / GRID, (ys - h // 2) / GRID
            # the part of the silhouette that faces the vine (the foot of a
            # tulip, not the empty middle of its bounding box) gets the stem
            toward = -(rx * nx + ry * ny)
            near = toward >= toward.max() - 1.5 / GRID
            k = np.flatnonzero(near)[np.argmin(np.abs(rx * ny - ry * nx)[near])]
            stem = rng.uniform(0.022, 0.04)
            cx = x + nx * (toward[k] + stem) - (rx[k] + toward[k] * nx)
            cy = y + ny * (toward[k] + stem) - (ry[k] + toward[k] * ny)
            if not layout.fits(mask, cx % 1.0, cy % 1.0):
                continue
            layout.add(motif, role, cx % 1.0, cy % 1.0, s, angle, flip, 1)
            ex, ey = cx + rx[k] + nx * 1.5 / GRID, cy + ry[k] + ny * 1.5 / GRID
            mx, my = (x + ex) / 2 + tx * stem * 0.25, (y + ey) / 2 + ty * stem * 0.25
            branches.append([x, float(y), float(mx), float(my), float(ex), float(ey)])
            return side
        return None

    for vine in vines:
        n = max(2, round(1.0 / (base * 1.05 * gap_factor())))
        offset = rng.random() / n
        sides = []
        for i in range(n):
            motif = next(main_source)
            size = min(base * 0.72 / math.sqrt(max(motif.fill, 0.15)), base * 1.2)
            sides.append(grow(vine, (i + 0.5 + rng.uniform(-0.15, 0.15)) / n + offset,
                              motif, size * rng.uniform(0.92, 1.08), 'hero',
                              1 if i % 2 else -1))
        for i in range(n):                          # buds between the big motifs
            side = -(sides[i] or 1)
            grow(vine, (i + 1.0) / n + offset, next(small_source), base * 0.42,
                 'filler', side)
    layout.strokes = dict(kind='vine', vines=vines, branches=branches, width=0.0055)
    return layout


# Morris (after William Morris): Packed density, but the motifs follow an
# invisible structure instead of falling at random. Wave 0..1 (browser slider)
MORRIS_WAVE = 0.6


def build_morris(roles, rng, scale=1.0, wave=MORRIS_WAVE, rotation='auto'):
    """Packed, laid out the way Morris built his repeats - with no stems drawn:
      * turnover symmetry: the left half of every cell is mirrored to the right
        (wallpaper group pm), so motifs face each other in pairs;
      * an invisible meander: a periodic S-curve x = c + a1 sin(2 pi y + p1)
        + a2 sin(4 pi y + p2) runs down every half cell; with its mirror it makes
        an ogee. The large motifs sit on its bends, the medium ones along it,
        turned with the curve, so the eye follows the line;
      * hierarchy and even density: the gaps are then filled largest-first,
        mirrored, and every motif is drawn 22 % larger than placed (like Packed),
        so they overlap and little background shows.
    One cell repeats m x m times and the curves are periodic: seamless."""
    layout = Layout('lattice')
    if any(m.tuck for pool in roles.values() for m in pool):
        layout.note = 'ends'
    motifs = list(dict.fromkeys(roles['hero'] + roles['medium'] + roles['filler']))
    mains, fillers = main_pools(roles)
    m = max(1, round(1.4 / scale))
    u = 1.0 / m
    wave = float(np.clip(wave, 0, 1))
    a1 = 0.04 + 0.16 * wave
    a2 = a1 * rng.uniform(0.15, 0.4)
    p1, p2 = rng.uniform(0, 2 * math.pi), rng.uniform(0, 2 * math.pi)
    hero = min(0.32 * scale, 0.44 * u) / math.sqrt(gap_factor())
    turning = rotation != 'off'

    def curve(y):
        t = 2 * math.pi * y
        return 0.25 + a1 * math.sin(t + p1) + a2 * math.sin(2 * t + p2)

    def slope(y):
        t = 2 * math.pi * y
        return 2 * math.pi * (a1 * math.cos(t + p1) + 2 * a2 * math.cos(2 * t + p2))

    def angle_for(motif, y, extra=0.0):
        if not turning or motif.fixed or (rotation == 'auto' and motif.upright):
            return 0
        a = -math.degrees(math.atan(slope(y))) + extra      # lean with the curve
        limit = 60 if rotation == 'free' else 30
        return int(round(float(np.clip(a, -limit, limit)) / 5) * 5) % 360

    def place(motif, role, cx, cy, size, angle, check):
        """Motif + its mirror in every cell (one motif if it sits on an axis)."""
        s = size / max(motif.size, 0.5)
        size_px = max(3, round(s * GRID))
        mask = motif.mask(size_px, angle, False)
        on_axis = min(abs(cx - round(cx * 2) / 2), 1) * u * GRID < 0.25 * mask.shape[1]
        if on_axis:
            cx = round(cx * 2) / 2
        spots = []
        for ci in range(m):
            for cj in range(m):
                x, y = (cx + ci) * u % 1.0, (cy + cj) * u % 1.0
                spots.append((x, y, angle, False))
                if not on_axis:
                    spots.append(((ci - cx) * u % 1.0, y, (-angle) % 360, True))
        if check and not all(layout.fits(motif.mask(size_px, a, f), x, y)
                             for x, y, a, f in spots):
            return False
        for x, y, a, f in spots:
            layout.add(motif, role, x, y, s, a, f, 1)
        return True

    # 1. large motifs on the bends of the meander (where it turns back)
    ys = np.linspace(0, 1, 400, endpoint=False)
    xs = np.array([curve(y) for y in ys])
    bends = [i for i in range(len(ys)) if (xs[i] - xs[i - 1]) * (xs[(i + 1) % len(ys)] - xs[i]) <= 0]
    picked = []
    for i in sorted(bends, key=lambda i: -abs(xs[i] - 0.25)):
        if all(min(abs(ys[i] - ys[j]), 1 - abs(ys[i] - ys[j])) > 0.18 for j in picked):
            picked.append(i)
    hero_pool = shuffled_cycle(mains or motifs, rng)
    for i in picked[:3]:
        motif = next(hero_pool)
        size = equal_size(motif, 0.85 * hero, 1.1 * hero)
        place(motif, 'hero', xs[i], ys[i], size, angle_for(motif, ys[i]), False)
    # 2. medium motifs along the curve, between the bends, leaning with it
    mid_pool = shuffled_cycle(motifs, rng)
    steps = max(2, round(1.0 / (0.55 * hero / u)))
    offset = rng.random()
    for k in range(steps):
        y = (k + offset) / steps
        motif = next(mid_pool)
        for shrink in (0.62, 0.5, 0.4):
            size = equal_size(motif, shrink * hero, 0.8 * hero)
            if place(motif, 'medium', curve(y), y, size, angle_for(motif, y), True):
                break
    # 3. fill the gaps, largest first, mirrored, until little is left
    small_pool = shuffled_cycle(fillers or motifs, rng)
    floor = 0.026 * GRID
    for _ in range(200):
        dist = free_distance(layout.blocked)
        idx = int(np.argmax(dist))
        r = dist.flat[idx]
        if r < floor:
            break
        gy, gx = divmod(idx, GRID)
        size = min(2.6 * r / GRID, 0.75 * hero)
        # the spot in cell units (cell 0, left half; place() mirrors it)
        cx, cy = (gx / GRID % u) / u, (gy / GRID % u) / u
        if cx > 0.5:
            cx = 1.0 - cx
        done = False
        for tries in range(3):              # another motif if this one does not fit
            motif = next(mid_pool if size > 0.35 * hero and tries < 2 else small_pool)
            angle = 0
            if turning and not motif.fixed and not (rotation == 'auto' and motif.upright):
                angle = int(rng.choice((-20, -10, 0, 10, 20))) % 360
            role = 'filler' if size < 0.35 * hero else 'medium'
            if any(place(motif, role, cx, cy, size * k, angle, True)
                   for k in (1.0, 0.8, 0.62, 0.48)):
                done = True
                break
        if not done:                        # nothing fits here: leave this spot
            yy, xx = np.ogrid[:GRID, :GRID]
            near = (np.minimum(abs(yy - gy), GRID - abs(yy - gy)) ** 2
                    + np.minimum(abs(xx - gx), GRID - abs(xx - gx)) ** 2) <= (0.5 * r) ** 2
            layout.blocked |= near
    for item in layout.items:          # drawn larger than placed, as in Packed
        item['size'] = min(item['size'] * 1.22, 0.9)
    return layout


def fill_holes(layout, fillers, style, rng, rotation='auto', symmetry=None, margin_px=1,
               hole_factor=0.75, spread=False, limit=None):
    """Fillers into every hole wider than the style allows (widest hole first).

    spread: instead of taking the fillers in turn, every hole gets the motif
    whose nearest copy is farthest from it (the least used one on a tie), so the
    same small motif never crowds one area. limit: at most this many fillers."""
    order = fillers[:]
    rng.shuffle(order)
    source = itertools.cycle(order)
    dead = np.zeros((GRID, GRID), bool)
    used = {m.index: 0 for m in fillers}
    start = len(layout.items)
    if spread:                          # copies placed already count too
        for it in layout.items:
            if it['motif'] in used:
                used[it['motif']] += 1

    def farthest(cx, cy):
        def value(motif):
            gaps = [torus_dist(cx, cy, it['x'], it['y']) for it in layout.items
                    if it['motif'] == motif.index]
            return min(min(gaps), 0.35) if gaps else 0.35
        return max(order, key=lambda m: value(m) - 0.03 * used[m.index]
                   + rng.uniform(0, 0.01))

    for _ in range(70):
        if limit is not None and len(layout.items) - start >= limit:
            break
        distance = free_distance(layout.blocked | dead)
        y, x = np.unravel_index(np.argmax(distance), distance.shape)
        hole = 2 * distance[y, x] / GRID
        if hole < style['hole'] * hole_factor:
            break
        first = farthest((x + 0.5) / GRID, (y + 0.5) / GRID) if spread else next(source)
        # a motif the user made bigger keeps its size (never shrunk to a hole
        # that is too small); then a plain-sized filler gets the hole instead
        plain_size = [m for m in fillers if m.size <= 1.05 and m is not first]
        tries = [first] + ([rng.choice(plain_size)] if first.size > 1.05 and plain_size
                           else [])
        placed = False
        for motif in tries:
            low = style['filler'] * (0.7 if motif.size <= 1.05 else 0.85)
            # spread: a wide hole gets one motif of up to medium size, not a small
            # one with a ring of still smaller ones around it
            high = max(style['filler'] * 1.5, style['medium']) if spread \
                else style['filler'] * 1.5
            size = float(np.clip(hole * 0.95 / min(motif.size, 1.0), low, high))
            for _try in range(5 if motif.size <= 1.05 else 2):
                angle, flip = pick_angle(motif, rng, rotation), rng.random() < 0.5
                cx, cy = (x + 0.5) / GRID, (y + 0.5) / GRID
                points = motif_orbit(motif, symmetry, cx, cy, angle, flip, size, rotation)
                if layout.orbit_fits(motif, round(size * GRID), points, margin_px):
                    role = 'medium' if spread and size >= 0.85 * style['medium'] else 'filler'
                    layout.add_orbit(motif, role, points, size, margin_px)
                    used[motif.index] += len(points)
                    placed = True
                    break
                size *= 0.88
            if placed:
                break
        if not placed:
            dead[max(0, y - 2):y + 3, max(0, x - 2):x + 3] = True


# --------------------------------------------------------------------------
# Botanical: the motifs grow out of one another, like a Jacobean / chintz print.
# Every motif has a stem end (found from its shape, or the end the user marked).
# Large motifs are spread first, turned along a slow invisible flow; medium ones
# grow out from behind them (their stem end hidden under the large motif), small
# ones from behind the medium ones and into the gaps; a small motif lies over the
# stem end that is still showing. Nothing is drawn by the program.
# --------------------------------------------------------------------------
BOT_END = 0.14              # share of a motif's length that is its stem end


def stem_end(motif):
    """Unit vector (x right, y down) from the centre of the upright drawing to its
    stem end: the end the user marked, else the thinnest of eight extremities
    (a little in favour of the bottom, most motifs are drawn upright)."""
    if getattr(motif, '_stem', None) is not None:
        return motif._stem
    if motif.tuck:
        motif._stem = (0.0, 1.0 if motif.tuck == 'bottom' else -1.0)
        return motif._stem
    alpha = np.asarray(motif.small.getchannel('A')) > 40
    ys, xs = np.nonzero(alpha)
    xs, ys = xs - xs.mean(), ys - ys.mean()
    thin = max(2.5, 0.035 * max(alpha.shape))      # a stem is at most this wide
    # how long the shape stays thin from each extremity (share of its length);
    # the bottom wins unless another end is clearly more of a stem
    bias = (1.0, 0.8, 0.5, 0.3, 0.25, 0.3, 0.5, 0.8)
    ends = []
    for k in range(8):
        a = math.pi / 2 + k * math.pi / 4
        dx, dy = math.cos(a), math.sin(a)
        proj = xs * dx + ys * dy
        hi, length = proj.max(), proj.max() - proj.min()
        depth = np.sort(hi - proj)
        run = 0.0
        for d in np.arange(2.0, 0.5 * length, 1.0):
            if np.searchsorted(depth, d) / d > thin:
                break
            run = d
        ends.append((run / length * bias[k], k, dx, dy, hi, run, length))
    best = max(ends)
    if best[0] < 1.5 * ends[0][0] or best[0] < 0.02:
        best = ends[0]
    _, _, dx, dy, hi, run, length = best
    proj = xs * dx + ys * dy
    near = hi - proj <= max(run, 0.06 * length)     # the end itself: its true direction
    vx, vy = float(xs[near].mean()), float(ys[near].mean())
    norm = math.hypot(vx, vy)
    motif._stem = (vx / norm, vy / norm) if norm > 1e-6 else (dx, dy)
    return motif._stem


def bot_shape(motif, size_px, angle, flip):
    """Silhouette that keeps thin stems, its stem end, the end's centre offset
    from the mask centre and the direction it grows in (unit vector, y down) -
    for the motif at this size, turned by `angle` (as render_tile turns it)."""
    key = ('bot', motif.px(size_px), angle, flip)
    if key not in motif._tips:
        turned = ('bot-turned', angle, flip)          # the turn is the slow part
        if turned not in motif._tips:
            alpha = motif.small.getchannel('A')
            ex, ey = stem_end(motif)
            if flip:
                alpha = ImageOps.mirror(alpha)
                ex = -ex
            a = np.asarray(alpha) > 40
            ys, xs = np.nonzero(a)
            proj = (xs - xs.mean()) * ex + (ys - ys.mean()) * ey
            lo, hi = proj.min(), proj.max()
            end = np.zeros_like(a)
            keep = proj >= hi - BOT_END * (hi - lo)
            end[ys[keep], xs[keep]] = True
            end = Image.fromarray((end * 255).astype(np.uint8))
            if angle:
                alpha = alpha.rotate(angle, resample=Image.BICUBIC, expand=True)
                end = end.rotate(angle, resample=Image.BILINEAR, expand=True)
            t = math.radians(angle)
            gx, gy = -ex, -ey                 # it grows away from its stem end
            grow = (gx * math.cos(t) + gy * math.sin(t), -gx * math.sin(t) + gy * math.cos(t))
            motif._tips[turned] = (alpha, end, grow)
        alpha, end, grow = motif._tips[turned]
        h, w = motif.mask(size_px, angle, flip).shape
        full = np.asarray(alpha.resize((w, h), Image.BOX)) > 10
        ends = np.asarray(end.resize((w, h), Image.BOX))
        tip = (ends > 40) & full
        if not tip.any():
            tip = np.zeros_like(full)
            tip[np.unravel_index(np.argmax(ends), tip.shape)] = True
        ty, tx = np.nonzero(tip)
        offset = (float(tx.mean()) - w // 2, float(ty.mean()) - h // 2)
        motif._tips[key] = (full | motif.mask(size_px, angle, flip), tip, offset, grow)
    return motif._tips[key]


def bot_angle(motif, direction, rotation):
    """Turn (degrees, as render_tile) that makes the motif grow along `direction`,
    within what the motif and the Rotation option allow."""
    if rotation == 'off' or motif.fixed:
        return 0
    ex, ey = stem_end(motif)
    want = math.degrees(math.atan2(-direction[1], direction[0]))
    have = math.degrees(math.atan2(ey, -ex))           # its growth, y up
    turn = (want - have + 180) % 360 - 180
    limit = 180 if rotation == 'free' else \
        30 if rotation == 'tilt' else 45 if motif.upright else 80
    return int(round(float(np.clip(turn, -limit, limit)) / 5) * 5) % 360


def build_botanical(roles, rng, scale=1.0, rotation='auto'):
    layout = Layout('botanical')
    motifs = list(dict.fromkeys(roles['hero'] + roles['medium'] + roles['filler']))
    # here the large ones are the full, heavy shapes (flowers), the airy ones
    # (fronds, sprigs) grow from them; a motif's size badge still moves it
    ranked = sorted(motifs, key=lambda m: -(m.fill * m.size ** 2))
    n = len(ranked)
    rest = ranked[max(1, math.ceil(n / 3)):] or ranked
    roles = dict(hero=ranked[:max(1, math.ceil(n / 3))], medium=rest, filler=rest)
    hero = 0.36 * scale / math.sqrt(gap_factor())
    sizes = dict(hero=hero, medium=0.66 * hero, filler=0.42 * hero)
    margin = max(1, round(GRID * (0.006 + 0.01 * max(spacing, 0.0))))
    # the flow: a slow, seamless swing around "up" the motifs grow along
    p = [rng.uniform(0, 2 * math.pi) for _ in range(3)]
    swing = math.radians(rng.uniform(40, 60))

    def flow(x, y):
        t = 2 * math.pi
        a = math.pi / 2 + swing * (0.6 * math.sin(t * (x + y) + p[0])
                                   + 0.4 * math.sin(t * (2 * x - y) + p[1])
                                   + 0.25 * math.sin(t * (x - 2 * y) + p[2])) / 1.25
        return math.cos(a), -math.sin(a)

    def shape(motif, size, angle, flip):
        return bot_shape(motif, max(3, round(size * GRID)), angle, flip)

    def fits(full, tip, x, y, host):
        index = wrap_index(full, x * GRID, y * GRID)
        owner = layout.owner[index]
        if host is None:
            return not (full & layout.blocked[index]).any()
        mine = owner == host
        if (tip & ~mine).sum() > 0.15 * tip.sum():        # its stem end under the host
            return False
        if (full & mine).sum() > MAX_HIDDEN * full.sum():
            return False
        zone = ndimage.binary_dilation(mine, iterations=margin + 1)
        return not (full & layout.blocked[index] & ~zone).any()

    def add(motif, role, size, x, y, angle, flip, host=None, z=None, cover=None):
        full = shape(motif, size, angle, flip)[0]
        index = wrap_index(full, x * GRID, y * GRID)
        layout.occupied[index] |= full
        owner = layout.owner[index]
        owner[full & ((owner < 0) | (cover is not None))] = len(layout.items)
        layout.owner[index] = owner
        wide = ndimage.binary_dilation(np.pad(full, margin), iterations=margin)
        layout.blocked[wrap_index(wide, x * GRID, y * GRID)] |= wide
        if z is None:
            z = ROLE_ORDER[role] * 10.0 if host is None else layout.items[host]['z'] - 1
        layout.items.append(dict(motif=motif.index, role=role, x=x % 1.0, y=y % 1.0,
                                 size=motif.px(max(3, round(size * GRID))) / GRID,
                                 angle=angle, flip=flip, z=float(z), host=host,
                                 area=float(full.sum()) / GRID ** 2))
        if host is not None:
            layout.items[-1]['under'] = [host]   # its stem end lies under the host
        return len(layout.items) - 1

    def pools(names):
        pool = list(dict.fromkeys(m for n in names for m in roles[n]))
        return shuffled_cycle(pool or motifs, rng)

    hero_pool, mid_pool, small_pool = pools(['hero']), pools(['medium']), pools(['filler'])

    # 1. large motifs, spread evenly (best of a few random spots each)
    fill = float(np.mean([m.fill for m in roles['hero']]))
    count = int(np.clip(round(0.20 / (hero ** 2 * fill)), 2, 14))
    spots = []
    for _ in range(count):
        motif = next(hero_pool)
        for _try in range(4):
            cands = [(rng.random(), rng.random()) for _ in range(24)]
            x, y = max(cands, key=lambda c: min([torus_dist(c[0], c[1], *s) for s in spots]
                                                or [1]) + 0.02 * rng.random())
            size = hero * rng.uniform(0.9, 1.1)
            flip = rng.random() < 0.5
            angle = bot_angle(motif, flow(x, y), rotation)
            full, tip, _, _ = shape(motif, size, angle, flip)
            if fits(full, tip, x, y, None):
                add(motif, 'hero', size, x, y, angle, flip)
                spots.append((x, y))
                break

    def grow_from(host, motif, role, size, tries=28):
        """Put `motif` with its stem end under item `host`, growing outwards."""
        item = layout.items[host]
        mine = layout.owner == host
        pad = GRID // 4
        depth = ndimage.distance_transform_edt(np.pad(mine, pad, mode='wrap'))[pad:-pad, pad:-pad]
        ys, xs = np.nonzero((depth >= 1.5) & (depth <= 4.5))
        if not len(ys):
            return None
        room = free_distance(layout.blocked)
        best = None
        for k in rng.sample(range(len(ys)), min(tries, len(ys))):
            ax, ay = (xs[k] + 0.5) / GRID, (ys[k] + 0.5) / GRID
            ox = (ax - item['x'] + 0.5) % 1.0 - 0.5
            oy = (ay - item['y'] + 0.5) % 1.0 - 0.5
            norm = math.hypot(ox, oy) or 1.0
            fx, fy = flow(ax, ay)
            d = (0.6 * ox / norm + 0.4 * fx, 0.6 * oy / norm + 0.4 * fy)
            norm = math.hypot(*d) or 1.0
            d = (d[0] / norm, d[1] / norm)
            flip = rng.random() < 0.5
            angle = bot_angle(motif, d, rotation)
            full, tip, (tx, ty), grow = shape(motif, size, angle, flip)
            if grow[0] * d[0] + grow[1] * d[1] < 0.3:      # cannot turn that way
                continue
            x = (ax - (tx + 0.5) / GRID) % 1.0
            y = (ay - (ty + 0.5) / GRID) % 1.0
            if not fits(full, tip, x, y, host):
                continue
            cx = int((x + 0.25 * size * grow[0]) * GRID) % GRID
            cy = int((y + 0.25 * size * grow[1]) * GRID) % GRID
            value = room[cy, cx] + 2.0 * rng.random()
            if best is None or value > best[0]:
                best = (value, x, y, angle, flip)
        if best is None:
            return None
        _, x, y, angle, flip = best
        return add(motif, role, size, x, y, angle, flip, host=host)

    # 2. medium motifs grow out from behind the large ones, small ones from those
    heroes = list(range(len(layout.items)))
    mids = []
    for host in heroes:
        for _ in range(4):
            for _try in range(2):
                done = grow_from(host, next(mid_pool), 'medium',
                                 sizes['medium'] * rng.uniform(0.85, 1.15))
                if done is not None:
                    mids.append(done)
                    break
    for host in mids + heroes:
        for _ in range(2 if host in mids else 1):
            grow_from(host, next(small_pool), 'filler',
                      sizes['filler'] * rng.uniform(0.85, 1.2), 18)

    # 3. the gaps: a small motif from behind the nearest one, or on its own
    dead = np.zeros((GRID, GRID), bool)
    for _ in range(60):
        dist = free_distance(layout.blocked | dead)
        gy, gx = np.unravel_index(np.argmax(dist), dist.shape)
        hole = 2 * dist[gy, gx] / GRID
        if hole < 0.62 * sizes['filler']:
            break
        size = float(np.clip(hole * 1.2, 0.8 * sizes['filler'], sizes['medium']))
        role = 'medium' if size > 0.8 * sizes['medium'] else 'filler'
        motif = next(mid_pool if role == 'medium' else small_pool)
        x, y = (gx + 0.5) / GRID, (gy + 0.5) / GRID
        placed = False
        near = layout.owner[wrap_index(np.ones((int(dist[gy, gx] * 2.6) + 3,) * 2, bool),
                                       gx, gy)]
        for host in [h for h in np.unique(near) if h >= 0][:4]:
            if grow_from(host, motif, role, size, 14) is not None:
                placed = True
                break
        if not placed:
            for k in (1.0, 0.85):
                flip = rng.random() < 0.5
                angle = bot_angle(motif, flow(x, y), rotation)
                full, tip, _, _ = shape(motif, size * k, angle, flip)
                if fits(full, tip, x, y, None):
                    add(motif, 'filler', size * k, x, y, angle, flip)
                    placed = True
                    break
        if not placed:
            dead[max(0, gy - 3):gy + 4, max(0, gx - 3):gx + 4] = True

    # 4. a stem end still showing gets a small motif over it (a joint on the stem)
    for i in range(len(layout.items)):
        item = layout.items[i]
        if item.get('under'):
            continue
        motif = next(m for m in motifs if m.index == item['motif'])
        full, tip, (tx, ty), _ = shape(motif, item['size'] / motif.size, item['angle'],
                                       item['flip'])
        bx = item['x'] + (tx + 0.5) / GRID
        by = item['y'] + (ty + 0.5) / GRID
        for k in (1.0, 1.0, 0.8, 0.8, 0.6, 0.6):
            small = next(small_pool)
            size = sizes['filler'] * k * rng.uniform(0.9, 1.1)
            flip = rng.random() < 0.5
            # it branches off sideways, the way a shoot leaves a stem
            gx, gy = shape(motif, item['size'] / motif.size, item['angle'], item['flip'])[3]
            t = math.radians(rng.choice((-55, 55)))
            d = (gx * math.cos(t) + gy * math.sin(t), -gx * math.sin(t) + gy * math.cos(t))
            angle = bot_angle(small, d, rotation)
            sfull, stip, (sx, sy), _ = shape(small, size, angle, flip)
            # its own stem end on the showing end, it grows on from there
            x, y = bx - (sx + 0.5) / GRID, by - (sy + 0.5) / GRID
            index = wrap_index(sfull, x * GRID, y * GRID)
            owner = layout.owner[index]
            mine = owner == i
            zone = ndimage.binary_dilation(mine, iterations=margin + 1)
            if (sfull & layout.blocked[index] & ~zone).any():
                continue
            add(small, 'filler', size, x, y, angle, flip, z=item['z'] + 1, cover=i)
            item['covered'] = True
            break
    for item in layout.items:
        item.pop('host', None)
    return layout


def band_region(y0, y1):
    ys = (np.arange(GRID) + 0.5) / GRID
    return np.repeat(((ys >= y0) & (ys <= y1))[:, None], GRID, axis=1)


def disc_region(radius):
    ys, xs = (np.mgrid[0:GRID, 0:GRID] + 0.5) / GRID
    return (xs - 0.5) ** 2 + (ys - 0.5) ** 2 <= radius ** 2


def build_border(roles, rng, scale=1.0, rotation='auto'):
    """Border print: a dense band along the bottom edge and a row of small
    motifs above it. Repeats left-right only."""
    layout = build_scatter(roles, 'dense', rng, None, scale, rotation,
                           region=band_region(0.58, 0.97))
    pool = [m for m in roles['filler'] if not m.tuck] or \
        [m for m in roles['medium'] + roles['hero'] if not m.tuck]
    if pool:
        size = STYLES['dense']['filler'] * scale
        n = max(3, round(1.0 / (size * 1.9 * gap_factor())))
        if len(pool) <= n:
            n = max(len(pool), round(n / len(pool)) * len(pool))
        for i in range(n):
            motif = pool[i % len(pool)]
            layout.add(motif, 'filler', (i + 0.5) / n, 0.50,
                       equal_size(motif, 0.7 * size, size * 1.2), 0, i % 2 == 1, 0)
    layout.repeat = 'x'
    return layout


def build_placement(roles, rng, scale=1.0, rotation='auto'):
    """Placement print: one engineered bouquet in the middle (not a repeat)."""
    layout = build_scatter(roles, 'dense', rng, None, scale, rotation,
                           region=disc_region(0.43), centre=True)
    layout.repeat = 'none'
    return layout


# Medallion in a seamless repeat: medallion radius (tile units) and where the
# copies go - 'grid' one per tile (straight rows), 'halfdrop' one in the middle
# and one on the corners (every other column drops by half)
MEDALLION_REPEATS = {'grid': (0.40, [(0.0, 0.0)]),
                     'halfdrop': (0.30, [(0.0, 0.0), (0.5, 0.5)])}


def build_medallion(roles, rng, symmetry, scale=1.0, rotation='auto', repeat='single'):
    """Medallion / mandala: radial symmetry about the centre. 'single': one
    image (not a repeat); 'grid' / 'halfdrop': the medallion repeated seamlessly,
    small motifs fill the gaps between the medallions."""
    if repeat not in MEDALLION_REPEATS:
        layout = build_scatter(roles, 'dense', rng, symmetry, scale, rotation,
                               region=disc_region(0.46), centre=True)
        layout.repeat = 'none'
        return layout
    radius, offsets = MEDALLION_REPEATS[repeat]
    shrink = radius / 0.46                      # motifs scale with the medallion
    medallion = build_scatter(roles, 'dense', rng, symmetry, scale * shrink, rotation,
                              region=disc_region(radius), centre=True)
    layout = Layout('dense')
    style = dict(layout.params)
    style['filler'] = min(style['filler'] * scale * max(shrink, 0.8), 0.62)
    margin_px = max(1, round(style['margin'] * GRID))
    everyone = roles['hero'] + roles['medium'] + roles['filler']
    by_index = {m.index: m for m in everyone}
    count = len(medallion.items)
    for n, (ox, oy) in enumerate(offsets):
        for it in medallion.items:
            motif = by_index[it['motif']]
            layout.add(motif, it['role'], it['x'] + ox, it['y'] + oy,
                       it['size'] / motif.size, it['angle'], it['flip'], margin_px,
                       z=it['z'], tucked=bool(it.get('tucked')),
                       under=[u + n * count for u in it.get('under', [])])
    # the gaps between the medallions: small motifs, the widest gap first
    fillers = [m for m in roles['filler'] if not m.tuck] or \
        [m for m in roles['medium'] + roles['hero'] if not m.tuck]
    if fillers:
        # only between the medallions (never inside one), mirrored about the
        # middle of the tile so the gaps look alike, and kept light
        disc = disc_region(radius + 0.02)
        for ox, oy in offsets:
            layout.blocked |= np.roll(disc, (round(oy * GRID), round(ox * GRID)), (0, 1))
        style['hole'] *= 1.3
        fill_holes(layout, fillers, style, rng, rotation, 'mirror', margin_px, 1.0)
    layout.note = medallion.note
    return layout


# --------------------------------------------------------------------------
# Quality score (0..100) - the design rules live here
# --------------------------------------------------------------------------
# points taken off the 100 for each rule broken completely
WEIGHTS = dict(holes=22, tracking=18, density=18, twins=10, colour=8,
               hero_spread=8, hero_rows=6, coverage=6, hierarchy=4, repeats=10, balance=6,
               harmony=4, proportion=4)
MOSAIC_WEIGHTS = dict(slivers=40, holes=25, density=20, coverage=15)


def score_layout(layout, motifs_by_index):
    style = layout.params
    items, occupied = layout.items, layout.occupied
    if len(items) < 2:
        return 0.0, {}
    is_grid = layout.style in ORDERED
    region = layout.region                    # Border / Medallion: only inside counts
    inside = np.ones_like(occupied) if region is None else region
    coverage = occupied[inside].mean()
    bad = {}

    # holes: widest empty circle
    hole = 2 * free_distance(occupied | ~inside).max() / GRID
    bad['holes'] = np.clip((hole - style['hole']) / style['hole'], 0, 1.5)

    # tracking: stripes of emptiness / density along rows, columns, diagonals
    field = occupied.astype(np.float64)
    profiles = [field.mean(axis=0), field.mean(axis=1)]
    rows = np.arange(GRID)[:, None]            # the two diagonals: row i shifted by i
    profiles += [field[rows, (rows + rows.T) % GRID].mean(axis=0),
                 field[rows, (rows.T - rows) % GRID].mean(axis=0)]
    cv = max(ndimage.uniform_filter1d(p, 5, mode='wrap').std() for p in profiles) \
        / max(coverage, 1e-6)
    bad['tracking'] = 0.0 if is_grid or region is not None else np.clip(cv / 0.50, 0, 1.5)

    # density: blurred coverage must be flat (no clumps, no bald areas)
    if region is None:
        blur = wrap_blur(field)
    else:
        inner = ndimage.binary_erosion(region, iterations=6)
        weight = ndimage.gaussian_filter(region.astype(np.float64), GRID * 0.11, mode='wrap')
        blur = ndimage.gaussian_filter(field * region, GRID * 0.11, mode='wrap') \
            / np.maximum(weight, 1e-6)
        blur = blur[inner if inner.any() else region]
    bad['density'] = np.clip(blur.std() / max(coverage, 1e-6) / 0.36, 0, 1.5)

    # visual weight balance: paint counts by how much it catches the eye (dark
    # and saturated colours weigh more than pale ones). A seamless tile has no
    # middle, so there the weight must be spread evenly (no heavy corner); a
    # placed design (Border, Medallion) has its centre of weight near the middle.
    bad['balance'] = 0.0
    owner = getattr(layout, 'owner', None)
    if owner is not None and (owner >= 0).any():
        weight = np.array([visual_weight(motifs_by_index[it['motif']]) for it in items]
                          + [0.0])
        field_w = weight[owner]               # owner -1 -> the extra 0 at the end
        mean_w = field_w[inside].mean()
        if region is None:
            blur_w = wrap_blur(field_w)
            bad['balance'] = np.clip(blur_w.std() / max(mean_w, 1e-6) / 0.36 - 0.5, 0, 1.5)
        else:
            yy, xx = np.nonzero(inside)
            w = field_w[yy, xx]
            if w.sum() > 1e-9:
                cx, cy = (xx * w).sum() / w.sum(), (yy * w).sum() / w.sum()
                mx, my = xx.mean(), yy.mean()
                bad['balance'] = np.clip(math.hypot(cx - mx, cy - my) / (0.08 * GRID), 0, 1.5)

    # the same motif must not sit next to itself
    xs = np.array([it['x'] for it in items])
    ys = np.array([it['y'] for it in items])
    ids = np.array([it['motif'] for it in items])
    dist = np.hypot(torus_delta(xs[:, None], xs[None]), torus_delta(ys[:, None], ys[None]))
    np.fill_diagonal(dist, 9)
    main = [i for i, it in enumerate(items) if it['role'] != 'filler']
    bad['twins'] = 0.0
    if len(main) > 2 and len(set(ids[main])) > 1:      # fillers may repeat freely
        sub = dist[np.ix_(main, main)]
        bad['twins'] = float(np.mean(ids[main][sub.argmin(axis=1)] == ids[main]))

    # colour balance: every part of the tile close to the overall colour mix
    labs = np.array([motifs_by_index[i].lab for i in ids])
    areas = np.array([it['area'] for it in items])
    overall = (labs * areas[:, None]).sum(axis=0) / areas.sum()
    deltas = []
    for cx in (1 / 6, 0.5, 5 / 6):
        for cy in (1 / 6, 0.5, 5 / 6):
            w = areas * np.exp(-(torus_delta(xs, cx) ** 2 + torus_delta(ys, cy) ** 2) / 0.045)
            if w.sum() > 1e-9:
                deltas.append(np.linalg.norm((labs * w[:, None]).sum(axis=0) / w.sum()
                                             - overall))
    bad['colour'] = np.clip(np.mean(deltas) / 35.0, 0, 1.5)

    # colour harmony: the hues of the motifs on the colour wheel should fit one
    # of the classic schemes, and the paint should split about 60-30-10
    bad['harmony'], bad['proportion'] = colour_harmony(labs, areas)

    # heroes: spread evenly, never lined up in a row or a column
    heroes = [i for i, it in enumerate(items) if it['role'] == 'hero']
    bad['hero_spread'] = bad['hero_rows'] = 0.0
    if len(heroes) > 1 and not is_grid:
        sub = dist[np.ix_(heroes, heroes)]
        ideal = 0.9 * math.sqrt(1.0 / len(heroes))
        bad['hero_spread'] = np.clip(1 - sub.min() / ideal, 0, 1)
        pairs = aligned = 0
        for a in range(len(heroes)):
            for b in range(a + 1, len(heroes)):
                pairs += 1
                i, j = heroes[a], heroes[b]
                aligned += min(torus_delta(xs[i], xs[j]), torus_delta(ys[i], ys[j])) < 0.035
        bad['hero_rows'] = aligned / pairs

    # target coverage and size hierarchy (heroes carry 40-60 % of the paint)
    bad['coverage'] = np.clip(abs(coverage - style['coverage']) / style['coverage'] / 0.4,
                              0, 1.5)
    bad['hierarchy'] = 0.0
    if not is_grid and layout.style != 'fractal':     # fractal: equal area per level
        share = areas[heroes].sum() / areas.sum() if heroes else 0.0
        bad['hierarchy'] = np.clip(max(0.40 - share, share - 0.60, 0) / 0.3, 0, 1)

    # repeats: one motif must not take over the tile. With n motifs an even
    # mix gives each 1 / n of the copies; more than REPEAT_SHARE (and more than
    # 1.5 times the even share) is penalised.
    bad['repeats'] = 0.0
    kinds = len(set(ids.tolist()))
    if not is_grid and kinds > 1:
        top = np.bincount(ids).max() / len(ids)
        allowed = max(REPEAT_SHARE, 1.5 / kinds)
        bad['repeats'] = np.clip((top - allowed) / 0.25, 0, 1)

    if layout.symmetry:
        bad['twins'] = bad['hero_rows'] = bad['hero_spread'] = 0.0
    total = 100.0 - sum(WEIGHTS[k] * float(v) for k, v in bad.items())
    return max(0.0, total), {k: round(float(v), 3) for k, v in bad.items()}


def visual_weight(motif):
    """How much a motif's paint catches the eye: darker and more saturated
    colours weigh more (lightness L and chroma from its mean Lab colour)."""
    L, a, b = (float(v) for v in motif.lab)
    return 0.4 + 0.45 * (100.0 - L) / 100.0 + 0.15 * min(math.hypot(a, b) / 60.0, 1.0)


# hue schemes on the colour wheel: sectors (centre offset, width) in degrees,
# turned to fit best - one hue family, analogous, complementary, split
# complementary, triad (Matsuda's templates, simplified)
HUE_SCHEMES = {
    'monochrome': [(0, 30)],
    'analogous': [(0, 90)],
    'complementary': [(0, 30), (180, 30)],
    'split complementary': [(0, 30), (150, 30), (210, 30)],
    'triad': [(0, 30), (120, 30), (240, 30)],
}
NEUTRAL_CHROMA = 12.0      # Lab chroma below this: a neutral, fits every scheme


def colour_harmony(labs, areas):
    """(harmony, proportion) penalties 0..1 from the motif colours and paint.

    harmony: share of the coloured paint whose hue lies outside the best
    fitting scheme, weighted by how far outside (30 degrees = full).
    proportion: the paint grouped into colour families (30 degree hue steps,
    neutrals one step, each split into dark / mid / light); the three largest
    should be about 60 %, 30 % and 10 %."""
    chroma = np.hypot(labs[:, 1], labs[:, 2])
    hue = np.degrees(np.arctan2(labs[:, 2], labs[:, 1])) % 360
    coloured = chroma >= NEUTRAL_CHROMA
    harmony = 0.0
    if coloured.sum() > 1:
        w = areas[coloured] / areas[coloured].sum()
        h = hue[coloured]
        best = 1.0
        turns = np.arange(0, 360, 5)[:, None]          # every turn at once
        for sectors in HUE_SCHEMES.values():
            off = np.full((len(turns), len(h)), 180.0)
            for centre, width in sectors:
                d = np.abs((h[None] - turns - centre + 180) % 360 - 180)
                off = np.minimum(off, np.maximum(d - width / 2, 0))
            best = min(best, float((np.clip(off / 30.0, 0, 1) @ w).min()))
        harmony = best
    # a family: hue step (or neutral) and lightness band (dark / mid / light),
    # so a one-hue palette still splits into dominant, secondary and accent
    band = np.digitize(labs[:, 0], (40.0, 65.0))
    families = np.where(coloured, (hue // 30).astype(int), -1) * 3 + band
    shares = sorted((areas[families == f].sum() for f in set(families.tolist())),
                    reverse=True)
    total = sum(shares)
    proportion = 0.0
    if len(shares) > 1 and total > 0:
        top = np.array((shares + [0, 0])[:3]) / total
        proportion = float(np.clip(np.abs(top - (0.6, 0.3, 0.1)).sum() / 0.8, 0, 1))
    return harmony, proportion


# --------------------------------------------------------------------------
# Improve: after Compose, every shown scatter is polished by local search -
# small changes are tried one at a time and kept when the score goes up
# (now and then a slightly worse one too, early on, to get out of a dead end):
# move a motif a little, move it into the widest gap or from a crowded area to
# a bare one, make it a bit larger or smaller, let two motifs of the same role
# trade places, add a small motif to the widest gap, take one away.
# Nothing is ever placed over another motif (the usual margins are kept).
# --------------------------------------------------------------------------
IMPROVE_SECONDS = 0.6       # per shown layout
IMPROVE_STYLES = ('dense', 'airy', 'packed', 'spaced', 'fractal')   # Tossed, One-way: 'dense'
IMPROVE_MOVES = dict(move=3, gap=2, level=3, resize=2, swap=2, add=3, remove=1)


def improvable(layout):
    """Free scatters only: symmetry, regions, drawn lines, tucked ends, stems
    hidden behind neighbours (Botanical, Morris) and ordered repeats have their
    own rules that moving motifs would break."""
    return (layout is not None and layout.symmetry is None and layout.region is None
            and layout.style in IMPROVE_STYLES and layout.strokes is None
            and (layout.math or {}).get('rule') in ('scatter', 'fractal', 'ladder')
            and len(layout.items) >= 3
            and not any(it.get('tucked') for it in layout.items))


def improve(layout, motifs_by_index, rng, seconds=IMPROVE_SECONDS, score=None):
    """(layout, score, detail, moves kept): the best layout found in `seconds`."""
    if score is None:
        score = score_layout(layout, motifs_by_index)[0]
    if not improvable(layout):
        return layout, score, None, 0
    grow = layout.params.get('grow') or 1.0          # Packed: drawn larger than placed
    margin_px = max(1, round(layout.params['margin'] * GRID))

    def empty():
        fresh = copy.copy(layout)
        fresh.items = []
        fresh.occupied = np.zeros((GRID, GRID), bool)
        fresh.blocked = np.zeros((GRID, GRID), bool)
        fresh.owner = np.full((GRID, GRID), -1, int)
        return fresh

    def put(lay, it, check=True):
        motif = motifs_by_index[it['motif']]
        size = it['size'] / motif.size
        if check and not lay.fits(motif.mask(max(3, round(size * GRID)), it['angle'],
                                             it['flip']), it['x'], it['y']):
            return False
        lay.add(motif, it['role'], it['x'], it['y'], size, it['angle'], it['flip'],
                margin_px, z=it['z'])
        return True

    def build(items):
        lay = empty()
        for it in items:
            put(lay, it, False)
        return lay

    def placed(rest, cand, base=None):
        base = base or build(rest)
        return (rest + [cand], base) if put(base, cand) else (None, None)

    items = [dict(it, size=it['size'] / grow) for it in layout.items]
    current, now = build(items), score
    best = (now, items, current)
    smalls = [it['size'] for it in items if it['role'] == 'filler'] \
        or [min(it['size'] for it in items)]
    small_size = float(np.median(smalls))
    pool = sorted({it['motif'] for it in items if it['role'] == 'filler'}) \
        or sorted({it['motif'] for it in items})
    start_count, kept = len(items), 0
    names, weights = zip(*IMPROVE_MOVES.items())
    started = time.time()
    while (spent := time.time() - started) < seconds:
        move = rng.choices(names, weights)[0]
        k = rng.randrange(len(items))
        it, rest = items[k], items[:k] + items[k + 1:]
        new = lay = None
        if move == 'move':
            step = rng.choice((0.015, 0.03, 0.06, 0.12))
            new, lay = placed(rest, dict(it, x=(it['x'] + rng.gauss(0, step)) % 1.0,
                                         y=(it['y'] + rng.gauss(0, step)) % 1.0))
        elif move == 'gap' and it['role'] != 'hero':
            base = build(rest)
            room = free_distance(base.blocked)
            y, x = np.unravel_index(np.argmax(room), room.shape)
            new, lay = placed(rest, dict(it, x=(x + 0.5) / GRID, y=(y + 0.5) / GRID), base)
        elif move == 'level':
            # a motif from a crowded area (by the blurred paint) to a bare one
            blur = wrap_blur(current.occupied.astype(np.float64))
            at = lambda i: blur[int(i['y'] * GRID) % GRID, int(i['x'] * GRID) % GRID]
            k = rng.choices(range(len(items)), [at(i) ** 3 + 1e-9 for i in items])[0]
            it, rest = items[k], items[:k] + items[k + 1:]
            base = build(rest)
            blur = wrap_blur(base.occupied.astype(np.float64))
            ys, xs = np.nonzero(~base.blocked)
            if len(ys):
                bare = ((blur.max() - blur[ys, xs]) ** 3 + 1e-9).tolist()
                for p in rng.choices(range(len(ys)), bare, k=6):
                    cand = dict(it, x=(xs[p] + 0.5) / GRID, y=(ys[p] + 0.5) / GRID)
                    if put(base, cand):
                        new, lay = rest + [cand], base
                        break
        elif move == 'resize':
            new, lay = placed(rest, dict(it, size=it['size'] *
                                         rng.choice((0.9, 0.95, 1.05, 1.1))))
        elif move == 'swap':
            j = rng.randrange(len(items))
            other = items[j]
            if j != k and other['motif'] != it['motif'] and other['role'] == it['role']:
                rest = [x for i, x in enumerate(items) if i not in (j, k)]
                base = build(rest)
                a = dict(it, x=other['x'], y=other['y'])
                b = dict(other, x=it['x'], y=it['y'])
                if put(base, a) and put(base, b):
                    new, lay = rest + [a, b], base
        elif move == 'add' and len(items) < 1.25 * start_count:
            room = free_distance(current.blocked)
            y, x = np.unravel_index(np.argmax(room), room.shape)
            motif = motifs_by_index[rng.choice(pool)]
            hole = 2 * room[y, x] / GRID
            cand = dict(motif=motif.index, role='filler', x=(x + 0.5) / GRID,
                        y=(y + 0.5) / GRID, flip=rng.random() < 0.5,
                        size=float(np.clip(hole * 1.2, 0.85 * small_size, 1.4 * small_size))
                        * motif.size,
                        angle=rng.choice([i['angle'] for i in items
                                          if i['motif'] == motif.index] or [0]),
                        z=float(ROLE_ORDER['filler'] * 10))
            base = build(items)
            for _ in range(3):
                if put(base, cand):
                    new, lay = items + [cand], base
                    break
                cand['size'] *= 0.85
        elif move == 'remove' and it['role'] != 'hero' \
                and len(items) > max(4, 0.7 * start_count):
            new, lay = rest, build(rest)
        if new is None:
            continue
        value = score_layout(lay, motifs_by_index)[0]
        heat = 0.3 * max(0.0, 1 - spent / seconds)       # simulated annealing
        if value > now or rng.random() < math.exp((value - now) / heat):
            items, current, now = new, lay, value
            kept += 1
            if now > best[0]:
                best = (now, items, current)
    now, items, current = best
    if current is layout or now <= score:
        return layout, score, None, 0
    for it in current.items:
        it['size'] *= grow
    return current, now, score_layout(current, motifs_by_index)[1], kept


# --------------------------------------------------------------------------
# Motif analytics: plain measurements of every motif and how well two motifs
# go together (the Fit table). No AI models: areas, colours, outlines, ratios.
# --------------------------------------------------------------------------
PALETTE_SIZE = 5            # main colours per motif
MISFIT = 45                 # mean pair score below this: "does not fit the others"
# weights of the pair score parts (sum 1). To be tuned on sets Elena calls good / bad.
PAIR_WEIGHTS = dict(contrast=0.30, colour=0.30, character=0.25, shape=0.15)



def motif_palette(lab_pixels, k=PALETTE_SIZE, rng=None):
    """The k main colours (Lab) with their shares, by k-means. Few pixels or
    few distinct colours give fewer entries; shares sum to 1, largest first."""
    pixels = np.asarray(lab_pixels, float)
    if len(pixels) > 4000:
        pixels = pixels[np.random.default_rng(0).choice(len(pixels), 4000, replace=False)]
    k = max(1, min(k, len(np.unique(np.round(pixels / 4), axis=0))))
    # start from spread-out pixels (k-means++ light: farthest point first)
    centres = [pixels[np.argmin(pixels[:, 0])]]
    for _ in range(k - 1):
        d = np.min([((pixels - c) ** 2).sum(axis=1) for c in centres], axis=0)
        centres.append(pixels[np.argmax(d)])
    centres = np.array(centres)
    for _ in range(12):
        label = ((pixels[:, None] - centres[None]) ** 2).sum(axis=2).argmin(axis=1)
        for j in range(k):
            if (label == j).any():
                centres[j] = pixels[label == j].mean(axis=0)
    shares = np.bincount(label, minlength=k) / len(pixels)
    order = np.argsort(-shares)
    keep = [j for j in order if shares[j] >= 0.03]
    total = shares[keep].sum()
    return [(centres[j].tolist(), float(shares[j] / total)) for j in keep]


def measure(motif):
    """Measure a loaded motif once (kept as motif.stats)."""
    if getattr(motif, 'stats', None):
        return motif.stats
    alpha = np.asarray(motif.alpha_thumb, float) / 255.0
    solid = alpha > 0.5
    fill = float(motif.fill)
    L = float(motif.lab[0])
    contrast = visual_weight(motif)
    # direction: main axis of the painted area (0 = upright, 90 = lying)
    ys, xs = np.nonzero(solid)
    if len(xs) > 2:
        cov = np.cov(np.vstack([xs - xs.mean(), ys - ys.mean()]))
        values, vectors = np.linalg.eigh(cov)
        main = vectors[:, -1]
        direction = float(np.degrees(np.arctan2(abs(main[0]), abs(main[1]))))
        elongation = float(1.0 - math.sqrt(max(values[0], 1e-9) / max(values[-1], 1e-9)))
    else:
        direction, elongation = 0.0, 0.0
    # outline character: round (1) or angular / spiky (0), solid (0) or lacy (1)
    area = max(1.0, float(solid.sum()))
    outline = float((solid & ~ndimage.binary_erosion(solid)).sum())
    roundness = float(np.clip(4 * math.pi * area / max(outline, 1.0) ** 2 / 0.8, 0, 1))
    filled = ndimage.binary_fill_holes(ndimage.binary_closing(solid, iterations=3))
    lacy = float(np.clip(1.0 - area / max(1.0, float(filled.sum())), 0, 1))
    motif.stats = dict(
        weight=round(fill * contrast, 4),          # paint x how much it catches the eye
        fill=round(fill, 4), lightness=round(L, 1), contrast=round(contrast, 3),
        direction=round(direction, 1), elongation=round(elongation, 3),
        roundness=round(roundness, 3), lacy=round(lacy, 3),
        complexity=round(float(motif.complexity), 3),
        palette=[([round(v, 1) for v in lab], round(share, 3))
                 for lab, share in motif_palette(motif.lab_pixels)],
    )
    return motif.stats


def palette_distance(pa, pb):
    """Mean Lab distance from each main colour to the nearest colour of the
    other palette, weighted by share, both ways."""
    def one_way(p, q):
        return sum(share * min(math.dist(c, d) for d, _ in q) for c, share in p)
    return 0.5 * (one_way(pa, pb) + one_way(pb, pa))


def pair_score(a, b):
    """0..100: how well two motifs go together, with its parts (each 0..1)."""
    sa, sb = measure(a), measure(b)
    big, small = (sa, sb) if sa['weight'] >= sb['weight'] else (sb, sa)
    ratio = small['weight'] / max(big['weight'], 1e-9)
    # size / weight contrast: best when the lighter one is 0.618 of the heavier
    contrast = math.exp(-(math.log(max(ratio, 1e-3) / GOLDEN) / 0.55) ** 2)
    # colour kinship: palettes close on the colour wheel and in lightness
    colour = math.exp(-palette_distance(sa['palette'], sb['palette']) / 28.0)
    # character kinship: both round or both angular, both solid or both lacy
    character = 1.0 - min(1.0, 0.6 * abs(sa['roundness'] - sb['roundness'])
                          + 0.8 * abs(sa['lacy'] - sb['lacy']))
    # complementary shapes: a long motif and a compact one fill gaps well
    shape = min(1.0, abs(sa['elongation'] - sb['elongation']) / 0.5)
    parts = dict(contrast=contrast, colour=colour, character=character, shape=shape)
    total = 100.0 * sum(PAIR_WEIGHTS[k] * v for k, v in parts.items())
    return round(total, 1), {k: round(v, 3) for k, v in parts.items()}


def role_order(motifs):
    """Motifs from most to least suited for the large role: visual weight and
    contrast count as much as complexity (each ranked 0..1 among the motifs)."""
    if len(motifs) < 2:
        return list(motifs)
    stats = [measure(m) for m in motifs]

    def rank(values):
        order = np.argsort(np.argsort(values))
        return order / max(1, len(values) - 1)
    weight = rank([s['weight'] for s in stats])
    contrast = rank([s['contrast'] for s in stats])
    complexity = rank([s['complexity'] for s in stats])
    value = 0.4 * weight + 0.2 * contrast + 0.4 * complexity
    return [motifs[i] for i in np.argsort(-value, kind='stable')]


def best_sets(motifs, size=4, count=3, table=None):
    """The motif sets (of up to `size`) with the highest mean pair score; each
    set starts from a different large motif and adds the best partners."""
    if len(motifs) < 2:
        return []
    table = table or {(a.index, b.index): pair_score(a, b)[0]
                      for a, b in itertools.combinations(motifs, 2)}
    get = lambda a, b: table.get((a.index, b.index), table.get((b.index, a.index), 0.0))
    found = []
    for lead in role_order(motifs):
        chosen = [lead]
        while len(chosen) < min(size, len(motifs)):
            rest = [m for m in motifs if m not in chosen]
            chosen.append(max(rest, key=lambda m: np.mean([get(m, c) for c in chosen])))
        mean = float(np.mean([get(x, y) for x, y in itertools.combinations(chosen, 2)]))
        key = frozenset(m.index for m in chosen)
        if key not in {f[2] for f in found}:
            found.append((round(mean, 1), chosen, key))
    found.sort(key=lambda f: -f[0])
    return [dict(score=s, ids=[m.index for m in c], lead=c[0].index) for s, c, _ in found[:count]]


def compatibility(motifs):
    """Everything the browser shows: per-motif numbers, the pair table,
    suggested sets and the motifs that do not fit the others."""
    for m in motifs:
        measure(m)
    pairs = {}
    for a, b in itertools.combinations(motifs, 2):
        score, parts = pair_score(a, b)
        pairs[(a.index, b.index)] = (score, parts)
    table = {k: v[0] for k, v in pairs.items()}
    misfits = []
    if len(motifs) >= 3:
        for m in motifs:
            mean = np.mean([s for (i, j), s in table.items() if m.index in (i, j)])
            if mean < MISFIT:
                misfits.append(dict(id=m.index, name=m.name, score=round(float(mean), 1)))
    order = role_order(motifs)
    return dict(
        motifs=[dict(id=m.index, name=m.name, **{k: v for k, v in m.stats.items()},
                     rank=order.index(m) + 1) for m in motifs],
        pairs=[dict(a=i, b=j, score=s, parts=p) for (i, j), (s, p) in pairs.items()],
        sets=best_sets(motifs, table=table),
        misfits=misfits,
        weights=PAIR_WEIGHTS,
    )


def partners(lead, motifs, count=5):
    """'This large motif goes best with these': the other motifs by pair score."""
    others = [m for m in motifs if m is not lead]
    scored = sorted(((pair_score(lead, m)[0], m) for m in others), key=lambda t: -t[0])
    return [dict(id=m.index, name=m.name, score=s) for s, m in scored[:count]]


# --------------------------------------------------------------------------
# Backgrounds from the motif palette
# --------------------------------------------------------------------------
def pick_backgrounds(motifs):
    lab = np.concatenate([m.lab_pixels for m in motifs])
    lightness = lab[:, 0]
    chroma = np.hypot(lab[:, 1], lab[:, 2])
    hue = math.degrees(math.atan2((np.sin(np.arctan2(lab[:, 2], lab[:, 1])) * chroma).sum(),
                                  (np.cos(np.arctan2(lab[:, 2], lab[:, 1])) * chroma).sum()))
    colourful = chroma.mean() > 8
    options = [
        ('light', (95.5, 5 if colourful else 2, hue if colourful else 85)),
        ('cream', (91.0, 11, 85)),
        ('muted', (80.0, 17, hue + 180) if colourful else (82.0, 8, 250)),
        ('mid', (62.0, 20, hue + 180) if colourful else (62.0, 8, 250)),
        ('deep', (30.0, 22, hue + 180) if colourful else (30.0, 10, 250)),
        ('dark', (15.0, 9, hue if colourful else 270)),
    ]
    ranked = []
    for name, (l, c, h) in options:
        rgb = lch_to_rgb(l, c, h)
        bg = rgb_to_lab(np.array(rgb, dtype=np.float64))
        # per motif: how much of its rim (mostly) and body melts into this colour
        lost = [0.7 * float(np.mean(np.linalg.norm(m.lab_edge - bg, axis=1) < 20))
                + 0.3 * float(np.mean(np.linalg.norm(m.lab_pixels - bg, axis=1) < 20))
                for m in motifs]
        ranked.append((max(lost), l, name, rgb))
    good = [r for r in ranked if r[0] < 0.35] or [min(ranked)]
    good.sort(key=lambda r: -r[1])          # light -> dark
    if len(good) > 3:                       # keep the widest range of moods
        good = [good[0], good[len(good) // 2], good[-1]]
    return [(name, rgb) for _, _, name, rgb in good]


def _wcag_lum(rgb):
    c = np.asarray(rgb, dtype=np.float64) / 255.0
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return c @ np.array([0.2126, 0.7152, 0.0722])


def _lab_to_rgb(lab):
    return lch_to_rgb(float(lab[0]), float(math.hypot(lab[1], lab[2])),
                      math.degrees(math.atan2(lab[2], lab[1])))


def suggest_backgrounds(motifs, count=5):
    """3-5 background colours worked out from the motifs' colours (Suggest button).

    k-means finds the main colours; candidates come from lightness contrast, a
    muted complementary hue, analogous / split-complementary / triadic hues and
    the motifs' own secondary colours made very pale or very dark. Each is scored
    by WCAG contrast and delta E against the motif colours; near-twins are dropped
    and at least one light and one dark colour is kept.
    """
    lab = np.concatenate([m.lab_pixels for m in motifs])
    if len(lab) > 8000:
        lab = lab[np.random.default_rng(0).choice(len(lab), 8000, replace=False)]
    k = min(5, len(np.unique(lab.round(0), axis=0)))
    centers = lab[np.random.default_rng(1).choice(len(lab), k, replace=False)]
    for _ in range(12):
        label = ((lab[:, None] - centers[None]) ** 2).sum(-1).argmin(1)
        centers = np.array([lab[label == i].mean(0) if (label == i).any() else centers[i]
                            for i in range(k)])
    label = ((lab[:, None] - centers[None]) ** 2).sum(-1).argmin(1)
    weight = np.bincount(label, minlength=k) / len(lab)
    order = weight.argsort()[::-1]
    centers, weight = centers[order], weight[order]
    chroma = np.hypot(centers[:, 1], centers[:, 2])
    hues = np.degrees(np.arctan2(centers[:, 2], centers[:, 1])) % 360
    main = next((i for i in range(k) if chroma[i] > 8), 0)
    hue = float(hues[main])
    light = float((centers[:, 0] * weight).sum()) < 62   # motifs mostly mid / dark
    l_bg, l_alt = (95.0, 20.0) if light else (20.0, 95.0)

    cands = [('Contrast', l_bg, 3, hue), ('Complementary', l_bg, 7, hue + 180),
             ('Complementary', l_alt, 8, hue + 180),
             ('Analogous', l_bg, 6, hue + 30), ('Analogous', l_bg, 6, hue - 30),
             ('Split-complementary', l_bg, 7, hue + 150), ('Split-complementary', l_bg, 7, hue + 210),
             ('Triadic', l_bg, 7, hue + 120), ('Triadic', l_bg, 7, hue + 240)]
    for i in range(1, k):   # the motifs' own secondary colours, much paler or darker
        for l in (l_bg, l_alt):
            cands.append(('From motifs', l, min(chroma[i] * 0.4, 8 if l > 60 else 14), hues[i]))

    motif_lum = np.array([_wcag_lum(_lab_to_rgb(c)) for c in centers])
    scored = []
    for name, l, c, h in cands:
        rgb = lch_to_rgb(l, c, h)
        bl = rgb_to_lab(np.array(rgb, dtype=np.float64))
        de = np.linalg.norm(centers - bl, axis=1)
        lb = _wcag_lum(rgb)
        wc = (np.maximum(lb, motif_lum) + 0.05) / (np.minimum(lb, motif_lum) + 0.05)
        score = (weight * np.minimum(wc, 7)).sum() + 0.6 * min(wc.min(), 4.5) \
            + 0.03 * (weight * np.minimum(de, 60)).sum() + 0.02 * min(de.min(), 30)
        scored.append((score, name, rgb, bl, float((weight * wc).sum())))
    scored.sort(key=lambda s: -s[0])
    out = []
    for s in scored:
        if all(np.linalg.norm(s[3] - o[3]) > 5 for o in out):
            out.append(s)
        if len(out) == count:
            break
    if len({o[3][0] > 60 for o in out}) == 1 and len(out) > 2:
        other = next((s for s in scored if (s[3][0] > 60) != (out[0][3][0] > 60)), None)
        if other:
            out[-1] = other
    return [dict(name=name, hex='#%02x%02x%02x' % rgb, contrast=round(wc, 1))
            for _, name, rgb, _, wc in out]


# --------------------------------------------------------------------------
# Mesh gradient background: soft blobs around the chosen background colour,
# placed on a torus so the gradient repeats seamlessly with the motifs
# --------------------------------------------------------------------------
MESH_FIELD_STEP = 16        # field is evaluated at 1/16 size, then upsampled
MESH_BASE_WEIGHT = 0.2      # how strongly the base tone shows between blobs
MESH_SPREAD = 20            # lightness swing of the deep / light blobs (Lab L)


def mesh_scene(background, seed):
    """Base tone (the background colour) plus a few rotated, elongated blobs."""
    rng = np.random.default_rng(seed)
    # work in CIE LCh so the swing looks equally strong on light and dark colours
    l0, a0, b0 = rgb_to_lab(np.array(background, dtype=np.float64))
    c0, h0 = math.hypot(a0, b0), math.degrees(math.atan2(b0, a0))
    spread = MESH_SPREAD
    mid = float(np.clip(l0, 5 + spread, 97 - spread))   # very light / dark: one side
    shift = rng.uniform(12, 25) * rng.choice([-1, 1])

    def tone(lightness, chroma, hue):
        return np.array(lch_to_rgb(lightness, chroma, hue), np.float32)

    blobs = []
    count = int(rng.integers(4, 7))
    for k in range(count):
        if k % 2 == 0:      # deep tone
            color = tone(mid - spread * rng.uniform(0.85, 1.0), c0 * 1.15 + 4, h0)
        else:               # light tone
            color = tone(mid + spread * rng.uniform(0.85, 1.0), c0 * 0.85 + 2, h0 + shift)
        major = rng.uniform(0.22, 0.42)
        # spread the blob centres over the tile, so no seed ends up flat
        cx, cy = (k + rng.uniform(0.2, 0.8)) / count, rng.random()
        blobs.append(dict(cx=cx, cy=cy, major=major,
                          minor=major * rng.uniform(0.4, 0.8), angle=rng.uniform(0, math.pi),
                          amp=rng.uniform(0.8, 1.0), color=color))
    return np.array(background, np.float32), blobs


def mesh_field(scene, x, y):
    """Colour field on the unit torus: every blob also counts from the 8 copies
    of the tile around it, so the field and its slope match across the edges."""
    base, blobs = scene
    wsum = np.full(x.shape, MESH_BASE_WEIGHT, np.float32)
    acc = wsum[..., None] * base
    for b in blobs:
        ca, sa = math.cos(b['angle']), math.sin(b['angle'])
        w = np.zeros(x.shape, np.float32)
        for ox in (-1, 0, 1):
            for oy in (-1, 0, 1):
                dx, dy = x - b['cx'] + ox, y - b['cy'] + oy
                u = (dx * ca + dy * sa) / b['major']
                v = (-dx * sa + dy * ca) / b['minor']
                w += np.exp(-0.5 * (u * u + v * v)).astype(np.float32)
        w *= b['amp']
        wsum += w
        acc += w[..., None] * b['color']
    return acc / wsum[..., None]


def mesh_background(background, seed, tile_px):
    scene = mesh_scene(background, seed)
    small = max(8, math.ceil(tile_px / MESH_FIELD_STEP))
    px, py = np.meshgrid((np.arange(small, dtype=np.float32) + 0.5) / small,
                         (np.arange(small, dtype=np.float32) + 0.5) / small)
    field = mesh_field(scene, px, py)
    rng = np.random.default_rng(seed + 1)
    out = np.empty((tile_px, tile_px, 3), np.uint8)
    for ch in range(3):
        full = ndimage.zoom(field[..., ch], tile_px / small, order=3,
                            mode='grid-wrap', grid_mode=True)[:tile_px, :tile_px]
        # dither before rounding to avoid 8-bit banding on long gradients
        noise = rng.random(full.shape, dtype=np.float32) - 0.5
        out[..., ch] = np.clip(np.rint(full + noise), 0, 255)
    return Image.fromarray(out, 'RGB')


# --------------------------------------------------------------------------
# Lines under the motifs: lattice frameworks, vines, ribbons. They are made of
# periodic curves (or drawn with their 8 neighbours), so they stay seamless.
# --------------------------------------------------------------------------
def stroke_paths(spec):
    """[(points N x 2 in tile units, width as a share of the tile, wrap)]."""
    kind, width = spec['kind'], spec.get('width', 0.0045)
    paths = []
    if kind == 'diamond':
        m = spec['m']
        for k in range(-m - 2, 2 * m + 2):
            c = (k + 0.5) / m
            paths.append((np.array([[-0.1, c + 0.1], [1.1, c - 1.1]]), width, False))
            paths.append((np.array([[-0.1, -0.1 - c], [1.1, 1.1 - c]]), width, False))
    elif kind == 'ogee':
        m, q = spec['m'], spec['q']
        y = np.linspace(-0.05, 1.05, 120 * q + 1)
        for j in range(-1, m + 2):
            for sign in (-1, 1):
                x = (j + sign * 0.5 * np.sin(2 * math.pi * q * y)) / m
                paths.append((np.stack([x, y], axis=1), width, False))
    elif kind == 'scale':
        m = spec['m']
        r = 0.5 / m
        t = np.linspace(0, math.pi, 48)
        for j in range(-2, 2 * m + 2):
            for i in range(-1, m + 2):
                cx, cy = (i + 0.5 * (j % 2)) / m, j * r
                paths.append((np.stack([cx + r * np.cos(t), cy + r * np.sin(t)], axis=1),
                              width, False))
    elif kind == 'lines':
        for y in spec['ys']:
            paths.append((np.array([[-0.1, y], [1.1, y]]), width, True))
    elif kind == 'vine':
        x = np.linspace(-0.05, 1.05, 400)
        for vine in spec['vines']:
            paths.append((np.stack([x, vine_y(vine, x)[0]], axis=1), width, True))
        t = np.linspace(0, 1, 20)[:, None]
        for x0, y0, x1, y1, x2, y2 in spec['branches']:
            a, b, c = np.array([x0, y0]), np.array([x1, y1]), np.array([x2, y2])
            curve = (1 - t) ** 2 * a + 2 * (1 - t) * t * b + t ** 2 * c
            paths.append((curve, width * 0.6, True))
    return paths


def render_strokes(canvas, spec, color):
    """Draw the lines antialiased (2x supersampling, or a soft blur at 4096 px)."""
    tile = canvas.width
    ss = 2 if tile <= 2048 else 1
    size, pad = tile * ss, 8 * ss
    mask = Image.new('L', (size + 2 * pad, size + 2 * pad), 0)
    draw = ImageDraw.Draw(mask)
    for points, width, wrap in stroke_paths(spec):
        w = max(1, round(width * size))
        for ox in ((-1, 0, 1) if wrap else (0,)):
            for oy in ((-1, 0, 1) if wrap else (0,)):
                p = (points + (ox, oy)) * size + pad
                lo, hi = p.min(axis=0) - w, p.max(axis=0) + w
                if hi[0] < 0 or hi[1] < 0 or lo[0] > size + 2 * pad or lo[1] > size + 2 * pad:
                    continue
                draw.line([tuple(v) for v in p], fill=255, width=w, joint='curve')
                if wrap:                        # round ends
                    for ex, ey in (p[0], p[-1]):
                        draw.ellipse((ex - w / 2, ey - w / 2, ex + w / 2, ey + w / 2), fill=255)
    if ss > 1:
        mask = mask.resize((tile + 16, tile + 16), Image.LANCZOS)
    else:
        mask = mask.filter(ImageFilter.GaussianBlur(0.9))
    mask = mask.crop((8, 8, 8 + tile, 8 + tile))
    canvas.paste(Image.new('RGB', canvas.size, tuple(color)), (0, 0), mask)


def stroke_color(background, motifs, kind):
    """Line colour: the hue of the motifs, clearly lighter / darker than the
    background (vines a bit stronger than frameworks)."""
    l0 = float(rgb_to_lab(np.array(background, dtype=np.float64))[0])
    lab = np.concatenate([m.lab_pixels for m in motifs]).mean(axis=0)
    chroma, hue = math.hypot(lab[1], lab[2]), math.degrees(math.atan2(lab[2], lab[1]))
    step = 36 if kind == 'vine' else 26
    lightness = l0 - step if l0 > 50 else l0 + step
    return lch_to_rgb(float(np.clip(lightness, 4, 97)), min(chroma * 0.8, 40), hue)


# --------------------------------------------------------------------------
# Collections: one hero print + coordinates / blenders in the same palette.
# The motif pieces reuse the layout builders; the geometric pieces (argyle,
# harlequin, chevron, stripe, gingham, spot) are drawn from palette colours.
# --------------------------------------------------------------------------
# hero layouts, one per collection in turn ("More" gives the next one)
HERO_KINDS = ('ogee', 'dense', 'halfdrop', 'diamond', 'scale', 'airy')
HERO_LABELS = {'ogee': 'ogee lattice', 'dense': 'allover', 'halfdrop': 'half drop',
               'diamond': 'diamond lattice', 'scale': 'scale lattice', 'airy': 'airy'}
# coordinates in turn: geometric / stripe / check piece of every collection
GEO_KINDS = ('argyle', 'harlequin', 'chevron')
STRIPE_KINDS = ('wide', 'ticking', 'awning')
CHECK_KINDS = ('gingham', 'spot')
# board order: hero (2 x 2), four 1 x 1 coordinates, trailing (4 x 1)
PIECES = ('hero', 'blender', 'geometric', 'stripe', 'check', 'trailing', 'lines', 'fills')
PIECE_LABELS = {'hero': 'Hero', 'blender': 'Blender', 'geometric': 'Geometric',
                'stripe': 'Stripe', 'check': 'Check', 'trailing': 'Trailing',
                'lines': 'Line art', 'fills': 'Fills only'}
BOARD_UNIT = 600            # px of one board cell in the saved collection board


def melts(motifs, rgb):
    """Worst share of a motif (mostly its rim) that melts into this colour."""
    bg = rgb_to_lab(np.array(rgb, dtype=np.float64))
    return max(0.7 * float(np.mean(np.linalg.norm(m.lab_edge - bg, axis=1) < 20))
               + 0.3 * float(np.mean(np.linalg.norm(m.lab_pixels - bg, axis=1) < 20))
               for m in motifs)


def lab_to_lch(lab):
    return (float(lab[0]), float(math.hypot(lab[1], lab[2])),
            float(math.degrees(math.atan2(lab[2], lab[1])) % 360))


def hue_gap(a, b):
    return abs((a - b + 180) % 360 - 180)


def collection_palette(motifs, backgrounds):
    """Five colours every piece of the collection is made from:
    light (ground of the blenders), tint (ground of the hero, a soft tone of
    the main colour), main, dark and accent - the motifs' own inks."""
    rng = np.random.default_rng(7)
    # every motif counts the same, however large it is drawn
    lab = np.concatenate([m.lab_pixels[rng.choice(len(m.lab_pixels), 1500)]
                          for m in motifs])
    k = min(6, len(lab))
    centres = lab[np.argsort(lab[:, 0])[np.linspace(0, len(lab) - 1, k).astype(int)]]
    for _ in range(14):                                 # small k-means in Lab
        label = np.argmin(((lab[:, None, :] - centres[None]) ** 2).sum(-1), axis=1)
        centres = np.array([lab[label == i].mean(axis=0) if (label == i).any()
                            else centres[i] for i in range(k)])
    weight = np.bincount(label, minlength=k) / len(lab)
    inks = [(w, lab_to_lch(c)) for w, c in zip(weight, centres) if w >= 0.03] \
        or [(1.0, lab_to_lch(lab.mean(axis=0)))]
    middle = [ink for ink in inks if 28 <= ink[1][0] <= 82 and ink[1][1] >= 6] or inks
    # main: the strongest hue family (several greens of a leaf count together)
    family = lambda c: sum(w for w, o in inks if o[1] >= 6 and hue_gap(o[2], c[2]) < 35)
    main = max(middle, key=lambda ink: (family(ink[1]), ink[0]))[1]
    # dark: a deep tone of the main hue family (dark green leaves, not brown berries)
    kin = [ink[1] for ink in inks if hue_gap(ink[1][2], main[2]) < 35] or [main]
    darkest = min(kin, key=lambda c: c[0])
    dark = (max(14.0, min(darkest[0], main[0] - 30)), min(max(darkest[1], 12.0), 28.0),
            main[2])
    others = [ink[1] for ink in inks if ink[1][1] > 18 and hue_gap(ink[1][2], main[2]) > 40]
    if others:
        accent = max(others, key=lambda c: c[1])
    else:                       # one-colour motifs: a deeper, warmer tone of main
        accent = (max(25.0, main[0] - 18), max(main[1], 30.0), (main[2] + 25) % 360)
    # light: a warm cream, unless the motifs melt into it
    light = lch_to_rgb(93, 9, 88)
    if melts(motifs, light) >= 0.35:
        light = backgrounds[0][1]
    # hero ground: a soft tone of the main colour that the motifs still read on
    tint = None
    for l in (74, 66, 82, 58, 88):
        rgb = lch_to_rgb(l, min(main[1] * 0.45, 16), main[2])
        if melts(motifs, rgb) < 0.35:
            tint = rgb
            break
    if tint is None:
        tint = backgrounds[len(backgrounds) // 2][1] if len(backgrounds) > 1 \
            else lch_to_rgb(70, min(main[1] * 0.45, 16), main[2])
    return dict(light=tuple(light), tint=tuple(tint), main=lch_to_rgb(*main),
                dark=lch_to_rgb(*dark), accent=lch_to_rgb(*accent))


def mix(a, b, t):
    return tuple(int(round(x + (y - x) * t)) for x, y in zip(a, b))


def geo_spec(piece, kind, palette, scale=1.0):
    """A geometric coordinate: integer repeats per tile, so it is seamless.
    m: cells across the tile, n: cells down; colours from the palette."""
    p = palette
    s = lambda count: max(2, int(round(count / scale)))
    if kind == 'argyle':                # harlequin diamonds + thin overstripes
        m = s(4)
        return dict(kind=kind, m=m, n=round(m * 1.6), colors=[p['dark'], p['tint']],
                    line=p['light'], width=0.05)
    if kind == 'harlequin':
        m = s(4)
        return dict(kind=kind, m=m, n=round(m * 1.4), colors=[p['main'], p['light']])
    if kind == 'chevron':
        m = s(4)
        return dict(kind=kind, m=m, n=m, colors=[p['main'], p['light']])
    if kind == 'wide':                  # broad stripe + narrow light stripe
        return dict(kind='stripe', m=s(10), n=1, bands=[(0.74, p['main']), (0.26, p['light'])])
    if kind == 'ticking':               # light ground, a dark stripe with pinstripes
        return dict(kind='stripe', m=s(8), n=1,
                    bands=[(0.46, p['light']), (0.08, p['dark']), (0.06, p['light']),
                           (0.26, p['dark']), (0.06, p['light']), (0.08, p['dark'])])
    if kind == 'awning':                # equal stripes + an accent pinstripe
        return dict(kind='stripe', m=s(6), n=1,
                    bands=[(0.44, p['tint']), (0.06, p['light']), (0.44, p['main']),
                           (0.06, p['accent'])])
    if kind == 'gingham':
        m = s(8)
        return dict(kind=kind, m=m, n=m,
                    colors=[p['light'], mix(p['light'], p['main'], 0.5), p['main']])
    m = s(7)                            # spot: half-drop dots
    return dict(kind='spot', m=m, n=m, colors=[p['light'], p['accent']], radius=0.16)


def geo_cell(spec, cw, ch):
    """One repeat cell as an RGB array (cw x ch px, already antialiased)."""
    ss = 4 if cw * ch < 250000 else 2
    w, h = cw * ss, ch * ss
    u = (np.arange(w, dtype=np.float32) + 0.5) / w
    v = (np.arange(h, dtype=np.float32) + 0.5) / h
    U, V = np.meshgrid(u, v)
    kind = spec['kind']
    if kind == 'stripe':
        edges = np.cumsum([f for f, _ in spec['bands']])
        edges = edges / edges[-1]
        index = np.searchsorted(edges, U, side='right').clip(0, len(edges) - 1)
        colors = [c for _, c in spec['bands']]
    elif kind in ('argyle', 'harlequin'):
        index = ((np.abs(U - 0.5) + np.abs(V - 0.5)) >= 0.5).astype(int)
        colors = list(spec['colors'])
        if kind == 'argyle':            # lines along the cell diagonals
            t, r = np.abs(U - V), np.abs(U + V - 1)
            dt, dr = np.minimum(t, 1 - t), np.minimum(r, 1 - r)
            px = w * h / math.hypot(w, h)
            line = np.minimum(dt, dr) * px < spec['width'] * w / 2
            index = np.where(line, 2, index)
            colors.append(spec['line'])
    elif kind == 'chevron':
        index = (np.floor((V + 0.5 * np.abs(2 * U - 1)) * 2) % 2).astype(int)
        colors = list(spec['colors'])
    elif kind == 'gingham':
        index = (U < 0.5).astype(int) + (V < 0.5).astype(int)
        colors = list(spec['colors'])
    else:                               # spot: one dot in the middle, one on the corners
        r = spec['radius']
        d = np.minimum(np.hypot(U - 0.5, V - 0.5),
                       np.hypot(np.minimum(U, 1 - U), np.minimum(V, 1 - V)))
        index = (d < r).astype(int)
        colors = list(spec['colors'])
    rgb = np.array(colors, dtype=np.uint8)[index]
    return np.asarray(Image.fromarray(rgb, 'RGB').resize((cw, ch), Image.BOX))


def render_geo(spec, width):
    m, n = spec['m'], spec['n']
    cw, ch = math.ceil(width / m), math.ceil(width / n)
    if spec['kind'] == 'stripe':        # every row is the same
        ch = max(4, min(ch, 32))
    cell = geo_cell(spec, cw, ch)
    rows = n if spec['kind'] != 'stripe' else math.ceil(width / ch)
    image = Image.fromarray(np.tile(cell, (rows, m, 1)), 'RGB')
    return image.resize((width, width), Image.LANCZOS) if image.size != (width, width) \
        else image


def collection_board(previews, palette, unit=BOARD_UNIT, gap=10):
    """The whole collection on one sheet: hero 2 x 2, four coordinates,
    trailing across the bottom, palette chips below (like a design board)."""
    places = {'hero': (0, 0, 2, 2), 'blender': (2, 0, 1, 1), 'geometric': (3, 0, 1, 1),
              'stripe': (2, 1, 1, 1), 'check': (3, 1, 1, 1), 'trailing': (0, 2, 4, 1),
              'lines': (0, 3, 2, 1), 'fills': (2, 3, 2, 1)}
    chip = unit // 4
    width = 4 * unit + 5 * gap
    board_rows = 4 if 'lines' in previews or 'fills' in previews else 3
    sheet = Image.new('RGB', (width, board_rows * unit + (board_rows + 1) * gap + chip + gap),
                      (250, 248, 244))
    for piece, tile in previews.items():
        c, r, cols, rows = places[piece]
        small = tile.resize((unit, unit), Image.LANCZOS)
        area = Image.new('RGB', (cols * unit + (cols - 1) * gap, rows * unit + (rows - 1) * gap))
        for y in range(0, area.height, unit):
            for x in range(0, area.width, unit):
                area.paste(small, (x, y))
        sheet.paste(area, (gap + c * (unit + gap), gap + r * (unit + gap)))
    draw = ImageDraw.Draw(sheet)
    y = board_rows * unit + (board_rows + 1) * gap
    for i, name in enumerate(('light', 'tint', 'main', 'dark', 'accent')):
        x = gap + i * (chip + gap)
        draw.rounded_rectangle((x, y, x + chip, y + chip), radius=chip // 6,
                               fill=tuple(palette[name]), outline=(205, 199, 189))
    return sheet


# --------------------------------------------------------------------------
# Rendering
# --------------------------------------------------------------------------
def render_tile(items, motifs_by_index, background, tile_px, mesh=None, strokes=None,
                stroke_rgb=None):
    if background is None:              # motifs only, on a transparent tile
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


# --------------------------------------------------------------------------
# Mosaic tilings: fold the plane into one mirror cell, sample the source there
# --------------------------------------------------------------------------
def fold(name, x, y):
    """Map tiling coordinates to the fundamental (mirror) cell."""
    if name in ('mirror', 'square'):
        x, y = np.mod(x, 2.0), np.mod(y, 2.0)
        x, y = np.where(x > 1, 2 - x, x), np.where(y > 1, 2 - y, y)
        if name == 'square':
            x, y = np.maximum(x, y), np.minimum(x, y)
        return x, y
    if name == 'hexagon':
        x, y = np.mod(x, 1.0), np.mod(y, SQRT3)
        best = np.full(x.shape, np.inf)
        dx, dy = np.zeros_like(x), np.zeros_like(y)
        for cx, cy in ((0, 0), (1, 0), (0, SQRT3), (1, SQRT3), (0.5, SQRT3 / 2)):
            d = (x - cx) ** 2 + (y - cy) ** 2
            near = d < best
            best = np.where(near, d, best)
            dx, dy = np.where(near, x - cx, dx), np.where(near, y - cy, dy)
        radius = np.hypot(dx, dy)
        theta = np.mod(np.arctan2(dy, dx), math.pi / 3)
        theta = np.where(theta > math.pi / 6, math.pi / 3 - theta, theta)
        return radius * np.cos(theta), radius * np.sin(theta)
    # triangle: reflect across the three sides until the point is inside
    x, y = np.mod(x, 3.0), np.mod(y, SQRT3)
    sides = ((0.0, 0.0, 0.0, 1.0), (0.0, 0.0, SQRT3 / 2, -0.5), (1.0, 0.0, -SQRT3 / 2, -0.5))
    for _ in range(14):
        for px, py, nx, ny in sides:
            d = np.minimum((x - px) * nx + (y - py) * ny, 0.0)
            x, y = x - 2 * d * nx, y - 2 * d * ny
    return x, y


def tiling_size(name, width):
    period_x, period_y, _ = TILINGS[name]
    return width, max(1, round(width * period_y / period_x))


def tiling_coords(tiling, width, height, row0, row1):
    """Source coordinates (in source tile units) for output rows row0..row1."""
    period_x, period_y, unit = TILINGS[tiling['name']]
    u = ((np.arange(width, dtype=np.float32) + 0.5) / width * period_x)[None, :]
    v = ((np.arange(row0, row1, dtype=np.float32) + 0.5) / height * period_y)[:, None]
    fx, fy = fold(tiling['name'], u + 0 * v, v + 0 * u)
    c, s = math.cos(math.radians(tiling['angle'])), math.sin(math.radians(tiling['angle']))
    return (tiling['ox'] + (fx * c - fy * s) * unit,
            tiling['oy'] + (fx * s + fy * c) * unit)


def tile_image(source, tiling, width):
    """Build the seamless mosaic tile from a seamless square source image."""
    width, height = tiling_size(tiling['name'], width)
    pixels = np.asarray(source)
    res = pixels.shape[0]
    bands = pixels.shape[2]
    out = np.empty((height, width, bands), np.uint8)
    for row0 in range(0, height, 256):
        row1 = min(height, row0 + 256)
        sx, sy = tiling_coords(tiling, width, height, row0, row1)
        coords = [sy * res - 0.5, sx * res - 0.5]
        for ch in range(bands):
            out[row0:row1, :, ch] = ndimage.map_coordinates(
                pixels[..., ch], coords, order=1, mode='grid-wrap')
    return Image.fromarray(out, 'RGBA' if bands == 4 else 'RGB')


def tile_mask(occupied, tiling):
    period_x, _, unit = TILINGS[tiling['name']]
    width, height = tiling_size(tiling['name'], max(8, round(GRID * period_x * unit)))
    sx, sy = tiling_coords(tiling, width, height, 0, height)
    return occupied[np.floor(sy * GRID).astype(int) % GRID,
                    np.floor(sx * GRID).astype(int) % GRID]


def score_mosaic(mask):
    """Mirrors cut motifs: reject slivers, holes and uneven density."""
    coverage = max(float(mask.mean()), 1e-6)
    hole = 2 * free_distance(mask).max() / GRID
    blur = ndimage.gaussian_filter(mask.astype(np.float64), GRID * 0.11, mode='wrap')
    labels, count = ndimage.label(np.tile(mask, (2, 2)))
    slivers = 0.0
    if count:
        sizes = ndimage.sum(np.ones_like(labels), labels, range(1, count + 1))
        edge = set(np.unique(np.concatenate([labels[0], labels[-1], labels[:, 0],
                                             labels[:, -1]])))
        inner = [sizes[i] for i in range(count) if (i + 1) not in edge]
        if inner:
            slivers = float(np.mean(np.array(inner) < 28))
    bad = dict(slivers=np.clip(slivers / 0.35, 0, 1.5),
               holes=np.clip((hole - 0.12) / 0.12, 0, 1.5),
               density=np.clip(blur.std() / coverage / 0.36, 0, 1.5),
               coverage=np.clip(abs(coverage - 0.5) / 0.3, 0, 1.5))
    total = 100.0 - sum(MOSAIC_WEIGHTS[k] * float(v) for k, v in bad.items())
    return max(0.0, total), {k: round(float(v), 3) for k, v in bad.items()}


# --------------------------------------------------------------------------
# The math behind a result, as short text lines shown under its preview
# --------------------------------------------------------------------------
SCATTER_STYLES = ('dense', 'airy', 'packed', 'spaced', 'tossed', 'oneway', 'twoway', 'symmetry',
                  'mirror', 'mosaic')
ROLE_NAMES = (('hero', 'large'), ('medium', 'medium'), ('filler', 'small'))
SYMMETRY_TEXT = {'pinwheel': 'four quarter-turns about the tile centre (p4)',
                 'halfturn': 'half-turn (p2)', 'mirror': 'two mirrors (pmm)',
                 'rosette': 'quarter-turns and mirrors (p4m)',
                 'twoway': 'every other copy turned upside down'}


def _angles(items):
    angles = sorted({((int(round(it['angle'])) + 180) % 360) - 180 for it in items})
    mirrored = sum(1 for it in items if it['flip']) / len(items)
    if angles == [0]:
        text = 'all upright (0°)'
    elif max(abs(a) for a in angles) <= 15:
        text = f'tilt {angles[0]}° to {angles[-1]}°'
    else:
        text = f'{len(angles)} different angles'
    return f'Angles: {text}; mirrored {round(100 * mirrored)}%'


def _sizes(items):
    parts, previous = [], None
    for role, name in ROLE_NAMES:
        sizes = sorted(it['size'] for it in items if it['role'] == role)
        if not sizes:
            continue
        median = sizes[len(sizes) // 2]
        ratio = f' (x{median / previous:.2f})' if previous else ''
        parts.append(f'{name} {median:.2f}{ratio}')
        previous = median
    return 'Sizes (share of the tile side): ' + ', '.join(parts)


def _placement(result):
    style, math_ = result['style'], result.get('math') or {}
    rule, kind = math_.get('rule'), result.get('kind')
    if rule in ('fractal', 'ladder'):
        sizes = ' > '.join(f'{s:.2f}' for s in math_['sizes'])
        counts = ' / '.join(str(c) for c in math_['counts'])
        name, paint = (('Fractal', ', equal paint on every size') if rule == 'fractal'
                       else ('Golden ladder', ''))
        return (f"{name}: sizes {sizes}, each x{math_['ratio']} (golden ratio); copies {counts} "
                f"(x{math_['growth']} per size{paint}); "
                f'largest by the R2 quasi-random sequence (step {R2[0]:.3f}, {R2[1]:.3f}), '
                'smaller ones into the widest gaps'
                + (f"; {math_['closed']} more of the smallest size close the last holes"
                   if math_.get('closed') else ''))
    if style == 'symmetry' and kind in WALLPAPER:
        return (f'Wallpaper group {kind}: {WALLPAPER_TEXT[kind]}; every placement repeated '
                f'{len(WALLPAPER[kind])} times on the tile; large by best of 60 spots, '
                'medium into the widest gaps, small into the holes, each with all its copies')
    if rule == 'scatter':
        hole = STYLES.get(style, STYLES['dense'])['hole'] * 0.75
        sizes = ('sizes large, x0.618, x0.382 (golden ratio)' if math_['sizes'] == 'golden'
                 else 'sizes large, x0.63, x0.28')
        heroes = ('large on a Fibonacci lattice (x step 0.618, y step 1/n)'
                  if math_['heroes'] == 'golden'
                  else 'large by best of 60 random spots (farthest from the others)')
        small = {'ring': 'small first around every large one, turning by the golden angle '
                         '137.5°',
                 'blue': 'small first by blue noise (no two closer than 1.6 x their size)',
                 'holes': 'small'}[math_['small']]
        return (f'Placement: {sizes}; {heroes}; medium into the widest gaps; {small} '
                f'into every hole wider than {round(100 * hole, 1)}% of the tile')
    if style == 'symmetry' and kind in SYMMETRY_TEXT:
        return (f'Symmetry: {SYMMETRY_TEXT[kind]}; large by best of 60 spots, medium into '
                'the widest gaps, small into the holes, each with all its copies')
    if style == 'mosaic' and kind:
        return (f'Kaleidoscope ({kind}): a piece of a Dense scatter mirrored over the plane, '
                f"turned {(result.get('tiling') or {}).get('angle', 0)}°")
    if style in SCATTER_STYLES:
        hole = STYLES.get(style, STYLES['dense'])['hole'] * 0.75
        return ('Placement: large by best of 60 random spots (farthest from the others); '
                'medium into the widest gaps; small into every hole wider than '
                f'{round(100 * hole, 1)}% of the tile')
    if rule == 'grid':
        kind = {'halfdrop': 'half drop (every other column down by half a step)',
                'brick': 'half brick (every other row across by half a step)',
                'straight': 'full drop (straight rows and columns)',
                'mirror': 'full drop, mirrored in 2 x 2 blocks'}[math_['kind']]
        return (f"Lattice: {kind}; {math_['cells']} x {math_['cells']} cells, step "
                f"{math_['step']:.3f} of the tile; {math_['mains']} main motifs in turn, same "
                'painted area each' + (f"; a small motif in every gap ({math_['accents']} kinds)"
                                       if math_['accents'] else ''))
    if rule in ('diagonal', 'columns'):
        line = (f"Lattice: {math_['columns']} columns x {math_['rows']} rows, steps "
                f"{1 / math_['columns']:.3f} x {1 / math_['rows']:.3f} of the tile; every "
                f"next column {math_['drop']:.3f} of the tile down")
        if rule == 'diagonal':
            line += f"; motifs turn by {math_['turn']} per column"
        if math_.get('mirror'):
            line += f"; every other {math_['mirror']} mirrored"
        return line + f"; motif size {math_['size']:.2f}"
    if rule == 'framework':
        return (f"Framework: {math_['kind']}, {math_['m']} across; one motif in each of "
                f"{math_['cells']} cells" + (f", {math_['accents']} accents on the crossings"
                                             if math_['accents'] else ''))
    if rule == 'stripe':
        counts = ' / '.join(str(c) for c in math_['counts'])
        return (f"Stripes: {math_['bands']} bands ({math_['accents']} narrow accent bands); "
                f'motifs per band {counts}; '
                + ('one motif per band' if math_['single'] else 'motifs mixed in every band'))
    if style == 'trailing':
        return 'Trailing: wavy vines (two sine waves each) across the tile, motifs along them'
    if style == 'morris':
        return ('Morris: mirrored in pairs; large motifs on the bends of an invisible meander, '
                'medium along it, small into the gaps')
    if style == 'botanical':
        return 'Botanical: every motif grows out of the stem end of one placed before'
    if style == 'border':
        return 'Border: a band along one edge, repeated left-right' if kind == 'border' \
            else 'Placement: one engineered bouquet, large in the middle'
    if style == 'medallion':
        return f'Medallion: radial symmetry about the centre ({KIND_LABELS.get(kind, kind)})'
    return 'Placement: ordered lattice, positions set by the repeat'


def _score(result):
    detail = result.get('detail') or {}
    weights = MOSAIC_WEIGHTS if result.get('tiling') else WEIGHTS
    lost = sorted(((weights.get(k, 0) * v, k) for k, v in detail.items()), reverse=True)
    lost = [f'{name} {points:.1f}' for points, name in lost if points >= 0.5][:4]
    text = f"Score {result['score']:.0f} = 100" + ''.join(f' - {part}' for part in lost)
    if result.get('improved') is not None and round(result['improved']) < round(result['score']):
        text += f" (improved from {result['improved']:.0f})"
    return text


def describe(result, motifs_by_index):
    """Lines of plain text: what was placed, by which rule, and why the score."""
    items = result['items']
    if not items:
        return []
    kind = result.get('kind')
    label = LAYOUTS.get(result['style'], result['style'])
    if kind:
        label += f' / {KIND_LABELS.get(kind, kind)}'
    paint = sum(it['area'] for it in items)
    count = Counter(it['motif'] for it in items)
    top = max(count.values()) / len(items)
    names = ', '.join(f'{motifs_by_index[i].name} x{n}' for i, n in count.most_common())
    return [
        f'{label}: {len(items)} copies, paint {round(100 * paint)}% of the tile',
        f'Motifs: {names}; most frequent {round(100 * top)}%',
        _sizes(items),
        _angles(items),
        _placement(result),
        _score(result),
    ]


def render_result(result, motifs_by_index, width):
    if result.get('geo'):
        return render_geo(result['geo'], width)
    tiling = result.get('tiling')
    if not tiling:
        return render_tile(result['items'], motifs_by_index, result['background'], width,
                           result.get('mesh'), result.get('strokes'),
                           result.get('stroke_color'))
    period_x, _, unit = TILINGS[tiling['name']]
    res = min(TILE_PX, round(width / (period_x * unit)))
    source = render_tile(result['items'], motifs_by_index, result['background'], res,
                         result.get('mesh'))
    return tile_image(source, tiling, width)


# --------------------------------------------------------------------------
# SVG export: the same tile as vectors. An SVG motif is copied in as vectors
# (defined once, placed with <use>), a PNG motif as an embedded image. Copies
# that cross an edge are repeated on the opposite side and everything is
# clipped to the tile, so the repeat is seamless like the PNG.
# --------------------------------------------------------------------------
SVG_NS = 'http://www.w3.org/2000/svg'
XLINK_NS = 'http://www.w3.org/1999/xlink'
XML_NS = 'http://www.w3.org/XML/1998/namespace'
SVG_SKIP = ('metadata', 'title', 'desc', 'script')
SVG_ROOT_SKIP = ('width', 'height', 'viewBox', 'x', 'y', 'version', 'id', 'style',
                 'preserveAspectRatio', 'baseProfile', 'enable-background')
SVG_MESH_PX = 2048          # a mesh background is a smooth image: this is plenty
SVG_DPI = 300               # print size of the SVG = the 300 dpi PNG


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


EXPORT_SCALES = (1 / 3, 0.5, 1.0, 2.0)    # Save at another scale (zoom bar)
AUTO_SKIP = ('border', 'medallion')       # Auto: allover patterns only
AUTO_SETS = 5                             # Auto "Best sets": how many sets
AUTO_POOL = 40                            # ... chosen among this many motifs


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


def render_svg_result(result, motifs_by_index, tile=TILE_PX, scale=1.0):
    """The tile as an SVG document (text) + how many motifs stayed vectors.
    scale: see scale_plan (the tile repeated n x n, or a larger print)."""
    defs, body, vector = [], [], [0, 0]
    width = height = tile
    if result.get('geo'):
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
        if result['background'] is None:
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
                ids[motif.index] = f'm{motif.index}_'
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
                    uses.append((y if item.get('zy') else 0, x if item.get('zy') else 0,
                                 len(uses), f'<use xlink:href="#{ids[motif.index]}" transform="'
                                f'translate({num(x)} {num(y)}){turn} '
                                f'scale({"-" if item["flip"] else ""}{s:.6g} {s:.6g}) '
                                f'translate({num(-w0 / 2)} {num(-h0 / 2)})"/>'))
        # Diagonal (zy): every copy in order of its height, lower on top
        body.extend(u[3] for u in sorted(uses))
    copies, size = scale_plan(result, scale)
    mm = lambda px: num(px / SVG_DPI * 25.4 * size)
    content = f'<g id="pc_one" clip-path="url(#pc_tile)">\n' + '\n'.join(body) + '\n</g>'
    content += ''.join(f'\n<use xlink:href="#pc_one" transform="translate({c * width} {r * height})"/>'
                       for r in range(copies) for c in range(copies) if r or c)
    full_w, full_h = width * copies, height * copies
    svg = (f'<?xml version="1.0" encoding="UTF-8"?>\n'
           f'<svg xmlns="{SVG_NS}" xmlns:xlink="{XLINK_NS}" version="1.1" '
           f'width="{mm(width)}mm" height="{mm(height)}mm" viewBox="0 0 {full_w} {full_h}">\n'
           f'<defs><clipPath id="pc_tile"><rect width="{width}" height="{height}"/></clipPath>\n'
           + '\n'.join(defs) + '</defs>\n' + content + '\n</svg>\n')
    return svg, vector


# --------------------------------------------------------------------------
# Composer: candidates -> score -> best six
# --------------------------------------------------------------------------
class Composer:
    def __init__(self, root):
        self.root = root
        self.motifs = scan_folder(root)
        self.by_index = {m.index: m for m in self.motifs}
        self.results = {}
        self.counter = 0
        self.collections = {}
        self.collection_count = 0
        self.lock = threading.Lock()
        self.settings_path = root / OUTPUT_DIR / SETTINGS_FILE
        try:
            saved = json.loads(self.settings_path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            saved = {}
        for motif in self.motifs:
            entry = saved.get(motif.key, '')
            # old files: just the mode; now {"mode": ..., "size": ...} when sized
            mode = entry.get('mode', '') if isinstance(entry, dict) else entry
            motif.mode = mode if mode in MOTIF_MODES else ''
            try:
                size = float(entry.get('size', 1.0)) if isinstance(entry, dict) else 1.0
            except (TypeError, ValueError):
                size = 1.0
            motif.size = min(MOTIF_SIZES, key=lambda v: abs(v - size))
        self.marks_path = root / OUTPUT_DIR / MARKS_FILE
        try:
            self.marks = json.loads(self.marks_path.read_text(encoding='utf-8'))['patterns']
        except (OSError, ValueError, KeyError, TypeError):
            self.marks = []
        self.export_folder = None

    def add_new_files(self):
        """Motif files that appeared in the folder since start (website uploads)
        join the list with new numbers; the old motifs and results stay."""
        known = {m.path for m in self.motifs}
        start = max(self.by_index, default=-1) + 1
        for path in [m.path for m in scan_folder(self.root) if m.path not in known]:
            motif = Motif(start, path, self.root)
            self.motifs.append(motif)
            self.by_index[motif.index] = motif
            start += 1

    def write_settings(self):
        self.settings_path.parent.mkdir(parents=True, exist_ok=True)
        data = {}
        for m in self.motifs:
            if m.size != 1.0:
                data[m.key] = dict(mode=m.mode, size=m.size)
            elif m.mode:
                data[m.key] = m.mode
        self.settings_path.write_text(json.dumps(data, indent=1, ensure_ascii=False),
                                      encoding='utf-8')

    def set_mode(self, index, mode):
        """Remember a per-motif setting (upright-only / tucked end)."""
        if mode not in MOTIF_MODES:
            raise ValueError(f'unknown motif mode: {mode}')
        self.by_index[index].mode = mode
        self.write_settings()
        return mode

    def set_size(self, index, size):
        """Remember a per-motif size factor (one of MOTIF_SIZES)."""
        size = min(MOTIF_SIZES, key=lambda v: abs(v - float(size)))
        self.by_index[index].size = size
        self.write_settings()
        return size

    def fit(self, indices):
        """The Fit table: the selected motifs' pair scores, or with one motif
        picked, its best partners among the motifs of its folder."""
        chosen = [self.by_index[i] for i in indices]
        if len(chosen) == 1:
            lead = chosen[0]
            group = [m for m in self.motifs if m.group == lead.group][:40]
            if lead not in group:
                group.append(lead)
            for m in group:
                m.load()
            return dict(lead=lead.index, partners=partners(lead, group, 6))
        if len(chosen) < 2:
            raise ValueError('Pick one motif (its best partners) or several (how they fit).')
        for m in chosen:
            m.load()
        return compatibility(chosen)

    def compose(self, indices, style_name, scale=1.0, rotation='auto', bg='flat', gap=0.0,
                colors=(), density=0.0, drop=0.4, mirror='motif', stem=None,
                medallion='single', layer=''):
        global spacing
        spacing = float(np.clip(gap, *SPACING_RANGE))
        motifs = []
        for i in indices:
            motif = self.by_index[i]
            try:
                motif.load()
                motifs.append(motif)
            except Exception as error:
                print(f'  skipped {motif.path.name}: {error}')
        if not motifs:
            raise ValueError('No usable motifs selected.')
        if style_name == 'collection':
            return self.collection(motifs, scale, rotation, bg)
        if style_name not in LAYOUTS:
            raise ValueError(f'unknown layout: {style_name}')
        roles = assign_roles(motifs)
        started = time.time()
        # (score, detail, items, tiling or None, label or None, extra)
        scored = []
        # One-way / Two-way: motifs face up ('straight' = not tilted, but Two-way
        # still turns every other copy upside down; 'off' = nothing ever turned)
        upright = {'tilt': 'tilt', 'off': 'off'}.get(rotation, 'straight')
        new_rng = lambda: random.Random(random.getrandbits(48))

        def run(layout, kind=None):
            score, detail = score_layout(layout, self.by_index)
            return (score, detail, layout.items, None, kind,
                    dict(strokes=layout.strokes, repeat=layout.repeat, note=layout.note,
                         math=layout.math, layout=layout))

        def best_of_each(groups):
            # winner of every kind first, then the runners-up
            for place in (0, 1, 2):
                scored.extend(sorted((g[place] for g in groups if len(g) > place),
                                     key=lambda c: -c[0]))

        def kinds(makers, count):
            best_of_each([sorted((run(make(new_rng()), kind) for _ in range(count)),
                                 key=lambda c: -c[0]) for kind, make in makers])

        def plain(make, count=CANDIDATES):
            scored.extend(sorted((run(make(new_rng())) for _ in range(count)),
                                 key=lambda c: -c[0]))

        def scatter(style, symmetry=None, rot=rotation):
            return lambda rng: build_scatter(roles, style, rng, symmetry, scale, rot)

        def grid(kind=None):
            return lambda rng: build_grid(roles, rng, scale, rotation, kind)

        if style_name == 'mosaic':
            sources = []
            for _ in range(CANDIDATES // 2):
                layout = build_scatter(roles, 'dense', new_rng(), None, scale, rotation)
                sources.append((score_layout(layout, self.by_index)[0], layout))
            sources.sort(key=lambda c: -c[0])
            groups = []
            for name in TILINGS:
                group = []
                for _ in range(16):
                    layout = random.choice(sources[:4])[1]
                    tiling = dict(name=name, ox=random.random(), oy=random.random(),
                                  angle=0 if rotation == 'off' else
                                  random.choice((0, 0, 15, 30, 45, 60, 75)))
                    score, detail = score_mosaic(tile_mask(layout.occupied, tiling))
                    group.append((score, detail, layout.items, tiling, name,
                                  dict(note=layout.note)))
                groups.append(sorted(group, key=lambda c: -c[0]))
            best_of_each(groups)
        elif style_name == 'symmetry':
            # wallpaper groups: WALLPAPER_SHOWN of them per Compose, More the next ones
            names = list(WALLPAPER)
            self.wallpaper_turn = getattr(self, 'wallpaper_turn', -WALLPAPER_SHOWN) \
                + WALLPAPER_SHOWN
            shown = [names[(self.wallpaper_turn + k) % len(names)]
                     for k in range(WALLPAPER_SHOWN)]
            kinds([(name, scatter('dense', name)) for name in shown],
                  max(4, CANDIDATES // WALLPAPER_SHOWN))
        elif style_name in ('dense', 'airy', 'packed', 'spaced') and len(motifs) <= 2 \
                and not any(m.tuck for m in motifs):
            # one or two motifs: the hierarchy can only come from size, so the
            # sizes go down a golden-ratio ladder instead of three loose roles
            plain(lambda rng: build_ladder(motifs, style_name, rng, scale, rotation),
                  CANDIDATES // 2)
        elif style_name in ('dense', 'airy', 'packed', 'spaced'):
            plain(scatter(style_name))
        elif style_name == 'fractal':
            plain(lambda rng: build_fractal(motifs, rng, scale, rotation), CANDIDATES // 4)
        elif style_name == 'tossed':
            plain(scatter('dense', rot='off' if rotation == 'off' else 'free'))
        elif style_name == 'oneway':
            plain(scatter('dense', rot=upright))
        elif style_name == 'twoway':
            plain(scatter('dense', 'twoway', upright))
        elif style_name == 'grid':
            plain(grid())
        elif style_name in ('fulldrop', 'halfdrop', 'brick'):
            plain(grid({'fulldrop': 'straight'}.get(style_name, style_name)))
        elif style_name in ('diagonal', 'columns'):
            # all selected motifs take turns in one lattice; the closest fits first
            columns = style_name == 'columns'
            for c in range(RESULTS):
                scored.append(run(build_diagonal(motifs, scale, density,
                                                 0.5 if columns else drop, c,
                                                 mirror if columns else None)))
        elif style_name == 'mirror':
            kinds([('mirror repeat', grid('mirror')),
                   ('mirror scatter', scatter('dense', 'mirror'))], CANDIDATES // 4)
        elif style_name == 'stripe':
            plain(lambda rng: build_stripe(roles, rng, scale, rotation))
        elif style_name == 'lattice':
            kinds([(kind, lambda rng, k=kind: build_lattice(roles, rng, k, scale, rotation))
                   for kind in LATTICES], CANDIDATES // 4)
        elif style_name == 'trailing':
            plain(lambda rng: build_trailing(roles, rng, scale, rotation), CANDIDATES // 2)
        elif style_name == 'morris':
            stem = stem or {}
            plain(lambda rng: build_morris(roles, rng, scale, stem.get('wave', MORRIS_WAVE),
                                           rotation), CANDIDATES // 4)
        elif style_name == 'botanical':
            plain(lambda rng: build_botanical(roles, rng, scale, rotation), CANDIDATES // 4)
        elif style_name == 'border':
            kinds([('border', lambda rng: build_border(roles, rng, scale, rotation)),
                   ('placement', lambda rng: build_placement(roles, rng, scale, rotation))],
                  CANDIDATES // 4)
        else:                                               # medallion
            kinds([(name, lambda rng, n=name: build_medallion(roles, rng, n, scale,
                                                              rotation, medallion))
                   for name in RADIAL], CANDIDATES // 5)
        if not scored or not scored[0][2]:
            raise ValueError('Nothing could be placed with these motifs and settings. '
                             'Try another size or style, or pick more motifs.')
        print(f'  {len(scored)} layouts in {time.time() - started:.1f}s, best score '
              f'{scored[0][0]:.0f}, roles: '
              + ', '.join(f'{r}={len(v)}' for r, v in roles.items()))
        # polish the layouts that will be shown (free scatters, see improve)
        polished = []
        for rank in range(min(RESULTS, len(scored))):
            score, detail, items, tiling, kind, extra = scored[rank]
            if tiling is not None or not improvable(extra.get('layout')):
                continue
            layout, value, better, kept = improve(extra['layout'], self.by_index, new_rng(),
                                                  score=score)
            if better is not None:
                scored[rank] = (value, better, layout.items, tiling, kind,
                                dict(extra, layout=layout, improved=score))
                polished.append(f'{score:.0f}->{value:.0f}')
        if polished:
            if not any(c[4] for c in scored[:RESULTS]):
                scored[:RESULTS] = sorted(scored[:RESULTS], key=lambda c: -c[0])
            print(f'  improved {", ".join(polished)} ({time.time() - started:.1f}s)')
        output = []
        notes = set()
        for rank, (score, detail, items, tiling, kind, extra) in enumerate(scored[:RESULTS]):
            # the motifs only: the backgrounds are the variants (see variants())
            name, background = 'none', None
            self.counter += 1
            key = str(self.counter)
            notes.add(extra.get('note'))
            strokes = extra.get('strokes')
            used = [m.index for m in motifs]
            if layer in ('outlines', 'fills'):
                # the same layout drawn with only the outlines / only the fills of
                # the layered motifs (the layout is made with the whole motifs)
                swap = {m.index: self.layer_motif(m, layer).index for m in motifs
                        if m.layered}
                items = [dict(it, motif=swap.get(it['motif'], it['motif'])) for it in items]
                used = [swap.get(i, i) for i in used]
            result = dict(items=items, background=background, background_name=name,
                          style=style_name, tiling=tiling, kind=kind, score=round(score, 1),
                          detail=detail, strokes=strokes, repeat=extra.get('repeat', 'xy'),
                          stroke_color=stroke_color((255, 255, 255), motifs, strokes['kind'])
                          if strokes else None, motifs=used,
                          mesh=random.getrandbits(31) if bg == 'mesh' else None,
                          math=extra.get('math'), improved=extra.get('improved'))
            buffer = io.BytesIO()
            render_result(result, self.by_index, PREVIEW_PX).save(buffer, 'PNG')
            result['preview'] = buffer.getvalue()
            self.results[key] = result
            kind_label = KIND_LABELS.get(kind, kind)
            label = f'{kind_label} {round(score)}' if kind else str(round(score))
            output.append(dict(id=key, score=round(score), label=label, background=name,
                               repeat=result['repeat'],
                               info=describe(result, self.by_index)))
        warning = ''
        if 'untucked' in notes:
            names = ', '.join(m.name for m in motifs if m.tuck)
            warning = (f'Could not hide the {"/".join(sorted({m.tuck for m in motifs if m.tuck}))}'
                       f' end of {names}: nothing to hide it under, so the motifs are'
                       ' placed upright with that end showing. For a flower on a stem'
                       ' use \u2191\u25be (bottom end hidden), or pick another motif'
                       ' to hide the ends under.')
        elif 'ends' in notes:
            warning = (f'{LAYOUTS[style_name]} keeps marked motifs upright but does not hide'
                       ' their ends. Use a scattered layout (Dense, Airy, Packed, Spaced,'
                       ' Tossed, One-way, Two-way), Symmetry, Border or Medallion for that.')
        if not warning and len(motifs) >= 3:
            misfits = compatibility(motifs)['misfits']
            if misfits:
                warning = ('Does not fit the others well (Fit shows why): '
                           + ', '.join(f"{m['name']} ({m['score']:.0f})" for m in misfits))
        return dict(results=output, warning=warning)

    def layer_motif(self, motif, layer, ink=None):
        """The motif drawn with only one of its SVG layers ('outlines' / 'fills'),
        the outlines optionally in another colour: a hidden extra motif with its own
        index (not in the motif list)."""
        motif = self.by_index[motif.source]
        key = (motif.index, layer, ink)
        twins = self.__dict__.setdefault('twins', {})
        if key not in twins:
            index = 1_000_000 + len(twins)
            twin = copy.copy(motif)
            twin.index, twin.layer, twin.ink, twin.loaded = index, layer, ink, False
            twin.name = f'{motif.name} ({layer}{" " + ink if ink else ""})'
            twin.load()
            self.by_index[index] = twin
            twins[key] = index
        return self.by_index[twins[key]]

    def inked(self, result, ink):
        """The result's items with the outlines-only motifs in the colour ink
        ('' = their own colour)."""
        items = []
        for it in result['items']:
            motif = self.by_index[it['motif']]
            if motif.layer == 'outlines':
                it = dict(it, motif=self.layer_motif(motif, 'outlines', ink or None).index)
            items.append(it)
        return items

    def set_ink(self, key, ink):
        """Line colour of one background variant of a Lines pattern: re-draw it."""
        result = self.results[key]
        if ink and not re.fullmatch(r'#[0-9a-f]{6}', ink):
            raise ValueError('Colour code like #e6e6e6, please.')
        result['items'] = self.inked(result, ink)
        result['ink'] = ink
        result.pop('file_name', None)
        buffer = io.BytesIO()
        render_result(result, self.by_index, PREVIEW_PX).save(buffer, 'PNG')
        result['preview'] = buffer.getvalue()
        return dict(id=key, ink=ink)

    def collection(self, motifs, scale=1.0, rotation='auto', bg='flat'):
        """One coordinated collection: a hero print with all the motifs, a tossed
        blender of the simplest motif, a trailing version of the smaller motifs
        and three geometric coordinates (geometric, stripe, check), all made from
        one palette taken from the motifs."""
        number = self.collection_count
        self.collection_count += 1
        roles = assign_roles(motifs)
        backgrounds = pick_backgrounds(motifs)
        palette = collection_palette(motifs, backgrounds)
        new_rng = lambda: random.Random(random.getrandbits(48))
        started = time.time()
        notes = set()

        def best(make, count):
            options = []
            for _ in range(count):
                layout = make(new_rng())
                options.append((score_layout(layout, self.by_index), layout))
            (score, detail), layout = max(options, key=lambda o: o[0][0])
            notes.add(layout.note)
            return layout, score, detail

        # hero: every motif, a structured or allover layout in turn
        hero_kind = HERO_KINDS[number % len(HERO_KINDS)]
        if hero_kind in LATTICES:
            make = lambda rng: build_lattice(roles, rng, hero_kind, scale, rotation)
        elif hero_kind == 'halfdrop':
            make = lambda rng: build_grid(roles, rng, scale, rotation, 'halfdrop')
        else:
            make = lambda rng: build_scatter(roles, hero_kind, rng, None, scale, rotation)
        hero = best(make, CANDIDATES // 3)

        # blender: the simplest motif alone, small, tossed sparsely
        simple = min(motifs, key=lambda m: m.complexity)
        alone = {'hero': [simple], 'medium': [simple], 'filler': [simple]}
        blender = best(lambda rng: build_scatter(alone, 'blender', rng, None, scale,
                                                 'off' if rotation == 'off' else 'free'), 12)

        # trailing: the smaller motifs (the hero motifs too if nothing else) on vines
        rest = [m for m in motifs if m not in roles['hero']] or motifs
        trail = best(lambda rng: build_trailing(assign_roles(rest), rng, scale, rotation), 10)

        pieces = []
        grounds = dict(hero=palette['tint'], blender=palette['light'],
                       trailing=palette['light'])
        for piece, (layout, score, detail) in (('hero', hero), ('blender', blender),
                                               ('trailing', trail)):
            ground = grounds[piece]
            # keep the motifs readable: fall back to a checked palette ground
            if melts(motifs, ground) >= 0.35:
                ground = backgrounds[len(backgrounds) // 2][1] if piece == 'hero' \
                    else backgrounds[0][1]
            strokes = layout.strokes
            kind = HERO_LABELS[hero_kind] if piece == 'hero' else None
            pieces.append((piece, kind, dict(
                items=layout.items, background=tuple(ground), score=round(score, 1),
                detail=detail, strokes=strokes, repeat='xy', tiling=None,
                # lattice lines and vines in the palette: dark on the hero, main on cream
                stroke_color=(palette['dark'] if piece == 'hero' else palette['main'])
                if strokes else None,
                mesh=random.getrandbits(31) if bg == 'mesh' else None)))
        # motifs drawn in layers (outline / fills / background): the hero print again
        # with only the outlines (line art on cream) and only the fills (no outlines)
        layered = [m for m in motifs if m.path.suffix.lower() == '.svg'
                   and svg_has_layers(m.path)]
        if layered:
            hero_items, hero_score, hero_detail = hero[0].items, hero[1], hero[2]
            for piece, layer, ground in (('lines', 'outlines', palette['light']),
                                         ('fills', 'fills', pieces[0][2]['background'])):
                swap = {m.index: self.layer_motif(m, layer).index for m in layered}
                items = [dict(it, motif=swap.get(it['motif'], it['motif']))
                         for it in hero_items]
                pieces.append((piece, None, dict(
                    items=items, background=tuple(ground), score=round(hero_score, 1),
                    detail=hero_detail, strokes=None, repeat='xy', tiling=None,
                    mesh=random.getrandbits(31) if bg == 'mesh' else None)))
        for piece, kinds in (('geometric', GEO_KINDS), ('stripe', STRIPE_KINDS),
                             ('check', CHECK_KINDS)):
            kind = kinds[number % len(kinds)]
            spec = geo_spec(piece, kind, palette, scale)
            pieces.append((piece, kind, dict(items=[], background=tuple(palette['light']),
                                             score=0.0, detail={}, strokes=None, repeat='xy',
                                             tiling=None, geo=spec, mesh=None)))
        pieces.sort(key=lambda p: PIECES.index(p[0]))

        self.counter += 1
        collection_key = 'c' + str(self.counter)
        output = []
        for piece, kind, result in pieces:
            self.counter += 1
            key = str(self.counter)
            result.update(style='collection_' + piece, kind=kind, piece=piece,
                          background_name=piece, collection=collection_key)
            buffer = io.BytesIO()
            render_result(result, self.by_index, PREVIEW_PX).save(buffer, 'PNG')
            result['preview'] = buffer.getvalue()
            self.results[key] = result
            label = PIECE_LABELS[piece] + (f' · {kind}' if kind else '')
            output.append(dict(id=key, score=round(result['score']), label=label,
                               background=piece, repeat='xy', piece=piece))
        self.collections[collection_key] = dict(
            pieces=[o['id'] for o in output], palette=palette, hero=hero_kind,
            motifs=[m.index for m in motifs])
        print(f'  collection {collection_key} ({HERO_LABELS[hero_kind]}) in '
              f'{time.time() - started:.1f}s')
        warning = ''
        if 'ends' in notes or 'untucked' in notes:
            warning = ('Some pieces keep marked motifs upright but cannot hide their ends'
                       ' (lattice, half drop and trailing layouts never do).')
        return dict(results=output, warning=warning, collection=collection_key,
                    palette=['#%02x%02x%02x' % tuple(palette[n])
                             for n in ('light', 'tint', 'main', 'dark', 'accent')])

    def variants(self, key, colors=()):
        """The pattern on every background: none (transparent), the user's own
        colours, then the colours Suggest works out from its motifs."""
        base = self.results[key]
        motifs = [self.by_index[i] for i in base['motifs']]
        # only the colours chosen in My colours; the suggested ones just when
        # nothing is chosen yet (a Suggest swatch counts once it is clicked)
        if colors:
            wanted = [('My colour', c) for c in colors]
        else:
            if 'suggested' not in base:
                base['suggested'] = suggest_backgrounds(motifs)
            wanted = [(s['name'], s['hex']) for s in base['suggested']]
        seen, grounds = [], []
        for name, hex_ in wanted:
            rgb = tuple(int(hex_[i:i + 2], 16) for i in (1, 3, 5))
            lab = rgb_to_lab(np.array(rgb, dtype=np.float64))
            if all(np.linalg.norm(lab - o) > 3 for o in seen):
                seen.append(lab)
                grounds.append((name, rgb))
        cache = base.setdefault('variant_keys', {})
        # Lines: the outlines get a colour per background, light on dark grounds
        lines = any(self.by_index[it['motif']].layer == 'outlines' for it in base['items'])
        output = [dict(id=key, label='No background', hex='')]
        for name, rgb in grounds:
            if rgb not in cache:
                strokes = base.get('strokes')
                result = dict(base, background=rgb, background_name=name, base=key,
                              stroke_color=stroke_color(rgb, motifs, strokes['kind'])
                              if strokes else None)
                for k in ('preview', 'file_name', 'suggested', 'variant_keys'):
                    result.pop(k, None)
                if lines:
                    result['ink'] = '#e6e6e6' if luminance(rgb) < 0.45 else ''
                    result['items'] = self.inked(result, result['ink'])
                buffer = io.BytesIO()
                render_result(result, self.by_index, PREVIEW_PX).save(buffer, 'PNG')
                result['preview'] = buffer.getvalue()
                cache[rgb] = f'{key}-{len(cache) + 1}'
                self.results[cache[rgb]] = result
            output.append(dict(id=cache[rgb], label=name, hex='#%02x%02x%02x' % rgb,
                               ink=self.results[cache[rgb]].get('ink', '') if lines else None))
        return dict(variants=output, repeat=base.get('repeat', 'xy'),
                    marked=base.get('mark_id') in self.marked_ids())

    def creative_fabrica(self, ids):
        """A Creative Fabrica pack for one pattern: for every background an SVG and a
        5000 px PNG (300 dpi) in one ZIP (and an EPS when Inkscape is installed), the same on a transparent background (no
        background at all), plus two 3:2 preview JPGs."""
        keys = [k for k in ids if self.results.get(k) and self.results[k]['background']]
        if not keys:
            raise ValueError('No backgrounds: add colours to My colours first.')
        first = self.results[keys[0]]
        base = self.results.get(first.get('base'), first)
        # neutral numbered names (pattern_001, ...): nothing from folder or motif names
        out = self.root / OUTPUT_DIR / 'creative_fabrica'
        out.mkdir(parents=True, exist_ok=True)
        folder = numbered_folder(out)
        stem = folder.name
        started = time.time()
        swatches, colors = [], []
        archive = folder / f'{folder.name}.zip'
        # the motifs alone (transparent) come last, after the coloured backgrounds
        jobs = [(f'{stem}_bg{i}', self.results[key]) for i, key in enumerate(keys, 1)]
        jobs.append((f'{stem}_transparent', base))     # the 'No background' variant
        inkscape = find_inkscape()      # EPS needs Inkscape; without it the pack has none
        with zipfile.ZipFile(archive, 'w') as pack:
            for i, (name, result) in enumerate(jobs, 1):
                svg = render_svg_result(result, self.by_index, CF_PX)[0]
                pack.writestr(f'{name}.svg', svg, zipfile.ZIP_DEFLATED)
                if inkscape:
                    pack.writestr(f'{name}.eps', svg_to_eps(inkscape, svg),
                                  zipfile.ZIP_DEFLATED)
                tile = render_result(result, self.by_index, CF_PX)
                small = tile.resize((1600, round(1600 * tile.height / tile.width)),
                                    Image.LANCZOS)
                if result['background'] is not None:
                    tile = tile.convert('RGB')
                    swatches.append(small.convert('RGB'))
                    colors.append(tuple(result['background']))
                else:   # the transparent one: on a checkerboard in the previews only
                    swatches.append(Image.alpha_composite(checkerboard(small.size),
                                                          small.convert('RGBA')).convert('RGB'))
                buffer = io.BytesIO()
                tile.save(buffer, 'PNG', dpi=(300, 300), compress_level=6)
                pack.writestr(f'{name}.png', buffer.getvalue(), zipfile.ZIP_STORED)
                print(f'  Creative Fabrica {i}/{len(jobs)} ({time.time() - started:.0f}s)')
        motifs = [self.by_index[m] for m in dict.fromkeys(base['motifs'])]
        for m in motifs:
            m.load()
        # every motif of the pattern on its own (transparent), numbered: motifs/
        with zipfile.ZipFile(archive, 'a') as pack:
            for i, motif in enumerate(motifs, 1):
                name = f'motifs/{stem}_motif{i}'
                svg, png = motif_files(motif)
                buffer = io.BytesIO()
                png.save(buffer, 'PNG', dpi=(300, 300), compress_level=6)
                pack.writestr(f'{name}.png', buffer.getvalue(), zipfile.ZIP_STORED)
                if svg:
                    pack.writestr(f'{name}.svg', svg, zipfile.ZIP_DEFLATED)
                    if inkscape:
                        pack.writestr(f'{name}.eps', svg_to_eps(inkscape, svg),
                                      zipfile.ZIP_DEFLATED)
        motifs.sort(key=lambda m: -m.complexity)
        formats = ['SVG', 'EPS', 'PNG'] if inkscape else ['SVG', 'PNG']
        cf_cover(swatches, colors, 'SEAMLESS PATTERN PACK', formats).save(
            folder / f'{folder.name}_preview_1.jpg', quality=92, dpi=(300, 300))
        cf_contents(swatches, colors, motifs, len(keys), formats, len(motifs)).save(
            folder / f'{folder.name}_preview_2.jpg', quality=92, dpi=(300, 300))
        print(f'  saved Creative Fabrica pack {folder} in {time.time() - started:.0f}s')
        if not inkscape:
            return str(folder) + (' (no EPS: install Inkscape from inkscape.org and restart,'
                                  ' then EPS files are added)')
        return str(folder)

    def adobe_stock(self, ids):
        """An Adobe Stock pattern set: every background tile side by side (or in a
        grid) on one white artboard with soft shadows and no text, as an EPS (vector,
        via Inkscape) + a JPEG of the same picture, and a row in adobe_stock.csv
        (bulk metadata: title and keywords made from the pattern)."""
        keys = [k for k in ids if self.results.get(k) and self.results[k]['background']]
        if not keys:
            raise ValueError('No backgrounds: add colours to My colours first.')
        keys = keys[:STOCK_COUNT]       # a set of 3 in a row, like the listings
        first = self.results[keys[0]]
        base = self.results.get(first.get('base'), first)
        out = self.root / OUTPUT_DIR / 'adobe_stock'
        out.mkdir(parents=True, exist_ok=True)
        folder = numbered_folder(out)
        stem = folder.name
        started = time.time()
        results = [self.results[k] for k in keys]
        tile, places, size = stock_layout(len(results))
        inkscape = find_inkscape()
        # vector: every tile as a group (ids made unique per tile). For the EPS
        # every vector motif is drawn ONCE as a PostScript procedure and each copy
        # just calls it, so the file stays small (Inkscape alone writes every copy
        # out in full: hundreds of MB for detailed line art)
        parts, rasters, copies = [], 0, []
        for i, (result, (x, y)) in enumerate(zip(results, places), 1):
            svg = render_svg_result(result, self.by_index, CF_PX)[0]
            rasters += svg.count('<image')
            group, uses, unit = stock_tile(svg, f't{i}_', x, y, tile, self.by_index,
                                           keep_uses=not inkscape)
            parts.append(stock_shadow_svg(x, y, tile) + group)
            copies.append(((x, y, tile), uses))
        w, h = size
        svg = (f'<?xml version="1.0" encoding="UTF-8"?>\n'
               f'<svg xmlns="{SVG_NS}" xmlns:xlink="{XLINK_NS}" version="1.1" '
               f'width="{w}pt" height="{h}pt" viewBox="0 0 {w} {h}">\n'
               f'<rect width="{w}" height="{h}" fill="#ffffff"/>\n' + '\n'.join(parts)
               + '\n</svg>\n')
        notes = []
        if inkscape:
            eps = stock_eps(inkscape, svg, h, copies, self.by_index)
            (folder / f'{stem}.eps').write_bytes(eps)
            print(f'  Adobe Stock EPS {len(eps) / 2 ** 20:.1f} MB ({time.time() - started:.0f}s)')
            if len(eps) > 45 * 2 ** 20:
                notes.append(f'EPS is {len(eps) / 2 ** 20:.0f} MB, Adobe Stock takes 45 MB'
                             ' at most: use fewer backgrounds or simpler motifs')
        else:
            (folder / f'{stem}.svg').write_text(svg, encoding='utf-8')
            notes.append('no EPS: install Inkscape from inkscape.org and restart; the SVG'
                         ' is saved instead (Adobe Stock takes SVG too)')
        if rasters:
            notes.append('the vector file has embedded pictures (PNG motifs, Mesh or Mosaic):'
                         ' Adobe Stock rejects vectors with rasters, use SVG motifs and plain'
                         ' backgrounds')
        # the same picture as a JPEG (sRGB)
        canvas = Image.new('RGBA', size, (255, 255, 255, 255))
        for result, (x, y) in zip(results, places):
            image = render_result(result, self.by_index, tile).convert('RGB')
            if image.size != (tile, tile):
                image = image.resize((tile, tile), Image.LANCZOS)
            shadowed(canvas, image, (x, y), blur=round(tile * 0.025), offset=round(tile * 0.015))
        canvas.convert('RGB').save(folder / f'{stem}.jpg', quality=92, dpi=(300, 300))
        # metadata: one row per set in adobe_stock.csv (the Adobe Stock CSV upload)
        motifs = [self.by_index[m] for m in dict.fromkeys(base['motifs'])]
        for m in motifs:
            m.load()
        title, keywords, ai = stock_metadata(base, motifs, [r['background'] for r in results])
        filename = f'{stem}.eps' if inkscape else f'{stem}.svg'
        write_stock_csv(out / 'adobe_stock.csv', filename, title, keywords)
        print(f'  saved Adobe Stock set {folder} in {time.time() - started:.0f}s')
        note = '; '.join(notes)
        return dict(path=str(folder), title=title, ai=ai,
                    note=note)

    def save_collection(self, key):
        """Every piece as a 4096 px tile (PNG + SVG) + the collection board + palette."""
        collection = self.collections[key]
        out = self.root / OUTPUT_DIR / 'collections'
        stem = re.sub(r'[^\w-]+', '_', self.root.name).strip('_') or 'pattern'
        number = 1
        while (out / f'{stem}_collection_{number:03d}').exists():
            number += 1
        folder = out / f'{stem}_collection_{number:03d}'
        folder.mkdir(parents=True)
        previews, files = {}, []
        for i, piece_key in enumerate(collection['pieces'], 1):
            result = self.results[piece_key]
            piece = result['piece']
            name = f'{i:02d}_{piece}' + (f'_{result["kind"]}'.replace(' ', '_')
                                         if result.get('kind') else '')
            tile = render_result(result, self.by_index, TILE_PX)
            tile.save(folder / f'{name}.png', dpi=(300, 300))
            (folder / f'{name}.svg').write_text(render_svg_result(result, self.by_index)[0],
                                                encoding='utf-8')
            previews[piece] = Image.open(io.BytesIO(result['preview'])).convert('RGB')
            color = result.get('stroke_color')
            files.append(dict(file=f'{name}.png', piece=piece, kind=result.get('kind'),
                              background='#%02x%02x%02x' % tuple(result['background']),
                              geo=result.get('geo'), mesh_seed=result.get('mesh'),
                              strokes=result.get('strokes'),
                              stroke_color='#%02x%02x%02x' % tuple(color) if color else None,
                              items=[dict(it, file=self.by_index[it['motif']].path.relative_to(
                                  self.root).as_posix()) for it in result['items']]))
        collection_board(previews, collection['palette']).save(folder / 'board.png')
        palette = {n: '#%02x%02x%02x' % tuple(c) for n, c in collection['palette'].items()}
        (folder / 'collection.json').write_text(json.dumps(
            dict(name=folder.name, hero=collection['hero'], palette=palette, tile_px=TILE_PX,
                 pieces=files), indent=1), encoding='utf-8')
        print(f'  saved collection {folder}')
        return str(folder)

    def save(self, key, scale=1.0):
        result = self.results[key]
        out = self.root / OUTPUT_DIR
        for directory in (out, out / 'previews', out / 'layouts'):
            directory.mkdir(parents=True, exist_ok=True)
        name = self.file_name(result) + scale_suffix(scale)
        width = TILE_PX
        if result.get('tiling'):
            period_x, _, unit = TILINGS[result['tiling']['name']]
            width = min(TILE_PX, round(TILE_PX * period_x * unit))
        tile = render_scaled(result, self.by_index, width, scale)
        tile.save(out / f'{name}.png', dpi=(300, 300))
        repeat = result.get('repeat', 'xy')
        if repeat != 'none':                    # Placement / Medallion: a single image
            small = tile.resize((REPEAT_TILE_PX,
                                 round(REPEAT_TILE_PX * tile.height / tile.width)),
                                Image.LANCZOS)
            rows = 3 if repeat == 'xy' else 1   # a border repeats left-right only
            sheet = Image.new(tile.mode, (small.width * 3, small.height * rows))
            for r in range(rows):
                for c in range(3):
                    sheet.paste(small, (c * small.width, r * small.height))
            sheet.save(out / 'previews' / f'{name}_3x{rows}.png')
        color = result.get('stroke_color')
        data = dict(name=name, style=result['style'], tile_px=list(tile.size),
                    kind=result.get('kind'), tiling=result.get('tiling'), score=result['score'],
                    score_detail=result['detail'], repeat=repeat,
                    background='#%02x%02x%02x' % result['background']
                    if result['background'] else None,
                    mesh_seed=result.get('mesh'), strokes=result.get('strokes'),
                    stroke_color='#%02x%02x%02x' % tuple(color) if color else None,
                    items=[dict(it, file=self.by_index[it['motif']].path.relative_to(
                        self.root).as_posix()) for it in result['items']])
        (out / 'layouts' / f'{name}.json').write_text(json.dumps(data, indent=1),
                                                      encoding='utf-8')
        print(f'  saved {out / (name + ".png")}')
        return str(out / f'{name}.png')

    def file_name(self, result):
        """stem_style_NNN, the same for the PNG and the SVG of one pattern."""
        if not result.get('file_name'):
            base = self.results.get(result.get('base'), result)
            if not base.get('stem_name'):
                out = self.root / OUTPUT_DIR
                stem = re.sub(r'[^\w-]+', '_', self.root.name).strip('_') or 'pattern'
                number = 1
                while any(next(out.glob(f'{stem}_{result["style"]}_{number:03d}{tail}'), None)
                          for tail in ('.*', '_*.*')):
                    number += 1
                base['stem_name'] = f'{stem}_{result["style"]}_{number:03d}'
            bg = result['background']
            result['file_name'] = base['stem_name'] + (
                '_%02x%02x%02x' % tuple(bg) if bg else '_transparent')
        return result['file_name']

    def save_svg(self, key, scale=1.0):
        result = self.results[key]
        out = self.root / OUTPUT_DIR
        out.mkdir(parents=True, exist_ok=True)
        name = self.file_name(result) + scale_suffix(scale)
        started = time.time()
        svg, (vector, images) = render_svg_result(result, self.by_index, scale=scale)
        path = out / f'{name}.svg'
        path.write_text(svg, encoding='utf-8')
        print(f'  saved {path} in {time.time() - started:.1f}s')
        note = ''
        if result.get('tiling'):
            note = ' (Mosaic is mirrored pixels, so it is kept as one image inside the SVG)'
        elif images:      # PNG motifs (and SVGs drawn on an opaque backdrop)
            note = f' ({vector} motifs as vectors, {images} as images)'
        return str(path) + note


    # ----------------------------------------------------------------------
    # My collection: star a pattern while composing, export all starred ones
    # ----------------------------------------------------------------------
    def write_marks(self):
        self.marks_path.parent.mkdir(parents=True, exist_ok=True)
        self.marks_path.write_text(json.dumps(dict(patterns=self.marks), indent=1,
                                              ensure_ascii=False, default=float),
                                   encoding='utf-8')

    def mark_recipe(self, result):
        """What it takes to draw the pattern again after a restart: the layout with
        motifs named by their file (indices change when the folder changes)."""
        items = []
        for it in result['items']:
            motif = self.by_index[it['motif']]
            source = self.by_index[motif.source]
            items.append(dict(it, motif=source.key, motif_layer=motif.layer,
                              motif_ink=motif.ink))
        color = result.get('stroke_color')
        return dict(items=items, style=result['style'], kind=result.get('kind'),
                    tiling=result.get('tiling'), strokes=result.get('strokes'),
                    stroke_color=list(color) if color else None,
                    repeat=result.get('repeat', 'xy'), score=result.get('score', 0),
                    detail=result.get('detail'), ink=result.get('ink', ''))

    def mark_result(self, mark):
        """The starred pattern as a result (key 'mark<id>'), drawn from its recipe."""
        key = 'mark' + mark['id']
        if key in self.results:
            return key
        recipe = mark['recipe']
        by_key = {m.key: m for m in self.motifs}
        items = []
        for it in recipe['items']:
            motif = by_key.get(it['motif'])
            if motif is None:
                raise ValueError(f'Motif {it["motif"]} of a pattern in My collection is'
                                 ' not in this folder any more.')
            motif.load()
            if it.get('motif_layer'):
                motif = self.layer_motif(motif, it['motif_layer'], it.get('motif_ink'))
            item = {k: v for k, v in it.items() if k not in ('motif_layer', 'motif_ink')}
            item['motif'] = motif.index
            items.append(item)
        color = recipe.get('stroke_color')
        result = dict(items=items, background=None, background_name='none',
                      style=recipe['style'], tiling=recipe.get('tiling'),
                      kind=recipe.get('kind'), score=recipe.get('score', 0),
                      detail=recipe.get('detail'), strokes=recipe.get('strokes'),
                      repeat=recipe.get('repeat', 'xy'), ink=recipe.get('ink', ''),
                      stroke_color=tuple(color) if color else None, mesh=None,
                      motifs=list(dict.fromkeys(it['motif'] for it in items)),
                      mark_id=mark['id'])
        buffer = io.BytesIO()
        render_result(result, self.by_index, PREVIEW_PX).save(buffer, 'PNG')
        result['preview'] = buffer.getvalue()
        self.results[key] = result
        return key

    def marked_ids(self):
        return {m['id'] for m in self.marks}

    def toggle_mark(self, key):
        """Star / unstar a pattern. A background variant stars its pattern without a
        background (only that one is exported for now)."""
        result = self.results[key]
        base_key = result.get('base') or key
        base = self.results[base_key]
        if base.get('mark_id') in self.marked_ids():
            self.unmark(base['mark_id'])
            return dict(marked=False, count=len(self.marks))
        number = max((int(m['id']) for m in self.marks), default=0) + 1
        mark = dict(id=str(number), recipe=self.mark_recipe(base),
                    added=time.strftime('%Y-%m-%d %H:%M'))
        self.marks.append(mark)
        base['mark_id'] = mark['id']
        self.results['mark' + mark['id']] = base
        self.write_marks()
        return dict(marked=True, count=len(self.marks))

    def unmark(self, mark_id):
        self.marks = [m for m in self.marks if m['id'] != mark_id]
        for result in self.results.values():
            if result.get('mark_id') == mark_id:
                result.pop('mark_id')
        self.results.pop('mark' + mark_id, None)
        self.write_marks()
        return dict(count=len(self.marks))

    def list_marks(self):
        """Every starred pattern: its tile, and the composed result it came from
        (so the star on that card shows filled)."""
        output, missing = [], []
        sources = {r['mark_id']: k for k, r in self.results.items()
                   if r.get('mark_id') and not k.startswith('mark')}
        for mark in self.marks:
            try:
                key = self.mark_result(mark)
            except ValueError as error:
                missing.append(str(error))
                continue
            output.append(dict(id=mark['id'], tile=key, source=sources.get(mark['id']),
                               repeat=self.results[key].get('repeat', 'xy')))
        return dict(marks=output, warning=missing[0] if missing else '')

    # ----------------------------------------------------------------------
    # Auto: build every layout by itself, keep the best of each, in groups
    # ----------------------------------------------------------------------
    def auto_start(self, mode, ids, options):
        """mode 'all': the selected motifs in every layout; 'each': every motif
        of the folder alone in every layout; 'best': up to AUTO_SETS best motif
        sets of the folder (Fit) in every layout. Runs in the background."""
        job = getattr(self, 'auto', None)
        if job and job['running']:
            raise ValueError('Auto is still running: Stop it first.')
        motifs = [m for m in self.motifs if m.source == m.index]
        # names without what every motif name of the folder starts with
        prefix = os.path.commonprefix([m.name for m in motifs]) if len(motifs) > 1 else ''
        short = lambda m: m.name[len(prefix):] or m.name
        if mode == 'all':
            chosen = [self.by_index[i] for i in ids]
            if not chosen:
                raise ValueError('Pick motifs first.')
            plan = [(' + '.join(short(m) for m in chosen), [m.index for m in chosen],
                     'selected')]
        elif mode == 'each':
            plan = [(short(m), [m.index], short(m)) for m in motifs]
        elif mode == 'best':
            pool = motifs[:AUTO_POOL]
            for m in pool:
                m.load()
            sets = best_sets(pool, size=4, count=AUTO_SETS) if len(pool) >= 2 else []
            if not sets:
                raise ValueError('Best sets need at least two motifs in the folder.')
            plan = [(f'Best set {n} (fit {s["score"]:.0f}): '
                     + ' + '.join(short(self.by_index[i]) for i in s['ids']), s['ids'],
                     f'best_set_{n}') for n, s in enumerate(sets, 1)]
        else:
            raise ValueError('unknown Auto mode')
        layouts = [k for k in LAYOUTS if k not in AUTO_SKIP]
        self.auto = job = dict(running=True, stop=False, done=0, version=0, error='', now='',
                               total=len(plan) * len(layouts))
        threading.Thread(target=self.auto_run, args=(job, plan, layouts, options),
                         daemon=True).start()
        return self.auto_status()

    def auto_run(self, job, plan, layouts, options):
        groups = self.__dict__.setdefault('auto_groups', [])
        try:
            for name, ids, stem in plan:
                number = max((int(g['id']) for g in groups), default=0) + 1
                group = dict(id=str(number), name=name, motifs=ids, results=[], stem=stem)
                groups.append(group)
                for style in layouts:
                    if job['stop']:
                        break
                    job['now'] = f'{name}: {LAYOUTS[style]}'
                    try:
                        with self.lock:
                            answer = self.compose(ids, style, **options)
                    except Exception as error:
                        print(f'  Auto {LAYOUTS[style]}: {error}')
                        answer = dict(results=[])
                    shown = answer['results']
                    for extra in shown[1:]:       # only the best of every layout stays
                        self.results.pop(extra['id'], None)
                    if shown:
                        best = shown[0]
                        group['results'].append(dict(id=best['id'], score=best['score'],
                                                     label=f'{LAYOUTS[style]} {best["score"]}',
                                                     repeat=best['repeat']))
                        group['results'].sort(key=lambda r: -r['score'])
                    job['done'] += 1
                    job['version'] += 1
                if not group['results']:
                    groups.remove(group)
                if job['stop']:
                    break
        except Exception as error:
            job['error'] = str(error)
        finally:
            job['running'] = False
            job['now'] = ''
            job['version'] += 1

    def auto_status(self):
        job = getattr(self, 'auto', None) or dict(running=False, done=0, total=0, now='',
                                                    error='', version=0)
        marked = self.marked_ids()
        groups = [dict(g, results=[dict(r, marked=self.results.get(r['id'], {}).get('mark_id')
                                        in marked) for r in g['results']])
                  for g in getattr(self, 'auto_groups', [])]
        return dict({k: job[k] for k in ('running', 'done', 'total', 'now', 'error', 'version')},
                    groups=groups)

    def auto_group(self, group_id):
        for group in getattr(self, 'auto_groups', []):
            if group['id'] == str(group_id):
                return group
        raise ValueError('This group is gone.')

    def auto_remove(self, group_id):
        group = self.auto_group(group_id)
        self.auto_groups.remove(group)
        return self.auto_status()

    def auto_star(self, group_id):
        """Every pattern of the group into My collection."""
        for r in self.auto_group(group_id)['results']:
            base = self.results[r['id']]
            if base.get('mark_id') not in self.marked_ids():
                self.toggle_mark(r['id'])
        return dict(count=len(self.marks))

    def auto_export(self, group_id, index, colors):
        """Pattern number index of the group (0 makes the folder) without
        background and on every background: composed_patterns/auto/<group>_NNN."""
        group = self.auto_group(group_id)
        if index == 0 or group.get('folder') is None:
            out = self.root / OUTPUT_DIR / 'auto'
            out.mkdir(parents=True, exist_ok=True)
            stem = re.sub(r'[^\w-]+', '_', group['stem']).strip('_')[:40] or 'group'
            group['folder'] = numbered_folder(out, stem.lower())
            group['inkscape'] = find_inkscape()
        folder, inkscape = group['folder'], group['inkscape']
        key = group['results'][index]['id']
        name = f'pattern_{index + 1:03d}'
        self.write_tile(self.results[key], folder, name, inkscape)
        for hex_, variant in self.on_backgrounds(key, colors):
            self.write_tile(variant, folder, f'{name}_{hex_}', inkscape)
        print(f'  Auto export {index + 1}/{len(group["results"])}: {folder / name}')
        return dict(path=str(folder), done=index + 1 >= len(group['results']),
                    total=len(group['results']))

    def write_tile(self, result, folder, name, inkscape):
        """One pattern into a folder: 5000 px PNG (300 dpi) + SVG (+ EPS)."""
        tile = render_result(result, self.by_index, CF_PX)
        tile.save(folder / f'{name}.png', dpi=(300, 300), compress_level=6)
        svg = render_svg_result(result, self.by_index, CF_PX)[0]
        (folder / f'{name}.svg').write_text(svg, encoding='utf-8')
        if inkscape:
            (folder / f'{name}.eps').write_bytes(svg_to_eps(inkscape, svg))

    def on_backgrounds(self, key, colors):
        """The pattern's background variants (My colours, or the suggested
        ones while My colours is empty): [(hex without #, result)]."""
        return [(v['hex'][1:], self.results[v['id']])
                for v in self.variants(key, colors)['variants'] if v['hex']]

    def export_marks(self, index, colors=None):
        """Export starred pattern number index (0 = the first, makes the folder):
        no background, a 5000 px transparent PNG (300 dpi) + SVG (+ EPS when
        Inkscape is installed), numbered pattern_001... in
        composed_patterns/my_collections/collection_NNN."""
        if not self.marks:
            raise ValueError('My collection is empty: star some patterns first.')
        if index == 0 or self.export_folder is None:
            out = self.root / OUTPUT_DIR / 'my_collections'
            out.mkdir(parents=True, exist_ok=True)
            self.export_folder = numbered_folder(out, 'collection')
            self.export_inkscape = find_inkscape()
        folder, inkscape = self.export_folder, self.export_inkscape
        mark = self.marks[index]
        result = self.results[self.mark_result(mark)]
        name = f'pattern_{index + 1:03d}'
        started = time.time()
        tile = render_result(result, self.by_index, CF_PX)
        tile.save(folder / f'{name}.png', dpi=(300, 300), compress_level=6)
        svg = render_svg_result(result, self.by_index, CF_PX)[0]
        (folder / f'{name}.svg').write_text(svg, encoding='utf-8')
        if inkscape:
            (folder / f'{name}.eps').write_bytes(svg_to_eps(inkscape, svg))
        if colors is not None:          # and on every background
            for hex_, variant in self.on_backgrounds(self.mark_result(mark), colors):
                self.write_tile(variant, folder, f'{name}_{hex_}', inkscape)
        print(f'  My collection {index + 1}/{len(self.marks)}: {folder / name}'
              f' ({time.time() - started:.0f}s)')
        done = index + 1 >= len(self.marks)
        if done:            # the recipes, for background variants later
            (folder / 'collection.json').write_text(json.dumps(dict(
                name=folder.name, size_px=CF_PX, background=None,
                patterns=[dict(file=f'pattern_{i:03d}', **m['recipe'])
                          for i, m in enumerate(self.marks, 1)]),
                indent=1, ensure_ascii=False, default=float), encoding='utf-8')
        return dict(path=str(folder), done=done, total=len(self.marks), eps=bool(inkscape))

# --------------------------------------------------------------------------
# Creative Fabrica pack: EPS (through Inkscape) and preview images
# --------------------------------------------------------------------------
def motif_files(motif):
    """One motif for the pack: (SVG text cropped to the drawing, or None for a PNG
    motif; transparent PNG, 5000 px on the longest side for an SVG motif)."""
    if motif.path.suffix.lower() != '.svg':
        image = Image.open(motif.path).convert('RGBA')
        if np.asarray(image)[..., 3].min() == 255:
            image = remove_flat_background(image)
        box = image.getchannel('A').point(lambda v: 255 if v > 8 else 0).getbbox()
        return None, image.crop(box) if box else image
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
    svg = ET.tostring(root, encoding='unicode')
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / 'motif.svg'
        path.write_text(svg, encoding='utf-8')
        png = render_svg(path, CF_PX)
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + svg, png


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


def svg_to_eps(inkscape, svg):
    """The SVG text as EPS (PostScript level 3) made by Inkscape."""
    with tempfile.TemporaryDirectory() as folder:
        source, target = Path(folder) / 'tile.svg', Path(folder) / 'tile.eps'
        source.write_text(svg, encoding='utf-8')
        subprocess.run([inkscape, str(source), '--export-type=eps',
                        f'--export-filename={target}', '--export-text-to-path'],
                       capture_output=True, timeout=600,
                       creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        if not target.is_file():
            raise RuntimeError('Inkscape could not make the EPS file (Inkscape 1.0 or newer'
                               ' is needed).')
        return target.read_bytes()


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
# Adobe Stock set: one white artboard, the tiles side by side with soft shadows
# --------------------------------------------------------------------------
STOCK_MP = 24e6             # artboard area: Adobe Stock wants 15-65 MP for vectors
STOCK_GAP, STOCK_MARGIN = 0.14, 0.20    # share of the tile side
STOCK_COUNT = 3             # backgrounds in an Adobe Stock set (the first 3)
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


def stock_layout(count):
    """(tile side, [(x, y) of each tile], (width, height)) of the artboard:
    up to 4 tiles in one row, then 2 rows (3x2, 4x2), then a square-ish grid;
    an unfinished last row is centred."""
    cols = count if count <= 4 else math.ceil(count / 2) if count <= 8 \
        else math.ceil(math.sqrt(count))
    rows = math.ceil(count / cols)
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
    base = svg_to_eps(inkscape, svg).decode('latin-1')
    used = sorted({i for _, uses in copies for i, _ in uses})
    procs = []
    for i in used:
        motif = motifs_by_index[i]
        w0, h0 = motif.master.size
        group = svg_motif(motif, f'm{i}_')[0]
        one = (f'<?xml version="1.0" encoding="UTF-8"?>\n<svg xmlns="{SVG_NS}" '
               f'xmlns:xlink="{XLINK_NS}" version="1.1" width="{w0}pt" height="{h0}pt" '
               f'viewBox="0 0 {w0} {h0}"><defs>{group}</defs><use xlink:href="#m{i}_"/></svg>')
        # the body flips y itself (1 0 0 -1 0 h0 cm): undo that, copies are placed
        # in SVG units (y down)
        procs.append(ps_procedures(f'PCm{i}', f'1 0 0 -1 0 {h0} cm\n'
                                   + eps_body(svg_to_eps(inkscape, one))))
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


# --------------------------------------------------------------------------
# Browser UI
# --------------------------------------------------------------------------
PAGE = r"""<!doctype html><html><head><meta charset="utf-8"><title>PatternComposer 2 · @VERSION@</title>
<style>
*{box-sizing:border-box}body{margin:0;font:14px/1.4 system-ui,sans-serif;background:#f4f2ee;color:#26221d;display:flex;height:100vh}
#side{width:380px;min-width:380px;background:#fff;border-right:1px solid #ddd8cf;display:flex;flex-direction:column}
#bar{padding:12px;border-bottom:1px solid #ddd8cf}
#gallery{overflow:auto;padding:8px 12px;flex:1}
h3{margin:12px 0 6px;font-size:12px;text-transform:uppercase;letter-spacing:.05em;color:#7a7266;cursor:pointer}
.thumbs{display:grid;grid-template-columns:repeat(4,1fr);gap:6px}
.t{aspect-ratio:1;border:2px solid transparent;border-radius:8px;background:#f1eee8 center/82% no-repeat;cursor:pointer;position:relative}
.t.on{border-color:#c2552d;background-color:#fbe9e1}
.mode{position:absolute;right:2px;top:2px;min-width:22px;padding:0 4px;border-radius:6px;background:#fffc;color:#b5ad9f;font-size:12px;line-height:18px;text-align:center;opacity:0}
.t:hover .mode,.mode.set{opacity:1}.mode.set{background:#26221d;color:#fff}
.msize{position:absolute;left:2px;bottom:2px;padding:0 4px;border-radius:6px;background:#fffc;color:#7a7266;font-size:11px;line-height:17px;opacity:0;user-select:none}
.t:hover .msize,.msize.set{opacity:1}.msize.set{background:#c2552d;color:#fff}
.msize i{display:none;font-style:normal;font-weight:bold;padding:0 4px;cursor:pointer}.t:hover .msize i{display:inline}.msize i:hover{background:#0002;border-radius:4px}.msize b{font-weight:normal}
#gapv,.sv{width:62px;min-width:62px;text-align:right;color:#26221d}
.row.dens,.row.drop,.row.mir,.row.stem,.row.med{display:none}
body.morris .row.stem,body.medallion .row.med{display:flex}
body.diagonal .row.dens,body.columns .row.dens,body.diagonal .row.drop,body.columns .row.mir{display:flex}
body.diagonal #gaprow,body.columns #gaprow{display:none}
.row input[type=range]{flex:1;accent-color:#7a7266}
.hint{font-size:11px;color:#7a7266;margin:0 0 8px}
.grp{display:flex;gap:6px;align-items:flex-start;margin-bottom:6px}
.grp>b{width:70px;min-width:70px;font-size:12px;font-weight:500;color:#7a7266;padding-top:5px}
.tabs{display:grid;grid-template-columns:repeat(4,1fr);gap:4px;flex:1}
.tab{padding:4px 2px;white-space:nowrap;text-align:center;border:1px solid #cfc8bb;border-radius:7px;cursor:pointer;background:#faf8f4;font-size:12px}
#layouts{margin-bottom:10px}
.tab.on{background:#26221d;color:#fff;border-color:#26221d}
.row{display:flex;gap:4px;align-items:center;margin-bottom:8px;font-size:12px}
.row b{width:70px;min-width:70px;font-weight:500;color:#7a7266}
.opt{flex:1;padding:4px 0;text-align:center;border:1px solid #cfc8bb;border-radius:6px;cursor:pointer;background:#faf8f4}
.opt.on{background:#7a7266;color:#fff;border-color:#7a7266}
#colors{display:flex;gap:6px;align-items:center;flex-wrap:wrap;flex:1}
.cc{width:26px;height:26px;border-radius:6px;border:1px solid #cfc8bb;cursor:pointer;position:relative}
.cc:hover::after{content:'\00d7';position:absolute;inset:0;display:flex;align-items:center;justify-content:center;background:#fffa;border-radius:5px;color:#26221d;font-size:16px}
#addc{display:flex;align-items:center;gap:4px;padding:3px 8px;border:1px dashed #b5ad9f;border-radius:6px;cursor:pointer;color:#7a7266;font-size:12px;position:relative}
#sugg{padding:3px 8px;border:1px solid #cfc8bb;border-radius:6px;cursor:pointer;color:#7a7266;font-size:12px;background:#faf8f4}
#suggs{display:flex;gap:6px;margin:-4px 0 8px 86px}#suggs span{width:22px;height:22px;border-radius:5px;border:1px solid #0002;cursor:pointer}
#addw{position:relative;display:inline-flex}#cpop{display:none;position:absolute;left:0;top:calc(100% + 4px);z-index:20;background:#fff;border:1px solid #cfc8bb;border-radius:8px;box-shadow:0 4px 14px #0002;padding:8px;gap:6px;align-items:center;white-space:nowrap}
#cpop.on{display:flex}#pickc{width:30px;height:28px;padding:0;border:1px solid #cfc8bb;border-radius:5px;cursor:pointer;background:none}
#hexc{width:76px;padding:4px 6px;border:1px solid #cfc8bb;border-radius:6px;font:13px monospace;color:#5a5348}
#cadd{padding:4px 10px;border:1px solid #b5ad9f;border-radius:6px;cursor:pointer;background:#faf8f4;font-size:12px;color:#5a5348}
button{font:inherit;padding:9px 14px;border:0;border-radius:8px;background:#c2552d;color:#fff;cursor:pointer}
button:disabled{opacity:.45;cursor:default}
#main{flex:1;overflow:auto;padding:16px}
#cards{display:grid;grid-template-columns:repeat(3,1fr);gap:14px}
.card{aspect-ratio:1;border-radius:10px;background-color:#fff;background-size:50% auto;cursor:pointer;position:relative;box-shadow:0 1px 4px #0002}
.card.rx{background-repeat:repeat-x;background-position:center}
.card.r0{background-size:contain;background-repeat:no-repeat;background-position:center}
.card span{position:absolute;left:8px;top:8px;background:#fffd;border-radius:6px;padding:1px 7px;font-size:12px}
#status{margin:0 0 12px;color:#7a7266;min-height:20px}
#status.warn{color:#a3271b;background:#fbe4df;border:1px solid #efb3a8;border-radius:8px;padding:8px 12px}
.cell{min-width:0}.info{margin-top:6px;font-size:11px;line-height:1.35;color:#5d564c}.info div{margin-bottom:2px}.info div:first-child{font-weight:600;color:#3d382f}
#mathsw{cursor:pointer;text-decoration:underline dotted}
#folder{font-size:12px;color:#7a7266;margin:-2px 0 8px;cursor:pointer;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}#folder:hover{color:#c2552d}#folder b{font-weight:600;color:#26221d}#folder:hover b{color:#c2552d}body.nomath .info{display:none}
#cards.board{grid-template-columns:repeat(4,1fr);gap:10px}
#cards.board .card{background-size:100% auto;border-radius:6px}
#cards.board .card.hero{grid-column:span 2;grid-row:span 2;background-size:50% auto}
#cards.board .card.trailing{grid-column:span 4;aspect-ratio:4/1;background-size:25% auto}
#cards.board .card.lines,#cards.board .card.fills{grid-column:span 2;aspect-ratio:2/1;background-size:50% auto}
#coll{display:none;gap:8px;align-items:center;margin:0 0 12px;flex-wrap:wrap}
#coll .chip{width:30px;height:30px;border-radius:7px;border:1px solid #cfc8bb}
#zoom{position:fixed;inset:0;display:none;background-size:34% auto;background-color:#e9e5dd;z-index:5}
#zoombar{position:fixed;left:50%;bottom:22px;transform:translateX(-50%);display:flex;gap:8px;background:#fff;padding:8px;border-radius:12px;box-shadow:0 2px 14px #0005}
#zoombar .ghost,#varbar .ghost,#minebar .ghost{background:#eee8de;color:#26221d}
#vars{position:fixed;inset:0;display:none;background:#f4f2ee;z-index:4;overflow:auto;padding:16px 16px 80px}
#vargrid{display:grid;grid-template-columns:repeat(4,1fr);gap:14px}
#vargrid .card .ink{position:absolute;left:8px;bottom:8px;width:30px;height:30px;padding:0;border:2px solid #fff;border-radius:50%;cursor:pointer;box-shadow:0 1px 4px #0005;overflow:hidden}
#vargrid .card .ink::-webkit-color-swatch-wrapper{padding:0}#vargrid .card .ink::-webkit-color-swatch{border:none;border-radius:50%}
#vargrid .card button{position:absolute;right:8px;bottom:8px;padding:5px 12px;font-size:12px}
#mybtn{display:none;float:right;margin-top:6px;padding:4px 10px;border:1px solid #cfc8bb;border-radius:14px;cursor:pointer;background:#faf8f4;font-size:12px;color:#5a5348}#mybtn:hover{border-color:#c2552d}#mybtn i{font-style:normal;color:#c2552d}
.card .star,.card .del{position:absolute;right:8px;top:8px;width:30px;height:30px;border-radius:50%;background:#fffe;color:#7a7266;font-size:19px;line-height:29px;text-align:center;font-weight:normal;cursor:pointer;box-shadow:0 1px 4px #0003;opacity:0;user-select:none}
.card:hover .star,.card .star.on,.card .del{opacity:1}.card .star.on{color:#c2552d}.card .del{font-size:17px}.card .del:hover{background:#c2552d;color:#fff}
#markv.on{color:#c2552d}
#mine{position:fixed;inset:0;display:none;background:#f4f2ee;z-index:3;overflow:auto;padding:16px 16px 80px}
#fitbox{position:fixed;inset:0;display:none;background:#f4f2ee;z-index:4;overflow:auto;padding:16px 16px 80px;font-size:13px}
#fitbox table{border-collapse:collapse;margin:8px 0 14px}#fitbox td,#fitbox th{padding:3px 6px;text-align:center;border:1px solid #e2dccf}
#fitbox img{width:40px;height:40px;object-fit:contain;vertical-align:middle}#fitbox th img{display:block}
#fitbox .set{cursor:pointer;margin:4px 0;padding:6px 8px;background:#fff;border-radius:8px;display:inline-flex;gap:4px;align-items:center}#fitbox .set:hover{outline:2px solid #c2552d}
#fitbox .set img{width:34px;height:34px}#fitbox .small{color:#7a7266;font-size:11px}
#fit{background:#eee8de;color:#26221d}#fitbar .ghost{background:#eee8de;color:#26221d}
#upl{display:none;box-sizing:border-box;margin:0 0 10px;padding:14px;border:2px dashed #cfc8bb;border-radius:10px;text-align:center;color:#7a7266;font-size:13px;cursor:pointer}
#upl:hover,#upl.over{border-color:#c2552d;color:#c2552d}#upl b{color:#c2552d}
#auto{position:fixed;inset:0;display:none;background:#f4f2ee;z-index:3;overflow:auto;padding:16px 16px 80px}
#autotop{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:0 0 14px}#autotop button,.ahead button,#autobar .ghost,#autoopen{background:#eee8de;color:#26221d}
#autotop button.run{background:#c2552d;color:#fff}#autostatus{color:#7a7266;font-size:13px}
.agroup{margin:0 0 18px}.ahead{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:0 0 8px;font-size:13px}.ahead button{padding:5px 10px;font-size:12px}
.ahead .adel{cursor:pointer;color:#7a7266;font-size:17px}.ahead .adel:hover{color:#c2552d}.ahead .small{color:#7a7266}
.agrid{display:grid;grid-template-columns:repeat(6,1fr);gap:10px}.agrid .card{background-size:50% auto}
#autobar{position:fixed;left:50%;bottom:22px;transform:translateX(-50%);display:flex;gap:8px;background:#fff;padding:8px;border-radius:12px;box-shadow:0 2px 14px #0005}
#zscale{display:flex;gap:2px;align-items:center;font-size:12px;color:#7a7266;margin-right:4px}#zscale span{padding:4px 7px;border-radius:6px;cursor:pointer}#zscale span.on{background:#26221d;color:#fff}
#minegrid{display:grid;grid-template-columns:repeat(4,1fr);gap:14px}
#minebar,#varbar{position:fixed;left:50%;bottom:22px;transform:translateX(-50%);display:flex;gap:8px;background:#fff;padding:8px;border-radius:12px;box-shadow:0 2px 14px #0005}
</style></head><body>
<div id="side"><div id="bar">
<div style="font-size:11px;color:#a39b8e;margin:-4px 0 6px">PatternComposer 2 · @VERSION@ · <span id="mathsw" title="Show or hide the math lines under every result">math: on</span></div>
<div id="folder" title="@FOLDERPATH@ (click: choose another folder of motifs)">&#128193; <b>@FOLDER@</b> &middot; change</div>
<div id="layouts"><div class="grp"><b>Scatter</b><div class="tabs"><div class="tab on" data-s="dense" title="Allover scatter, motifs close together">Dense</div><div class="tab" data-s="airy" title="Allover scatter with more background">Airy</div><div class="tab" data-s="packed" title="Allover / packed: motifs touch and overlap, almost no background">Packed</div><div class="tab" data-s="spaced" title="Spaced / sparse: motifs float on lots of background">Spaced</div><div class="tab" data-s="tossed" title="Tossed: motifs turned every way, the print has no top or bottom (marked motifs stay upright)">Tossed</div><div class="tab" data-s="oneway" title="Directional / one-way: every motif faces up">One-way</div><div class="tab" data-s="twoway" title="Two-way: motifs face up and down in turn, fabric can be cut either way (with Rotation Off they stay upright and are mirrored instead)">Two-way</div><div class="tab" data-s="fractal" title="Fractal: every motif at four sizes, each 0.618 (golden ratio) of the one before; the largest are spread by a quasi-random sequence, the smaller ones fill the gaps">Fractal</div></div></div><div class="grp"><b>Repeat</b><div class="tabs"><div class="tab" data-s="grid" title="Ordered repeat: half drop, brick or straight, picked by score">Grid</div><div class="tab" data-s="fulldrop" title="Full drop: the motifs repeat in straight rows and columns">Full drop</div><div class="tab" data-s="halfdrop" title="Half drop: every other column drops by half a cell">Half drop</div><div class="tab" data-s="brick" title="Half brick: every other row shifts by half a cell">Half brick</div><div class="tab" data-s="mirror" title="Mirror / flip: motifs mirrored left-right (and upside down) in a repeat or a mirrored scatter">Mirror</div><div class="tab" data-s="diagonal" title="Diagonal: the selected motifs in turn, upright, in dense diagonal rows; the lower motif covers the stem of the one above">Diagonal</div><div class="tab" data-s="columns" title="Columns: the selected motifs in turn, in vertical chains (the head sits on the stem end above), neighbour columns drop by half; mirrored every other motif or every other column">Columns</div></div></div><div class="grp"><b>Structure</b><div class="tabs"><div class="tab" data-s="symmetry" title="Whole motifs repeated by turns and mirrors (pinwheel, half-turn, mirror, rosette)">Symmetry</div><div class="tab" data-s="mosaic" title="Kaleidoscope: a piece of a scatter mirrored over the plane">Mosaic</div><div class="tab" data-s="stripe" title="Stripe: motifs in horizontal bands with small accents between">Stripe</div><div class="tab" data-s="lattice" title="Ogee / diamond / scale: a drawn framework with a motif in every cell">Lattice</div><div class="tab" data-s="trailing" title="Trailing / meander: wavy vines join the motifs into one line">Trailing</div><div class="tab" data-s="morris" title="Morris: Packed laid out like a William Morris print: mirrored in pairs (turnover), large motifs on the bends of an invisible meander, medium ones along it, small ones fill the gaps">Morris</div><div class="tab" data-s="botanical" title="Botanical: the motifs grow out of one another, like a Jacobean print: every stem end hides behind a neighbour, the motifs turn along a slow flow, large flowers first, leaves and sprigs grow from them and fill the gaps">Botanical</div></div></div><div class="grp"><b>Placed</b><div class="tabs"><div class="tab" data-s="border" title="Border / placement: a band along one edge (repeats left-right), or one engineered bouquet">Border</div><div class="tab" data-s="medallion" title="Medallion / mandala: radial symmetry about the centre, a single image or repeated as a pattern (Repeat below)">Medallion</div></div></div><div class="grp"><b>Collection</b><div class="tabs"><div class="tab" data-s="collection" title="Collection: a hero print with all motifs + coordinates in the same palette (tossed blender, geometric, stripe, check, trailing). More gives the next collection.">Collection</div></div></div></div>
<div class="row" data-k="scale"><b>Size</b><div class="opt" data-v="0.75">S</div><div class="opt on" data-v="1">M</div><div class="opt" data-v="1.35">L</div><div class="opt" data-v="1.8">XL</div></div>
<div class="row dens" title="How close the motifs are (Airy leaves background, Dense overlaps more)"><b>Density</b><input type="range" id="dens" min="-2" max="2" step="0.5" value="0"><span id="densv" class="sv">Normal</span></div>
<div class="row drop" title="Diagonal: how far every next column moves down (a share of the step); about 1/2 is a classic half drop, less gives a gentler diagonal"><b>Drop</b><input type="range" id="drop" min="0.15" max="0.85" step="0.05" value="0.4"><span id="dropv" class="sv">40%</span></div>
<div class="row mir" data-k="mirror" title="Columns: mirror every other motif in a column, or every other column"><b>Mirror</b><div class="opt on" data-v="motif">Each motif</div><div class="opt" data-v="column">Each column</div></div>
<div class="row med" data-k="medallion" title="Medallion: one image, or the medallion repeated as a seamless pattern (in straight rows, or every other column dropped by half), small motifs fill the gaps"><b>Repeat</b><div class="opt on" data-v="single">Single</div><div class="opt" data-v="grid">Grid</div><div class="opt" data-v="halfdrop">Half drop</div></div>
<div class="row stem" title="Morris: how far the invisible line the motifs follow meanders (low: almost straight columns, high: a deep ogee)"><b>Wave</b><input type="range" id="stemv" min="0" max="1" step="0.1" value="0.6"><span id="stemvv" class="sv">60%</span></div>
<div class="row" id="gaprow" title="Space between the motifs: Tight lets them touch, Wide leaves more background. In Grid, Stripe, Lattice, Trailing it sets the gap in the repeat."><b>Spacing</b><input type="range" id="gap" min="-1" max="3" step="0.25" value="0"><span id="gapv">Normal</span></div>
<div class="row" data-k="bg"><b>Background</b><div class="opt on" data-v="flat">Flat</div><div class="opt" data-v="mesh">Mesh</div></div>
<div class="row" title="Your own background colours: an opened pattern is shown on exactly these (on suggested colours only while this is empty). Click a colour to remove it."><b>My colours</b><div id="colors"><span id="addw"><span id="addc">+ Add colour</span><span id="cpop"><input type="color" id="pickc" value="#f3e4b5" title="Pick a colour"><input id="hexc" value="#F3E4B5" title="Colour code, e.g. #C5D8DF"><span id="cadd">Add</span></span></span><span id="sugg" title="Suggest backgrounds that suit the selected motifs' colours">Suggest</span></div></div>
<div id="suggs"></div>
<div class="row" data-k="rotation"><b>Rotation</b><div class="opt on" data-v="auto">Auto</div><div class="opt" data-v="off">Off</div><div class="opt" data-v="tilt">Tilt</div><div class="opt" data-v="free">Free</div></div>
<div class="row" data-k="layer" id="layerrow" style="display:none" title="Motifs drawn in layers (outlines, fills, background): the pattern with all layers, only the outlines (line art) or only the fills"><b>Layers</b><div class="opt on" data-v="">All</div><div class="opt" data-v="outlines">Lines</div><div class="opt" data-v="fills">Fills</div></div>
<p class="hint">Corner badge on a motif: &#8635; turns freely &middot; &#8593; upright only &middot; &#8593;&#9662; upright, bottom end hidden under another motif &middot; &#8593;&#9652; upright, top end hidden &middot; bottom badge (100%): this motif's own size, &minus; smaller, + bigger, or scroll</p>
<button id="go" disabled>Compose</button> <button id="autoopen" title="Auto: every layout by itself, the best of each, for the selected motifs, for every motif of the folder, or for the best motif sets of the folder. Results in groups you can export on your backgrounds">Auto</button> <button id="fit" title="Fit: how well the selected motifs go together, and the best sets. One motif picked: its best partners">Fit</button> <span id="count">0 motifs selected</span><span id="mybtn" title="My collection: the patterns you starred. Open to see them, remove some, or export them all at once"><i>&#9733;</i> My collection <b>0</b></span></div>
<label id="upl" title="Your motifs stay on the server for 3 hours after your last visit, then they are deleted"><b>+ Upload motifs</b><br>SVG or PNG, up to 40, or drop them here<input type="file" id="uplf" multiple accept=".svg,.png,image/svg+xml,image/png" hidden></label><div id="gallery"></div></div>
<div id="main"><p id="status">Pick motifs on the left, choose a layout, press Compose.</p><div id="coll"><span id="chips"></span><button id="savecoll">Save collection</button></div><div id="cards"></div></div>
<div id="vars"><p id="varstatus" style="margin:0 0 12px;color:#7a7266">Backgrounds</p><div id="vargrid"></div><div id="varbar"><button id="saveall">Save all</button><button id="cf" title="Creative Fabrica pack: two 3:2 preview images + a ZIP with an SVG, EPS (needs Inkscape) and a 5000x5000 PNG (300 dpi) for every background and a transparent one">Creative Fabrica</button><button id="as" title="Adobe Stock pattern set: the first 3 backgrounds side by side on white with soft shadows, as one EPS (vector, needs Inkscape) + the same JPEG, and a row in adobe_stock.csv with an English title and keywords">Adobe Stock</button><button class="ghost" id="markv" title="Add this pattern to My collection (without background)">&#9734; Add to collection</button><button class="ghost" id="varclose">Close</button></div></div>
<div id="mine"><p id="minestatus" style="margin:0 0 12px;color:#7a7266">My collection</p><div id="minegrid"></div><div id="minebar"><button id="mineexpbg" title="Every pattern here without background and on My colours (the suggested backgrounds while My colours is empty): 5000 px PNG + SVG (+ EPS with Inkscape)">Export with backgrounds</button><button id="mineexp" title="Every pattern here without background: a 5000x5000 transparent PNG (300 dpi) + SVG (+ EPS with Inkscape), named pattern_001... in composed_patterns/my_collections/collection_NNN">Export without background</button><button class="ghost" id="mineclose">Close</button></div></div>
<div id="auto"><div id="autotop"><b>Auto</b>
<button data-mode="all" title="The selected motifs in every layout; the best pattern of each layout">All layouts: selected motifs</button>
<button data-mode="best" title="Fit finds up to 5 motif sets of the folder that go together best; each set in every layout">Best sets of the folder</button>
<button data-mode="each" title="Every motif of the folder alone, in every layout (takes long: about 2 minutes per motif)">Each motif of the folder</button>
<span id="autostatus"></span></div><div id="autogroups"></div>
<div id="autobar"><button class="ghost" id="autostop" style="display:none">Stop</button><button class="ghost" id="autoclose">Close</button></div></div>
<div id="fitbox"><div id="fitbody"></div><div id="fitbar" style="position:fixed;left:50%;bottom:22px;transform:translateX(-50%);background:#fff;padding:8px;border-radius:12px;box-shadow:0 2px 14px #0005"><button class="ghost" id="fitclose">Close</button></div></div>
<div id="zoom"><div id="zoombar"><span id="zscale" title="Scale of the saved file: 50% and 33% repeat the pattern 2x2 or 3x3 in the same tile (smaller motifs), 200% makes the tile twice as large"><span data-v="0.3333">33%</span><span data-v="0.5">50%</span><span data-v="1" class="on">100%</span><span data-v="2">200%</span></span><button id="save">Save PNG</button><button id="savesvg" title="The same tile as an SVG: SVG motifs stay vectors, PNG motifs are embedded as images. Seamless like the PNG.">Save SVG</button><button class="ghost" id="close">Close</button></div></div>
<script>
const SITE='@SITE@'==='1';
if(SITE){const plain=window.fetch;   // website: a saved file arrives as a download
 window.fetch=async(...a)=>{const r=await plain(...a);
  if(typeof a[0]==='string'&&a[0].startsWith('/api/'))r.clone().json().then(d=>{if(d&&d.download){const l=document.createElement('a');
   l.href=d.download;l.download='';document.body.append(l);l.click();l.remove();}}).catch(()=>{});
  return r;};}
(()=>{const f=document.getElementById('folder');if(SITE){f.remove();return;}
 f.onclick=async()=>{if(f.dataset.busy)return;f.dataset.busy=1;const old=f.innerHTML;f.innerHTML='&#128193; choose a folder in the window that opened\u2026';
  try{const r=await fetch('/api/folder',{method:'POST',body:'{}'});const d=await r.json();
   if(d.error){f.innerHTML=old;status(d.error,true);}else if(d.cancelled)f.innerHTML=old;else location.reload();}
  catch(e){f.innerHTML=old;}delete f.dataset.busy;};})();
(()=>{const sw=document.getElementById('mathsw');let off=false;try{off=localStorage.getItem('nomath')==='1';}catch(e){}
 const show=()=>{document.body.classList.toggle('nomath',off);sw.textContent='math: '+(off?'off':'on');};show();
 sw.onclick=()=>{off=!off;try{localStorage.setItem('nomath',off?'1':'0');}catch(e){}show();};})();
let names={},style='dense',picked=new Set(),current=null,collection=null,opts={scale:'1',rotation:'auto',bg:'flat',mirror:'motif',medallion:'single',layer:''},layered=new Set(),gap=0,dens=0,drop=0.4,stem={wave:0.6};
const SIZES=[0.5,0.7,0.85,1,1.2,1.45,1.75,2.1];
function showSize(b,v){b.dataset.v=v;b.querySelector('b').textContent=Math.round(v*100)+'%';b.classList.toggle('set',v!=1);
 b.title='Size of this motif: '+Math.round(v*100)+'% (\u2212 smaller, + bigger, or scroll)';}
function gapText(v){return v==0?'Normal':v<0?'Tight':v<=1?'Loose':v<=2?'Wide':'Very wide';}
const $=s=>document.querySelector(s),status=(t,warn)=>{$('#status').textContent=t;$('#status').classList.toggle('warn',!!warn);};
const MODES=['','upright','bottom','top'],MODE_TEXT={'':'\u21bb','upright':'\u2191','bottom':'\u2191\u25be','top':'\u2191\u25b4'},
 MODE_TIP={'':'Turns freely (click: upright only)','upright':'Upright only (click: hide bottom end)','bottom':'Upright, bottom end hidden under another motif (click: hide top end)','top':'Upright, top end hidden under another motif (click: turns freely)'};
function showMode(b,m){b.dataset.m=m||'';b.textContent=MODE_TEXT[b.dataset.m];b.title=MODE_TIP[b.dataset.m];b.classList.toggle('set',!!m);}
function refresh(){$('#layerrow').style.display=[...picked].some(i=>layered.has(i))?'':'none';if(!$('#cards').children.length)$('#coll').style.display='none';$('#count').textContent=picked.size+' motifs selected';$('#go').disabled=!picked.size;
 $('#go').textContent=$('#cards').children.length?'More':'Compose';}
fetch('/api/motifs').then(r=>r.json()).then(list=>{const groups={};
 if(SITE&&!list.length)status('Upload your motifs (SVG or PNG with a transparent background), pick some, choose a layout, press Compose.');
 list.forEach(m=>{if(m.layered)layered.add(m.id);});
 list.forEach(m=>(groups[m.group]=groups[m.group]||[]).push(m));
 for(const g in groups){const h=document.createElement('h3');h.textContent=(g||'motifs')+' ('+groups[g].length+')';
  const box=document.createElement('div');box.className='thumbs';
  groups[g].forEach(m=>{const d=document.createElement('div');d.className='t';d.title=m.name;d.dataset.id=m.id;names[m.id]=m.name;
   d.style.backgroundImage='url(/thumb/'+m.id+')';
   const b=document.createElement('span');b.className='mode';showMode(b,m.mode);d.append(b);
   const z=document.createElement('span');z.className='msize';z.innerHTML='<i>\u2212</i><b></b><i>+</i>';showSize(z,m.size||1);d.append(z);
   const resize=async step=>{const i=SIZES.indexOf(+z.dataset.v),next=SIZES[Math.max(0,Math.min(SIZES.length-1,(i<0?3:i)+step))];
    if(next==+z.dataset.v)return;showSize(z,next);
    const r=await fetch('/api/motif',{method:'POST',body:JSON.stringify({id:m.id,size:next})});const data=await r.json();
    if(data.error){status(data.error);return;}showSize(z,data.size);$('#cards').innerHTML='';refresh();};
   z.onclick=e=>{e.stopPropagation();resize(e.target==z.firstChild?-1:1);};
   z.oncontextmenu=e=>{e.preventDefault();e.stopPropagation();resize(-1);};
   z.onwheel=e=>{e.preventDefault();e.stopPropagation();resize(e.deltaY<0?1:-1);};
   b.onclick=async e=>{e.stopPropagation();const next=MODES[(MODES.indexOf(b.dataset.m)+1)%MODES.length];
    const r=await fetch('/api/motif',{method:'POST',body:JSON.stringify({id:m.id,mode:next})});const data=await r.json();
    if(data.error){status(data.error);return;}showMode(b,data.mode);$('#cards').innerHTML='';refresh();};
   d.onclick=()=>{picked.has(m.id)?picked.delete(m.id):picked.add(m.id);d.classList.toggle('on');$('#cards').innerHTML='';refresh();};box.append(d);});
  h.onclick=()=>{const all=[...box.children],on=all.every(d=>d.classList.contains('on'));
   all.forEach(d=>{if(d.classList.contains('on')===on)d.click();});};
  $('#gallery').append(h,box);}});
document.querySelectorAll('.tab').forEach(t=>t.onclick=()=>{document.querySelectorAll('.tab').forEach(x=>x.classList.remove('on'));
 t.classList.add('on');style=t.dataset.s;document.body.classList.toggle('diagonal',style=='diagonal');document.body.classList.toggle('columns',style=='columns');document.body.classList.toggle('morris',style=='morris');document.body.classList.toggle('medallion',style=='medallion');$('#cards').innerHTML='';refresh();});
document.querySelectorAll('.opt').forEach(o=>o.onclick=()=>{const row=o.parentElement;
 row.querySelectorAll('.opt').forEach(x=>x.classList.remove('on'));o.classList.add('on');
 opts[row.dataset.k]=o.dataset.v;$('#cards').innerHTML='';refresh();});
let colors=[];try{colors=JSON.parse(localStorage.getItem('pc2colors')||'[]').filter(c=>/^#[0-9a-f]{6}$/i.test(c));}catch(e){}
try{if(!localStorage.getItem('pc2f3e4b5')){colors=['#f3e4b5',...colors.filter(c=>c!=='#f3e4b5')].slice(0,6);localStorage.setItem('pc2f3e4b5','1');localStorage.setItem('pc2colors',JSON.stringify(colors));}}catch(e){if(!colors.length)colors=['#f3e4b5'];}
function showColors(){$('#colors').querySelectorAll('.cc').forEach(x=>x.remove());
 colors.forEach((c,i)=>{const d=document.createElement('span');d.className='cc';d.style.background=c;d.title=c+' (click to remove)';
  d.onclick=()=>{colors.splice(i,1);saveColors();};$('#addw').before(d);});
 $('#addw').style.display=colors.length>=6?'none':'';}
function saveColors(){try{localStorage.setItem('pc2colors',JSON.stringify(colors));}catch(e){}showColors();if(opened)openVariants(opened);}
$('#sugg').onclick=async()=>{if(!picked.size){status('Pick motifs first, then press Suggest.');return;}
 $('#sugg').textContent='...';
 try{const r=await fetch('/api/suggest_bg',{method:'POST',body:JSON.stringify({ids:[...picked]})});const data=await r.json();
  if(data.error){status(data.error,true);return;}
  $('#suggs').innerHTML='';data.suggestions.forEach(s=>{const d=document.createElement('span');d.style.background=s.hex;
   d.title=s.name+' '+s.hex+', contrast '+s.contrast+':1 (click: add to My colours)';
   d.onclick=()=>{colors=[s.hex,...colors.filter(c=>c!==s.hex)].slice(0,6);d.remove();saveColors();};$('#suggs').append(d);});
 }finally{$('#sugg').textContent='Suggest';}};
function addColor(c){c=c.toLowerCase();if(!colors.includes(c)&&colors.length<6){colors.push(c);saveColors();}}
function hexOf(t){const m=String(t).replace(/\s+/g,'').match(/#?([0-9a-f]{6}|[0-9a-f]{3})(?![0-9a-f])/i);if(!m)return null;
 let v=m[1];if(v.length===3)v=v.replace(/./g,'$&$&');return '#'+v.toLowerCase();}
function closePop(){$('#cpop').classList.remove('on');}
$('#addc').onclick=e=>{e.stopPropagation();const p=$('#cpop');p.classList.toggle('on');if(p.classList.contains('on')){$('#hexc').focus();$('#hexc').select();}};
$('#cpop').onclick=e=>e.stopPropagation();document.addEventListener('click',closePop);
$('#pickc').oninput=e=>{$('#hexc').value=e.target.value.toUpperCase();$('#hexc').style.borderColor='';};
$('#hexc').oninput=e=>{const c=hexOf(e.target.value);e.target.style.borderColor=c||!e.target.value?'':'#c0392b';if(c)$('#pickc').value=c;};
function addFromPop(){const c=hexOf($('#hexc').value);if(!c){$('#hexc').style.borderColor='#c0392b';return;}addColor(c);closePop();}
$('#cadd').onclick=addFromPop;
$('#hexc').onkeydown=e=>{if(e.key==='Enter')addFromPop();else if(e.key==='Escape')closePop();};
showColors();
$('#gap').oninput=e=>{gap=+e.target.value;$('#gapv').textContent=gapText(gap)+(gap?' '+(gap>0?'+':'')+gap:'');$('#cards').innerHTML='';refresh();};
$('#dens').oninput=e=>{dens=+e.target.value;$('#densv').textContent=dens==0?'Normal':(dens<0?'Airy ':'Dense ')+(dens>0?'+':'')+dens;$('#cards').innerHTML='';refresh();};
$('#drop').oninput=e=>{drop=+e.target.value;$('#dropv').textContent=Math.round(drop*100)+'%';$('#cards').innerHTML='';refresh();};
$('#stemv').oninput=e=>{stem.wave=+e.target.value;$('#stemvv').textContent=Math.round(stem.wave*100)+'%';$('#cards').innerHTML='';refresh();};
$('#go').onclick=async()=>{$('#go').disabled=true;status('Composing and scoring layouts...');
 const r=await fetch('/api/compose',{method:'POST',body:JSON.stringify({ids:[...picked],style,scale:+opts.scale,rotation:opts.rotation,bg:opts.bg,spacing:gap,colors,density:dens,drop,mirror:opts.mirror,medallion:opts.medallion,layer:opts.layer,stem})});const data=await r.json();
 if(data.error){status(data.error,true);refresh();return;}
 $('#cards').innerHTML='';$('#cards').classList.toggle('board',!!data.collection);collection=data.collection||null;
 $('#coll').style.display=collection?'flex':'none';
 $('#chips').innerHTML=(data.palette||[]).map(c=>'<span class="chip" title="'+c+'" style="display:inline-block;background:'+c+'"></span>').join(' ');
 data.results.forEach(c=>{const d=document.createElement('div');d.className='card';if(c.piece)d.classList.add(c.piece);
  d.style.backgroundImage='url(/tile/'+c.id+')';d.innerHTML='<span>'+c.label+'</span>';
  if(c.repeat==='x')d.classList.add('rx');if(c.repeat==='none')d.classList.add('r0');
  d.onclick=()=>collection?zoom(c.id,c.repeat):openVariants(c);
  d.dataset.id=c.id;if(!collection)d.append(starEl(c.id,false));
  if(collection||!(c.info||[]).length){$('#cards').append(d);return;}
  const cell=document.createElement('div');cell.className='cell';const info=document.createElement('div');info.className='info';
  c.info.forEach(line=>{const p=document.createElement('div');p.textContent=line;info.append(p);});
  cell.append(d,info);$('#cards').append(cell);});
 if(data.warning)status(data.warning,true);
 else if(collection)status('Collection: hero + coordinates in one palette. Click a piece to see its repeat, or save the whole collection. More gives another one.');
 else status('Best '+data.results.length+' layouts, motifs only. Click one to see it on all backgrounds and save.');refresh();};
$('#savecoll').onclick=async()=>{const b=$('#savecoll');b.disabled=true;b.textContent='Saving (6 tiles, PNG + SVG)...';
 const r=await fetch('/api/save_collection',{method:'POST',body:JSON.stringify({id:collection})});const data=await r.json();
 b.disabled=false;b.textContent='Save collection';status(data.error||('Collection saved: '+data.path));};
$('#close').onclick=()=>$('#zoom').style.display='none';
function zoom(id,repeat){current=id;const z=$('#zoom').style;z.backgroundImage='url(/tile/'+id+'?t='+Date.now()+')';
 z.backgroundColor=repeat==='none'?'#e9e5dd':'#fff';
 z.backgroundSize=repeat==='none'?'contain':'34% auto';z.backgroundRepeat=repeat==='none'?'no-repeat':repeat==='x'?'repeat-x':'repeat';
 z.backgroundPosition=repeat==='xy'?'0 0':'center';z.display='block';}
let opened=null,variants=[];
function pickOnly(ids){picked=new Set(ids);document.querySelectorAll('#gallery .t').forEach(d=>d.classList.toggle('on',picked.has(+d.dataset.id)));$('#cards').innerHTML='';refresh();$('#fitbox').style.display='none';}
const fthumb=(id,tip)=>'<img src="/thumb/'+id+'" title="'+(tip||names[id]||'')+'">',heat=v=>'background:hsl('+Math.round(Math.max(0,Math.min(1,(v-40)/45))*110)+',55%,82%)';
$('#fit').onclick=async()=>{if(!picked.size){status('Pick one motif (its best partners) or several (how they fit), then press Fit.');return;}
 $('#fitbox').style.display='block';$('#fitbody').textContent='Measuring the motifs...';
 const r=await fetch('/api/fit',{method:'POST',body:JSON.stringify({ids:[...picked]})});const d=await r.json();
 if(d.error){$('#fitbody').textContent=d.error;return;}
 let h='';
 if(d.partners){h='<b>Goes best with '+fthumb(d.lead)+'</b> <span class="small">(pair score, 100 = very well; click a set to select it)</span><br>';
  for(let n=1;n<=Math.min(3,d.partners.length);n++){const ps=d.partners.slice(0,n),ids=[d.lead,...ps.map(p=>p.id)];
   h+='<div class="set" data-ids="'+ids.join(',')+'">'+ids.map(i=>fthumb(i)).join('')+' <span>'+ps.map(p=>Math.round(p.score)).join(' / ')+'</span></div><br>';}
 }else{
  h+='<b>Best sets</b> <span class="small">(mean pair score; click to select)</span><br>';
  d.sets.forEach(s=>{h+='<div class="set" data-ids="'+s.ids.join(',')+'">'+s.ids.map(i=>fthumb(i)).join('')+' <span>'+Math.round(s.score)+'</span></div><br>';});
  if(d.misfits.length)h+='<p style="color:#a3271b">Does not fit the others: '+d.misfits.map(m=>m.name+' ('+Math.round(m.score)+')').join(', ')+'</p>';
  const ms={};d.motifs.forEach(m=>ms[m.id]=m);const ids=d.motifs.map(m=>m.id),get=(a,b)=>d.pairs.find(p=>(p.a==a&&p.b==b)||(p.a==b&&p.b==a));
  const tip=m=>m.name+'\nweight '+m.weight.toFixed(2)+', lightness '+Math.round(m.lightness)+'\nlong '+m.elongation.toFixed(2)+', round '+m.roundness.toFixed(2)+', lacy '+m.lacy.toFixed(2);
  h+='<b>How well they go together</b> <span class="small">(100 = very well: '+Object.entries(d.weights).map(([k,v])=>k+' '+Math.round(v*100)+'%').join(', ')+'; hover a number for its parts, a motif for its measurements)</span><table><tr><th></th>'+ids.map(i=>'<th>'+fthumb(i,tip(ms[i]))+'</th>').join('')+'</tr>';
  ids.forEach(a=>{h+='<tr><th>'+fthumb(a,tip(ms[a]))+'</th>'+ids.map(b=>{if(a==b)return '<td>&middot;</td>';const p=get(a,b);
   return '<td style="'+heat(p.score)+'" title="'+Object.entries(p.parts).map(([k,v])=>k+' '+Math.round(v*100)).join(', ')+'">'+Math.round(p.score)+'</td>';}).join('')+'</tr>';});
  h+='</table>';}
 $('#fitbody').innerHTML=h;$('#fitbody').querySelectorAll('.set').forEach(e=>e.onclick=()=>pickOnly(e.dataset.ids.split(',').map(Number)));};
$('#fitclose').onclick=()=>{$('#fitbox').style.display='none';};
const post=(u,b)=>fetch(u,{method:'POST',body:JSON.stringify(b)}).then(r=>r.json());
function setCount(n){$('#mybtn b').textContent=n;$('#mybtn').style.display=n?'inline-block':'none';}
function showStar(s,on){s.classList.toggle('on',on);s.textContent=on?'\u2605':'\u2606';s.title=on?'In My collection (click to remove)':'Add to My collection';}
function starEl(id,on){const s=document.createElement('b');s.className='star';showStar(s,on);
 s.onclick=async e=>{e.stopPropagation();const d=await post('/api/mark',{id});if(d.error){status(d.error,true);return;}
  showStar(s,d.marked);setCount(d.count);};return s;}
function cardStar(id,on){const c=$('#cards').querySelector('.card[data-id="'+id+'"] .star');if(c)showStar(c,on);}
function showMarkv(on){const b=$('#markv');b.classList.toggle('on',on);b.innerHTML=on?'\u2605 In collection':'\u2606 Add to collection';
 b.title=on?'In My collection (click to remove)':'Add this pattern to My collection (without background)';}
$('#markv').onclick=async()=>{if(!opened)return;const d=await post('/api/mark',{id:opened.id});
 if(d.error){$('#varstatus').textContent=d.error;return;}showMarkv(d.marked);cardStar(opened.id,d.marked);setCount(d.count);};
async function openMine(){$('#mine').style.display='block';$('#minestatus').textContent='Loading My collection...';
 const d=await post('/api/marks',{});if(d.error){$('#minestatus').textContent=d.error;return;}
 $('#minegrid').innerHTML='';setCount(d.marks.length);
 const src=new Set(d.marks.map(m=>m.source));
 $('#cards').querySelectorAll('.card[data-id]').forEach(c=>{const s=c.querySelector('.star');if(s)showStar(s,src.has(c.dataset.id));});
 d.marks.forEach(m=>{const c=document.createElement('div');c.className='card';c.style.backgroundImage='url(/tile/'+m.tile+')';
  if(m.repeat==='x')c.classList.add('rx');if(m.repeat==='none')c.classList.add('r0');
  c.innerHTML='<span>'+m.id+'</span><b class="del" title="Remove from My collection">\u00d7</b>';
  c.querySelector('.del').onclick=async e=>{e.stopPropagation();const r=await post('/api/unmark',{id:m.id});
   if(r.error){$('#minestatus').textContent=r.error;return;}c.remove();setCount(r.count);if(m.source)cardStar(m.source,false);mineText(r.count);};
  c.onclick=()=>openVariants({id:m.tile});$('#minegrid').append(c);});
 mineText(d.marks.length,d.warning);}
function mineText(n,warn){$('#mineexp').disabled=$('#mineexpbg').disabled=!n;$('#minestatus').textContent=(warn?warn+' ':'')+(n?n+' patterns in My collection, without background. Click one to see it on the backgrounds, \u00d7 removes it.':'My collection is empty: press the star on a pattern to add it.');}
$('#mybtn').onclick=openMine;$('#mineclose').onclick=()=>$('#mine').style.display='none';
function mineExport(b,label,bgs){b.onclick=async()=>{b.disabled=true;let i=0,d;
 try{do{b.textContent='Exporting '+(i+1)+(d?' / '+d.total:'')+'...';d=await post('/api/export_marks',{index:i,backgrounds:bgs,colors});
   if(d.error)throw new Error(d.error);i++;}while(!d.done);
  $('#minestatus').textContent='Exported '+d.total+' patterns'+(bgs?' without and with backgrounds':' without background')+' (PNG 5000 px + SVG'+(d.eps?' + EPS':'')+'): '+d.path+(d.eps?'':' | no EPS: install Inkscape from inkscape.org and restart');}
 catch(err){$('#minestatus').textContent=err.message;}
 b.disabled=false;b.textContent=label;};}
mineExport($('#mineexp'),'Export without background',false);mineExport($('#mineexpbg'),'Export with backgrounds',true);
post('/api/marks',{count_only:true}).then(d=>setCount(d.count||0));
async function saveBoth(id){for(const api of ['/api/save','/api/save_svg']){
 const r=await fetch(api,{method:'POST',body:JSON.stringify({id})});const data=await r.json();if(data.error)throw new Error(data.error);
 if(api=='/api/save')var path=data.path;}return path;}
async function openVariants(c){opened=c;$('#vars').style.display='block';$('#varstatus').textContent='Putting the pattern on the backgrounds...';
 const r=await fetch('/api/variants',{method:'POST',body:JSON.stringify({id:c.id,colors})});const data=await r.json();
 if(data.error){$('#varstatus').textContent=data.error;return;}
 variants=data.variants;$('#vargrid').innerHTML='';showMarkv(!!data.marked);
 variants.forEach(v=>{const d=document.createElement('div');d.className='card';d.style.backgroundImage='url(/tile/'+v.id+')';
  if(data.repeat==='x')d.classList.add('rx');if(data.repeat==='none')d.classList.add('r0');
  d.innerHTML='<span>'+v.label+(v.hex?' '+v.hex:'')+'</span><button title="Save this one (PNG + SVG)">Save</button>'+(v.ink!=null&&v.hex?'<input type="color" class="ink" title="Line colour on this background" value="'+(v.ink||'#020202')+'">':'');
  const ink=d.querySelector('.ink');
  if(ink){ink.onclick=e=>e.stopPropagation();ink.onchange=async()=>{const r=await fetch('/api/ink',{method:'POST',body:JSON.stringify({id:v.id,ink:ink.value})});const data=await r.json();
   if(data.error){$('#varstatus').textContent=data.error;return;}d.style.backgroundImage='url(/tile/'+v.id+'?t='+Date.now()+')';};}
  const b=d.querySelector('button');
  b.onclick=async e=>{e.stopPropagation();b.disabled=true;b.textContent='Saving...';
   try{const p=await saveBoth(v.id);b.textContent='Saved';$('#varstatus').textContent='Saved: '+p;}
   catch(err){b.disabled=false;b.textContent='Save';$('#varstatus').textContent=err.message;}};
  d.onclick=()=>zoom(v.id,data.repeat);$('#vargrid').append(d);});
 $('#varstatus').textContent='This pattern on '+(variants.length-1)+(colors.length?' backgrounds from My colours.':' suggested backgrounds (add colours to My colours to see only yours).')+' Click one to see the repeat.';}
$('#varclose').onclick=()=>{$('#vars').style.display='none';opened=null;};
$('#saveall').onclick=async()=>{const b=$('#saveall');b.disabled=true;
 try{for(let i=0;i<variants.length;i++){b.textContent='Saving '+(i+1)+' / '+variants.length+'...';await saveBoth(variants[i].id);}
  $('#varstatus').textContent='Saved all '+variants.length+' (PNG + SVG) in composed_patterns';
  $('#vargrid').querySelectorAll('.card button').forEach(x=>{x.disabled=true;x.textContent='Saved';});}
 catch(err){$('#varstatus').textContent=err.message;}
 b.disabled=false;b.textContent='Save all';};
$('#cf').onclick=async()=>{const b=$('#cf'),ids=variants.filter(v=>v.hex).map(v=>v.id);
 if(!ids.length){$('#varstatus').textContent='No backgrounds: add colours to My colours first.';return;}
 b.disabled=true;b.textContent='Preparing '+ids.length+'...';$('#varstatus').textContent='Making the Creative Fabrica pack: an SVG and a 5000 px PNG for each of '+ids.length+' backgrounds and a transparent one, this takes a while...';
 try{const r=await fetch('/api/creative_fabrica',{method:'POST',body:JSON.stringify({ids})});const data=await r.json();
  $('#varstatus').textContent=data.error||('Creative Fabrica pack (2 previews + ZIP): '+data.path);}
 catch(err){$('#varstatus').textContent=err.message;}
 b.disabled=false;b.textContent='Creative Fabrica';};
$('#as').onclick=async()=>{const b=$('#as'),ids=variants.filter(v=>v.hex).map(v=>v.id);
 if(!ids.length){$('#varstatus').textContent='No backgrounds: add colours to My colours first.';return;}
 b.disabled=true;b.textContent='Preparing...';$('#varstatus').textContent='Making the Adobe Stock set from '+Math.min(3,ids.length)+' backgrounds...';
 try{const r=await fetch('/api/adobe_stock',{method:'POST',body:JSON.stringify({ids})});const d=await r.json();
  $('#varstatus').textContent=d.error||('Adobe Stock set (EPS + JPEG, title and keywords in adobe_stock.csv): '+d.path+' | '+d.title+(d.note?' | '+d.note:'')+(d.ai?' | Tick "Created using generative AI tools" when uploading':''));}
 catch(err){$('#varstatus').textContent=err.message;}
 b.disabled=false;b.textContent='Adobe Stock';};
let zscale=1;document.querySelectorAll('#zscale span').forEach(e=>e.onclick=()=>{zscale=+e.dataset.v;
 document.querySelectorAll('#zscale span').forEach(x=>x.classList.toggle('on',x===e));});
function saveAs(button,api,label){const b=$(button);b.onclick=async()=>{b.disabled=true;b.textContent='Saving...';
 const r=await fetch(api,{method:'POST',body:JSON.stringify({id:current,scale:zscale})});const data=await r.json();
 b.disabled=false;b.textContent=label;$('#zoom').style.display='none';
 status(data.error||('Saved: '+data.path),!!data.error);if(opened)$('#varstatus').textContent=data.error||('Saved: '+data.path);};}
saveAs('#save','/api/save','Save PNG');saveAs('#savesvg','/api/save_svg','Save SVG');
// Auto: every layout by itself, the best of each, in groups
let autoVersion=-1;
const autoBody=()=>({ids:[...picked],scale:+opts.scale,rotation:opts.rotation,bg:opts.bg,spacing:gap,colors,density:dens,drop,mirror:opts.mirror,medallion:opts.medallion,layer:opts.layer,stem});
function autoShow(d){$('#autostop').style.display=d.running?'':'none';
 document.querySelectorAll('#autotop button').forEach(b=>{b.disabled=d.running;b.classList.toggle('run',b.dataset.mode==='all'&&!!picked.size&&!d.running);});
 $('#autotop button[data-mode="all"]').disabled=d.running||!picked.size;
 $('#autostatus').textContent=d.error?d.error:d.running?'Building '+(d.done+1)+' / '+d.total+': '+d.now:(d.groups.length?'Click a pattern to see it on the backgrounds. Export puts every pattern of a group, without and with backgrounds (My colours), in composed_patterns/auto.':'Pick motifs for the first button, or let Auto choose from the whole folder.');
 if(d.version===autoVersion&&$('#autogroups').children.length===d.groups.length)return;autoVersion=d.version;
 $('#autogroups').innerHTML='';
 d.groups.slice().reverse().forEach(g=>{const box=document.createElement('div');box.className='agroup';
  box.innerHTML='<div class="ahead"><b></b><span class="small">'+g.results.length+' patterns'+(g.results.length?', best '+g.results[0].score:'')+'</span><button class="astar" title="Every pattern of this group into My collection">★ All to My collection</button><button class="aexp" title="Every pattern without background and on My colours (suggested backgrounds while My colours is empty): 5000 px PNG + SVG (+ EPS with Inkscape), in composed_patterns/auto">Export with backgrounds</button><b class="adel" title="Remove this group">×</b></div><div class="agrid"></div>';
  box.querySelector('b').textContent=g.name;
  g.results.forEach(r=>{const c=document.createElement('div');c.className='card';c.style.backgroundImage='url(/tile/'+r.id+')';
   if(r.repeat==='x')c.classList.add('rx');if(r.repeat==='none')c.classList.add('r0');
   const t=document.createElement('span');t.textContent=(r.marked?'★ ':'')+r.label;c.append(t);
   c.onclick=()=>openVariants({id:r.id});box.querySelector('.agrid').append(c);});
  box.querySelector('.adel').onclick=async()=>{autoShow(await post('/api/auto_remove',{group:g.id}));};
  box.querySelector('.astar').onclick=async()=>{const r=await post('/api/auto_star',{group:g.id});if(r.error){status(r.error,true);return;}setCount(r.count);autoVersion=-1;autoPoll();};
  const ex=box.querySelector('.aexp');
  ex.onclick=async()=>{ex.disabled=true;let i=0,r;
   try{do{ex.textContent='Exporting '+(i+1)+' / '+g.results.length+'...';r=await post('/api/auto_export',{group:g.id,index:i,colors});
     if(r.error)throw new Error(r.error);i++;}while(!r.done);$('#autostatus').textContent='Exported '+r.total+' patterns with backgrounds: '+r.path;}
   catch(err){$('#autostatus').textContent=err.message;}ex.disabled=false;ex.textContent='Export with backgrounds';};
  $('#autogroups').append(box);});}
async function autoPoll(){const d=await post('/api/auto_status',{});if(d.error&&!d.groups){$('#autostatus').textContent=d.error;return;}
 autoShow(d);if(d.running)setTimeout(autoPoll,2500);}
$('#autoopen').onclick=()=>{$('#auto').style.display='block';autoPoll();};
$('#autoclose').onclick=()=>{$('#auto').style.display='none';};
$('#autostop').onclick=async()=>{$('#autostop').textContent='Stopping...';await post('/api/auto_stop',{});$('#autostop').textContent='Stop';};
document.querySelectorAll('#autotop button').forEach(b=>b.onclick=async()=>{
 const d=await post('/api/auto',Object.assign(autoBody(),{mode:b.dataset.mode}));
 if(d.error){$('#autostatus').textContent=d.error;return;}autoVersion=-1;autoShow(d);setTimeout(autoPoll,1500);});
if(SITE)$('#autoopen').style.display='none';
if(SITE){const box=$('#upl');box.style.display='block';
 const send=async list=>{const fs=[...list].filter(f=>/\.(svg|png)$/i.test(f.name));if(!fs.length)return;
  status('Uploading '+fs.length+' motif'+(fs.length>1?'s':'')+'...');
  const files=await Promise.all(fs.map(f=>new Promise(ok=>{const rd=new FileReader();rd.onload=()=>ok({name:f.name,data:rd.result});rd.readAsDataURL(f);})));
  const d=await post('/api/upload',{files});if(d.error){status(d.error,true);return;}location.reload();};
 $('#uplf').onchange=e=>send(e.target.files);
 document.addEventListener('dragover',e=>{e.preventDefault();box.classList.add('over');});
 document.addEventListener('dragleave',e=>{if(!e.relatedTarget)box.classList.remove('over');});
 document.addEventListener('drop',e=>{e.preventDefault();box.classList.remove('over');send(e.dataTransfer.files);});}
</script></body></html>"""


# The browser closed the connection (page reloaded, request cancelled, images
# replaced while they were still loading). Nothing to answer, nothing broken.
GONE = (ConnectionAbortedError, ConnectionResetError, BrokenPipeError)


def code_version():
    """Short commit hash of this program (shown in the page title), e.g. 8181b40."""
    here = Path(__file__).resolve().parent
    try:
        import subprocess
        out = subprocess.run(['git', 'rev-parse', '--short', 'HEAD'], cwd=here,
                             capture_output=True, text=True, timeout=5)
        if out.returncode == 0 and out.stdout.strip():
            return out.stdout.strip()
    except Exception:
        pass
    try:                                # no git on PATH: read .git directly
        head = (here / '.git' / 'HEAD').read_text().strip()
        if head.startswith('ref: '):
            ref = head[5:]
            path = here / '.git' / ref
            if path.exists():
                return path.read_text().strip()[:7]
            for line in (here / '.git' / 'packed-refs').read_text().splitlines():
                if line.endswith(' ' + ref):
                    return line[:7]
        return head[:7]
    except Exception:
        return 'unknown'


VERSION = code_version()


# --------------------------------------------------------------------------
# Website (--site): every visitor has their own folder, motifs and results
# --------------------------------------------------------------------------
SITE_PORT = 7860            # Hugging Face Spaces expects this port
SESSION_HOURS = 3           # a visitor idle this long is forgotten, files deleted
MAX_VISITORS = 20           # one active visitor holds about 0.5 GB
MAX_MOTIFS = 40             # motifs per visitor
MAX_MOTIF_BYTES = 8 << 20   # one uploaded motif
COOKIE = 'pc2'
# one calculation at a time for everyone: the layout code keeps a few settings
# (spacing) in module globals
COMPUTE = threading.Lock()


LAST_FOLDER_FILE = Path.home() / '.patterncomposer2.json'


def remembered_folder():
    """The folder opened last time (or None)."""
    try:
        path = Path(json.loads(LAST_FOLDER_FILE.read_text(encoding='utf-8'))['folder'])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return path if path.is_dir() else None


def remember_folder(root):
    try:
        LAST_FOLDER_FILE.write_text(json.dumps(dict(folder=str(root)), ensure_ascii=False),
                                    encoding='utf-8')
    except OSError:
        pass


def ask_folder(start=None):
    """A native folder dialog on this computer (tkinter); '' when cancelled."""
    try:
        import tkinter
        from tkinter import filedialog
    except ImportError:
        raise ValueError('No folder dialog here (tkinter is missing): start the program'
                         ' with the folder, python PatternComposer2.py D:\\motifs')
    try:
        window = tkinter.Tk()
    except tkinter.TclError as error:
        raise ValueError(f'No folder dialog here ({error}): start the program with the'
                         ' folder, python PatternComposer2.py D:\\motifs')
    window.withdraw()
    window.attributes('-topmost', True)
    try:
        window.update()
        return filedialog.askdirectory(parent=window, title='PatternComposer 2: folder of motifs',
                                       initialdir=str(start) if start else None,
                                       mustexist=True) or ''
    finally:
        window.destroy()


def open_folder(text):
    """A Composer on a folder (a motif file: its folder), checked."""
    root = Path(str(text).strip().strip('"\''))
    if not root.is_dir() and root.parent.is_dir() and (
            root.is_file() or any(root.parent.glob(root.name + '.*'))):
        root = root.parent                     # a motif file was given: use its folder
    if not root.is_dir():
        raise ValueError(f'Folder not found: {root}')
    composer = Composer(root)
    if not composer.motifs:
        raise ValueError(f'No SVG or PNG motifs found in {root}')
    return composer


class Visitors:
    """Local use: the one composer on the given folder. Website: a composer per
    visitor (cookie) on a fresh temporary folder."""

    def __init__(self, composer=None):
        self.local = composer
        self.site = composer is None
        self.lock = threading.Lock()
        self.visitors = {}          # cookie -> [composer, last used]
        self.base = Path(tempfile.mkdtemp(prefix='patterncomposer_site_')) if self.site else None

    def get(self, sid):
        """(composer, new cookie or None)."""
        if not self.site:
            return self.local, None
        now = time.time()
        with self.lock:
            self.forget(now)
            entry = self.visitors.get(sid) if sid else None
            new = None
            if entry is None:
                new = sid = secrets.token_urlsafe(18)
                folder = self.base / sid / 'pattern'     # file names start with 'pattern'
                folder.mkdir(parents=True)
                composer = Composer(folder)
                composer.lock = COMPUTE
                composer.downloads = {}
                entry = self.visitors[sid] = [composer, now]
            entry[1] = now
            return entry[0], new

    def forget(self, now):
        stale = [k for k, (_, t) in self.visitors.items() if now - t > SESSION_HOURS * 3600]
        if len(self.visitors) - len(stale) >= MAX_VISITORS:
            oldest = sorted(self.visitors, key=lambda k: self.visitors[k][1])
            stale += oldest[:len(self.visitors) - len(stale) - MAX_VISITORS + 1]
        for key in set(stale):
            composer, _ = self.visitors.pop(key)
            shutil.rmtree(composer.root.parent, ignore_errors=True)


def upload_motifs(composer, files):
    """Uploaded motifs ([{name, data: data URL}]) into the visitor's folder."""
    saved = 0
    for f in files:
        name = re.sub(r'[^\w.-]+', '_', Path(str(f.get('name', ''))).name).strip('._')[:80]
        suffix = Path(name).suffix.lower()
        if suffix not in ('.svg', '.png'):
            continue
        if len(composer.motifs) + saved >= MAX_MOTIFS:
            raise ValueError(f'At most {MAX_MOTIFS} motifs.')
        data = str(f.get('data', ''))
        raw = base64.b64decode(data.split(',', 1)[1] if data.startswith('data:') else data)
        if len(raw) > MAX_MOTIF_BYTES:
            raise ValueError(f'{name} is larger than {MAX_MOTIF_BYTES >> 20} MB.')
        if suffix == '.svg' and b'<svg' not in raw[:4096].lower():
            raise ValueError(f'{name} is not an SVG.')
        if suffix == '.png' and not raw.startswith(b'\x89PNG'):
            raise ValueError(f'{name} is not a PNG.')
        target, n = composer.root / name, 1
        while target.exists():
            n += 1
            target = composer.root / f'{Path(name).stem}_{n}{suffix}'
        target.write_bytes(raw)
        saved += 1
    composer.add_new_files()
    return dict(saved=saved, total=len(composer.motifs))


def offer_download(composer, answer):
    """Website: a saved file (a folder: zipped) becomes a download link; the
    path on the server is replaced by the file name."""
    text = answer.get('path', '')
    path = Path(text.split(' (')[0])
    if not path.exists():
        return answer
    if path.is_dir():
        path = Path(shutil.make_archive(str(path), 'zip', path))
    token = secrets.token_urlsafe(12)
    composer.downloads[token] = path
    answer['download'] = f'/download/{token}/{path.name}'
    answer['path'] = path.name + ' (downloaded)'
    return answer


DOWNLOADS = ('/api/save', '/api/save_svg', '/api/creative_fabrica', '/api/adobe_stock',
             '/api/export_marks', '/api/save_collection')


def hex_colors(data):
    return [c.lower() for c in data.get('colors', [])[:6]
            if isinstance(c, str) and re.fullmatch(r'#[0-9a-fA-F]{6}', c)]


def export_scale(data):
    value = float(data.get('scale', 1.0) or 1.0)
    return min(EXPORT_SCALES, key=lambda v: abs(v - value))


def compose_options(data):
    """The settings of a Compose request, checked."""
    rotation = data.get('rotation', 'auto')
    stem = data.get('stem') or {}
    return dict(
        scale=min(2.5, max(0.5, float(data.get('scale', 1.0)))),
        rotation=rotation if rotation in ROTATIONS else 'auto',
        bg='mesh' if data.get('bg') == 'mesh' else 'flat',
        gap=float(data.get('spacing', 0.0)),
        colors=hex_colors(data),
        density=float(np.clip(float(data.get('density', 0.0)), *DENSITY_RANGE)),
        drop=float(np.clip(float(data.get('drop', 0.4)), *DROP_RANGE)),
        mirror='column' if data.get('mirror') == 'column' else 'motif',
        stem=dict(wave=float(np.clip(float(stem.get('wave', MORRIS_WAVE)), 0, 1))),
        medallion=data.get('medallion', 'single'),
        layer=data.get('layer') if data.get('layer') in ('outlines', 'fills') else '')


def make_handler(visitors):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def handle(self):
            try:
                super().handle()
            except GONE:
                self.close_connection = True

        def visitor(self):
            sid = None
            for part in self.headers.get('Cookie', '').split(';'):
                key, _, value = part.strip().partition('=')
                if key == COOKIE:
                    sid = value
            composer, self.new_sid = visitors.get(sid)
            self.visitor_composer = composer
            return composer

        def send(self, body, kind='application/json', code=200, filename=None):
            if getattr(self, 'saving', False) and isinstance(body, dict) and body.get('path'):
                self.saving = False
                if 'done' not in body or body['done']:
                    body = offer_download(self.visitor_composer, body)
            if not isinstance(body, bytes):
                body = (body if isinstance(body, str) else json.dumps(body)).encode('utf-8')
            self.send_response(code)
            self.send_header('Content-Type', kind)
            if getattr(self, 'new_sid', None):
                self.send_header('Set-Cookie', f'{COOKIE}={self.new_sid}; Path=/; HttpOnly;'
                                 ' SameSite=Lax; Max-Age=' + str(SESSION_HOURS * 3600))
                self.new_sid = None
            if filename:
                self.send_header('Content-Disposition', f'attachment; filename="{filename}"')
            if kind == 'image/png':     # tiles change (line colour): never reuse an old one
                self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            try:
                composer = self.visitor()
                if self.path == '/':
                    root = '' if visitors.site else str(composer.root)
                    self.send(PAGE.replace('@VERSION@', VERSION).replace(
                        '@SITE@', '1' if visitors.site else '').replace(
                        '@FOLDERPATH@', html_escape(root)).replace(
                        '@FOLDER@', html_escape(Path(root).name or root)),
                        'text/html; charset=utf-8')
                elif self.path.startswith('/download/') and visitors.site:
                    path = composer.downloads.get(self.path.split('/')[2])
                    if not path or not path.exists():
                        self.send('not found', 'text/plain', 404)
                    else:
                        kind = {'.png': 'image/png', '.svg': 'image/svg+xml',
                                '.zip': 'application/zip'}.get(path.suffix,
                                                               'application/octet-stream')
                        self.send(path.read_bytes(), kind, filename=path.name)
                elif self.path == '/api/motifs':
                    self.send([dict(id=m.index, name=m.name, group=m.group, mode=m.mode,
                                    size=m.size, layered=m.layered)
                               for m in composer.motifs])
                elif self.path.startswith('/thumb/'):
                    motif = composer.by_index[int(self.path.split('/')[-1])]
                    with composer.lock:
                        motif.load()
                    buffer = io.BytesIO()
                    fit(motif.small, 160).save(buffer, 'PNG')
                    self.send(buffer.getvalue(), 'image/png')
                elif self.path.startswith('/tile/'):
                    self.send(composer.results[self.path.split('/')[-1].split('?')[0]]['preview'],
                              'image/png')
                else:
                    self.send('not found', 'text/plain', 404)
            except GONE:
                self.close_connection = True
            except Exception as error:
                try:
                    self.send(str(error), 'text/plain', 500)
                except GONE:
                    self.close_connection = True

        def do_POST(self):
            try:
                composer = self.visitor()
                data = json.loads(self.rfile.read(int(self.headers.get('Content-Length', 0))))
                if visitors.site and self.path in DOWNLOADS:
                    self.saving = True
                if self.path == '/api/folder' and not visitors.site:
                    path = data.get('path') or ask_folder(composer.root)
                    if not path:
                        self.send(dict(cancelled=True))
                        return
                    new = open_folder(path)
                    if getattr(composer, 'auto', None):
                        composer.auto['stop'] = True
                    visitors.local = new
                    remember_folder(new.root)
                    print(f'{len(new.motifs)} motifs found in {new.root} (subfolders included)')
                    self.send(dict(folder=str(new.root), motifs=len(new.motifs)))
                    return
                if self.path in ('/api/auto_status', '/api/auto_stop') and not visitors.site:
                    # no lock: answered while Auto builds in the background
                    if self.path == '/api/auto_stop' and getattr(composer, 'auto', None):
                        composer.auto['stop'] = True
                    self.send(composer.auto_status())
                    return
                with composer.lock:
                    if self.path == '/api/upload' and visitors.site:
                        self.send(upload_motifs(composer, data.get('files', [])[:MAX_MOTIFS]))
                    elif self.path == '/api/compose':
                        self.send(composer.compose(data['ids'], data['style'],
                                                   **compose_options(data)))
                    elif self.path.startswith('/api/auto') and visitors.site:
                        raise ValueError('Auto is not on the website yet.')
                    elif self.path == '/api/auto':
                        self.send(composer.auto_start(data.get('mode'), [int(i) for i in data.get('ids', [])],
                                                      compose_options(data)))
                    elif self.path == '/api/auto_remove':
                        self.send(composer.auto_remove(data.get('group')))
                    elif self.path == '/api/auto_star':
                        self.send(composer.auto_star(data.get('group')))
                    elif self.path == '/api/auto_export':
                        self.send(composer.auto_export(data.get('group'), int(data.get('index', 0)),
                                                       hex_colors(data)))
                    elif self.path == '/api/motif':
                        motif = composer.by_index[int(data['id'])]
                        if 'mode' in data:
                            composer.set_mode(motif.index, data.get('mode') or '')
                        if 'size' in data:
                            composer.set_size(motif.index, data['size'])
                        self.send(dict(mode=motif.mode, size=motif.size))
                    elif self.path == '/api/suggest_bg':
                        chosen = [composer.by_index[int(i)] for i in data.get('ids', [])]
                        if not chosen:
                            raise ValueError('Pick motifs first.')
                        for m in chosen:
                            m.load()
                        self.send(dict(suggestions=suggest_backgrounds(chosen)))
                    elif self.path == '/api/fit':
                        self.send(composer.fit([int(i) for i in data.get('ids', [])][:12]))
                    elif self.path == '/api/variants':
                        colors = [c.lower() for c in data.get('colors', [])[:6]
                                  if isinstance(c, str)
                                  and re.fullmatch(r'#[0-9a-fA-F]{6}', c)]
                        self.send(composer.variants(str(data['id']), colors))
                    elif self.path == '/api/ink':
                        self.send(composer.set_ink(str(data['id']),
                                                   str(data.get('ink', '')).lower()))
                    elif self.path == '/api/save':
                        self.send(dict(path=composer.save(data['id'], export_scale(data))))
                    elif self.path == '/api/save_svg':
                        self.send(dict(path=composer.save_svg(data['id'], export_scale(data))))
                    elif self.path == '/api/creative_fabrica':
                        self.send(dict(path=composer.creative_fabrica(
                            [str(i) for i in data.get('ids', [])])))
                    elif self.path == '/api/adobe_stock':
                        self.send(composer.adobe_stock([str(i) for i in data.get('ids', [])]))
                    elif self.path == '/api/mark':
                        self.send(composer.toggle_mark(str(data['id'])))
                    elif self.path == '/api/unmark':
                        self.send(composer.unmark(str(data['id'])))
                    elif self.path == '/api/marks':
                        self.send(dict(count=len(composer.marks)) if data.get('count_only')
                                  else composer.list_marks())
                    elif self.path == '/api/export_marks':
                        self.send(composer.export_marks(
                            int(data.get('index', 0)),
                            hex_colors(data) if data.get('backgrounds') else None))
                    elif self.path == '/api/save_collection':
                        self.send(dict(path=composer.save_collection(data['id'])))
                    else:
                        self.send(dict(error='unknown request'), code=404)
            except GONE:
                self.close_connection = True
            except Exception as error:
                try:
                    self.send(dict(error=str(error)))
                except GONE:
                    self.close_connection = True

    return Handler


def main():
    args, port = sys.argv[1:], PORT
    if args and args[0] in ('-h', '--help'):
        print(__doc__)
        return
    if '--site' in args:
        args.remove('--site')
        port = int(os.environ.get('PORT', SITE_PORT))
        if '--port' in args:
            port = int(args[args.index('--port') + 1])
        server = ThreadingHTTPServer(('0.0.0.0', port), make_handler(Visitors()))
        print(f'PatternComposer 2 website, version {VERSION}, port {port}')
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print('Stopped.')
        return
    if '--port' in args:                       # optional: --port 8762
        at = args.index('--port')
        try:
            port = int(args[at + 1])
        except (IndexError, ValueError):
            raise SystemExit('Usage: --port NUMBER, e.g. --port 8762')
        del args[at:at + 2]
    text = ' '.join(args).strip()
    if not text:                               # no folder given: the last one, or ask
        text = str(remembered_folder() or '')
        if not text:
            try:
                text = ask_folder()
            except ValueError as error:
                raise SystemExit(str(error))
        if not text:
            print(__doc__)
            return
    try:
        composer = open_folder(text)
    except ValueError as error:
        raise SystemExit(str(error))
    root = composer.root
    remember_folder(root)
    print(f'{len(composer.motifs)} motifs found in {root} (subfolders included)')
    while True:
        try:
            server = ThreadingHTTPServer(('127.0.0.1', port), make_handler(Visitors(composer)))
            break
        except OSError:
            port += 1
    url = f'http://127.0.0.1:{port}/'
    print(f'PatternComposer 2, version {VERSION}')
    print(f'Open {url}   (Ctrl+C to stop)')
    threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print('Stopped.')


if __name__ == '__main__':
    main()
