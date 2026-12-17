"""The web server behind the page (page.html), the website mode (--site) and
the command line (main).
"""

import base64
import json
import os
import re
import secrets
import shutil
import sys
import tempfile
import threading
import time
import webbrowser
from html import escape as html_escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import numpy as np

from .advice import advise
from .backgrounds import suggest_backgrounds
from .jobs import job_status, start_job
from .composer import Composer
from .swatches import palettes as swatch_palettes
from .config import DENSITY_RANGE, DROP_RANGE, PORT, ROTATIONS
from .motif_report import analysis
from .motifs import fit
from . import fast
from .polish import warm_up
from .render import EXPORT_SCALES, png_bytes
from .structure import MORRIS_WAVE


PAGE = (Path(__file__).with_name('page.html')).read_text(encoding='utf-8')
DRAW_PAGE = (Path(__file__).with_name('draw.html')).read_text(encoding='utf-8')
EDITOR_PAGE = (Path(__file__).with_name('editor.html')).read_text(encoding='utf-8')
COLORWAYS_PAGE = (Path(__file__).with_name('colorways.html')).read_text(encoding='utf-8')
ANALYSIS_PAGE = (Path(__file__).with_name('analysis.html')).read_text(encoding='utf-8')


# The browser closed the connection (page reloaded, request cancelled, images
# replaced while they were still loading). Nothing to answer, nothing broken.
GONE = (ConnectionAbortedError, ConnectionResetError, BrokenPipeError)


def code_version():
    """Short commit hash of this program (shown in the page title), e.g. 8181b40."""
    here = Path(__file__).resolve().parent.parent      # the folder of PatternComposer2.py
    try:
        import subprocess
        out = subprocess.run(['git', 'rev-parse', '--short', 'HEAD'], cwd=here,
                             capture_output=True, text=True, timeout=5)
        if out.returncode == 0 and out.stdout.strip():
            return out.stdout.strip()
    except Exception:
        pass
    try:                                # no git on PATH: read .git directly
        head = (here / '.git' / 'HEAD').read_text().strip()
        if head.startswith('ref: '):
            ref = head[5:]
            path = here / '.git' / ref
            if path.exists():
                return path.read_text().strip()[:7]
            for line in (here / '.git' / 'packed-refs').read_text().splitlines():
                if line.endswith(' ' + ref):
                    return line[:7]
        return head[:7]
    except Exception:
        return 'unknown'


VERSION = code_version()


# --------------------------------------------------------------------------
# Website (--site): every visitor has their own folder, motifs and results
# --------------------------------------------------------------------------
SITE_PORT = 7860            # Hugging Face Spaces expects this port
SESSION_HOURS = 3           # a visitor idle this long is forgotten, files deleted
MAX_VISITORS = 20           # one active visitor holds about 0.5 GB
MAX_MOTIFS = 40             # motifs per visitor
MAX_MOTIF_BYTES = 8 << 20   # one uploaded motif
COOKIE = 'pc2'
# one calculation at a time for everyone: the layout code keeps a few settings
# (spacing) in module globals
COMPUTE = threading.RLock()


LAST_FOLDER_FILE = Path.home() / '.patterncomposer2.json'


def remembered_folder():
    """The folder opened last time (or None)."""
    try:
        path = Path(json.loads(LAST_FOLDER_FILE.read_text(encoding='utf-8'))['folder'])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return path if path.is_dir() else None


def remember_folder(root):
    try:
        LAST_FOLDER_FILE.write_text(json.dumps(dict(folder=str(root)), ensure_ascii=False),
                                    encoding='utf-8')
    except OSError:
        pass


def ask_folder(start=None):
    """A native folder dialog on this computer (tkinter); '' when cancelled."""
    try:
        import tkinter
        from tkinter import filedialog
    except ImportError:
        raise ValueError('No folder dialog here (tkinter is missing): start the program'
                         ' with the folder, python PatternComposer2.py D:\\motifs')
    try:
        window = tkinter.Tk()
    except tkinter.TclError as error:
        raise ValueError(f'No folder dialog here ({error}): start the program with the'
                         ' folder, python PatternComposer2.py D:\\motifs')
    window.withdraw()
    window.attributes('-topmost', True)
    try:
        window.update()
        return filedialog.askdirectory(parent=window, title='PatternComposer 2: folder of motifs',
                                       initialdir=str(start) if start else None,
                                       mustexist=True) or ''
    finally:
        window.destroy()


