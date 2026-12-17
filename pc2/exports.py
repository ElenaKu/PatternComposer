import io
import json
import re
import time
import zipfile

from PIL import Image

from .adobe_stock import (eps_with_metadata, stock_eps, stock_grid, stock_layout,
    stock_metadata, stock_shadow_svg, stock_tile, svg_with_metadata, write_stock_csv)
from .config import CF_PX, OUTPUT_DIR, REPEAT_TILE_PX, TILE_PX, TILINGS
from .creative_fabrica import (cf_contents, cf_cover, checkerboard, find_inkscape,
    motif_png, motif_svg, numbered_folder, shadowed, svgs_to_eps)
from .hero_collection import collection_board
from .jobs import in_background, parallel
from .render import forget_layers, png_bytes, render_result, render_scaled, scale_suffix
from .svg_export import SVG_NS, XLINK_NS, render_svg_result


def next_stock_name(out):
    """pattern_NNN: the next number after every pattern_NNN file or folder in out."""
    taken = [int(m.group(1)) for m in (re.fullmatch(r'pattern_(\d+)(?:\.\w+)?', p.name, re.I)
                                       for p in out.iterdir()) if m]
    return f'pattern_{max(taken, default=0) + 1:03d}'


class ExportsMixin:
    """Composer: saving an opened pattern (PNG, SVG, collection) and the
Creative Fabrica / Adobe Stock sets."""

    def creative_fabrica(self, ids, job=None):
        """A Creative Fabrica pack for one pattern: for every background an SVG and a
        5000 px PNG (300 dpi) in one ZIP (and an EPS when Inkscape is installed), the same on a transparent background (no
        background at all), plus two 3:2 preview JPGs. The composer is locked only
        while the pack is planned; the files are drawn several at a time."""
        with self.lock:
            keys = [k for k in ids if self.results.get(k) and self.results[k]['background']]
            if not keys:
                raise ValueError('No backgrounds: add colours to My colours first.')
            # one pattern on many backgrounds, or several patterns (My collection):
            # a transparent variant for each pattern, the motifs of all of them
            # (a companion has its own drawn ground: no transparent one for it)
            bases = [self.results[b] for b in dict.fromkeys(
                self.results[k].get('base') or k for k in keys
                if not self.results[k].get('companion')) if b in self.results]
            if not bases:
                bases = [self.results[keys[0]]]
            # neutral numbered names (pattern_001, ...): nothing from folder or motif names
            out = self.root / OUTPUT_DIR / 'creative_fabrica'
            out.mkdir(parents=True, exist_ok=True)
            folder = numbered_folder(out)
            # the motifs alone (transparent) come last, after the coloured backgrounds
            jobs = [(f'{folder.name}_bg{i}', self.results[key]) for i, key in enumerate(keys, 1)]
            for i, base in enumerate(bases, 1):     # the 'No background' variants
                jobs.append((f'{folder.name}_transparent' + (f'{i}' if len(bases) > 1 else ''),
                             base))
            motifs = [self.by_index[m] for m in dict.fromkeys(
                m for base in bases for m in base['motifs'])]
            for m in motifs:
                m.load()
        stem = folder.name
        started = time.time()
        archive = folder / f'{folder.name}.zip'
        inkscape = find_inkscape()      # EPS needs Inkscape; without it the pack has none
        if job is not None:
            job.total = len(jobs) + len(motifs) + 2
        # the vectors first (quick): Inkscape turns all of them into EPS in one run
        # while the 5000 px pictures are drawn
        svgs = [render_svg_result(result, self.by_index, CF_PX)[0] for _, result in jobs]
        motif_svgs = [motif_svg(m) for m in motifs]
        vectors = [(name, svg) for (name, _), svg in zip(jobs, svgs)]
        vectors += [(f'motifs/{stem}_motif{i}', svg)
                    for i, svg in enumerate(motif_svgs, 1) if svg]

        def make_eps():
            files = dict(zip([n for n, _ in vectors],
                             svgs_to_eps(inkscape, [v for _, v in vectors]))) if inkscape else {}
            if job is not None:
                job.step()
            return files
        eps_made = in_background(make_eps)

        def background(entry):
            name, result = entry
            tile = render_result(result, self.by_index, CF_PX)
            small = tile.resize((1600, round(1600 * tile.height / tile.width)),
                                Image.LANCZOS)
            if result['background'] is not None:
                tile = tile.convert('RGB')
                swatch, color = small.convert('RGB'), tuple(result['background'])
            else:   # the transparent one: on a checkerboard in the previews only
                swatch, color = Image.alpha_composite(checkerboard(small.size),
                                                      small.convert('RGBA')).convert('RGB'), None
            png = png_bytes(tile, dpi=(300, 300), compress_level=6)
            print(f'  Creative Fabrica {name} ({time.time() - started:.0f}s)')
            return png, swatch, color

        # the motifs alone are drawn in the worker processes meanwhile
        motifs_made = [in_background(motif_png, m, svg) for m, svg in zip(motifs, motif_svgs)]
        swatches, colors, coloured, named = [], [], [], []
        try:
            pictures = parallel(background, jobs, job)
        finally:
            forget_layers()
        motif_pngs = []
        for made in motifs_made:
            motif_pngs.append(made.result())
            if job is not None:
                job.step()
        eps_files = eps_made.result()
        with zipfile.ZipFile(archive, 'w') as pack:
            for (name, _), svg, (png, swatch, color) in zip(jobs, svgs, pictures):
                pack.writestr(f'{name}.svg', svg, zipfile.ZIP_DEFLATED)
                if name in eps_files:
                    pack.writestr(f'{name}.eps', eps_files[name], zipfile.ZIP_DEFLATED)
                pack.writestr(f'{name}.png', png, zipfile.ZIP_STORED)
                swatches.append(swatch)
                named.append((name, swatch))
                if color is not None:
                    colors.append(color)
                    coloured.append(swatch)
            # every motif of the pattern on its own (transparent), numbered: motifs/
            for i, (svg, png) in enumerate(zip(motif_svgs, motif_pngs), 1):
                name = f'motifs/{stem}_motif{i}'
                pack.writestr(f'{name}.png', png, zipfile.ZIP_STORED)
                if svg:
                    pack.writestr(f'{name}.svg', svg, zipfile.ZIP_DEFLATED)
                    if name in eps_files:
                        pack.writestr(f'{name}.eps', eps_files[name], zipfile.ZIP_DEFLATED)
        motifs.sort(key=lambda m: -m.complexity)
        formats = ['SVG', 'EPS', 'PNG'] if inkscape else ['SVG', 'PNG']
        cf_cover(coloured or swatches, colors, 'SEAMLESS PATTERN PACK', formats).save(
            folder / f'{folder.name}_preview_1.jpg', quality=92, dpi=(300, 300))
        cf_contents(swatches, colors, motifs, len(keys), formats, len(motifs)).save(
            folder / f'{folder.name}_preview_2.jpg', quality=92, dpi=(300, 300))
        # the same as preview 1 for every background: the main pattern and its
        # companions made on that background (Elena, 17 Dec); without companions the
        # pattern fills the picture. Transparent ones on the checkerboard. Named like
        # the files in the ZIP; a companion has no preview of its own.
        for i, (name, swatch) in enumerate(named):
            key = keys[i] if i < len(keys) else None
            if key is not None and self.results[key].get('companion'):
                continue
            group = [swatch]
            if key is not None:
                main = self.results[key]
                own = [j for j, k in enumerate(keys) if self.results[k].get('companion')
                       and self.results[k].get('base') == key]
                if not own:     # starred companions (My collection): the same ground
                    own = [j for j, k in enumerate(keys) if self.results[k].get('companion')
                           and not self.results[k].get('base') in keys
                           and tuple(self.results[k]['background']) == tuple(main['background'])]
                group += [named[j][1] for j in own]
            cf_cover(group, colors, 'SEAMLESS PATTERN PACK', formats, keep_order=True).save(
                folder / f'{name}_preview.jpg', quality=92, dpi=(300, 300))
        if job is not None:
            job.step()
        print(f'  saved Creative Fabrica pack {folder} in {time.time() - started:.0f}s')
        if not inkscape:
            return str(folder) + (' (no EPS: install Inkscape from inkscape.org and restart,'
                                  ' then EPS files are added)')
        return str(folder)

    def adobe_stock(self, ids, job=None):
        """An Adobe Stock pattern set as ONE file: every background tile side by side
        (or in a grid) on one white artboard with soft shadows and no text, as an EPS
        (vector, via Inkscape; SVG without Inkscape) with the title and keywords
        inside it (XMP), saved as composed_patterns/adobe_stock/pattern_NNN.eps.
        A JPEG preview of the same picture goes to adobe_stock/previews/ (for you,
        not for the upload); adobe_stock.csv keeps the same title and keywords as a
        spare (CSV upload)."""
        with self.lock:
            keys = [k for k in ids if self.results.get(k) and self.results[k]['background']]
            if not keys:
                raise ValueError('No backgrounds: add colours to My colours first.')
            first = self.results[keys[0]]
            base = self.results.get(first.get('base'), first)
            out = self.root / OUTPUT_DIR / 'adobe_stock'
            out.mkdir(parents=True, exist_ok=True)
            inkscape = find_inkscape()
            stem = next_stock_name(out)
            path = out / (stem + ('.eps' if inkscape else '.svg'))
            path.touch()                # taken: a second set at once gets the next number
            results = [self.results[k] for k in keys]
            motifs = [self.by_index[m] for m in dict.fromkeys(base['motifs'])]
            for m in motifs:
                m.load()
        started = time.time()
        try:
            tile, places, size = stock_layout(len(results))
            title, keywords, ai = stock_metadata(base, motifs, [r['background'] for r in results])
            if job is not None:
                job.total = 2 * len(results) + 1
            # vector: every tile as a group (ids made unique per tile). For the EPS
            # every vector motif is drawn ONCE as a PostScript procedure and each copy
            # just calls it, so the file stays small (Inkscape alone writes every copy
            # out in full: hundreds of MB for detailed line art)
            parts, rasters, copies = [], 0, []

            def vector(entry):
                i, (result, (x, y)) = entry
                svg = render_svg_result(result, self.by_index, CF_PX)[0]
                group, uses, unit = stock_tile(svg, f't{i}_', x, y, tile, self.by_index,
                                               keep_uses=not inkscape)
                return svg.count('<image'), stock_shadow_svg(x, y, tile) + group, \
                    ((x, y, tile), uses)
            for count, part, copy in parallel(vector, list(enumerate(zip(results, places), 1)),
                                              job):
                rasters += count
                parts.append(part)
                copies.append(copy)
            w, h = size
            svg = (f'<?xml version="1.0" encoding="UTF-8"?>\n'
                   f'<svg xmlns="{SVG_NS}" xmlns:xlink="{XLINK_NS}" version="1.1" '
                   f'width="{w}pt" height="{h}pt" viewBox="0 0 {w} {h}">\n'
                   f'<rect width="{w}" height="{h}" fill="#ffffff"/>\n' + '\n'.join(parts)
                   + '\n</svg>\n')
            notes = []
            if inkscape:
                eps = eps_with_metadata(stock_eps(inkscape, svg, h, copies, self.by_index),
                                        title, keywords)
                path.write_bytes(eps)
                print(f'  Adobe Stock EPS {len(eps) / 2 ** 20:.1f} MB ({time.time() - started:.0f}s)')
                if len(eps) > 45 * 2 ** 20:
                    notes.append(f'EPS is {len(eps) / 2 ** 20:.0f} MB, Adobe Stock takes 45 MB'
                                 ' at most: use fewer backgrounds or simpler motifs')
            else:
                path.write_text(svg_with_metadata(svg, title, keywords), encoding='utf-8')
                notes.append('no EPS: install Inkscape from inkscape.org and restart; the SVG'
                             ' is saved instead (Adobe Stock takes SVG too)')
            if len(results) > 5 and len(results) % stock_grid(len(results))[0]:
                notes.append(f'{len(results)} backgrounds cannot make equal rows: tick one'
                             ' more or one less')
            if rasters:
                notes.append('the vector file has embedded pictures (PNG motifs, Mesh or Mosaic):'
                             ' Adobe Stock rejects vectors with rasters, use SVG motifs and plain'
                             ' backgrounds')
            # a JPEG preview of the same picture (sRGB), apart from the upload file
            canvas = Image.new('RGBA', size, (255, 255, 255, 255))

            def picture(result):
                image = render_result(result, self.by_index, tile).convert('RGB')
                if image.size != (tile, tile):
                    image = image.resize((tile, tile), Image.LANCZOS)
                return image
            for image, (x, y) in zip(parallel(picture, results, job), places):
                shadowed(canvas, image, (x, y), blur=round(tile * 0.025),
                         offset=round(tile * 0.015))
            previews = out / 'previews'
            previews.mkdir(exist_ok=True)
            preview = previews / f'{stem}.jpg'
            canvas.convert('RGB').save(preview, quality=92, dpi=(300, 300))
            # the title and keywords are inside the file; the CSV row is a spare
            with self.lock:                 # one file shared by every set
                write_stock_csv(out / 'adobe_stock.csv', path.name, title, keywords)
            if job is not None:
                job.step()
            print(f'  saved Adobe Stock set {path} in {time.time() - started:.0f}s')
            note = '; '.join(notes)
            return dict(path=str(path), preview=str(preview), title=title, ai=ai,
                        note=note)
        except BaseException:
            if path.is_file() and not path.stat().st_size:
                path.unlink()          # free the number taken above
            raise

    def save_collection(self, key, only=None):
        """Every piece as a 4096 px tile (PNG + SVG) + the collection board + palette.
        only: the pieces (hero, blender, ...) to keep; the hero always stays."""
        with self.lock:
            collection = dict(self.collections[key])
            if only is not None:
                collection['pieces'] = [k for k in collection['pieces']
                                        if self.results[k]['piece'] in set(only) | {'hero'}]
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
        with self.lock:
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
            if result.get('colorway'):          # a colorway: its name too
                result['file_name'] += '_' + re.sub(r'[^\w]+', '', result['colorway'])
        return result['file_name']

    def save_svg(self, key, scale=1.0):
        with self.lock:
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

    def write_tiles(self, tiles, folder, inkscape):
        """Several patterns [(result, name)] into a folder: 5000 px PNG (300 dpi)
        + SVG each, a few at a time (+ EPS, all in one Inkscape run)."""
        svgs = [render_svg_result(result, self.by_index, CF_PX)[0] for result, _ in tiles]
        for (_, name), svg in zip(tiles, svgs):
            (folder / f'{name}.svg').write_text(svg, encoding='utf-8')
        made = in_background(self.write_eps, inkscape, [
            (folder / f'{name}.eps', svg) for (_, name), svg in zip(tiles, svgs)])
        try:
            parallel(lambda t: render_result(t[0], self.by_index, CF_PX).save(
                folder / f'{t[1]}.png', dpi=(300, 300), compress_level=6), tiles)
        finally:
            forget_layers()
        made.result()

    @staticmethod
    def write_eps(inkscape, files):
        """[(path, svg text)] as EPS files (one Inkscape run; none without Inkscape)."""
        if not inkscape:
            return
        for (path, _), eps in zip(files, svgs_to_eps(inkscape, [svg for _, svg in files])):
            path.write_bytes(eps)

    def on_backgrounds(self, key, colors):
        """The pattern's background variants (My colours, or the suggested
        ones while My colours is empty): [(hex without #, result)]."""
        return [(v['hex'][1:], self.results[v['id']])
                for v in self.variants(key, colors)['variants'] if v['hex']]
