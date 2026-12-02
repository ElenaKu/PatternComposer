"""Visitors of the website: each has their own motifs, results and settings.

Local use (python -m patterncomposer <folder>): one composer on that folder,
shared by every browser tab, as before.

Website (python -m patterncomposer --site): every visitor gets a cookie and
their own composer on a fresh temporary folder; their uploaded motifs and
saved files live there. A visitor idle for SESSION_HOURS is forgotten and
the folder deleted. The calculation runs one request at a time for everyone
(COMPUTE lock): a queue, and the layout code keeps a few settings in module
globals.
"""

import base64
import re
import secrets
import shutil
import tempfile
import threading
import time
from pathlib import Path

from .composer import Composer

SESSION_HOURS = 3
MAX_SESSIONS = 20          # one active visitor holds about 0.5 GB
MAX_FILES = 40              # motifs per visitor
MAX_FILE_BYTES = 8 << 20    # one motif
COOKIE = 'pc'
COMPUTE = threading.Lock()


class Sessions:
    def __init__(self, folder=None):
        self.site = folder is None
        self.lock = threading.Lock()
        self.visitors = {}          # id -> [composer, last used]
        self.local = None
        if not self.site:
            self.local = Composer(folder)
            self.local.lock = COMPUTE
        self.base = Path(tempfile.mkdtemp(prefix='patterncomposer_site_')) if self.site else None

    def get(self, sid):
        """(composer, sid) - sid is new when the visitor had none."""
        if not self.site:
            return self.local, sid
        now = time.time()
        with self.lock:
            self.forget(now)
            entry = self.visitors.get(sid) if sid else None
            if entry is None:
                sid = secrets.token_urlsafe(18)
                folder = self.base / sid
                folder.mkdir(parents=True)
                composer = Composer(folder)
                composer.stem = 'pattern'
                composer.lock = COMPUTE
                entry = self.visitors[sid] = [composer, now]
            entry[1] = now
            return entry[0], sid

    def forget(self, now):
        stale = [k for k, (_, t) in self.visitors.items() if now - t > SESSION_HOURS * 3600]
        if len(self.visitors) - len(stale) >= MAX_SESSIONS:
            oldest = sorted(self.visitors, key=lambda k: self.visitors[k][1])
            stale += oldest[:len(self.visitors) - len(stale) - MAX_SESSIONS + 1]
        for key in set(stale):
            composer, _ = self.visitors.pop(key)
            shutil.rmtree(composer.root, ignore_errors=True)


def safe_name(name):
    stem = re.sub(r'[^\w.-]+', '_', Path(str(name)).name).strip('._') or 'motif'
    return stem[:80]


def upload(composer, files):
    """Save uploaded motifs ([{name, data: base64 or data URL}]) into the
    visitor's folder (subfolder 'uploads') and load them."""
    folder = composer.root / 'uploads'
    folder.mkdir(parents=True, exist_ok=True)
    have = len(composer.motifs)
    saved = 0
    for f in files:
        name = safe_name(f.get('name', ''))
        if Path(name).suffix.lower() not in ('.svg', '.png'):
            continue
        if have + saved >= MAX_FILES:
            raise ValueError(f'At most {MAX_FILES} motifs.')
        data = str(f.get('data', ''))
        data = data.split(',', 1)[1] if data.startswith('data:') else data
        raw = base64.b64decode(data)
        if len(raw) > MAX_FILE_BYTES:
            raise ValueError(f'{name} is larger than {MAX_FILE_BYTES >> 20} MB.')
        if name.lower().endswith('.svg') and b'<svg' not in raw[:4096].lower():
            raise ValueError(f'{name} is not an SVG.')
        if name.lower().endswith('.png') and not raw.startswith(b'\x89PNG'):
            raise ValueError(f'{name} is not a PNG.')
        target, n = folder / name, 1
        while target.exists():
            n += 1
            target = folder / f'{Path(name).stem}_{n}{Path(name).suffix}'
        target.write_bytes(raw)
        saved += 1
    composer.reload()
    return saved
