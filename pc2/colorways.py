"""Colorways: the opened pattern in other colours, the composition unchanged.

One colour mechanism for the whole program (pc2/recolor.py, also used by the
editor pattern_ui.py): a palette (presets, a palette from a picture) is laid on
the motif colours by OKLab groups and lightness rank, every shade kept as a
lighter / darker step; the harmonies turn every hue on the colour wheel. The
colorways appear as more cards in the Backgrounds window, so Save all exports
them together with the My colours backgrounds.
"""

import base64
import copy
import io
import json
import re
from pathlib import Path

from PIL import Image

from .backgrounds import pick_backgrounds
from .hero_collection import collection_palette
from .recolor import family_mapping, image_palette, pixel_shares, shifted

PRESETS = {                             # name: (background, motif colours)
    'nordic': ('#f3eee4', ['#1e2a2f', '#47676b', '#9fb7b0', '#c98a5e']),
    'noir': ('#161412', ['#efe8da', '#b9ae98', '#7a6f5e']),
    'terracotta': ('#f5e9dc', ['#3e4a3d', '#7a3b26', '#c4643d', '#e3a36d']),
    'sage': ('#eef0e6', ['#2f3e34', '#6b8a6e', '#a9bfa0', '#d9a46c']),
    'navy': ('#0f2033', ['#6c8ebf', '#e0a96d', '#f1e6d2']),
    'blush': ('#fbf0ec', ['#5b3a3a', '#b5656b', '#e3a5a0', '#9cae94']),
}
HARMONIES = {                           # name: (hue turn, chroma factor, lightness inverted)
    'complement': (180, 1.0, False),
    'triad +120': (120, 1.0, False),
    'triad -120': (-120, 1.0, False),
    'muted': (0, 0.45, False),
    'night': (0, 1.0, True),
}
# the order the Colorways button goes through, COLORWAYS_SHOWN at a time
ORDER = ('complement', 'terracotta', 'sage', 'triad +120', 'navy', 'muted', 'nordic',
         'blush', 'triad -120', 'noir', 'night')
COLORWAYS_SHOWN = 6
# the user's own choice (the Colorway settings page): which entries the button
# uses, in which order, and her own palettes; kept for the next start
SETTINGS_FILE = Path.home() / '.patterncomposer2_colorways.json'
HEX = re.compile(r'^#[0-9a-f]{6}$')


def default_settings():
    out = []
    for name in ORDER:
        if name in HARMONIES:
            out.append(dict(name=name, kind='harmony', on=True))
        else:
            bg, colors = PRESETS[name]
            out.append(dict(name=name, kind='palette', on=True, bg=bg, colors=list(colors)))
    return out


def clean_settings(entries):
    """The settings as sent by the page, checked."""
    out, seen = [], set()
    for e in (entries or [])[:60]:
        name = re.sub(r'[^\w +-]', '', str(e.get('name', '')))[:30].strip() or 'palette'
        while name in seen:
            name += '+'
        seen.add(name)
        if e.get('kind') == 'harmony' and name in HARMONIES:
            out.append(dict(name=name, kind='harmony', on=bool(e.get('on', True))))
            continue
        bg = str(e.get('bg', '')).lower()
        colors = [c.lower() for c in e.get('colors', [])[:8] if HEX.match(str(c).lower())]
        if HEX.match(bg) and colors:
            out.append(dict(name=name, kind='palette', on=bool(e.get('on', True)), bg=bg,
                            colors=colors))
    return out or default_settings()


def load_settings():
    try:
        return clean_settings(json.loads(SETTINGS_FILE.read_text(encoding='utf-8')))
    except (OSError, ValueError, TypeError, AttributeError):
        return default_settings()


def hex_rgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


