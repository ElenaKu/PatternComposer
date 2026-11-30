"""The browser page: every button exists, and what it sends reaches compose()."""
import json
import os
import re
import threading
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

import PatternComposer2 as pc


def options(row_key):
    row = re.search(r'<div class="row" data-k="%s">(.*?)</div>\s*\n' % row_key, pc.PAGE, re.S)
    assert row, f'no {row_key} row on the page'
    return re.findall(r'data-v="([^"]+)"', row.group(1))


def test_every_layout_has_a_button():
    buttons = re.findall(r'data-s="([^"]+)"', pc.PAGE)
    assert len(buttons) == len(set(buttons)), 'a layout button appears twice'
    assert set(buttons) == set(pc.LAYOUTS) | {'collection'}


def test_rotation_buttons_match_the_options():
    assert tuple(options('rotation')) == pc.ROTATIONS


def test_size_buttons():
    sizes = [float(v) for v in options('scale')]
    assert sizes == sorted(sizes) and len(sizes) == 4 and 1.0 in sizes


def test_background_buttons():
    assert options('bg') == ['flat', 'mesh']


def test_spacing_slider_range():
    slider = re.search(r'<input type="range" id="gap"([^>]*)>', pc.PAGE).group(1)
    low = float(re.search(r'min="([^"]+)"', slider).group(1))
    high = float(re.search(r'max="([^"]+)"', slider).group(1))
    assert (low, high) == pc.SPACING_RANGE


def test_motif_badges_match_the_server():
    sizes = re.search(r'const SIZES=\[([^\]]+)\]', pc.PAGE).group(1)
    assert tuple(float(v) for v in sizes.split(',')) == pc.MOTIF_SIZES
    modes = re.search(r'const MODES=\[([^\]]+)\]', pc.PAGE).group(1)
    assert tuple(m.strip("'") for m in modes.split(',')) == pc.MOTIF_MODES


def test_compose_request_sends_every_setting():
    call = re.search(r"fetch\('/api/compose',\{method:'POST',body:JSON.stringify\(\{(.*?)\}\)",
                     pc.PAGE).group(1)
    for key in ('ids', 'style', 'scale', 'rotation', 'bg', 'spacing', 'colors'):
        assert re.search(r'\b%s\b' % key, call), f'{key} is not sent to the server'


# --- the HTTP server ---------------------------------------------------------------

class Recorder:
    """Stands in for Composer and remembers what compose() was called with."""
    motifs = []
    lock = threading.Lock()

    def __init__(self):
        self.calls = []

    def compose(self, *args):
        self.calls.append(args)
        return dict(results=[], warning='')


@pytest.fixture
def server():
    def start(composer):
        httpd = ThreadingHTTPServer(('127.0.0.1', 0), pc.make_handler(composer))
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        start.servers.append(httpd)
        return f'http://127.0.0.1:{httpd.server_address[1]}'
    start.servers = []
    yield start
    for httpd in start.servers:
        httpd.shutdown()
        httpd.server_close()


def post(url, data):
    request = urllib.request.Request(url, json.dumps(data).encode(), method='POST')
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read())


def get(url):
    with urllib.request.urlopen(url, timeout=60) as response:
        return response.headers.get('Content-Type'), response.read()


def test_server_passes_every_setting_to_compose(server):
    recorder = Recorder()
    url = server(recorder)
    post(url + '/api/compose', dict(ids=[1, 2], style='halfdrop', scale=1.35, rotation='off',
                                    bg='mesh', spacing=2.5, colors=['#AABBCC']))
    assert recorder.calls[-1] == ([1, 2], 'halfdrop', 1.35, 'off', 'mesh', 2.5, ['#aabbcc'])


def test_server_cleans_bad_settings(server):
    recorder = Recorder()
    url = server(recorder)
    post(url + '/api/compose', dict(ids=[0], style='dense', scale=99, rotation='sideways',
                                    bg='plaid', spacing=-0.5,
                                    colors=['red', '#12345', '#123456', 7] + ['#000000'] * 9))
    ids, style, scale, rotation, bg, gap, colors = recorder.calls[-1]
    assert scale == 2.5 and rotation == 'auto' and bg == 'flat' and gap == -0.5
    assert colors == ['#123456', '#000000', '#000000']
    post(url + '/api/compose', dict(ids=[0], style='dense'))
    assert recorder.calls[-1][2:] == (1.0, 'auto', 'flat', 0.0, [])


def test_server_end_to_end(server, composer, motifs):
    url = server(composer)
    kind, body = get(url + '/')
    assert kind.startswith('text/html') and b'PatternComposer' in body
    listed = json.loads(get(url + '/api/motifs')[1])
    assert {m['name'] for m in listed} == set(motifs)
    kind, body = get(url + '/thumb/0')
    assert kind == 'image/png' and body[:4] == b'\x89PNG'
    tulip = motifs['tulip']
    assert post(url + '/api/motif', dict(id=tulip.index, mode='upright', size=1.45)) == \
        dict(mode='upright', size=1.45)
    answer = post(url + '/api/compose', dict(ids=[m.index for m in composer.motifs],
                                             style='airy', rotation='free', spacing=1))
    assert len(answer['results']) == pc.RESULTS and not answer.get('error')
    for out in answer['results']:
        result = composer.results[out['id']]
        assert all(it['angle'] == 0 for it in result['items'] if it['motif'] == tulip.index)
    kind, body = get(url + '/tile/' + answer['results'][0]['id'])
    assert kind == 'image/png'
    saved = post(url + '/api/save', dict(id=answer['results'][0]['id']))
    assert saved['path'].endswith('.png')
    error = post(url + '/api/compose', dict(ids=[0], style='nonsense'))
    assert 'unknown layout' in error['error']


# --- the real page in a browser (only if Playwright is installed) ---------------------

def test_page_buttons_reach_the_server(server, composer):
    """Clicks every kind of control in a real browser and checks the request
    the page sends (skipped when Playwright is not installed)."""
    sync_api = pytest.importorskip('playwright.sync_api')
    url = server(composer)
    sent = []
    with sync_api.sync_playwright() as p:
        try:
            browser = p.chromium.launch(executable_path=os.environ.get('PC_TEST_CHROMIUM'))
        except Exception as error:                      # no browser installed
            pytest.skip(f'no browser for Playwright: {error}')
        page = browser.new_page()
        page.on('request', lambda r: sent.append(json.loads(r.post_data))
                if r.url.endswith('/api/compose') else None)
        page.goto(url)
        page.wait_for_selector('.t')
        for thumb in page.query_selector_all('.t')[:3]:
            thumb.click()
        page.click('.tab[data-s="halfdrop"]')
        page.click('.row[data-k="scale"] .opt[data-v="1.35"]')
        page.click('.row[data-k="rotation"] .opt[data-v="off"]')
        page.click('.row[data-k="bg"] .opt[data-v="mesh"]')
        page.fill('#gap', '2.5')
        page.dispatch_event('#gap', 'input')
        page.evaluate("""() => {const c = document.querySelector('#pickc');
                         c.value = '#336699'; c.dispatchEvent(new Event('change'));}""")
        page.click('#go')
        page.wait_for_selector('.card', timeout=60000)
        browser.close()
    body = sent[-1]
    assert len(body['ids']) == 3
    assert body['style'] == 'halfdrop' and body['scale'] == 1.35
    assert body['rotation'] == 'off' and body['bg'] == 'mesh'
    assert body['spacing'] == 2.5 and body['colors'] == ['#336699']
