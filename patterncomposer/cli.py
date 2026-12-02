"""Command line entry point."""

import sys
import threading
import webbrowser
from http.server import ThreadingHTTPServer
from pathlib import Path

from . import __doc__ as USAGE
from .config import PORT
from .sessions import Sessions
from .server import VERSION, make_handler


def main():
    if len(sys.argv) < 2:   # python -m patterncomposer <folder> | --site [--public]
        print(USAGE)
        return
    args, port = sys.argv[1:], PORT
    if '--port' in args:                       # optional: --port 8762
        at = args.index('--port')
        try:
            port = int(args[at + 1])
        except (IndexError, ValueError):
            raise SystemExit('Usage: --port NUMBER, e.g. --port 8762')
        del args[at:at + 2]
    site = '--site' in args                    # website: every visitor uploads their own motifs
    if site:
        args.remove('--site')
        sessions = Sessions()
        host = '0.0.0.0' if '--public' in args else '127.0.0.1'
        print('Website mode: every visitor uploads their own motifs.')
    else:
        host = '127.0.0.1'
        root = Path(' '.join(args).strip().strip('"\''))
        if not root.is_dir() and root.parent.is_dir() and (
                root.is_file() or any(root.parent.glob(root.name + '.*'))):
            root = root.parent                     # a motif file was given: use its folder
        if not root.is_dir():
            raise SystemExit(f'Folder not found: {root}')
        sessions = Sessions(root)
        if not sessions.local.motifs:
            raise SystemExit(f'No SVG or PNG motifs found in {root}')
        print(f'{len(sessions.local.motifs)} motifs found in {root} (subfolders included)')
    while True:
        try:
            server = ThreadingHTTPServer((host, port), make_handler(sessions))
            break
        except OSError:
            port += 1
    url = f'http://127.0.0.1:{port}/'
    print(f'PatternComposer 2, version {VERSION}')
    print(f'Open {url}   (Ctrl+C to stop)')
    threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print('Stopped.')
