"""Edit step: the Pattern UI editor opened on a chosen result.

The editor (pattern_ui.py next to the pc2 folder) runs in the same program on its
own port; a result is handed over as placements in its units. Coordinates:
the composer keeps x, y as shares of the tile, size = longest motif side as a
share of the tile, angle counter-clockwise (PIL); the editor uses tile units
(pattern_ui.T), the same size share and a clockwise SVG angle; both mirror
first, then turn.
"""

import sys
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

EDITOR = {'port': None}


def editor():
    root = str(Path(__file__).resolve().parent.parent)
    if root not in sys.path:
        sys.path.insert(0, root)
    import pattern_ui
    return pattern_ui


def start(folder, first_port=8769):
    """Start the editor once (a thread), preloaded with the motif folder."""
    ui = editor()
    ui.STATE['preload'] = str(folder)
    if EDITOR['port'] is None:
        port = first_port
        while True:
            try:
                server = ThreadingHTTPServer((ui.HOST, port), ui.Handler)
                break
            except OSError:
                port += 1
        threading.Thread(target=server.serve_forever, daemon=True).start()
        EDITOR['port'] = port
    return f'http://{ui.HOST}:{EDITOR["port"]}/'


def hand_over(result, by_index, folder):
    """Put a composer result into the editor; returns the editor's address."""
    motifs = [by_index[it['motif']] for it in result['items']]
    if any(m.path.suffix.lower() != '.svg' for m in motifs):
        raise ValueError('The editor works with SVG motifs only; this pattern has PNG motifs.')
    url = start(folder)
    ui = editor()
    T = ui.T
    ui.STATE['incoming'] = dict(
        placements=[dict(path=str(by_index[it['motif']].path),
                         x=round(it['x'] * T, 2), y=round(it['y'] * T, 2),
                         s=round(it['size'], 4), angle=round(-it['angle'] % 360, 2),
                         flip=-1 if it['flip'] else 1)
                    for it in sorted(result['items'], key=lambda it: it.get('z', 0))])
    return url