def open_folder(text):
    """A Composer on a folder (a motif file: its folder), checked."""
    root = Path(str(text).strip().strip('"\''))
    if not root.is_dir() and root.parent.is_dir() and (
            root.is_file() or any(root.parent.glob(root.name + '.*'))):
        root = root.parent                     # a motif file was given: use its folder
    if not root.is_dir():
        raise ValueError(f'Folder not found: {root}')
    composer = Composer(root)
    if not composer.motifs:
        raise ValueError(f'No SVG or PNG motifs found in {root}')
    return composer


class Visitors:
    """Local use: the one composer on the given folder. Website: a composer per
    visitor (cookie) on a fresh temporary folder."""

    def __init__(self, composer=None):
        self.local = composer
        self.site = composer is None
        self.lock = threading.Lock()
        self.visitors = {}          # cookie -> [composer, last used]
        self.base = Path(tempfile.mkdtemp(prefix='patterncomposer_site_')) if self.site else None

    def get(self, sid):
        """(composer, new cookie or None)."""
        if not self.site:
            return self.local, None
        now = time.time()
        with self.lock:
            self.forget(now)
            entry = self.visitors.get(sid) if sid else None
            new = None
            if entry is None:
                new = sid = secrets.token_urlsafe(18)
                folder = self.base / sid / 'pattern'     # file names start with 'pattern'
                folder.mkdir(parents=True)
                composer = Composer(folder)
                composer.lock = COMPUTE
                composer.downloads = {}
                composer.site = True
                entry = self.visitors[sid] = [composer, now]
            entry[1] = now
            return entry[0], new

    def forget(self, now):
        stale = [k for k, (_, t) in self.visitors.items() if now - t > SESSION_HOURS * 3600]
        if len(self.visitors) - len(stale) >= MAX_VISITORS:
            oldest = sorted(self.visitors, key=lambda k: self.visitors[k][1])
            stale += oldest[:len(self.visitors) - len(stale) - MAX_VISITORS + 1]
        for key in set(stale):
            composer, _ = self.visitors.pop(key)
            shutil.rmtree(composer.root.parent, ignore_errors=True)


def upload_motifs(composer, files):
    """Uploaded motifs ([{name, data: data URL}]) into the visitor's folder."""
    saved = 0
    for f in files:
        name = re.sub(r'[^\w.-]+', '_', Path(str(f.get('name', ''))).name).strip('._')[:80]
        suffix = Path(name).suffix.lower()
        if suffix not in ('.svg', '.png'):
            continue
        if len(composer.motifs) + saved >= MAX_MOTIFS:
            raise ValueError(f'At most {MAX_MOTIFS} motifs.')
        data = str(f.get('data', ''))
        raw = base64.b64decode(data.split(',', 1)[1] if data.startswith('data:') else data)
        if len(raw) > MAX_MOTIF_BYTES:
            raise ValueError(f'{name} is larger than {MAX_MOTIF_BYTES >> 20} MB.')
        if suffix == '.svg' and b'<svg' not in raw[:4096].lower():
            raise ValueError(f'{name} is not an SVG.')
        if suffix == '.png' and not raw.startswith(b'\x89PNG'):
            raise ValueError(f'{name} is not a PNG.')
        target, n = composer.root / name, 1
        while target.exists():
            n += 1
            target = composer.root / f'{Path(name).stem}_{n}{suffix}'
        target.write_bytes(raw)
        saved += 1
    composer.add_new_files()
    return dict(saved=saved, total=len(composer.motifs))