class ColorwaysMixin:
    def colorway_settings(self, entries=None, keep=True, reset=False):
        """The Colorway settings (read; or set them with entries / reset).
        keep: written to SETTINGS_FILE (local use; the website keeps them per visitor)."""
        if reset:
            entries = default_settings()
        if entries is not None:
            self._colorway_settings = clean_settings(entries)
            if keep:
                try:
                    SETTINGS_FILE.write_text(json.dumps(self._colorway_settings), encoding='utf-8')
                except OSError:
                    pass
        elif getattr(self, '_colorway_settings', None) is None:
            self._colorway_settings = load_settings() if keep else default_settings()
        return dict(entries=self._colorway_settings, defaults=default_settings())

    def colour_twin(self, motif, mapping):
        """The motif repainted with mapping: a hidden extra motif (like the layer
        motifs), drawn and exported as vectors like the original."""
        key = ('colorway', motif.index, tuple(sorted(mapping.items())))
        twins = self.__dict__.setdefault('twins', {})
        if key not in twins:
            index = 1_000_000 + len(twins)
            twin = copy.copy(motif)
            twin.index, twin.ink, twin.loaded = index, dict(mapping), False
            twin.name = motif.name
            twin.load()
            self.by_index[index] = twin
            twins[key] = index
        return self.by_index[twins[key]]

    def colour_facts(self, base):
        """(SVG motifs of a result, their colours, paint share of every colour)."""
        motifs = {}
        for it in base['items']:
            m = self.by_index[it['motif']]
            if m.path.suffix.lower() == '.svg' and m.svg_colours():
                motifs[m.index] = m
        shares = {}
        for m in motifs.values():
            for c, v in pixel_shares(m.small, m.svg_colours()).items():
                shares[c] = shares.get(c, 0.0) + v / len(motifs)
        return list(motifs.values()), sorted(shares), shares

    def colorway(self, key, name, mapping, background):
        """Store one colorway of the result key; the card for the browser."""
        base = self.results[key]
        items = []
        for it in base['items']:
            m = self.by_index[it['motif']]
            own = {c: mapping[c] for c in m.svg_colours() if c in mapping} \
                if m.path.suffix.lower() == '.svg' else {}
            items.append(dict(it, motif=self.colour_twin(m, own).index) if own else it)
        rgb = hex_rgb(background)
        result = dict(base, items=items, background=rgb, background_name=name, base=key,
                      colorway=name, stroke_color=base.get('stroke_color'))
        for k in ('preview', 'file_name', 'suggested', 'variant_keys', 'colorway_turn'):
            result.pop(k, None)
        self.preview(result)
        self.counter += 1
        new_key = f'{key}-cw{self.counter}'
        self.results[new_key] = result
        return dict(id=new_key, label=name, hex=background, colorway=True)

    def colorways(self, key, picture=None, palette=None):
        """The next COLORWAYS_SHOWN colorways of a result; with picture (a data
        URL) or palette ({'bg', 'colors'}) one colorway from those colours."""
        base = self.results[key]
        motifs, colours, shares = self.colour_facts(base)
        if not colours:
            raise ValueError('Colorways repaint SVG motifs; this pattern has none.')
        if picture or palette:
            found = None
            if picture:
                data = picture.split(',', 1)[-1]
                image = Image.open(io.BytesIO(base64.b64decode(data)))
                found = image_palette(image, 7)
                bg = found[0]['hex']
                colors = [f['hex'] for f in found[1:]] or [bg]
            else:
                bg = palette['bg']
                colors = [c for c in palette.get('colors', []) if c != bg] or [bg]
            mapping = family_mapping(colours, shares, colors, bg)
            card = self.colorway(key, 'From picture', mapping, bg)
            return dict(variants=[card], found=found)
        entries = [e for e in (getattr(self, '_colorway_settings', None)
                               or self.colorway_settings(keep=not getattr(self, 'site', False))
                               ['entries']) if e['on']]
        if not entries:
            raise ValueError('No colorway is switched on: open the colorway settings (\u2699).')
        turn = base.get('colorway_turn', 0)
        shown = min(COLORWAYS_SHOWN, len(entries))
        base['colorway_turn'] = turn + shown
        cards = []
        for k in range(shown):
            e = entries[(turn + k) % len(entries)]
            if e['kind'] == 'harmony':
                hue, chroma, invert = HARMONIES[e['name']]
                mapping, bg = shifted(colours, shares, hue, chroma, invert)
            else:
                bg, colors = e['bg'], e['colors']
                mapping = family_mapping(colours, shares, colors, bg)
            cards.append(self.colorway(key, e['name'], mapping, bg))
        return dict(variants=cards)

    def companions(self, key):
        """Companions of a result: simple patterns picked from its large motifs
        (contrast in shape, kinship in colour and scale); one card each, the rule
        that picked it shown under it."""
        from .companions import companions
        base = self.results[key]
        motifs = [self.by_index[i] for i in base.get('motifs') or
                  dict.fromkeys(it['motif'] for it in base['items'])]
        if not base['items']:
            raise ValueError('Companions follow the motifs of a pattern; this one has none.')
        ground = base['background'] if base.get('background') is not None else \
            collection_palette(motifs, pick_backgrounds(motifs))['light']
        cards = []
        for family, rule, fields in companions(base, self.by_index, motifs, tuple(ground)):
            result = dict(base, **fields, background=tuple(ground), colorway=
                          'companion_' + family.replace(' ', '_'), companion=rule,
                          base=key, tiling=None, mesh=None, strokes=None, geo=None)
            if not fields.get('vector_ground'):
                result.pop('vector_ground', None)
            for k in ('preview', 'file_name', 'suggested', 'variant_keys', 'colorway_turn',
                      'defects', 'reference'):
                result.pop(k, None)
            self.preview(result)
            self.counter += 1
            new_key = f'{key}-cp{self.counter}'
            self.results[new_key] = result
            cards.append(dict(id=new_key, label=family, hex='#%02x%02x%02x' % tuple(int(v) for v in ground), colorway=True,
                              rule=rule))
        return dict(variants=cards)

    def warps(self, key):
        """The result with formulas laid over it: three seamless warps (wave,
        log-spiral, Droste) and a hyperbolic disc (one picture, not seamless)."""
        from .warp import DISC, WARPS, formula
        base = self.results[key]
        cards = []
        plans = [dict(warp=dict(kind=k, params=dict(p))) for k, p in WARPS.items()]
        plans.append(dict(disc=dict(DISC), repeat='none'))
        for plan in plans:
            kind = plan['warp']['kind'] if 'warp' in plan else 'disc'
            info = plan.get('warp') or dict(kind='disc', params=plan['disc'])
            result = dict(base, **plan, colorway='warp_' + kind, base=key, companion=None)
            for k in ('preview', 'file_name', 'suggested', 'variant_keys', 'colorway_turn',
                      '_draw_tile'):
                result.pop(k, None)
            self.preview(result)
            self.counter += 1
            new_key = f'{key}-wp{self.counter}'
            self.results[new_key] = result
            cards.append(dict(id=new_key, label=kind, hex='', colorway=True,
                              rule=formula(info), repeat=result.get('repeat', 'xy')))
        return dict(variants=cards)
