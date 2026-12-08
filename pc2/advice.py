"""Advice: the opened pattern, its motifs and backgrounds are shown to Google
Gemini (vision), which answers with a few short, concrete suggestions: what to
swap, which background or colorway, what is missing.

The API key: the environment variable GEMINI_API_KEY, or the key typed into the
page once, kept in ~/.patterncomposer2_gemini.json on this computer (never in the
project folder). On the website a visitor's key stays only in memory.
Model: GEMINI_MODEL, else the first of MODELS the key can use.
"""

import base64
import io
import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw

from .config import LAYOUTS
from .describe import describe
from .layout import assign_roles


KEY_FILE = Path.home() / '.patterncomposer2_gemini.json'
API = 'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent'
# newest first; a model the key cannot use (404) is skipped, a busy one (503) tried
# again after a pause, then the next one
MODELS = ('gemini-3.8-flash', 'gemini-flash-latest', 'gemini-3.6-flash', 'gemini-3.5-flash-lite',
          'gemini-flash-lite-latest', 'gemini-2.5-flash', 'gemini-2.5-flash-lite')
LANGUAGE = os.environ.get('GEMINI_LANGUAGE', 'Russian')
OTHER_MOTIFS = 24           # motifs of the folder (not in the pattern) offered as swaps
TIMEOUT = 120

working_model = None        # the model that answered last time


def saved_key():
    try:
        return str(json.loads(KEY_FILE.read_text(encoding='utf-8'))['key']).strip()
    except (OSError, ValueError, KeyError, TypeError):
        return ''


def save_key(key):
    try:
        KEY_FILE.write_text(json.dumps(dict(key=key)), encoding='utf-8')
    except OSError:
        pass


def forget_key():
    try:
        KEY_FILE.unlink()
    except OSError:
        pass


def api_key(composer):
    if getattr(composer, 'site', False):
        return getattr(composer, 'gemini_key', '')
    return os.environ.get('GEMINI_API_KEY', '').strip() or saved_key()


def jpeg_b64(image, quality=85):
    buffer = io.BytesIO()
    flat = Image.new('RGB', image.size, (255, 255, 255))
    flat.paste(image, mask=image.getchannel('A') if image.mode == 'RGBA' else None)
    flat.save(buffer, 'JPEG', quality=quality)
    return base64.b64encode(buffer.getvalue()).decode('ascii')


def repeat_picture(result, repeat):
    """The pattern 2 x 2 (a border: 2 x 1, a single image: once), so the repeat shows."""
    tile = Image.open(io.BytesIO(result['preview'])).convert('RGBA')
    tile = tile.resize((512, round(512 * tile.height / tile.width)), Image.LANCZOS)
    nx, ny = {'x': (2, 1), 'none': (1, 1)}.get(repeat, (2, 2))
    out = Image.new('RGBA', (tile.width * nx, tile.height * ny), (255, 255, 255, 255))
    for i in range(nx):
        for j in range(ny):
            out.alpha_composite(tile, (i * tile.width, j * tile.height))
    return out