def offer_download(composer, answer):
    """Website: a saved file (a folder: zipped) becomes a download link; the
    path on the server is replaced by the file name."""
    text = answer.get('path', '')
    path = Path(text.split(' (')[0])
    if not path.exists():
        return answer
    if path.is_dir():
        path = Path(shutil.make_archive(str(path), 'zip', path))
    token = secrets.token_urlsafe(12)
    composer.downloads[token] = path
    answer['download'] = f'/download/{token}/{path.name}'
    answer['path'] = path.name + ' (downloaded)'
    return answer


DOWNLOADS = ('/api/save', '/api/save_svg', '/api/creative_fabrica', '/api/adobe_stock',
             '/api/export_marks', '/api/save_collection', '/api/export_collection')


def hex_colors(data):
    return [c.lower() for c in data.get('colors', [])[:6]
            if isinstance(c, str) and re.fullmatch(r'#[0-9a-fA-F]{6}', c)]


def export_scale(data):
    value = float(data.get('scale', 1.0) or 1.0)
    return min(EXPORT_SCALES, key=lambda v: abs(v - value))


def compose_options(data):
    """The settings of a Compose request, checked."""
    rotation = data.get('rotation', 'auto')
    stem = data.get('stem') or {}
    return dict(
        scale=min(2.5, max(0.5, float(data.get('scale', 1.0)))),
        rotation=rotation if rotation in ROTATIONS else 'auto',
        bg='mesh' if data.get('bg') == 'mesh' else 'flat',
        gap=float(data.get('spacing', 0.0)),
        colors=hex_colors(data),
        density=float(np.clip(float(data.get('density', 0.0)), *DENSITY_RANGE)),
        drop=float(np.clip(float(data.get('drop', 0.4)), *DROP_RANGE)),
        mirror='column' if data.get('mirror') == 'column' else 'motif',
        stem=dict(wave=float(np.clip(float(stem.get('wave', MORRIS_WAVE)), 0, 1))),
        medallion=data.get('medallion', 'single'),
        lines=data.get('lines') != 'hide',
        layer=data.get('layer') if data.get('layer') in ('outlines', 'fills') else '')


def set_motif(composer, data):
    motif = composer.by_index[int(data['id'])]
    if 'mode' in data:
        composer.set_mode(motif.index, data.get('mode') or '')
    if 'size' in data:
        composer.set_size(motif.index, data['size'])
    return dict(mode=motif.mode, size=motif.size)


def suggest(composer, data):
    chosen = [composer.by_index[int(i)] for i in data.get('ids', [])]
    if not chosen:
        raise ValueError('Pick motifs first.')
    for m in chosen:
        m.load()
    return dict(suggestions=suggest_backgrounds(chosen))


def int_ids(data):
    return [int(i) for i in data.get('ids', [])]


def str_ids(data):
    return [str(i) for i in data.get('ids', [])]


