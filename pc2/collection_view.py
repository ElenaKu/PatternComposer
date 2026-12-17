"""My collection viewer: the starred patterns as a set to work with. Pick several
of them and make a Creative Fabrica pack or an Adobe Stock set from the picked ones,
or give them roles (hero, companions, a geometric companion) and export them as a
collection. Everything here works from the starred recipes alone (pc2/marks.py), so
it can later run as a program of its own."""
import json
import time

from PIL import Image, ImageDraw

from .config import CF_PX, OUTPUT_DIR
from .creative_fabrica import find_inkscape, numbered_folder
from .jobs import in_background, parallel
from .render import forget_layers, png_bytes, render_result
from .svg_export import render_svg_result

ROLES = ('hero', 'companion', 'geometric')
SHEET = 2400                # the collection preview sheet, px wide


class CollectionViewMixin:
    """Composer: packs and collections made from picked starred patterns."""

    def picked_marks(self, mark_ids):
        marks = {m['id']: m for m in self.marks}
        picked = [marks[i] for i in mark_ids if i in marks]
        if not picked:
            raise ValueError('Pick some patterns first (the tick on each card).')
        return picked

    def on_colour(self, key, colors, every=False):
        """Background variant keys of a starred pattern: the first of My colours
        (the first suggested one while My colours is empty), or all of them.
        A companion keeps the background it was made on."""
        result = self.results[key]
        if result.get('companion') and result.get('background') is not None:
            return [key]
        keys = [v['id'] for v in self.variants(key, colors)['variants'] if v['hex']]
        return keys if every else keys[:1]

    def marks_backgrounds(self, mark_ids, colors=()):
        """The picked starred patterns on backgrounds, for the Creative Fabrica and
        Adobe Stock buttons: one pattern on every background, several patterns
        each on the first background."""
        with self.lock:
            picked = self.picked_marks(mark_ids)
            ids = []
            for mark in picked:
                ids += self.on_colour(self.mark_result(mark), colors, len(picked) == 1)
        return dict(ids=ids)

    def export_collection(self, roles, colors=(), job=None):
        """roles: {mark id: hero / companion / geometric}. Every piece as a 5000 px PNG
        (300 dpi) + SVG (+ EPS with Inkscape) on its background, plus a preview sheet,
        in composed_patterns/collections/collection_NNN."""
        with self.lock:
            roles = {str(k): v for k, v in roles.items() if v in ROLES}
            if 'hero' not in roles.values():
                raise ValueError('Choose the hero: click the role tag on a card until it'
                                 ' says hero.')
            picked = self.picked_marks(list(roles))
            order = sorted(picked, key=lambda m: ROLES.index(roles[m['id']]))
            pieces, counts = [], {}
            for mark in order:
                role = roles[mark['id']]
                counts[role] = counts.get(role, 0) + 1
                name = role if role == 'hero' else f'{role}_{counts[role]}'
                key = self.on_colour(self.mark_result(mark), colors)[0]
                pieces.append((name, role, self.results[key], mark))
            out = self.root / OUTPUT_DIR / 'collections'
            out.mkdir(parents=True, exist_ok=True)
            folder = numbered_folder(out, 'collection')
        inkscape = find_inkscape()
        if job is not None:
            job.total = len(pieces) + 1
        started = time.time()

        svgs = [render_svg_result(p[2], self.by_index, CF_PX)[0] for p in pieces]
        for p, svg in zip(pieces, svgs):
            (folder / f'{p[0]}.svg').write_text(svg, encoding='utf-8')
        made = in_background(self.write_eps, inkscape, [     # one Inkscape run
            (folder / f'{p[0]}.eps', svg) for p, svg in zip(pieces, svgs)])

        def piece(entry):
            name, role, result, mark = entry
            tile = render_result(result, self.by_index, CF_PX)
            if result.get('background') is not None:
                tile = tile.convert('RGB')
            (folder / f'{name}.png').write_bytes(png_bytes(tile, dpi=(300, 300),
                                                           compress_level=6))
            return tile.resize((800, round(800 * tile.height / tile.width)), Image.LANCZOS)
        try:
            smalls = parallel(piece, pieces, job)
        finally:
            forget_layers()
        made.result()
        collection_sheet([(p[0], s) for p, s in zip(pieces, smalls)]).save(
            folder / 'preview.jpg', quality=92, dpi=(300, 300))
        (folder / 'collection.json').write_text(json.dumps(dict(
            name=folder.name, size_px=CF_PX, pieces=[dict(
                file=name, role=role, mark=mark['id'],
                background='#%02x%02x%02x' % tuple(result['background'])
                if result.get('background') is not None else None,
                **{k: v for k, v in mark['recipe'].items() if k != 'background'})
                for name, role, result, mark in pieces]),
            indent=1, ensure_ascii=False, default=float), encoding='utf-8')
        if job is not None:
            job.step()
        print(f'  saved collection {folder} ({time.time() - started:.0f}s)')
        return dict(path=str(folder), total=len(pieces), eps=bool(inkscape))


def repeat_view(tile, side):
    """A tile shown repeated 2 x 2, cut to a square of side px."""
    small = tile.convert('RGB').resize((side // 2, round(side / 2 * tile.height / tile.width)),
                                       Image.LANCZOS)
    sheet = Image.new('RGB', (side, side), (255, 255, 255))
    for r in range(0, side, max(1, small.height)):
        for c in range(0, side, small.width):
            sheet.paste(small, (c, r))
    return sheet


def collection_sheet(pieces, width=SHEET):
    """The hero large on the left, the other pieces in a grid on the right, each named."""
    gap = 24
    hero_side = round(width * 0.55)
    rest = pieces[1:]
    cols = 2 if len(rest) > 3 else 1
    rows = max(1, -(-len(rest) // cols))
    right = width - hero_side - 3 * gap
    cell = min((right - (cols - 1) * gap) // cols, (hero_side - (rows - 1) * gap) // rows)
    height = hero_side + 2 * gap + 40
    canvas = Image.new('RGB', (width, height), (250, 248, 244))
    draw = ImageDraw.Draw(canvas)
    canvas.paste(repeat_view(pieces[0][1], hero_side), (gap, gap))
    draw.text((gap, gap + hero_side + 8), pieces[0][0], fill=(60, 55, 50))
    x0 = hero_side + 2 * gap
    for i, (name, tile) in enumerate(rest):
        x = x0 + (i % cols) * (cell + gap)
        y = gap + (i // cols) * (cell + gap)
        canvas.paste(repeat_view(tile, cell), (x, y))
        draw.rectangle((x, y + cell - 22, x + 8 + 7 * len(name), y + cell), fill=(255, 255, 255))
        draw.text((x + 4, y + cell - 18), name, fill=(60, 55, 50))
    used = x0 + cols * cell + (cols - 1) * gap + gap if rest else hero_side + 2 * gap
    return canvas.crop((0, 0, min(width, used), height))
