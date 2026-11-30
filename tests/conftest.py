"""Shared fixtures for the PatternComposer2 tests.

The tests build a small folder of synthetic motifs (drawn with Pillow) so they
need nothing but the packages the app itself needs. Run from the repo folder:

    py -m pytest              (Windows)
    python3 -m pytest         (macOS / Linux)
"""
import math
import random
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import PatternComposer2 as pc  # noqa: E402

SIDE = 400


def _canvas():
    return Image.new('RGBA', (SIDE, SIDE), (0, 0, 0, 0))


def draw_rose():
    """Busy round flower (becomes a hero: lots of detail)."""
    image = _canvas()
    d = ImageDraw.Draw(image)
    c = SIDE / 2
    for k in range(8):
        t = 2 * math.pi * k / 8
        x, y = c + 105 * math.cos(t), c + 105 * math.sin(t)
        d.ellipse((x - 75, y - 75, x + 75, y + 75), fill=(196, 40, 60, 255),
                  outline=(90, 10, 30, 255), width=8)
    for r, col in ((90, (230, 90, 110, 255)), (55, (150, 20, 40, 255)),
                   (25, (250, 200, 80, 255))):
        d.ellipse((c - r, c - r, c + r, c + r), fill=col, outline=(80, 10, 20, 255), width=5)
    return image


def draw_leaf():
    """Long diagonal leaf: not symmetric, so it is not 'upright'."""
    image = Image.new('RGBA', (SIDE, SIDE // 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(image)
    d.ellipse((10, 20, SIDE - 10, SIDE // 2 - 20), fill=(40, 130, 60, 255))
    d.line((20, SIDE // 4, SIDE - 20, SIDE // 4), fill=(20, 70, 30, 255), width=6)
    for k in range(1, 7):
        x = 40 + k * 48
        d.line((x, SIDE // 4, x + 30, SIDE // 4 - 50), fill=(20, 70, 30, 255), width=4)
    return image.rotate(25, expand=True)


def draw_tulip():
    """Left-right symmetric flower on a stem (an upright motif)."""
    image = Image.new('RGBA', (SIDE // 2, SIDE), (0, 0, 0, 0))
    d = ImageDraw.Draw(image)
    w = SIDE // 2
    d.rectangle((w / 2 - 8, 180, w / 2 + 8, SIDE - 5), fill=(50, 120, 50, 255))
    d.polygon([(w / 2, 10), (w - 10, 80), (w - 25, 200), (25, 200), (10, 80)],
              fill=(240, 150, 30, 255))
    d.polygon([(w / 2, 60), (w - 45, 120), (w / 2, 200), (45, 120)], fill=(200, 90, 20, 255))
    return image


def draw_dot():
    """Plain small dot (a filler)."""
    image = Image.new('RGBA', (120, 120), (0, 0, 0, 0))
    ImageDraw.Draw(image).ellipse((5, 5, 115, 115), fill=(40, 70, 160, 255))
    return image


def draw_star():
    image = _canvas()
    c = SIDE / 2
    pts = []
    for k in range(10):
        r = 190 if k % 2 == 0 else 80
        t = -math.pi / 2 + math.pi * k / 5
        pts.append((c + r * math.cos(t), c + r * math.sin(t)))
    ImageDraw.Draw(image).polygon(pts, fill=(235, 195, 40, 255), outline=(150, 110, 0, 255))
    return image


MOTIFS = {
    'rose.png': draw_rose,
    'leaf.png': draw_leaf,
    'tulip.png': draw_tulip,
    'dot.png': draw_dot,
    'star.png': draw_star,
}

SVG_BUD = """<svg xmlns="http://www.w3.org/2000/svg" width="200" height="300" viewBox="0 0 200 300">
  <rect x="94" y="140" width="12" height="155" fill="#3a7a3a"/>
  <ellipse cx="100" cy="90" rx="70" ry="85" fill="#a0306e"/>
  <ellipse cx="100" cy="95" rx="35" ry="50" fill="#e070a8"/>
</svg>"""


def make_folder(path, names=None, svg=False):
    path.mkdir(parents=True, exist_ok=True)
    for name, draw in MOTIFS.items():
        if names is None or name in names:
            draw().save(path / name)
    if svg:
        (path / 'bud.svg').write_text(SVG_BUD, encoding='utf-8')
    return path


@pytest.fixture(autouse=True)
def fast_and_repeatable(monkeypatch):
    """Fewer candidates and small renders (same code paths, much faster);
    fixed random seed so a failure can be reproduced."""
    monkeypatch.setattr(pc, 'CANDIDATES', 8)
    monkeypatch.setattr(pc, 'PREVIEW_PX', 192)
    monkeypatch.setattr(pc, 'TILE_PX', 384)
    monkeypatch.setattr(pc, 'REPEAT_TILE_PX', 96)
    monkeypatch.setattr(pc, 'spacing', 0.0)
    random.seed(1234)
    np.random.seed(1234)
    yield


@pytest.fixture
def composer(tmp_path):
    """A fresh Composer on a private copy of the motif folder (its settings
    file and saved patterns do not leak between tests)."""
    folder = make_folder(tmp_path / 'motifs')
    comp = pc.Composer(folder)
    for m in comp.motifs:
        m.load()
    return comp


@pytest.fixture
def motifs(composer):
    return {m.name: m for m in composer.motifs}


class Shared:
    """One Composer for the tests that only read results: every (layout,
    options) combination is composed once and reused, with its own fixed seed."""

    def __init__(self, folder):
        self.composer = pc.Composer(folder)
        for m in self.composer.motifs:
            m.load()
        self.by_index = self.composer.by_index
        self.cache = {}

    def compose(self, style, **options):
        key = (style, tuple(sorted((k, tuple(v) if isinstance(v, list) else v)
                                   for k, v in options.items())))
        if key not in self.cache:
            random.seed(repr(key))
            ids = [m.index for m in self.composer.motifs]
            answer = self.composer.compose(ids, style, **options)
            self.cache[key] = ([self.composer.results[r['id']] for r in answer['results']],
                               answer)
        return self.cache[key]


@pytest.fixture(scope='session')
def shared_store(tmp_path_factory):
    return Shared(make_folder(tmp_path_factory.mktemp('shared')))


@pytest.fixture
def shared(shared_store, fast_and_repeatable):
    return shared_store
