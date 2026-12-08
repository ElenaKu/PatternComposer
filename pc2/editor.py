"""The editor (/editor): a composed pattern opened to move its motifs by hand.

Click a motif, then drag it, turn it, make it larger or smaller, mirror it
left-right or top-bottom, replace it with another motif or delete it. The tile
stays seamless by itself: positions wrap around the tile edges, a motif that
crosses an edge comes back in on the other side.

The page gets the result's items and sends them back changed; Save puts them
into the result (and into the same pattern on its backgrounds).

Coordinates are the composer's own: x, y = the motif's centre as shares of the
tile, size = its longest side as a share of the tile, angle counter-clockwise,
mirrored first, then turned. So for a mirror as seen on the screen:
  left-right   flip = not flip, angle = -angle
  top-bottom   flip = not flip, angle = 180 - angle
"""

from .motifs import fit
from .render import png_bytes

EDIT_PX = 720               # motif picture sent to the page (longest side)
SIZE_RANGE = (0.01, 1.5)    # motif size the page may ask for (share of the tile)
PLACE = ('motif', 'x', 'y', 'size', 'angle', 'flip')


def editable(result):
    """Why a result cannot be edited here ('' when it can)."""
    if result.get('tiling') or result.get('mosaic_ground') or result.get('picture'):
        return 'A mosaic is one picture mirrored over the tile: it has no motifs to move.'
    if result.get('vector_ground') or result.get('geo') or not result.get('items'):
        return 'This pattern is drawn, not made of motifs: there is nothing to move.'
    if any(it.get('tint') for it in result['items']):
        return 'A companion made of motif silhouettes cannot be edited here yet.'
    return ''


def motif_png(motif):
    """The motif as a PNG for the page (kept on the motif)."""
    motif.load()
    if getattr(motif, 'edit_png', None) is None or motif.edit_png[0] is not motif.master:
        motif.edit_png = (motif.master, png_bytes(fit(motif.master, EDIT_PX)))
    return motif.edit_png[1]


def load(composer, key):
    result = composer.results[key]
    base = composer.results.get(result.get('base'), result)    # always the pattern itself
    why = editable(base)
    if why:
        raise ValueError(why)
    key = result.get('base', key)
    items = [dict(k=k, motif=it['motif'], x=it['x'], y=it['y'], size=it['size'],
                  angle=it['angle'], flip=bool(it['flip']), z=it.get('z', 0))
             for k, it in enumerate(base['items'])]
    used = list(dict.fromkeys(it['motif'] for it in base['items']))
    # motifs to replace with: the pattern's own first, then the rest of the folder
    own = [composer.by_index[i] for i in used]
    sources = {getattr(m, 'source', m.index) for m in own}
    others = [m for m in composer.motifs if m.index not in sources]
    ground = result.get('background') or (246, 241, 231)
    return dict(id=key, items=items, repeat=base.get('repeat', 'xy'),
                ground='#%02x%02x%02x' % tuple(ground),
                lines=bool(base.get('strokes')),
                motifs=[dict(id=m.index, name=m.name, own=True) for m in own]
                + [dict(id=m.index, name=m.name, own=False) for m in others])


def save(composer, key, items):
    """Put the edited items into the result; the pattern on its backgrounds
    follows. Returns the ids whose pictures changed."""
    result = composer.results[key]
    key = result.get('base', key)
    base = composer.results[key]
    why = editable(base)
    if why:
        raise ValueError(why)
    old = base['items']
    kept, new = {}, []
    for it in items:
        k = int(it['k'])
        if not 0 <= k < len(old) or k in kept:
            continue
        motif = composer.by_index[int(it['motif'])]
        motif.load()
        fresh = dict(old[k], motif=motif.index, x=float(it['x']) % 1.0, y=float(it['y']) % 1.0,
                     size=min(max(float(it['size']), SIZE_RANGE[0]), SIZE_RANGE[1]),
                     angle=round(float(it['angle']) % 360, 2), flip=bool(it['flip']))
        if any(fresh[name] != old[k][name] for name in PLACE):
            # moved by hand: its end no longer hides under a neighbour
            fresh.pop('tucked', None)
            fresh.pop('under', None)
            share = (fresh['size'] / old[k]['size']) ** 2 if old[k]['size'] else 1.0
            if fresh['motif'] == old[k]['motif'] and 'area' in fresh:
                fresh['area'] = fresh['area'] * share
        kept[k] = len(new)
        new.append(fresh)
    if not new:
        raise ValueError('Every motif was deleted: nothing to save.')
    for it in new:                      # 'under' holds positions in the item list
        if 'under' in it:
            it['under'] = [kept[j] for j in it['under'] if j in kept]
    changed = [key]
    base['items'] = new
    base['edited'] = True
    base.pop('_draw_tile', None)
    composer.preview(base)
    for variant_key in (base.get('variant_keys') or {}).values():
        variant = composer.results.get(variant_key)
        if variant is None:
            continue
        variant['items'] = new
        if variant.get('ink'):          # Lines: the outlines in this background's colour
            variant['items'] = composer.inked(variant, variant['ink'])
        variant.pop('_draw_tile', None)
        composer.preview(variant)
        changed.append(variant_key)
    return dict(changed=changed, count=len(new))
