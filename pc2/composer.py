"""Composer: candidates -> score -> best six
"""

import copy
import json
import random
import re
import threading
import time

import numpy as np

from .analytics import compatibility, pair_score, partners
from .auto import AutoMixin
from .backgrounds import pick_backgrounds, suggest_backgrounds
from .botanical import build_botanical
from .colorways import ColorwaysMixin
from .collection_view import CollectionViewMixin
from .drawing import DrawingMixin
from .editing import EditorMixin
from .colour import rgb_to_lab
from . import config
from .config import (MIRROR_FREE, CANDIDATES, KIND_LABELS, LAYOUTS, MARKS_FILE, MOTIF_MODES,
    MOTIF_SIZES, OUTPUT_DIR, PREVIEW_PX, RADIAL, RESULTS, SETTINGS_FILE, SPACING_RANGE,
    TILINGS, WALLPAPER, WALLPAPER_SHOWN, KALEIDO)
from .adobe_stock import lab_to_rgb_safe
from .creative_fabrica import luminance
from .describe import describe
from .reference import (LIKENESS_POINTS, analyse, describe_reference, load_picture,
                        reference_style, unlikeness)
from .exports import ExportsMixin
from .hero_collection import (HERO_KINDS, HERO_LABELS, MOTIF_KINDS, PIECES, PIECE_LABELS,
                              SLOT_KINDS, collection_palette, geo_spec, melts,
                              motif_coordinate)
from .hybrid import HYBRID_TILINGS, build_skeleton
from .polish import build_candidates, polish_all
from .layout import assign_roles, role_rank
from .marks import MarksMixin
from .mosaic import INNER_OF, score_mosaic, sliver_share, tile_mask
from .motifs import Motif, scan_folder, svg_has_layers
from .sprigs import (FACING_LABELS, ROSETTE_FACINGS, ROSETTE_KINDS, SPRIG_KINDS,
                     build_rosettes, build_sprigs)
from .placed import (BLOCK_LATTICES, build_blocks, build_border, build_medallion,
                     build_placement)
from .render import png_bytes, render_result
from .repeats import build_diagonal, build_grid
from .scatter import build_fractal, build_ladder, build_scatter
from .score import score_layout
from .strokes import stroke_color
from .structure import (LATTICES, MORRIS_WAVE, build_lattice, build_morris, build_stripe,
    build_trailing)


def role_letters(roles):
    """Which role each motif got (L large / M medium / S small), shown on its tile."""
    role_of = {}
    for role, letter in (('filler', 'S'), ('medium', 'M'), ('hero', 'L')):
        for m in roles.get(role, []):
            role_of[m.index] = letter
    return role_of


