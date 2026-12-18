"""Put tiles on the download website (docs/ on GitHub Pages).

    python publish_tiles.py "D:\\PatternComposer\\composed_patterns"   add every tile in a folder
    python publish_tiles.py pattern_001.png pattern_002.svg            add single files
    python publish_tiles.py                                            only rebuild the list
    python publish_tiles.py --push ...                                 then git commit + push

A tile is all files with the same name: pattern_001.png, pattern_001.svg, pattern_001.eps
become one card with PNG, SVG and EPS buttons. Files go to docs/tiles/, a small preview to
docs/tiles/thumbs/, and the list the page reads to docs/tiles/tiles.json.
To take a tile off the site, delete its files from docs/tiles/ and run the script again.
"""
import io
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

from PIL import Image

Image.MAX_IMAGE_PIXELS = None
ROOT = Path(__file__).resolve().parent
TILES = ROOT / 'docs' / 'tiles'
THUMBS = TILES / 'thumbs'
LIST = TILES / 'tiles.json'
FORMATS = ['png', 'jpg', 'jpeg', 'svg', 'eps', 'pdf']
PICTURES = ['png', 'jpg', 'jpeg']
THUMB = 480
GITHUB_LIMIT = 95 * 1024 * 1024


def tile_files(paths):
    """Every file the site can offer, from files and folders (not their sub-folders)."""
    for path in map(Path, paths):
        items = sorted(path.iterdir()) if path.is_dir() else [path]
        for item in items:
            if item.is_file() and item.suffix.lower().lstrip('.') in FORMATS:
                yield item


def add(paths):
    TILES.mkdir(parents=True, exist_ok=True)
    count = 0
    for src in tile_files(paths):
        if src.stat().st_size > GITHUB_LIMIT:
            print(f'skipped {src.name}: larger than 95 MB, GitHub refuses it')
            continue
        dst = TILES / src.name.replace(' ', '_')
        if src.resolve() != dst.resolve():
            shutil.copy2(src, dst)
        count += 1
    print(f'{count} files added')


def picture(stem, exts):
    """The tile as a Pillow image: from PNG/JPG, else rendered from SVG."""
    for ext in PICTURES:
        if ext in exts:
            return Image.open(TILES / f'{stem}.{exts[ext]}')
    if 'svg' in exts:
        try:
            import resvg_py
        except ImportError:
            print(f'{stem}: only SVG and no resvg-py (pip install resvg-py), no preview')
            return None
        svg = (TILES / f'{stem}.{exts["svg"]}').read_text(encoding='utf-8')
        png = bytes(resvg_py.svg_to_bytes(svg_string=svg, width=THUMB * 2))
        return Image.open(io.BytesIO(png))
    return None


def rebuild():
    """Write tiles.json from what lies in docs/tiles; keep the order tiles were added in."""
    THUMBS.mkdir(parents=True, exist_ok=True)
    old = {}
    if LIST.exists():
        old = {t['id']: t for t in json.loads(LIST.read_text(encoding='utf-8'))}
    groups = {}
    for f in sorted(TILES.iterdir()):
        ext = f.suffix.lower().lstrip('.')
        if f.is_file() and ext in FORMATS:
            groups.setdefault(f.stem, {})[ext] = f.suffix.lstrip('.')
    tiles = []
    now = int(time.time())
    for stem, exts in groups.items():
        thumb = THUMBS / f'{stem}.jpg'
        sources = [TILES / f'{stem}.{e}' for e in exts.values()]
        entry = old.get(stem, {})
        if not thumb.exists() or thumb.stat().st_mtime < max(s.stat().st_mtime for s in sources):
            img = picture(stem, exts)
            if img is None:
                continue
            size = img.size
            img = img.convert('RGBA')
            flat = Image.new('RGB', img.size, 'white')
            flat.paste(img, mask=img.getchannel('A'))
            flat.thumbnail((THUMB, THUMB), Image.LANCZOS)
            flat.save(thumb, quality=85)
            entry['size'] = list(size)
        order = [e for e in ['png', 'jpg', 'jpeg', 'svg', 'eps', 'pdf'] if e in exts]
        tiles.append(dict(
            id=stem,
            title=stem.replace('_', ' ').replace('-', ' ').strip().capitalize(),
            thumb=f'tiles/thumbs/{stem}.jpg',
            size=entry.get('size'),
            added=entry.get('added', now),
            files=[dict(type=e.upper().replace('JPEG', 'JPG'), url=f'tiles/{stem}.{exts[e]}',
                        bytes=(TILES / f'{stem}.{exts[e]}').stat().st_size) for e in order]))
    for thumb in THUMBS.glob('*.jpg'):
        if thumb.stem not in groups:
            thumb.unlink()
    tiles.sort(key=lambda t: (-t['added'], t['id']))
    LIST.write_text(json.dumps(tiles, indent=1, ensure_ascii=False), encoding='utf-8')
    print(f'{len(tiles)} tiles on the site')


def push():
    git = ['git', '-C', str(ROOT)]
    subprocess.run(git + ['add', 'docs/tiles'], check=True)
    if subprocess.run(git + ['diff', '--cached', '--quiet']).returncode == 0:
        print('nothing new to publish')
        return
    subprocess.run(git + ['commit', '-m', 'Site: update tiles'], check=True)
    subprocess.run(git + ['push', 'origin', 'HEAD'], check=True)
    print('pushed; the site updates in a minute or two')


if __name__ == '__main__':
    args = [a for a in sys.argv[1:] if a != '--push']
    if args:
        add(args)
    rebuild()
    if '--push' in sys.argv:
        push()
