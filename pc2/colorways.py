"""Colorways: the opened pattern in other colours, the composition unchanged.

One colour mechanism for the whole program (pc2/recolor.py, also used by the
editor pattern_ui.py): a palette (presets, a palette from a picture) is laid on
the motif colours by OKLab groups and lightness rank, every shade kept as a
lighter / darker step; the harmonies turn every hue on the colour wheel. The
colorways appear as more cards in the Backgrounds window, so Save all exports
them together with the My colours backgrounds.
"""

import copy
import io
import base64

from PIL import Image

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


def hex_rgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


class ColorwaysMixin:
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
        turn = base.get('colorway_turn', 0)
        base['colorway_turn'] = turn + COLORWAYS_SHOWN
        cards = []
        for k in range(COLORWAYS_SHOWN):
            name = ORDER[(turn + k) % len(ORDER)]
            if name in HARMONIES:
                hue, chroma, invert = HARMONIES[name]
                mapping, bg = shifted(colours, shares, hue, chroma, invert)
            else:
                bg, colors = PRESETS[name]
                mapping = family_mapping(colours, shares, colors, bg)
            cards.append(self.colorway(key, name, mapping, bg))
        return dict(variants=cards)
