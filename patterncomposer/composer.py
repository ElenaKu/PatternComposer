"""Composer: candidates -> score -> best six; saving results."""

import io
import json
import random
import re
import threading
import time
import zipfile

import numpy as np
from PIL import Image

from . import config
from .config import (
    CANDIDATES, CF_PX, KIND_LABELS, LAYOUTS, MOTIF_MODES, MOTIF_SIZES, OUTPUT_DIR, PREVIEW_PX,
    RADIAL, REPEAT_TILE_PX, RESULTS, SETTINGS_FILE, SPACING_RANGE, TILE_PX, WALLPAPER, WALLPAPER_SHOWN,
    TILINGS,
)
from .color import rgb_to_lab
from .motifs import scan_folder
from .layout import assign_roles
from .builders import (
    BLOCK_LATTICES, LATTICES, MORRIS_WAVE, build_blocks, build_border, build_diagonal, build_grid, build_lattice,
    build_fractal, build_ladder, build_medallion, build_morris, build_placement, build_scatter, build_stripe,
    build_trailing,
)
from .scoring import score_layout
from .explain import describe
from .backgrounds import pick_backgrounds, suggest_backgrounds
from .strokes import stroke_color
from .collection import (
    HERO_KINDS, HERO_LABELS, MOTIF_KINDS, PIECES, PIECE_LABELS, SLOT_KINDS,
    collection_board, collection_palette, geo_spec, melts, motif_coordinate,
)
from .mosaic import render_result, score_mosaic, tile_mask
from .svg_export import render_svg_result
from .creative_fabrica import cf_contents, cf_cover
from .analytics import compatibility, partners


