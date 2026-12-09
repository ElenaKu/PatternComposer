"""Our own simple editor (pc2/editor.html, opened with Edit): click a motif,
move it, turn it, resize it, mirror it left-right or top-bottom, replace it
with another motif, copy or delete it. Positions are kept modulo the tile, so
the pattern stays seamless by itself. Saving writes the items back into the
result: its preview, its backgrounds and its exports follow."""

import math

from .render import png_bytes

EDIT_FIELDS = ('motif', 'x', 'y', 'size', 'angle', 'flip', 'z', 'tint', 'role', 'layer')


class EditorMixin:
    def editable(self, key):
        result = self.results[key]
        if not result.get('items') or result.get('tiling') or result.get('geo') \
                or result.get('vector_ground') or result.get('picture'):
            raise ValueError('Edit moves motifs; this pattern is a mosaic or a drawn '
                             'ground without separate motifs.')
        return result

    def edit_data(self, key):
        """What the editor page needs: the items, the ground, the motif sizes and
        the motifs a selected one can be replaced with (its folder group)."""
        result = self.editable(key)
        used = {it['motif'] for it in result['items']}
        groups = {self.by_index[i].group for i in used if i in self.by_index}
        choices = [m for m in self.motifs if m.group in groups][:60]
        motifs = self.motif_sizes([self.by_index[i] for i in used] + choices)
        bg = result.get('background')
        return dict(items=[{k: it.get(k) for k in EDIT_FIELDS if k in it}
                           for it in result['items']],
                    background='#%02x%02x%02x' % tuple(bg) if bg else None,
                    motifs=motifs, choices=[dict(id=m.index, name=m.name) for m in choices])

    def motif_sizes(self, motifs):
        sizes = {}
        for m in motifs:
            m.load()
            w, h = m.small.size
            sizes[m.index] = dict(w=w, h=h, name=m.name)
        return sizes

    def edit_layer(self, mark_id):
        """A pattern from My collection to lay over the edited one in the editor:
        its motifs (the editor moves them as one layer)."""
        mark = next((m for m in self.marks if m['id'] == mark_id), None)
        if mark is None:
            raise ValueError('This pattern is not in My collection any more.')
        result = self.results[self.mark_result(mark)]
        if not result.get('items') or result.get('tiling') or result.get('geo') \
                or result.get('picture') or result.get('repeat', 'xy') != 'xy':
            raise ValueError('Only a square seamless tile can be a layer (not a mosaic, '
                             'a border or a placement).')
        items = [{k: it.get(k) for k in EDIT_FIELDS if k in it and k != 'layer'}
                 for it in result['items']]
        used = {it['motif'] for it in items}
        return dict(items=items, motifs=self.motif_sizes([self.by_index[i] for i in used]))

    def motif_png(self, index):
        """The motif drawn for the editor (cached)."""
        motif = self.by_index[index]
        motif.load()
        if getattr(motif, 'small_png', None) is None:
            motif.small_png = png_bytes(motif.small)
        return motif.small_png

    def edit_items(self, key, items):
        """Write the edited items back into the result (checked)."""
        result = self.editable(key)
        old = {it['motif']: it for it in result['items']}
        clean = []
        for it in (items or [])[:600]:
            index = int(it.get('motif', -1))
            if index not in self.by_index:
                continue
            size = float(min(0.95, max(0.01, float(it.get('size', 0.1)))))
            base = old.get(index) or result['items'][0]
            # painted area follows the size (used by the numbers under the result)
            area = base.get('area', 0.0) * (size / max(base['size'], 1e-6)) ** 2
            item = dict(base, motif=index, x=float(it.get('x', 0)) % 1.0,
                        y=float(it.get('y', 0)) % 1.0, size=size,
                        angle=float(it.get('angle', 0)) % 360, flip=bool(it.get('flip')),
                        z=float(it.get('z', base.get('z', 0))), area=area,
                        role=it.get('role') if it.get('role') in ('hero', 'medium', 'filler')
                        else base.get('role', 'filler'))
            if not math.isfinite(item['x'] + item['y'] + item['angle'] + item['z']):
                continue
            item.pop('under', None)     # a moved motif no longer hides an end
            item.pop('tucked', None)
            item.pop('zy', None)
            item.pop('layer', None)
            if it.get('layer'):         # a layer added in the editor stays one
                item['layer'] = int(it['layer'])
            if it.get('tint'):
                item['tint'] = [int(max(0, min(255, v))) for v in it['tint'][:3]]
            else:
                item.pop('tint', None)
            clean.append(item)
        if not clean:
            raise ValueError('A pattern needs at least one motif.')
        result['items'] = clean
        result['edited'] = True
        for k in ('variant_keys', '_draw_tile', 'file_name'):
            result.pop(k, None)
        self.preview(result)
        return dict(ok=True, count=len(clean))
