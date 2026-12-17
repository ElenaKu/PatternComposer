"""Polishing the shown results, all at the same time.

After Compose has picked the results to show, each one is polished: Improve
(pc2/improve.py), then the defect repair (pc2/defects.py). Both work against a
time budget per result, so one after another they were most of the wait
(6 results x (0.6 s + 0.8 s)). Here every result gets its own processor core:
the same work and the same budgets, but the wait is one budget, not six.

Worker processes are started once (when the program starts) and reused. They
get the selected motifs without their large pictures - layout and score only
need the silhouettes and the colour numbers. With one core, or when a worker
cannot be started, the results are polished one after another as before.
"""

import copy
import hashlib
import multiprocessing
import os
import pickle
import random
import signal
import threading
import time
from collections import OrderedDict
from concurrent.futures import ProcessPoolExecutor

from . import config, fast
from .config import RESULTS
from .defects import defect_layout, defect_mode, repair
from .improve import improvable, improve
from .score import score_layout

REPAIR_BUDGET = {'free': 0.8, 'fill': 0.3}     # at most, seconds per result, by defect mode
REPAIR_TRIES = {'free': 100, 'fill': 40}       # changes measured per result, by defect mode
WORKERS = min(RESULTS, os.cpu_count() or 1)
HEAVY = ('master', 'thumb_png', 'report')       # not needed for layout and score

_pool = None
_pool_lock = threading.Lock()
_failures = 0
_motifs = OrderedDict()         # in a worker: digest -> {index: motif}
_packed = (frozenset(), None, None)     # the last motifs sent: (indices, digest, bytes)


def polish_one(entry, motifs_by_index, seeds):
    """entry: dict(score, detail, items, tiling, layout). Returns it polished,
    with improved (the score before Improve, or None), defects (or None when
    there is nothing to check) and the two log notes."""
    score, detail, items = entry['score'], entry['detail'], entry['items']
    tiling, layout = entry['tiling'], entry['layout']
    out = dict(entry, improved=None, defects=None, checked=False, polished='', fixed='')
    if tiling is None and improvable(layout):
        new, value, better, kept = improve(layout, motifs_by_index, random.Random(seeds[0]),
                                           score=score)
        if better is not None:
            out.update(improved=score, polished=f'{score:.0f}->{value:.0f}')
            score, detail, items, layout = value, better, new.items, new
    mode = defect_mode(layout, tiling)
    if mode is not None:
        new_items, defects, value, what = repair(
            items, motifs_by_index, random.Random(seeds[1]), layout, mode == 'free',
            seconds=REPAIR_BUDGET.get(mode, 0), tries=REPAIR_TRIES.get(mode, 0))
        if what:
            out['fixed'] = f'{what} {score:.0f}->{value:.0f}'
            unlike = detail.get('unlike', 0)        # Reference: kept
            score, detail = value - unlike, score_layout(
                defect_layout(new_items, motifs_by_index, layout), motifs_by_index)[1]
            if unlike:
                detail['unlike'] = unlike
        items = new_items
        out.update(defects=defects, checked=True)
    out.update(score=score, detail=detail, items=items, layout=layout)
    return out


def needs_time(entry):
    """Does polishing this result run against a time budget (worth a worker)?"""
    layout, tiling = entry['layout'], entry['tiling']
    return (tiling is None and improvable(layout)) or \
        defect_mode(layout, tiling) in REPAIR_BUDGET


def light(motif):
    """A copy of a loaded motif without its large pictures and caches."""
    twin = copy.copy(motif)
    for name in HEAVY:
        if name in twin.__dict__:
            twin.__dict__[name] = None
    twin._rotated, twin._masks, twin._tips = {}, {}, {}
    return twin


def _start_worker():
    signal.signal(signal.SIGINT, signal.SIG_IGN)    # Ctrl+C stops the program, quietly
    parent = multiprocessing.parent_process()

    def watch():                # the program was killed: do not stay behind
        while parent is None or parent.is_alive():
            time.sleep(2.0)
        os._exit(0)
    threading.Thread(target=watch, daemon=True).start()


def _ready():
    fast.warm_up()
    return os.getpid()


def _worker_motifs(digest, packed):
    motifs = _motifs.get(digest)
    if motifs is None:
        motifs = _motifs[digest] = pickle.loads(packed)
        while len(_motifs) > 4:
            _motifs.popitem(last=False)
    else:
        _motifs.move_to_end(digest)     # same motifs as last time: their masks are ready
    return motifs


def _work(task):
    digest, packed, spacing, entry, seeds = task
    motifs = _worker_motifs(digest, packed)
    config.spacing = spacing
    return polish_one(entry, motifs, seeds)