# --------------------------------------------------------------------------
# Composer: candidates -> score -> best six
# --------------------------------------------------------------------------
class Composer:
    def __init__(self, root):
        self.root = root
        self.stem = root.name            # start of saved file names
        self.results = {}
        self.counter = 0
        self.collections = {}
        self.collection_count = 0
        self.spacing = 0.0
        self.lock = threading.Lock()
        self.settings_path = root / OUTPUT_DIR / SETTINGS_FILE
        self.reload()

    def reload(self):
        """Read the motif folder again (after an upload). Motifs already known
        keep their numbers (results refer to them), new ones get the next."""
        old = {m.key: m for m in getattr(self, 'motifs', [])}
        found = scan_folder(self.root)
        if old:
            top = max(m.index for m in old.values()) + 1
            fresh = []
            for m in found:
                if m.key in old:
                    fresh.append(old[m.key])
                else:
                    m.index, top = top, top + 1
                    fresh.append(m)
            found = fresh
        self.motifs = found
        self.by_index = {m.index: m for m in self.motifs}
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

    def edit(self, key):
        """Open the editor (Edit step) on a result; returns its address."""
        from .edit import hand_over
        return hand_over(self.results[key], self.by_index, self.root)

    def fit(self, indices):
        """Motif analytics for the browser: the selected motifs' table, or with
        one motif picked, its best partners among the motifs of its folder."""
        chosen = [self.by_index[i] for i in indices]
        if len(chosen) == 1:
            lead = chosen[0]
            group = [m for m in self.motifs if m.group == lead.group][:40]
            for m in group:
                m.load()
            return dict(lead=lead.index, partners=partners(lead, group, 6))
        if len(chosen) < 2:
            raise ValueError('Pick one motif (its best partners) or several (how they fit).')
        for m in chosen:
            m.load()
        return compatibility(chosen)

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

    def compose(self, indices, style_name, scale=1.0, rotation='auto', bg='flat', gap=0.0,
                colors=(), density=0.0, drop=0.4, mirror='motif', stem=None,
                medallion='single'):
        self.spacing = config.spacing = float(np.clip(gap, *SPACING_RANGE))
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
                         math=layout.math))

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
        elif style_name in ('dense', 'airy', 'packed', 'spaced') and len(motifs) <= 2 and not any(m.tuck for m in motifs):
            # one or two motifs: the hierarchy can only come from size, so the
            # sizes go down a golden-ratio ladder instead of three loose roles
            plain(lambda rng: build_ladder(motifs, 'dense', rng, scale, rotation),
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
        elif style_name == 'blocks':
            # one bouquet repeated: the best of every lattice, mirror variants drawn
            kinds([(name, lambda rng, n=name: build_blocks(roles, rng, n, scale, rotation))
                   for name in BLOCK_LATTICES], CANDIDATES // 4)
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
        output = []
        notes = set()
        for rank, (score, detail, items, tiling, kind, extra) in enumerate(scored[:RESULTS]):
            # the motifs only: the backgrounds are the variants (see variants())
            name, background = 'none', None
            self.counter += 1
            key = str(self.counter)
            notes.add(extra.get('note'))
            strokes = extra.get('strokes')
            result = dict(items=items, background=background, background_name=name,
                          style=style_name, tiling=tiling, kind=kind, score=round(score, 1),
                          detail=detail, strokes=strokes, repeat=extra.get('repeat', 'xy'),
                          stroke_color=stroke_color((255, 255, 255), motifs, strokes['kind'])
                          if strokes else None, motifs=[m.index for m in motifs],
                          mesh=random.getrandbits(31) if bg == 'mesh' else None,
                          math=extra.get('math'))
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

        # trailing: the smaller motifs (the hero motifs too if nothing else) on vines
        rest = [m for m in motifs if m not in roles['hero']] or motifs
        trail = best(lambda rng: build_trailing(assign_roles(rest), rng, scale, rotation), 10)

        pieces = []
        grounds = dict(hero=palette['tint'], trailing=palette['light'])
        for piece, (layout, score, detail) in (('hero', hero), ('trailing', trail)):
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
        turns = {slot: number % len(kinds) for slot, kinds in SLOT_KINDS.items()}
        for slot, kinds in SLOT_KINDS.items():
            kind = kinds[turns[slot]]
            pieces.append((slot, kind, self.coordinate(slot, kind, motifs, palette, scale,
                                                        rotation)))
        pieces.sort(key=lambda p: PIECES.index(p[0]))

        self.counter += 1
        collection_key = 'c' + str(self.counter)
        output = [self.collection_piece(collection_key, piece, kind, result)
                  for piece, kind, result in pieces]
        self.collections[collection_key] = dict(
            pieces=[o['id'] for o in output], palette=palette, hero=hero_kind,
            motifs=[m.index for m in motifs], turns=turns,
            options=dict(scale=scale, rotation=rotation))
        print(f'  collection {collection_key} ({HERO_LABELS[hero_kind]}) in '
              f'{time.time() - started:.1f}s')
        warning = ''
        if 'ends' in notes or 'untucked' in notes:
            warning = ('Some pieces keep marked motifs upright but cannot hide their ends'
                       ' (lattice, half drop and trailing layouts never do).')
        return dict(results=output, warning=warning, collection=collection_key,
                    palette=['#%02x%02x%02x' % tuple(palette[n])
                             for n in ('light', 'tint', 'main', 'dark', 'accent')])

    def coordinate(self, slot, kind, motifs, palette, scale, rotation):
        """One coordinate of a collection: drawn shapes or the motifs themselves."""
        base = dict(score=0.0, detail={}, strokes=None, repeat='xy', tiling=None, mesh=None)
        if kind == 'tossed':            # the simplest motif alone, small, tossed sparsely
            simple = min(motifs, key=lambda m: m.complexity)
            alone = {'hero': [simple], 'medium': [simple], 'filler': [simple]}
            options = []
            for _ in range(12):
                layout = build_scatter(alone, 'blender', random.Random(random.getrandbits(48)),
                                       None, scale, 'off' if rotation == 'off' else 'free')
                options.append((score_layout(layout, self.by_index)[0], layout))
            score, layout = max(options, key=lambda o: o[0])
            return dict(base, items=layout.items, background=tuple(palette['light']),
                        score=round(score, 1))
        if kind in MOTIF_KINDS:
            items, spec, ground = motif_coordinate(kind, motifs, palette, scale,
                                                   random.Random(random.getrandbits(48)),
                                                   rotation)
            return dict(base, items=items, background=tuple(ground), geo=spec)
        return dict(base, items=[], background=tuple(palette['light']),
                    geo=geo_spec(slot, kind, palette, scale))

    def collection_piece(self, collection_key, piece, kind, result):
        """Store a piece, render its preview; the card the browser shows."""
        self.counter += 1
        key = str(self.counter)
        result.update(style='collection_' + piece, kind=kind, piece=piece,
                      background_name=piece, collection=collection_key)
        buffer = io.BytesIO()
        render_result(result, self.by_index, PREVIEW_PX).save(buffer, 'PNG')
        result['preview'] = buffer.getvalue()
        self.results[key] = result
        label = PIECE_LABELS[piece] + (f' · {kind}' if kind else '')
        return dict(id=key, score=round(result['score']), label=label, background=piece,
                    repeat='xy', piece=piece, slot=piece in SLOT_KINDS)

    def collection_next(self, collection_key, piece):
        """The next variant of one coordinate of a collection (More for that type)."""
        collection = self.collections[collection_key]
        kinds = SLOT_KINDS[piece]
        collection['turns'][piece] = (collection['turns'][piece] + 1) % len(kinds)
        kind = kinds[collection['turns'][piece]]
        config.spacing = self.spacing
        motifs = [self.by_index[i] for i in collection['motifs']]
        opts = collection['options']
        result = self.coordinate(piece, kind, motifs, collection['palette'], opts['scale'],
                                 opts['rotation'])
        card = self.collection_piece(collection_key, piece, kind, result)
        at = [self.results[k]['piece'] for k in collection['pieces']].index(piece)
        collection['pieces'][at] = card['id']
        return card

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
        output = [dict(id=key, label='No background', hex='')]
        for name, rgb in grounds:
            if rgb not in cache:
                strokes = base.get('strokes')
                result = dict(base, background=rgb, background_name=name, base=key,
                              stroke_color=stroke_color(rgb, motifs, strokes['kind'])
                              if strokes else None)
                for k in ('preview', 'file_name', 'suggested', 'variant_keys'):
                    result.pop(k, None)
                buffer = io.BytesIO()
                render_result(result, self.by_index, PREVIEW_PX).save(buffer, 'PNG')
                result['preview'] = buffer.getvalue()
                cache[rgb] = f'{key}-{len(cache) + 1}'
                self.results[cache[rgb]] = result
            output.append(dict(id=cache[rgb], label=name, hex='#%02x%02x%02x' % rgb))
        return dict(variants=output, repeat=base.get('repeat', 'xy'))

    def creative_fabrica(self, ids):
        """A Creative Fabrica pack for one pattern: for every background an SVG and a
        5000 px JPG (300 dpi) in one ZIP, plus two 3:2 preview JPGs."""
        keys = [k for k in ids if self.results.get(k) and self.results[k]['background']]
        if not keys:
            raise ValueError('No backgrounds: add colours to My colours first.')
        first = self.results[keys[0]]
        self.file_name(first)
        base = self.results.get(first.get('base'), first)
        stem = base['stem_name']
        out = self.root / OUTPUT_DIR / 'creative_fabrica'
        folder, number = out / stem, 1
        while folder.exists():
            number += 1
            folder = out / f'{stem}_{number}'
        folder.mkdir(parents=True)
        started = time.time()
        swatches, colors = [], []
        archive = folder / f'{folder.name}.zip'
        with zipfile.ZipFile(archive, 'w') as pack:
            for i, key in enumerate(keys, 1):
                result = self.results[key]
                name = f'{stem}_{i:02d}_' + '%02x%02x%02x' % tuple(result['background'])
                svg = render_svg_result(result, self.by_index, CF_PX)[0]
                pack.writestr(f'{name}.svg', svg, zipfile.ZIP_DEFLATED)
                tile = render_result(result, self.by_index, CF_PX).convert('RGB')
                buffer = io.BytesIO()
                tile.save(buffer, 'JPEG', quality=95, dpi=(300, 300), subsampling=0)
                pack.writestr(f'{name}.jpg', buffer.getvalue(), zipfile.ZIP_STORED)
                swatches.append(tile.resize((1600, round(1600 * tile.height / tile.width)),
                                            Image.LANCZOS))
                colors.append(tuple(result['background']))
                print(f'  Creative Fabrica {i}/{len(keys)} ({time.time() - started:.0f}s)')
        motifs = [self.by_index[m] for m in dict.fromkeys(base['motifs'])]
        for m in motifs:
            m.load()
        motifs.sort(key=lambda m: -m.complexity)
        formats = ['SVG', 'JPG']
        cf_cover(swatches, colors, 'SEAMLESS PATTERN PACK', formats).save(
            folder / f'{folder.name}_preview_1.jpg', quality=92, dpi=(300, 300))
        cf_contents(swatches, colors, motifs, len(keys), formats).save(
            folder / f'{folder.name}_preview_2.jpg', quality=92, dpi=(300, 300))
        print(f'  saved Creative Fabrica pack {folder} in {time.time() - started:.0f}s')
        return str(folder)

    def save_collection(self, key, only=None):
        """Every piece as a 4096 px tile (PNG + SVG) + the collection board + palette.
        only: the pieces (hero, blender, ...) to keep; the hero always stays."""
        collection = dict(self.collections[key])
        if only:
            collection['pieces'] = [k for k in collection['pieces']
                                    if self.results[k]['piece'] in set(only) | {'hero'}]
        out = self.root / OUTPUT_DIR / 'collections'
        stem = re.sub(r'[^\w-]+', '_', self.stem).strip('_') or 'pattern'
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

    def save(self, key):
        result = self.results[key]
        out = self.root / OUTPUT_DIR
        for directory in (out, out / 'previews', out / 'layouts'):
            directory.mkdir(parents=True, exist_ok=True)
        name = self.file_name(result)
        width = TILE_PX
        if result.get('tiling'):
            period_x, _, unit = TILINGS[result['tiling']['name']]
            width = min(TILE_PX, round(TILE_PX * period_x * unit))
        tile = render_result(result, self.by_index, width)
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
                stem = re.sub(r'[^\w-]+', '_', self.stem).strip('_') or 'pattern'
                number = 1
                while any(next(out.glob(f'{stem}_{result["style"]}_{number:03d}{tail}'), None)
                          for tail in ('.*', '_*.*')):
                    number += 1
                base['stem_name'] = f'{stem}_{result["style"]}_{number:03d}'
            bg = result['background']
            result['file_name'] = base['stem_name'] + (
                '_%02x%02x%02x' % tuple(bg) if bg else '_transparent')
        return result['file_name']

    def save_svg(self, key):
        result = self.results[key]
        out = self.root / OUTPUT_DIR
        out.mkdir(parents=True, exist_ok=True)
        name = self.file_name(result)
        started = time.time()
        svg, (vector, images) = render_svg_result(result, self.by_index)
        path = out / f'{name}.svg'
        path.write_text(svg, encoding='utf-8')
        print(f'  saved {path} in {time.time() - started:.1f}s')
        note = ''
        if result.get('tiling'):
            note = ' (Mosaic is mirrored pixels, so it is kept as one image inside the SVG)'
        elif images:      # PNG motifs (and SVGs drawn on an opaque backdrop)
            note = f' ({vector} motifs as vectors, {images} as images)'
        return str(path) + note
