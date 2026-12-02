"""Command line entry point."""

import sys
import threading
import webbrowser
from http.server import ThreadingHTTPServer
from pathlib import Path

from . import __doc__ as USAGE
from .config import PORT
from .composer import Composer
from .server import VERSION, make_handler


def main():
    if len(sys.argv) < 2:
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
    root = Path(' '.join(args).strip().strip('"\''))
    if not root.is_dir() and root.parent.is_dir() and (
            root.is_file() or any(root.parent.glob(root.name + '.*'))):
        root = root.parent                     # a motif file was given: use its folder
    if not root.is_dir():
        raise SystemExit(f'Folder not found: {root}')
    composer = Composer(root)
    if not composer.motifs:
        raise SystemExit(f'No SVG or PNG motifs found in {root}')
    print(f'{len(composer.motifs)} motifs found in {root} (subfolders included)')
    while True:
        try:
            server = ThreadingHTTPServer(('127.0.0.1', port), make_handler(composer))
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