class Composer(ExportsMixin, MarksMixin, CollectionViewMixin, AutoMixin, ColorwaysMixin, DrawingMixin,
               EditorMixin):
    def __init__(self, root):
        self.root = root
        self.motifs = scan_folder(root)
        self.by_index = {m.index: m for m in self.motifs}
        self.results = {}
        self.counter = 0
        self.collections = {}
        self.collection_count = 0
        # reentrant: long exports take it themselves, only while they change state
        self.lock = threading.RLock()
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

    def set_reference(self, picture):
        """Measure a reference pattern picture (data URL) for the Reference layout."""
        stats = analyse(load_picture(picture))
        style, kind, rotation = reference_style(stats)
        text = describe_reference(stats, style, kind, rotation)
        self.reference = dict(stats=stats, style=style, kind=kind, rotation=rotation,
                              text=text)
        return dict(text=text)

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

    def set_mosaic_picture(self, picture):
        """The picture Mosaic cuts its pieces from (data URL), or None to go back
        to the motifs."""
        if not picture:
            self.mosaic_picture = None
            return dict(text='Mosaic uses the selected motifs again.')
        from .picture_mosaic import load_source
        self.mosaic_picture = load_source(picture)
        return dict(text=f'Mosaic now cuts pieces from your picture ({self.mosaic_picture.width}'
                         ' px square, the middle of it): press Compose; More gives new pieces.')

    def picture_mosaic(self, rotation='auto'):
        """Mosaic from the user's picture: the best piece of every tiling."""
        from .picture_mosaic import best_pieces, describe_picture
        angles = (0,) if rotation == 'off' else (0, 0, 15, 30, 45, 60, 75, 90)
        started = time.time()
        order, tried = best_pieces(self.mosaic_picture, angles)
        output = []
        for score, detail, tiling in order[:RESULTS]:
            self.counter += 1
            key = str(self.counter)
            result = dict(items=[], background=(255, 255, 255), background_name='picture',
                          style='mosaic', tiling=tiling, kind=tiling['name'],
                          score=round(score, 1), detail=detail, strokes=None, repeat='xy',
                          motifs=[], mesh=None, picture_image=self.mosaic_picture,
                          tried=tried, picture=True)
            self.preview(result)
            self.results[key] = result
            output.append(dict(id=key, score=round(score), label=f"{tiling['name']} "
                               f"{round(score)}", background='picture', repeat='xy',
                               info=describe_picture(result)))
        print(f'  picture mosaic: {tried} pieces in {time.time() - started:.1f}s, best '
              f'{output[0]["score"]}')
        return dict(results=output, warning='')

    def compose(self, indices, style_name, scale=1.0, rotation='auto', bg='flat', gap=0.0,
                colors=(), density=0.0, drop=0.4, mirror='motif', stem=None,
                medallion='single', layer='', lines=True):
        if style_name == 'mosaic' and getattr(self, 'mosaic_picture', None) is not None:
            return self.picture_mosaic(rotation)
        config.spacing = float(np.clip(gap, *SPACING_RANGE))
        motifs = []
        for i in indices:
            motif = self.by_index[i]
            try:
                motif.load()
                motifs.append(motif)
            except Exception as error:
                print(f'  skipped {motif.path.name}: {error}')
        if style_name == 'collection' and not indices:
            motifs = self.auto_collection_motifs()
        if not motifs:
            raise ValueError('No usable motifs selected.')
        if style_name == 'collection':
            answer = self.collection(motifs, scale, rotation, bg)
            if not indices:             # picked by the program: show which ones
                answer['picked'] = [m.index for m in motifs]
            return answer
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
            args = getattr(make, 'scatter', None)
            if args is not None:        # free scatters: built in the worker processes
                seeds = [random.getrandbits(48) for _ in range(count)]
                built = build_candidates(roles, args, seeds, self.by_index)
                if built is not None:
                    scored.extend(sorted(((score, detail, layout.items, None, None, dict(
                        strokes=layout.strokes, repeat=layout.repeat, note=layout.note,
                        math=layout.math, layout=layout))
                        for layout, score, detail in built), key=lambda c: -c[0]))
                    return
                rngs = iter(random.Random(seed) for seed in seeds)
                scored.extend(sorted((run(make(next(rngs))) for _ in range(count)),
                                     key=lambda c: -c[0]))
                return
            scored.extend(sorted((run(make(new_rng())) for _ in range(count)),
                                 key=lambda c: -c[0]))

        def scatter(style, symmetry=None, rot=rotation):
            make = lambda rng: build_scatter(roles, style, rng, symmetry, scale, rot)
            if style != 'reference':    # its style lives in this process only
                make.scatter = (style, symmetry, scale, rot)
            return make

        def grid(kind=None):
            return lambda rng: build_grid(roles, rng, scale, rotation, kind)

        if style_name == 'mosaic':
            # whole motifs only (Elena, 8 Dec: no cut motifs): mirror groups on a
            # lattice of small cells, every motif with all its copies, packed close
            # so the copies meet into rosettes (Mosaic from a picture still cuts it)
            kinds([(name, scatter('dense', name))
                   for name in KALEIDO], max(4, CANDIDATES // len(KALEIDO)))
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
        elif style_name == 'blocks':
            # one bouquet repeated: the best of every lattice, mirror variants drawn
            kinds([(name, lambda rng, n=name: build_blocks(roles, rng, n, scale, rotation))
                   for name in BLOCK_LATTICES], CANDIDATES // 4)
        elif style_name == 'reference':
            # the logic of a loaded pattern picture: its numbers as a style, and
            # candidates lose points for being unlike it
            ref = getattr(self, 'reference', None)
            if not ref:
                raise ValueError('Load a reference pattern first (Picture, under the layouts).')
            config.STYLES['reference'] = ref['style']
            rot = 'off' if rotation == 'off' else ref['rotation']
            make = (grid() if ref['kind'] == 'grid'
                    else scatter('reference', rot=rot))
            for c in sorted((run(make(new_rng())) for _ in range(CANDIDATES)),
                            key=lambda c: -c[0]):
                unlike = LIKENESS_POINTS * unlikeness(c[5]['layout'], ref['stats'])
                scored.append((c[0] - unlike, dict(c[1], unlike=round(unlike, 1))) + c[2:4]
                              + (c[4], dict(c[5], reference=ref['text'])))
            scored.sort(key=lambda c: -c[0])
        elif style_name == 'mirror':
            kinds([('mirror repeat', grid('mirror')),
                   ('mirror scatter', scatter('dense', 'mirror'))], CANDIDATES // 4)
        elif style_name == 'stripe':
            plain(lambda rng: build_stripe(roles, rng, scale, rotation))
        elif style_name == 'sprigs':
            # one sprig turned four ways, heads meeting in fours (Elena, 8 Dec)
            kinds([(kind, lambda rng, k=kind: build_sprigs(roles, rng, k, scale, rotation))
                   for kind in SPRIG_KINDS], 3)
        elif style_name == 'rosettes':
            # four sprigs round a point + single upright sprigs between (Elena, 14 Dec);
            # stems, heads or sides to the middle (17 Dec): the best of every way first,
            # so the first page shows each of them, then the rest by score
            groups = {}
            for facing in ROSETTE_FACINGS:
                for kind in ROSETTE_KINDS:
                    label = f'{kind} {FACING_LABELS[facing]}'.strip()
                    groups[(facing, kind)] = sorted(
                        (run(build_rosettes(roles, new_rng(), kind, scale, rotation, facing),
                             label) for _ in range(2)), key=lambda c: -c[0])
            winners = sorted((g[0] for g in groups.values() if g), key=lambda c: -c[0])
            firsts = []
            for facing in ROSETTE_FACINGS:
                best = max((groups[(facing, k)][0] for k in ROSETTE_KINDS
                            if groups[(facing, k)]), key=lambda c: c[0], default=None)
                if best is not None:
                    firsts.append(best)
            scored.extend(sorted(firsts, key=lambda c: -c[0]))
            scored.extend(c for c in winners if not any(c is f for f in firsts))
            scored.extend(sorted((g[1] for g in groups.values() if len(g) > 1),
                                 key=lambda c: -c[0]))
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
        # polish the layouts that will be shown, every one on its own processor
        # core (pc2/polish.py): Improve for the free scatters, then the defect
        # check - accidental lines, holes and clumps, a repeat that shows; motifs
        # are moved (or small ones added) until they are gone
        shown = scored[:RESULTS]
        entries = [dict(score=c[0], detail=c[1], items=c[2], tiling=c[3],
                        layout=c[5].get('layout')) for c in shown]
        polished, fixed = [], []
        for rank, done in enumerate(polish_all(entries, self.by_index,
                                               lambda: random.getrandbits(48))):
            kind, extra = shown[rank][4], dict(shown[rank][5], layout=done['layout'])
            if done['improved'] is not None:
                extra['improved'] = done['improved']
                polished.append(done['polished'])
            if done['checked']:
                extra['defects'] = done['defects']
            if done['fixed']:
                fixed.append(done['fixed'])
            scored[rank] = (done['score'], done['detail'], done['items'], done['tiling'],
                            kind, extra)
        if polished:
            print(f'  improved {", ".join(polished)}')
        if fixed:
            print(f'  defects fixed: {"; ".join(fixed)}')
        if entries:
            print(f'  polished in {time.time() - started:.1f}s from the start')
        if polished or fixed:
            if not any(c[4] for c in scored[:RESULTS]):
                scored[:RESULTS] = sorted(scored[:RESULTS], key=lambda c: -c[0])
        output = []
        notes = set()
        for rank, (score, detail, items, tiling, kind, extra) in enumerate(scored[:RESULTS]):
            # the motifs only: the backgrounds are the variants (see variants())
            name, background = 'none', None
            self.counter += 1
            key = str(self.counter)
            notes.add(extra.get('note'))
            # Lines Hide (Elena, 8 Dec): the frame / vine lines are left out,
            # the motifs dressing them stay
            strokes = extra.get('strokes') if lines else None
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
                          math=extra.get('math'), improved=extra.get('improved'),
                          defects=extra.get('defects'), reference=extra.get('reference'))
            if extra.get('strokes') and not lines:     # the editor can show them again
                result['strokes_hidden'] = extra['strokes']
            if extra.get('mosaic_ground'):
                result['mosaic_ground'] = extra['mosaic_ground']
            self.preview(result)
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
        return dict(results=output, warning=warning, roles=role_letters(roles))

    def preview(self, result):
        """The on-screen preview of a result (PNG bytes, kept in the result)."""
        # level 3: the same pixels, half the time of the default 6, ~7 % larger
        result['preview'] = png_bytes(render_result(result, self.by_index, PREVIEW_PX),
                                      compress_level=3)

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
        self.preview(result)
        return dict(id=key, ink=ink)

    def auto_collection_motifs(self):
        """Collection with nothing selected: the program picks the motifs from the
        whole folder by their roles. One large motif (L) leads, a new one each
        press; then 1 more large, 2 medium (M) and 2 small (S) that go best with it
        (Fit pair score, plus a bonus for a word shared in the file names, e.g. the
        same theme). Variants of one drawing (_v01 / _v02) count once."""
        pool, seen = [], set()
        for m in self.motifs:
            if m.layer:
                continue
            stem = re.sub(r'_v\d+(_seed_\d+)?$', '', m.name)
            if stem in seen:
                continue
            try:
                m.load()
            except Exception as error:
                print(f'  skipped {m.path.name}: {error}')
                continue
            seen.add(stem)
            pool.append(m)
        if len(pool) < 3:
            return pool
        roles = assign_roles(pool)
        large = role_rank(roles['hero'])
        medium = [m for m in roles['medium'] if m not in large]
        small = [m for m in roles['filler'] if m not in large and m not in medium]
        lead = large[self.collection_count % len(large)]

        def words(m):
            return {w for w in re.split(r'[^a-z]+', m.name.lower()) if len(w) >= 4}
        counts = {}
        for m in pool:
            for w in words(m):
                counts[w] = counts.get(w, 0) + 1
        theme = {w for w in words(lead) if counts[w] <= len(pool) / 2}

        def fit(m):
            return pair_score(lead, m)[0] + (15 if words(m) & theme else 0)
        chosen = [lead]
        for group, count in ((large, 1), (medium, 2), (small, 2)):
            chosen += sorted((m for m in group if m not in chosen), key=fit, reverse=True)[:count]
        print('  collection picked: ' + ', '.join(m.name for m in chosen))
        return chosen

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
                    roles=role_letters(roles),
                    palette=['#%02x%02x%02x' % tuple(palette[n])
                             for n in ('light', 'tint', 'main', 'dark', 'accent')])

    def nested(self, sources, angles, own, count=12):
        """Mosaic inside a mosaic: a coarse mirror tiling whose cell holds a finer
        tiling of another type (0.618^2 the size), two levels."""
        outer_names = ('square', 'hexagon', 'triangle', 'mirror')
        group = []
        for _ in range(count):
            outer = random.choice(outer_names)
            inner = INNER_OF[outer]         # one that fits the outer cell exactly
            layout = random.choice(sources[:4])[1]
            tiling = dict(name=outer, inner=inner, ox=random.random(), oy=random.random(),
                          angle=random.choice(angles))
            mask, seam, top = tile_mask(layout.occupied, tiling, seams=True)
            score, detail = score_mosaic(mask, seam, top, 0.5, own(layout))
            group.append((score, detail, layout.items, tiling, f'{inner} in {outer}',
                          dict(note=layout.note)))
        return sorted(group, key=lambda c: -c[0])

    def hybrids(self, roles, sources, airy, angles, scale, rotation, own, count=8):
        """Mosaic under the motifs: a toned mosaic ground, the large motifs on
        the nodes of its tiling, the others in the cells (pc2/hybrid.py)."""
        motifs = list(dict.fromkeys(roles['hero'] + roles['medium'] + roles['filler']))
        lab = np.concatenate([m.lab_pixels[:2000] for m in motifs]).mean(axis=0)
        ink = lab_to_rgb_safe(lab)
        group = []
        for _ in range(count):
            name = random.choice(HYBRID_TILINGS)
            free = name in MIRROR_FREE
            source = random.choice((airy if free else sources)[:4])[1]
            tries = [dict(name=name, ox=random.random(), oy=random.random(),
                          angle=random.choice(angles)) for _ in range(6 if free else 3)]
            scored = []
            for t in tries:
                mask, seam, top = tile_mask(source.occupied, t, seams=True)
                scored.append((score_mosaic(mask, seam, top, 0.3 if free else 0.5,
                                            own(source))[0], t))
            ground_score, tiling = max(scored, key=lambda c: c[0])
            layout = build_skeleton(roles, name, random.Random(random.getrandbits(48)),
                                    scale, rotation)
            score, detail = score_layout(layout, self.by_index)
            # the ground counts a fifth: the motifs are what the eye reads
            total = 0.8 * score + 0.2 * ground_score
            detail = dict(detail, ground=round((100 - ground_score) / 100, 3))
            ground = dict(tiling=tiling, items=source.items, ink=list(ink), score=round(
                ground_score, 1), heroes=sum(1 for it in layout.items if it['role'] == 'hero'))
            group.append((total, detail, layout.items, None, 'under motifs',
                          dict(note=None, mosaic_ground=ground, math=None)))
        return sorted(group, key=lambda c: -c[0])

    def second_piece(self, layout, tiling, angles, tries=8):
        """Another piece of the same scatter (so the colours match) with the same
        density as the first, or None."""
        first = tile_mask(layout.occupied, tiling).mean()
        best = None
        for _ in range(tries):
            piece = (random.random(), random.random(), random.choice(angles))
            other = dict(tiling, ox=piece[0], oy=piece[1], angle=piece[2])
            gap = abs(tile_mask(layout.occupied, other).mean() - first)
            if best is None or gap < best[0]:
                best = (gap, piece)
        return best[1] if best[0] < 0.06 else None

    def coordinate(self, slot, kind, motifs, palette, scale, rotation):
        """One coordinate of a collection: drawn shapes or the motifs themselves."""
        base = dict(score=0.0, detail={}, strokes=None, repeat='xy', tiling=None, mesh=None)
        if kind == 'tossed':            # the simplest motif alone, small, tossed sparsely
            simple = role_rank(motifs)[-1]
            alone = {'hero': [simple], 'medium': [simple], 'filler': [simple]}
            options = []
            for _ in range(12):
                layout = build_scatter(alone, 'blender', random.Random(random.getrandbits(48)),
                                       None, scale, 'off' if rotation == 'off' else 'free')
                options.append((score_layout(layout, self.by_index)[0], layout))
            score, layout = max(options, key=lambda o: o[0])
            ground = palette['light']
            if melts(motifs, ground) >= 0.35:
                ground = pick_backgrounds(motifs)[0][1]
            return dict(base, items=layout.items, background=tuple(ground),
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
        self.preview(result)
        self.results[key] = result
        label = PIECE_LABELS[piece] + (f' · {kind}' if kind else '')
        return dict(id=key, score=round(result['score']), label=label, background=piece,
                    repeat='xy', piece=piece, slot=piece in SLOT_KINDS)

    def collection_next(self, collection_key, piece):
        """The next variant of one coordinate of a collection."""
        collection = self.collections[collection_key]
        kinds = SLOT_KINDS[piece]
        collection['turns'][piece] = (collection['turns'][piece] + 1) % len(kinds)
        kind = kinds[collection['turns'][piece]]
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
        if base.get('picture'):         # a mosaic of a picture keeps its own colours
            return dict(variants=[dict(id=key, label='Picture colours', hex='')],
                        repeat='xy', marked=False)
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
                self.preview(result)
                cache[rgb] = f'{key}-{len(cache) + 1}'
                self.results[cache[rgb]] = result
            output.append(dict(id=cache[rgb], label=name, hex='#%02x%02x%02x' % rgb,
                               ink=self.results[cache[rgb]].get('ink', '') if lines else None))
        return dict(variants=output, repeat=base.get('repeat', 'xy'),
                    marked=base.get('mark_id') in self.marked_ids())

    def merge(self, keys, names=None):
        """Several patterns as one: each a layer, the first at the bottom (its
        ground stays the ground), the others over it without their grounds."""
        from .render import ground_only
        keys = [str(k) for k in keys]
        if len(keys) < 2:
            raise ValueError('Pick at least two patterns to merge.')
        names = [str(n) for n in (names or [])][:len(keys)]
        layers = []
        for i, key in enumerate(keys):
            result = self.results[key]
            name = names[i] if i < len(names) else key
            if result.get('tiling') or result.get('picture'):
                raise ValueError(f'{name}: a mosaic cannot be a layer.')
            if i and ground_only(result):
                raise ValueError(f'{name} is all ground and would cover the layers under it: '
                                 'it can only be the first (bottom) layer.')
            layer = dict(result)
            for k in ('preview', 'file_name', 'suggested', 'variant_keys', 'colorway_turn',
                      'mark_id', 'stem_name', 'defects', 'reference'):
                layer.pop(k, None)
            layers.append(layer)
        repeats = {layer.get('repeat', 'xy') for layer in layers}
        motifs = list(dict.fromkeys(i for layer in layers for i in layer.get('motifs') or
                                    (it['motif'] for it in layer['items'])))
        background = layers[0].get('background')
        result = dict(style='layers', layers=layers, layer_names=names, items=[],
                      motifs=motifs, background=tuple(background)
                      if isinstance(background, (tuple, list)) else None,
                      repeat='none' if 'none' in repeats else 'x' if 'x' in repeats else 'xy',
                      score=layers[-1].get('score', 0), detail={}, kind=None)
        self.preview(result)
        self.counter += 1
        key = f'{keys[-1]}-ly{self.counter}'
        self.results[key] = result
        bg = result['background']
        return dict(id=key, label='layers: ' + ' + '.join(names or keys),
                    hex='#%02x%02x%02x' % tuple(int(v) for v in bg) if bg else '',
                    colorway=True, repeat=result['repeat'])
