import os
import re
import threading

from .analytics import best_sets
from .config import LAYOUTS, OUTPUT_DIR
from .creative_fabrica import find_inkscape, numbered_folder


AUTO_SKIP = ('border', 'medallion', 'reference')       # Auto: allover patterns only
AUTO_SETS = 5                             # Auto "Best sets": how many sets
AUTO_POOL = 40                            # ... chosen among this many motifs


class AutoMixin:
    """Composer: Auto, every layout for some motifs, built in the background."""

    # ----------------------------------------------------------------------
    # Auto: build every layout by itself, keep the best of each, in groups
    # ----------------------------------------------------------------------
    def auto_start(self, mode, ids, options):
        """mode 'all': the selected motifs in every layout; 'each': every motif
        of the folder alone in every layout; 'best': up to AUTO_SETS best motif
        sets of the folder (Fit) in every layout. Runs in the background."""
        job = getattr(self, 'auto', None)
        if job and job['running']:
            raise ValueError('Auto is still running: Stop it first.')
        motifs = [m for m in self.motifs if m.source == m.index]
        # names without what every motif name of the folder starts with
        prefix = os.path.commonprefix([m.name for m in motifs]) if len(motifs) > 1 else ''
        short = lambda m: m.name[len(prefix):] or m.name
        if mode == 'all':
            chosen = [self.by_index[i] for i in ids]
            if not chosen:
                raise ValueError('Pick motifs first.')
            plan = [(' + '.join(short(m) for m in chosen), [m.index for m in chosen],
                     'selected')]
        elif mode == 'each':
            plan = [(short(m), [m.index], short(m)) for m in motifs]
        elif mode == 'best':
            pool = motifs[:AUTO_POOL]
            for m in pool:
                m.load()
            sets = best_sets(pool, size=4, count=AUTO_SETS) if len(pool) >= 2 else []
            if not sets:
                raise ValueError('Best sets need at least two motifs in the folder.')
            plan = [(f'Best set {n} (fit {s["score"]:.0f}): '
                     + ' + '.join(short(self.by_index[i]) for i in s['ids']), s['ids'],
                     f'best_set_{n}') for n, s in enumerate(sets, 1)]
        else:
            raise ValueError('unknown Auto mode')
        layouts = [k for k in LAYOUTS if k not in AUTO_SKIP]
        self.auto = job = dict(running=True, stop=False, done=0, version=0, error='', now='',
                               total=len(plan) * len(layouts))
        threading.Thread(target=self.auto_run, args=(job, plan, layouts, options),
                         daemon=True).start()
        return self.auto_status()

    def auto_run(self, job, plan, layouts, options):
        groups = self.__dict__.setdefault('auto_groups', [])
        try:
            for name, ids, stem in plan:
                number = max((int(g['id']) for g in groups), default=0) + 1
                group = dict(id=str(number), name=name, motifs=ids, results=[], stem=stem)
                groups.append(group)
                for style in layouts:
                    if job['stop']:
                        break
                    job['now'] = f'{name}: {LAYOUTS[style]}'
                    try:
                        with self.lock:
                            answer = self.compose(ids, style, **options)
                    except Exception as error:
                        print(f'  Auto {LAYOUTS[style]}: {error}')
                        answer = dict(results=[])
                    shown = answer['results']
                    for extra in shown[1:]:       # only the best of every layout stays
                        self.results.pop(extra['id'], None)
                    if shown:
                        best = shown[0]
                        group['results'].append(dict(id=best['id'], score=best['score'],
                                                     label=f'{LAYOUTS[style]} {best["score"]}',
                                                     repeat=best['repeat']))
                        group['results'].sort(key=lambda r: -r['score'])
                    job['done'] += 1
                    job['version'] += 1
                if not group['results']:
                    groups.remove(group)
                if job['stop']:
                    break
        except Exception as error:
            job['error'] = str(error)
        finally:
            job['running'] = False
            job['now'] = ''
            job['version'] += 1

    def auto_status(self):
        job = getattr(self, 'auto', None) or dict(running=False, done=0, total=0, now='',
                                                    error='', version=0)
        marked = self.marked_ids()
        groups = [dict(g, results=[dict(r, marked=self.results.get(r['id'], {}).get('mark_id')
                                        in marked) for r in g['results']])
                  for g in getattr(self, 'auto_groups', [])]
        return dict({k: job[k] for k in ('running', 'done', 'total', 'now', 'error', 'version')},
                    groups=groups)

    def auto_group(self, group_id):
        for group in getattr(self, 'auto_groups', []):
            if group['id'] == str(group_id):
                return group
        raise ValueError('This group is gone.')

    def auto_remove(self, group_id):
        group = self.auto_group(group_id)
        self.auto_groups.remove(group)
        return self.auto_status()

    def auto_star(self, group_id):
        """Every pattern of the group into My collection."""
        for r in self.auto_group(group_id)['results']:
            base = self.results[r['id']]
            if base.get('mark_id') not in self.marked_ids():
                self.toggle_mark(r['id'])
        return dict(count=len(self.marks))

    def auto_export(self, group_id, index, colors):
        """Pattern number index of the group (0 makes the folder) without
        background and on every background: composed_patterns/auto/<group>_NNN."""
        with self.lock:
            group = self.auto_group(group_id)
            if index == 0 or group.get('folder') is None:
                out = self.root / OUTPUT_DIR / 'auto'
                out.mkdir(parents=True, exist_ok=True)
                stem = re.sub(r'[^\w-]+', '_', group['stem']).strip('_')[:40] or 'group'
                group['folder'] = numbered_folder(out, stem.lower())
                group['inkscape'] = find_inkscape()
            folder, inkscape = group['folder'], group['inkscape']
            key = group['results'][index]['id']
            name = f'pattern_{index + 1:03d}'
            tiles = [(self.results[key], name)]
            tiles += [(variant, f'{name}_{hex_}') for hex_, variant
                      in self.on_backgrounds(key, colors)]
        self.write_tiles(tiles, folder, inkscape)
        print(f'  Auto export {index + 1}/{len(group["results"])}: {folder / name}')
        return dict(path=str(folder), done=index + 1 >= len(group['results']),
                    total=len(group['results']))