# POST /api/...: the answer of every request (made while holding the composer's lock)
ROUTES = {
    '/api/compose': lambda c, d: c.compose(d['ids'], d['style'], **compose_options(d)),
    '/api/auto': lambda c, d: c.auto_start(d.get('mode'), int_ids(d), compose_options(d)),
    '/api/auto_remove': lambda c, d: c.auto_remove(d.get('group')),
    '/api/auto_star': lambda c, d: c.auto_star(d.get('group')),
    '/api/auto_export': lambda c, d: c.auto_export(d.get('group'), int(d.get('index', 0)),
                                                   hex_colors(d)),
    '/api/motif': set_motif,
    '/api/suggest_bg': suggest,
    '/api/fit': lambda c, d: c.fit(int_ids(d)[:12]),
    '/api/analysis': analysis,
    '/api/variants': lambda c, d: c.variants(str(d['id']), hex_colors(d)),
    '/api/ink': lambda c, d: c.set_ink(str(d['id']), str(d.get('ink', '')).lower()),
    '/api/save': lambda c, d: dict(path=c.save(d['id'], export_scale(d))),
    '/api/save_svg': lambda c, d: dict(path=c.save_svg(d['id'], export_scale(d))),
    '/api/mark': lambda c, d: c.toggle_mark(str(d['id'])),
    '/api/unmark': lambda c, d: c.unmark(str(d['id'])),
    '/api/marks_backgrounds': lambda c, d: c.marks_backgrounds(
        [str(i) for i in d['ids']], d.get('colors') or ()),
    '/api/marks': lambda c, d: (dict(count=len(c.marks)) if d.get('count_only')
                                else c.list_marks()),
    '/api/export_marks': lambda c, d: c.export_marks(
        int(d.get('index', 0)), hex_colors(d) if d.get('backgrounds') else None),
    '/api/reference': lambda c, d: c.set_reference(str(d['picture'])),
    '/api/colorway_settings': lambda c, d: c.colorway_settings(
        d.get('entries'), keep=not getattr(c, 'site', False), reset=bool(d.get('reset'))),
    '/api/mosaic_picture': lambda c, d: c.set_mosaic_picture(d.get('picture')),
    '/api/colorway_from_picture': lambda c, d: dict(palettes=swatch_palettes(
        d['picture'], d.get('name') or 'picture')),
    '/api/companions': lambda c, d: c.companions(str(d['id']), d.get('family')),
    '/api/merge': lambda c, d: c.merge(str_ids(d), d.get('names')),
    '/api/colorways': lambda c, d: c.colorways(str(d['id']), d.get('picture'), d.get('palette')),
    '/api/draw_save': lambda c, d: dict(path=c.save_drawing(str(d['id']), d.get('background'),
                                                            d.get('layers'))),
    '/api/edit_data': lambda c, d: c.edit_data(str(d['id'])),
    '/api/edit_layer': lambda c, d: c.edit_layer(str(d['mark'])),
    '/api/edit_items': lambda c, d: c.edit_items(str(d['id']), d.get('items'), d.get('lines')),
    '/api/edit_lines': lambda c, d: c.stroke_svg(str(d['id']), d['spec']),
    '/api/save_collection': lambda c, d: dict(path=c.save_collection(d['id'], d.get('pieces'))),
    '/api/collection_next': lambda c, d: c.collection_next(str(d['id']), str(d['piece'])),
    '/api/advice': advise,
}


# exports that take the composer's lock themselves, only while they read or change
# its state: the page stays usable while the files are drawn
UNLOCKED = {'/api/save', '/api/save_svg', '/api/export_marks', '/api/auto_export',
            '/api/save_collection', '/api/advice'}

# exports that run in the background (pc2/jobs.py): the answer is a job, the page
# asks /api/job until it is finished
JOBS = {
    '/api/creative_fabrica': lambda c, d: lambda job: dict(
        path=c.creative_fabrica(str_ids(d), job)),
    '/api/adobe_stock': lambda c, d: lambda job: c.adobe_stock(str_ids(d), job),
    '/api/export_collection': lambda c, d: lambda job: c.export_collection(
        d['roles'], d.get('colors') or (), job),
}


