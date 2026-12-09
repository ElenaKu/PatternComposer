import json
import time

from .config import CF_PX, OUTPUT_DIR
from .creative_fabrica import find_inkscape, numbered_folder


class MarksMixin:
    """Composer: My collection (patterns starred while composing) and its export."""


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
                    detail=result.get('detail'), ink=result.get('ink', ''),
                    # a companion keeps its drawn ground and its background colour
                    vector_ground=result.get('vector_ground'),
                    ground_hex=result.get('ground_hex'),
                    background=list(result['background']) if (result.get('companion')
                    or result.get('layered')) and result.get('background') else None,
                    companion=result.get('companion'), layered=result.get('layered'))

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
        if recipe.get('layered'):       # two patterns as layers: keeps its ground
            result['layered'] = recipe['layered']
        if recipe.get('companion') or recipe.get('layered'):
            result.update(vector_ground=recipe.get('vector_ground'),
                          ground_hex=recipe.get('ground_hex'), companion=recipe.get('companion'),
                          background=tuple(recipe['background'])
                          if recipe.get('background') else None)
            if not result['vector_ground']:
                result.pop('vector_ground')
        self.preview(result)
        self.results[key] = result
        return key

    def marked_ids(self):
        return {m['id'] for m in self.marks}

    def toggle_mark(self, key):
        """Star / unstar a pattern. A background variant stars its pattern without a
        background (only that one is exported for now)."""
        result = self.results[key]
        # a companion is a pattern of its own (the others star their pattern)
        base_key = key if result.get('companion') else (result.get('base') or key)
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
                               repeat=self.results[key].get('repeat', 'xy'),
                               companion=bool(self.results[key].get('companion')),
                               layered=bool(self.results[key].get('layered'))))
        return dict(marks=output, warning=missing[0] if missing else '')

    def export_marks(self, index, colors=None):
        """Export starred pattern number index (0 = the first, makes the folder):
        no background, a 5000 px transparent PNG (300 dpi) + SVG (+ EPS when
        Inkscape is installed), numbered pattern_001... in
        composed_patterns/my_collections/collection_NNN."""
        with self.lock:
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
            tiles = [(result, name)]
            if colors is not None:          # and on every background
                tiles += [(variant, f'{name}_{hex_}') for hex_, variant
                          in self.on_backgrounds(self.mark_result(mark), colors)]
        started = time.time()
        self.write_tiles(tiles, folder, inkscape)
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