def pack(by_index, indices):
    """The motifs for the workers, pickled once; the same set again reuses the
    last bytes (and the workers their masks)."""
    global _packed
    wanted = frozenset((i, id(by_index[i])) for i in indices)     # a new folder: new motifs
    if not wanted <= _packed[0]:
        packed = pickle.dumps({i: light(by_index[i]) for i, _ in sorted(wanted)},
                              pickle.HIGHEST_PROTOCOL)
        _packed = (wanted, hashlib.blake2b(packed, digest_size=12).hexdigest(), packed)
    return _packed[1], _packed[2]


def _build(task):
    """In a worker: scatter candidates built and scored, one per seed."""
    from .scatter import build_scatter
    digest, packed, spacing, roles, args, seeds = task
    motifs = _worker_motifs(digest, packed)
    config.spacing = spacing
    roles = {role: [motifs[i] for i in indices] for role, indices in roles.items()}
    out = []
    for seed in seeds:
        layout = build_scatter(roles, args[0], random.Random(seed), *args[1:])
        out.append((layout,) + score_layout(layout, motifs))
    return out


def build_candidates(roles, args, seeds, by_index):
    """Scatter candidates (build_scatter(roles, *args) with one rng per seed) built
    in the workers, split between them: [(layout, score, detail)] in seed order,
    or None when there are no workers (then they are built here as before)."""
    global _pool, _failures
    workers = pool()
    if workers is None or len(seeds) < 2 * WORKERS:
        return None
    try:
        digest, packed = pack(by_index, {m.index for ms in roles.values() for m in ms})
        ids = {role: [m.index for m in ms] for role, ms in roles.items()}
        chunks = [seeds[w::WORKERS] for w in range(WORKERS)]
        parts = list(workers.map(_build, [(digest, packed, config.spacing, ids, args, c)
                                          for c in chunks]))
    except Exception as error:
        _failures += 1
        with _pool_lock:
            _pool = None
        print(f'  building the layouts here ({error.__class__.__name__}: {error})')
        return None
    out = [None] * len(seeds)
    for w, part in enumerate(parts):
        out[w::WORKERS] = part
    return out


def pool():
    """The worker processes (started on first use), or None with a single core."""
    global _pool
    if WORKERS < 2 or _failures >= 2:
        return None
    with _pool_lock:
        if _pool is None:
            _pool = ProcessPoolExecutor(WORKERS, mp_context=multiprocessing.get_context('spawn'),
                                        initializer=_start_worker)
        return _pool


def in_worker(function, *args):
    """function(*args) in a worker process (a top-level function): for work that
    keeps Python busy, like drawing an SVG, so several can run at once. Here
    when there are no workers."""
    workers = pool() if multiprocessing.parent_process() is None else None
    if workers is not None:             # (a worker itself does it at once)
        try:
            return workers.submit(function, *args).result()
        except Exception as error:      # a broken pool: draw it here
            print(f'  working here ({error.__class__.__name__}: {error})')
    return function(*args)


def warm_up():
    """Start the workers in the background, so the first Compose does not wait
    for them (each one loads numpy and scipy: a second or two)."""
    def run():
        global _failures
        try:
            fast.warm_up()          # here too: the other layouts are scored here
            workers = pool()
            if workers is not None:
                for future in [workers.submit(_ready) for _ in range(WORKERS)]:
                    future.result()
        except Exception as error:
            _failures = 2
            print(f'  polishing one result at a time (no worker processes: {error})')
    threading.Thread(target=run, daemon=True).start()


def polish_all(entries, by_index, new_seed):
    """Every entry polished (see polish_one), in order. by_index: the loaded
    motifs by index; the workers get the ones the entries are made of."""
    global _pool, _failures
    seeds = [(new_seed(), new_seed()) for _ in entries]
    timed = [i for i, e in enumerate(entries) if needs_time(e)]
    done = {}
    workers = pool() if len(timed) > 1 else None
    if workers is not None:
        try:
            digest, packed = pack(by_index, {it['motif'] for i in timed
                                             for it in entries[i]['items']})
            tasks = [(digest, packed, config.spacing, entries[i], seeds[i]) for i in timed]
            done = dict(zip(timed, workers.map(_work, tasks)))
        except Exception as error:      # a worker died or could not start: go on without
            _failures += 1
            with _pool_lock:
                _pool = None
            try:
                workers.shutdown(wait=False, cancel_futures=True)
            except Exception:
                pass
            print(f'  polishing one result at a time ({error.__class__.__name__}: {error})')
            done = {}
    return [done[i] if i in done else polish_one(e, by_index, seeds[i])
            for i, e in enumerate(entries)]