def motif_sheet(entries):
    """One picture of numbered motif thumbnails: [(number, motif)]."""
    cell, cols = 150, 6
    rows = (len(entries) + cols - 1) // cols
    sheet = Image.new('RGBA', (cell * cols, cell * rows), (255, 255, 255, 255))
    draw = ImageDraw.Draw(sheet)
    for k, (number, motif) in enumerate(entries):
        x, y = (k % cols) * cell, (k // cols) * cell
        thumb = motif.thumbnail(120).convert('RGBA')
        sheet.alpha_composite(thumb, (x + (cell - thumb.width) // 2,
                                      y + 22 + (120 - thumb.height) // 2))
        draw.rectangle((x + 2, y + 2, x + 30, y + 20), fill=(38, 34, 29, 255))
        draw.text((x + 7, y + 5), str(number), fill=(255, 255, 255, 255))
    return sheet


def gather(composer, key, variant_ids):
    """Pictures and facts of the opened pattern (made under the composer's lock)."""
    result = composer.results[key]
    by_index = composer.by_index
    shown = [composer.results[v] for v in variant_ids if v in composer.results] or [result]
    grounded = [r for r in shown if r.get('background')] or shown
    repeat = result.get('repeat', 'xy')
    sources = [by_index[getattr(by_index[i], 'source', i)] for i in result['motifs']]
    roles = assign_roles(sources) if sources else {}
    role_of = {}
    for role, letter in (('filler', 'S small'), ('medium', 'M medium'), ('hero', 'L large')):
        for m in roles.get(role, []):
            role_of[m.index] = letter
    used = {m.index for m in sources}
    others = [m for m in composer.motifs if m.index not in used
              and getattr(m, 'layer', None) is None][:OTHER_MOTIFS]
    numbered = list(enumerate(sources + others, 1))
    lines = [f'Layout: {LAYOUTS.get(result["style"], result["style"])}'
             + (f' / {result["kind"]}' if result.get('kind') else '')
             + f', program score {result.get("score")} of 100']
    lines += describe(result, by_index)
    lines.append('Motifs in the pattern (numbers on the motif sheet):')
    lines += [f'  {n}. {m.name} - role {role_of.get(m.index, "?")}'
              for n, m in numbered if m.index in used]
    if others:
        lines.append('Other motifs of the folder, not used (possible swaps):')
        lines += [f'  {n}. {m.name}' for n, m in numbered if m.index not in used]
    hexes = ['#%02x%02x%02x' % tuple(r['background']) for r in shown if r.get('background')]
    lines.append('Backgrounds shown now: ' + (', '.join(hexes) or 'none (transparent)'))
    pictures = [repeat_picture(grounded[0], repeat), motif_sheet(numbered)]
    return '\n'.join(lines), pictures


PROMPT = """You are an experienced surface pattern designer and art director who sells \
seamless patterns on Creative Fabrica, Adobe Stock and Spoonflower. Picture 1 is a \
pattern made by the program PatternComposer (the tile repeated so the repeat shows), \
on its first background. Picture 2 is the motif sheet: the numbered motifs in the \
pattern first, then other motifs of the same folder.

{facts}

Give short, concrete advice to make this pattern sell better. At most 6 bullet points, \
each one line, most important first:
- what is wrong (balance, empty holes, clusters, tangents, a visible repeat, scale contrast, \
direction, colour)
- which motif to take out or swap for which (by number), or what kind of motif is missing \
(for example a small blender or a leaf filler)
- the best background: one of those shown or a new one as a hex code
- a colorway idea (2-4 hex codes)
- which program setting to change, if any (names as in the program: Size S/M/L/XL, \
Spacing, Density, Rotation Auto/Off/Tilt/Free, layouts Dense, Airy, Packed, Spaced, \
Tossed, Half drop, Botanical, Morris and so on).
End with one line: "Оценка: N/10" (how ready it is for sale).
No introduction, no general theory. Answer in {language}; keep program setting names \
and hex codes as they are."""


BUSY = (429, 500, 502, 503, 504)     # overloaded / limit of this model: wait, then another model
WAITS = (3,)                        # seconds before the 2nd try of one model
BUDGET = 150                        # seconds for all tries together


def call(model, key, body):
    """One request: (answer JSON, None) or (None, (HTTP code, message))."""
    request = urllib.request.Request(
        API.format(model=model), data=body, method='POST',
        headers={'Content-Type': 'application/json', 'x-goog-api-key': key})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            return json.loads(response.read().decode('utf-8')), None
    except urllib.error.HTTPError as error:
        detail = error.read().decode('utf-8', 'replace')
        try:
            message = json.loads(detail)['error']['message']
        except (ValueError, KeyError, TypeError):
            message = detail[:300]
        return None, (error.code, message)
    except urllib.error.URLError as error:
        raise ValueError(f'No connection to Gemini: {error.reason}')
    except TimeoutError:
        return None, (504, 'no answer in time')


def ask_gemini(key, text, pictures, sleep=time.sleep, log=None):
    """The answer text of Gemini (raises ValueError with a readable reason).
    A busy model (503 high demand, 429 limit, 5xx) is tried again after a pause,
    then the next model; a model the key cannot use (404) is skipped at once.
    log: a list that gets one line per request (shown in the page's debug box)."""
    log = [] if log is None else log
    global working_model
    parts = [dict(text=text)] + [dict(inline_data=dict(mime_type='image/jpeg',
                                                       data=jpeg_b64(p))) for p in pictures]
    body = json.dumps(dict(contents=[dict(role='user', parts=parts)],
                           generationConfig=dict(temperature=0.6))).encode('utf-8')
    wanted = os.environ.get('GEMINI_MODEL', '').strip()
    models = ([wanted] if wanted else []) + ([working_model] if working_model else []) + list(MODELS)
    models = list(dict.fromkeys(models))
    started, busy, missing = time.monotonic(), [], []
    for model in models:
        for attempt in range(len(WAITS) + 1):
            sent = time.monotonic()
            answer, failure = call(model, key, body)
            line = (f'{time.strftime("%H:%M:%S")}  {model}  try {attempt + 1}  -> '
                    + ('200 OK' if answer is not None else f'{failure[0]} {failure[1][:160]}')
                    + f'  ({time.monotonic() - sent:.1f}s)')
            log.append(line)
            print('  Gemini:', line)
            if answer is not None:
                break
            code, message = failure
            if code == 404:
                missing.append(model)
                break
            if code in (400, 401, 403) and re.search(r'API key|API_KEY|permission',
                                                     message, re.I):
                raise KeyError(message)
            if code not in BUSY:
                raise ValueError(f'Gemini ({code}): {message}')
            if attempt == len(WAITS) or time.monotonic() - started > BUDGET:
                busy.append(f'{model} ({code})')
                break
            # 429 "limit": the next model has its own limit, no use waiting
            if code == 429:
                busy.append(f'{model} ({code})')
                break
            log.append(f'          wait {WAITS[attempt]}s, then try {model} again')
            sleep(WAITS[attempt])
        if answer is None:
            if time.monotonic() - started > BUDGET:
                break
            continue
        working_model = model
        candidates = answer.get('candidates') or []
        texts = [p.get('text', '') for c in candidates[:1]
                 for p in (c.get('content') or {}).get('parts', []) if not p.get('thought')]
        reply = '\n'.join(t for t in texts if t).strip()
        if not reply:
            reason = (answer.get('promptFeedback') or {}).get('blockReason') or (
                candidates[0].get('finishReason') if candidates else 'empty answer')
            raise ValueError(f'Gemini gave no advice ({reason}).')
        return reply, model
    if busy:
        raise ValueError('Gemini is overloaded right now, every model was busy: '
                         + ', '.join(busy) + '. Try again in a few minutes.')
    raise ValueError(f'No Gemini model answered (not found: {", ".join(missing)}).'
                     ' Set GEMINI_MODEL to a model name from ai.google.dev.')


def advise(composer, data):
    """POST /api/advice: {id, variants: [ids shown], key (optional, typed now)}."""
    typed = str(data.get('key') or '').strip()
    if typed:
        if getattr(composer, 'site', False):
            composer.gemini_key = typed
        else:
            save_key(typed)
    key = api_key(composer)
    if not key:
        return dict(need_key=True)
    key_id = str(data['id'])
    with composer.lock:
        if key_id not in composer.results:
            raise ValueError('Open a pattern first.')
        facts, pictures = gather(composer, key_id, [str(v) for v in data.get('variants', [])][:6])
    log = [f'{len(pictures)} pictures, prompt {len(facts)} characters; models in order: '
           + ', '.join(([os.environ['GEMINI_MODEL']] if os.environ.get('GEMINI_MODEL') else [])
                       + list(MODELS))]
    try:
        reply, model = ask_gemini(key, PROMPT.format(facts=facts, language=LANGUAGE), pictures,
                                  log=log)
    except ValueError as error:
        return dict(error=str(error), log=log)
    except KeyError as error:           # the key was refused: ask for another one
        if getattr(composer, 'site', False):
            composer.gemini_key = ''
        elif not os.environ.get('GEMINI_API_KEY'):
            forget_key()
        return dict(need_key=True, error=f'Gemini did not accept the key: {error}', log=log)
    return dict(advice=reply, model=model, log=log)
