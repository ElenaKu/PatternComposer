"""Long exports (Creative Fabrica, Adobe Stock) in the background, so the page
stays usable meanwhile: the request starts a job and answers at once, the page
asks /api/job for its progress until it is finished.

Exports hold the composer's lock only while they read or change its state
(choosing the folder, making background variants); drawing the 5000 px tiles,
Inkscape and writing the files run without it, several files at a time.
"""

import itertools
import os
import threading
from concurrent.futures import Future, ThreadPoolExecutor


# files drawn at the same time: every one holds a 5000 px tile (about 100 MB)
WORKERS = max(1, min(3, (os.cpu_count() or 2) - 1))

_ids = itertools.count(1)


class Job:
    def __init__(self, kind):
        self.id = str(next(_ids))
        self.kind = kind
        self.done = 0
        self.total = 0
        self.running = True
        self.answer = None
        self.error = ''
        self.lock = threading.Lock()

    def step(self):
        with self.lock:
            self.done += 1

    def status(self):
        answer = dict(job=self.id, kind=self.kind, done=self.done, total=self.total,
                      finished=not self.running)
        if not self.running:
            if self.error:
                answer['error'] = self.error
            else:
                answer.update(self.answer or {})
        return answer


def start_job(composer, kind, work, finish=None):
    """Run work(job) -> answer dict in a thread; finish(answer) -> answer (the
    website turns the saved folder into a download link)."""
    jobs = composer.__dict__.setdefault('jobs', {})
    for old in [k for k, j in jobs.items() if not j.running][:-8]:
        jobs.pop(old, None)                 # keep only the last few finished ones
    job = Job(kind)
    jobs[job.id] = job

    def run():
        try:
            answer = work(job)
            job.answer = finish(answer) if finish else answer
        except Exception as error:          # shown on the page
            job.error = str(error) or error.__class__.__name__
        finally:
            job.running = False
    threading.Thread(target=run, daemon=True).start()
    return job.status()


def job_status(composer, job_id):
    job = getattr(composer, 'jobs', {}).get(str(job_id))
    if job is None:
        raise ValueError('This export is gone (the program was restarted?).')
    return job.status()


def parallel(function, items, job=None):
    """[function(item) for item in items], WORKERS at a time, in order; each
    finished item is one step of the job."""
    def one(item):
        value = function(item)
        if job is not None:
            job.step()
        return value
    if WORKERS == 1 or len(items) < 2:
        return [one(item) for item in items]
    with ThreadPoolExecutor(WORKERS) as pool:
        return list(pool.map(one, items))


def in_background(function, *args):
    """function(*args) started in a thread; .result() of the answer waits for it
    (and raises its error). For Inkscape while the pictures are drawn."""
    future = Future()

    def run():
        try:
            future.set_result(function(*args))
        except BaseException as error:
            future.set_exception(error)
    threading.Thread(target=run, daemon=True).start()
    return future