def make_handler(visitors):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def handle(self):
            try:
                super().handle()
            except GONE:
                self.close_connection = True

        def visitor(self):
            sid = None
            for part in self.headers.get('Cookie', '').split(';'):
                key, _, value = part.strip().partition('=')
                if key == COOKIE:
                    sid = value
            composer, self.new_sid = visitors.get(sid)
            self.visitor_composer = composer
            return composer

        def send(self, body, kind='application/json', code=200, filename=None):
            if getattr(self, 'saving', False) and isinstance(body, dict) and body.get('path'):
                self.saving = False
                if 'done' not in body or body['done']:
                    body = offer_download(self.visitor_composer, body)
            if not isinstance(body, bytes):
                body = (body if isinstance(body, str) else json.dumps(body)).encode('utf-8')
            self.send_response(code)
            self.send_header('Content-Type', kind)
            if getattr(self, 'new_sid', None):
                self.send_header('Set-Cookie', f'{COOKIE}={self.new_sid}; Path=/; HttpOnly;'
                                 ' SameSite=Lax; Max-Age=' + str(SESSION_HOURS * 3600))
                self.new_sid = None
            if filename:
                self.send_header('Content-Disposition', f'attachment; filename="{filename}"')
            if kind == 'image/png':     # tiles change (line colour): never reuse an old one
                self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            try:
                composer = self.visitor()
                if self.path == '/':
                    root = '' if visitors.site else str(composer.root)
                    self.send(PAGE.replace('@VERSION@', VERSION).replace(
                        '@SITE@', '1' if visitors.site else '').replace(
                        '@FOLDERPATH@', html_escape(root)).replace(
                        '@FOLDER@', html_escape(Path(root).name or root)),
                        'text/html; charset=utf-8')
                elif self.path.split('?')[0] == '/colorways':
                    self.send(COLORWAYS_PAGE, 'text/html; charset=utf-8')
                elif self.path.split('?')[0] == '/analysis':
                    self.send(ANALYSIS_PAGE.replace('@VERSION@', VERSION),
                              'text/html; charset=utf-8')
                elif self.path.split('?')[0] == '/draw' and not visitors.site:
                    wanted = parse_qs(urlparse(self.path).query).get('id', [''])[0]
                    ground = bool(composer.results.get(wanted, {}).get('mosaic_ground'))
                    self.send(DRAW_PAGE.replace('@VERSION@', VERSION).replace(
                        '@GROUND@', 'true' if ground else 'false'), 'text/html; charset=utf-8')
                elif self.path.split('?')[0] == '/edit' and not visitors.site:
                    self.send(EDITOR_PAGE, 'text/html; charset=utf-8')
                elif self.path.startswith('/motifpng/') and not visitors.site:
                    index = int(self.path.split('/')[-1].split('?')[0])
                    with composer.lock:
                        png = composer.motif_png(index)
                    self.send(png, 'image/png')
                elif self.path.startswith('/drawtile/') and not visitors.site:
                    key = self.path.split('/')[-1].split('?')[0]
                    layer = parse_qs(urlparse(self.path).query).get('layer', ['motifs'])[0]
                    with composer.lock:
                        tile = composer.drawing_tile(key, layer=layer)
                    self.send(tile, 'image/png')
                elif self.path.startswith('/download/') and visitors.site:
                    path = composer.downloads.get(self.path.split('/')[2])
                    if not path or not path.exists():
                        self.send('not found', 'text/plain', 404)
                    else:
                        kind = {'.png': 'image/png', '.svg': 'image/svg+xml',
                                '.zip': 'application/zip'}.get(path.suffix,
                                                               'application/octet-stream')
                        self.send(path.read_bytes(), kind, filename=path.name)
                elif self.path == '/api/motifs':
                    # each SVG is read once here (layers): slow on a cloud drive, so the
                    # page asks /api/motifs_progress meanwhile and shows "12 of 80"
                    listing, total = [], len(composer.motifs)
                    composer.listing = (0, total)
                    for m in composer.motifs:
                        listing.append(dict(id=m.index, name=m.name, group=m.group,
                                            mode=m.mode, size=m.size, layered=m.layered))
                        composer.listing = (len(listing), total)
                    self.send(listing)
                elif self.path == '/api/motifs_progress':
                    done, total = getattr(composer, 'listing', (0, len(composer.motifs)))
                    self.send(dict(done=done, total=total))
                elif self.path.startswith('/thumb/'):
                    # no lock: a thumbnail never waits for a Compose or an export
                    motif = composer.by_index[int(self.path.split('/')[-1])]
                    if getattr(motif, 'thumb_png', None) is None:
                        motif.thumb_png = png_bytes(motif.thumbnail(160))
                    self.send(motif.thumb_png, 'image/png')
                elif self.path.startswith('/tile/'):
                    self.send(composer.results[self.path.split('/')[-1].split('?')[0]]['preview'],
                              'image/png')
                else:
                    self.send('not found', 'text/plain', 404)
            except GONE:
                self.close_connection = True
            except Exception as error:
                try:
                    self.send(str(error), 'text/plain', 500)
                except GONE:
                    self.close_connection = True

        def do_POST(self):
            try:
                composer = self.visitor()
                data = json.loads(self.rfile.read(int(self.headers.get('Content-Length', 0))))
                if visitors.site and self.path in DOWNLOADS:
                    self.saving = True
                if self.path == '/api/folder' and not visitors.site:
                    path = data.get('path') or ask_folder(composer.root)
                    if not path:
                        self.send(dict(cancelled=True))
                        return
                    new = open_folder(path)
                    if getattr(composer, 'auto', None):
                        composer.auto['stop'] = True
                    visitors.local = new
                    remember_folder(new.root)
                    print(f'{len(new.motifs)} motifs found in {new.root} (subfolders included)')
                    self.send(dict(folder=str(new.root), motifs=len(new.motifs)))
                    return
                if self.path in ('/api/auto_status', '/api/auto_stop') and not visitors.site:
                    # no lock: answered while Auto builds in the background
                    if self.path == '/api/auto_stop' and getattr(composer, 'auto', None):
                        composer.auto['stop'] = True
                    self.send(composer.auto_status())
                    return
                if self.path == '/api/job':
                    self.send(job_status(composer, data.get('id')))
                    return
                if self.path in JOBS:
                    finish = (lambda answer: offer_download(composer, answer)) \
                        if visitors.site else None
                    self.saving = False
                    self.send(start_job(composer, self.path.split('/')[-1],
                                        JOBS[self.path](composer, data), finish))
                    return
                if self.path in UNLOCKED:
                    self.send(ROUTES[self.path](composer, data))
                    return
                with composer.lock:
                    if self.path == '/api/upload' and visitors.site:
                        answer = upload_motifs(composer, data.get('files', [])[:MAX_MOTIFS])
                    elif self.path.startswith('/api/auto') and visitors.site:
                        raise ValueError('Auto is not on the website yet.')
                    elif self.path == '/api/draw_save' and visitors.site:
                        raise ValueError('Drawing is not on the website yet.')
                    elif self.path.startswith('/api/edit_') and visitors.site:
                        raise ValueError('The editor is not on the website yet.')
                    elif self.path in ROUTES:
                        answer = ROUTES[self.path](composer, data)
                    else:
                        self.send(dict(error='unknown request'), code=404)
                        return
                    self.send(answer)
            except GONE:
                self.close_connection = True
            except Exception as error:
                try:
                    self.send(dict(error=str(error)))
                except GONE:
                    self.close_connection = True

    return Handler


