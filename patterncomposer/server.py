"""Local HTTP server for the browser UI."""

import io
import json
import re
import shutil
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import quote, unquote

import numpy as np

from .config import DENSITY_RANGE, DROP_RANGE
from .motifs import fit
from .layout import ROTATIONS
from .builders import MORRIS_WAVE
from .backgrounds import suggest_backgrounds
from .sessions import COOKIE, upload


# --------------------------------------------------------------------------
# Browser UI
# --------------------------------------------------------------------------
PAGE = (Path(__file__).resolve().parent / 'web' / 'index.html').read_text(encoding='utf-8')


# The browser closed the connection (page reloaded, request cancelled, images
# replaced while they were still loading). Nothing to answer, nothing broken.
GONE = (ConnectionAbortedError, ConnectionResetError, BrokenPipeError)


def code_version():
    """Short commit hash of this program (shown in the page title), e.g. 8181b40."""
    here = Path(__file__).resolve().parent.parent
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


def download(composer, saved):
    """{path, url}: what a save made and where the browser downloads it. A
    folder (shop pack, collection) is downloaded as one ZIP of it."""
    text = str(saved)
    path = Path(text)
    if not path.exists():                       # 'file.svg (note)'
        cut = re.match(r'(.+?\.\w+)( \(.*\))?$', text)
        path = Path(cut.group(1)) if cut else path
    if path.is_dir():
        archive = path.with_suffix('.zip') if path.suffix != '.zip' else path
        if not archive.exists():
            shutil.make_archive(str(archive.with_suffix('')), 'zip', path)
        path = archive
    relative = path.resolve().relative_to(composer.root.resolve()).as_posix()
    return dict(path=text, url='/download/' + quote(relative), name=path.name)


def make_handler(sessions):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def handle(self):
            try:
                super().handle()
            except GONE:
                self.close_connection = True

        def visitor(self):
            cookie = SimpleCookie(self.headers.get('Cookie', ''))
            sid = cookie[COOKIE].value if COOKIE in cookie else None
            composer, new = sessions.get(sid)
            self.new_sid = new if new != sid else None
            return composer

        def send(self, body, kind='application/json', code=200, name=None):
            if not isinstance(body, bytes):
                body = (body if isinstance(body, str) else json.dumps(body)).encode('utf-8')
            self.send_response(code)
            self.send_header('Content-Type', kind)
            self.send_header('Content-Length', str(len(body)))
            if name:
                self.send_header('Content-Disposition', f'attachment; filename="{name}"')
            if getattr(self, 'new_sid', None):
                self.send_header('Set-Cookie', f'{COOKIE}={self.new_sid}; Path=/; HttpOnly; SameSite=Lax')
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            try:
                composer = self.visitor()
                if self.path == '/':
                    self.send(PAGE.replace('@VERSION@', VERSION)
                              .replace('@SITE@', 'site' if sessions.site else 'local'),
                              'text/html; charset=utf-8')
                elif self.path.startswith('/download/'):
                    root = composer.root.resolve()
                    path = (root / unquote(self.path[len('/download/'):])).resolve()
                    if root not in path.parents or not path.is_file():
                        raise ValueError('not found')
                    kind = {'.png': 'image/png', '.svg': 'image/svg+xml', '.zip': 'application/zip',
                            '.jpg': 'image/jpeg', '.json': 'application/json'}.get(
                                path.suffix.lower(), 'application/octet-stream')
                    self.send(path.read_bytes(), kind, name=path.name)
                elif self.path == '/api/motifs':
                    self.send([dict(id=m.index, name=m.name, group=m.group, mode=m.mode,
                                    size=m.size)
                               for m in composer.motifs])
                elif self.path.startswith('/thumb/'):
                    motif = composer.by_index[int(self.path.split('/')[-1])]
                    with composer.lock:
                        motif.load()
                    buffer = io.BytesIO()
                    fit(motif.small, 160).save(buffer, 'PNG')
                    self.send(buffer.getvalue(), 'image/png')
                elif self.path.startswith('/tile/'):
                    self.send(composer.results[self.path.split('/')[-1]]['preview'],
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
                data = json.loads(self.rfile.read(int(self.headers.get('Content-Length', 0))))
                composer = self.visitor()
                if self.path == '/api/upload':
                    with composer.lock:
                        count = upload(composer, data.get('files', []))
                    self.send(dict(added=count, total=len(composer.motifs)))
                    return
                with composer.lock:
                    if self.path == '/api/compose':
                        scale = min(2.5, max(0.5, float(data.get('scale', 1.0))))
                        rotation = data.get('rotation', 'auto')
                        rotation = rotation if rotation in ROTATIONS else 'auto'
                        bg = 'mesh' if data.get('bg') == 'mesh' else 'flat'
                        gap = float(data.get('spacing', 0.0))
                        colors = [c.lower() for c in data.get('colors', [])[:6]
                                  if isinstance(c, str)
                                  and re.fullmatch(r'#[0-9a-fA-F]{6}', c)]
                        density = float(np.clip(float(data.get('density', 0.0)),
                                                *DENSITY_RANGE))
                        drop = float(np.clip(float(data.get('drop', 0.4)), *DROP_RANGE))
                        mirror = 'column' if data.get('mirror') == 'column' else 'motif'
                        stem = data.get('stem') or {}
                        stem = dict(wave=float(np.clip(float(stem.get('wave', MORRIS_WAVE)), 0, 1)))
                        self.send(composer.compose(data['ids'], data['style'],
                                                   scale, rotation, bg, gap, colors,
                                                   density, drop, mirror, stem,
                                                   data.get('medallion', 'single')))
                    elif self.path == '/api/motif':
                        motif = composer.by_index[int(data['id'])]
                        if 'mode' in data:
                            composer.set_mode(motif.index, data.get('mode') or '')
                        if 'size' in data:
                            composer.set_size(motif.index, data['size'])
                        self.send(dict(mode=motif.mode, size=motif.size))
                    elif self.path == '/api/suggest_bg':
                        chosen = [composer.by_index[int(i)] for i in data.get('ids', [])]
                        if not chosen:
                            raise ValueError('Pick motifs first.')
                        for m in chosen:
                            m.load()
                        self.send(dict(suggestions=suggest_backgrounds(chosen)))
                    elif self.path == '/api/edit':
                        self.send(dict(url=composer.edit(str(data['id']))))
                    elif self.path == '/api/fit':
                        self.send(composer.fit([int(i) for i in data.get('ids', [])][:12]))
                    elif self.path == '/api/variants':
                        colors = [c.lower() for c in data.get('colors', [])[:6]
                                  if isinstance(c, str)
                                  and re.fullmatch(r'#[0-9a-fA-F]{6}', c)]
                        self.send(composer.variants(str(data['id']), colors))
                    elif self.path == '/api/save':
                        self.send(download(composer, composer.save(data['id'])))
                    elif self.path == '/api/save_svg':
                        self.send(download(composer, composer.save_svg(data['id'])))
                    elif self.path == '/api/creative_fabrica':
                        self.send(download(composer, composer.creative_fabrica(
                            [str(i) for i in data.get('ids', [])])))
                    elif self.path == '/api/save_collection':
                        self.send(download(composer, composer.save_collection(
                            data['id'], data.get('pieces'))))
                    elif self.path == '/api/collection_next':
                        self.send(composer.collection_next(str(data['id']), str(data['piece'])))
                    else:
                        self.send(dict(error='unknown request'), code=404)
            except GONE:
                self.close_connection = True
            except Exception as error:
                try:
                    self.send(dict(error=str(error)))
                except GONE:
                    self.close_connection = True

    return Handler