def main(usage=''):
    """usage: the help text printed by --help (the docstring of PatternComposer2.py)."""
    args, port = sys.argv[1:], PORT
    if args and args[0] in ('-h', '--help'):
        print(usage)
        return
    if '--site' in args:
        args.remove('--site')
        port = int(os.environ.get('PORT', SITE_PORT))
        if '--port' in args:
            port = int(args[args.index('--port') + 1])
        server = ThreadingHTTPServer(('0.0.0.0', port), make_handler(Visitors()))
        print(f'PatternComposer 2 website, version {VERSION}, port {port}')
        print(fast.status())
        warm_up()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print('Stopped.')
        return
    if '--port' in args:                       # optional: --port 8762
        at = args.index('--port')
        try:
            port = int(args[at + 1])
        except (IndexError, ValueError):
            raise SystemExit('Usage: --port NUMBER, e.g. --port 8762')
        del args[at:at + 2]
    text = ' '.join(args).strip()
    if not text:                               # no folder given: the last one, or ask
        text = str(remembered_folder() or '')
        if not text:
            try:
                text = ask_folder()
            except ValueError as error:
                raise SystemExit(str(error))
        if not text:
            print(usage)
            return
    try:
        composer = open_folder(text)
    except ValueError as error:
        raise SystemExit(str(error))
    root = composer.root
    remember_folder(root)
    print(f'{len(composer.motifs)} motifs found in {root} (subfolders included)')
    while True:
        try:
            server = ThreadingHTTPServer(('127.0.0.1', port), make_handler(Visitors(composer)))
            break
        except OSError:
            port += 1
    url = f'http://127.0.0.1:{port}/'
    print(f'PatternComposer 2, version {VERSION}')
    print(fast.status())
    print(f'Open {url}   (Ctrl+C to stop)')
    warm_up()
    threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print('Stopped.')
