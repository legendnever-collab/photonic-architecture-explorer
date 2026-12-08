"""P11: run independent design steps in worker processes.

The close-lens study designs every lens option (per manufacturing profile and side) and field-checks every lens
pair independently; these steps are pure functions of picklable inputs, so a process pool gives the same results in
the same order as the serial loop. Workers: environment variable PAE_WORKERS; otherwise
(CPU count − 1, at most 8) once a program entry point has called enable() (the Workspace server, the Windows
launcher, the fixture builder), and 1 for library use. 1, a single job or any pool failure runs serially in this
process. Workers use the spawn start method (the same on Windows and Linux): like any spawn pool, the calling
script must keep its work under `if __name__ == '__main__':`, which is why library use stays serial unless asked.
Workers keep the parent's BLAS thread setting, so their arithmetic is the parent's.
"""

from __future__ import annotations

import atexit
import concurrent.futures as cf
import multiprocessing as mp
import os
import pickle
import threading

MAX_WORKERS = 8
_POOL = None
_LOCK = threading.Lock()
_BROKEN = False
_ENABLED = False


def enable():
    """Called by program entry points (guarded by __main__): use the default worker count."""
    global _ENABLED
    _ENABLED = True


def workers():
    value = os.environ.get('PAE_WORKERS', '').strip()
    if value:
        try:
            return max(1, min(64, int(value)))
        except ValueError:
            return 1
    if not _ENABLED:
        return 1
    return max(1, min(MAX_WORKERS, (os.cpu_count() or 1) - 1))


def _pool():
    global _POOL
    with _LOCK:
        if _POOL is None:
            _POOL = cf.ProcessPoolExecutor(max_workers=workers(), mp_context=mp.get_context('spawn'))
            atexit.register(shutdown)
        return _POOL


def shutdown():
    global _POOL
    with _LOCK:
        if _POOL is not None:
            _POOL.shutdown(wait=False, cancel_futures=True)
            _POOL = None


_LOCAL = threading.local()


class serial:
    """Context manager: pmap runs in this thread only (a study with its own time budget, P11)."""
    def __enter__(self):
        self.saved = getattr(_LOCAL, 'serial', False)
        _LOCAL.serial = True
        return self

    def __exit__(self, *exc):
        _LOCAL.serial = self.saved
        return False


def active():
    """True when pmap would use worker processes from this thread."""
    return (not _BROKEN and not getattr(_LOCAL, 'serial', False) and workers() > 1
            and mp.parent_process() is None)


def pmap(func, jobs):
    """[func(*job) for job in jobs], in worker processes when that can help. func must be a module-level function
    that returns its errors as values (an exception raised inside a worker is re-raised here)."""
    global _BROKEN
    from . import progress   # P13: progress counts and cancellation of a running design
    jobs = list(jobs)
    progress.add_work(len(jobs))
    if len(jobs) <= 1 or not active():
        out = []
        for job in jobs:
            out.append(func(*job))
            progress.work_done()
        return out
    try:
        futures = [_pool().submit(func, *job) for job in jobs]
        out = []
        try:
            for f in futures:
                out.append(f.result())
                progress.work_done()
        except progress.Cancelled:
            for f in futures:
                f.cancel()
            raise
        return out
    except (cf.process.BrokenProcessPool, pickle.PicklingError, AttributeError, OSError, RuntimeError, TypeError):
        # the pool cannot run here (no spawn, an unpicklable argument, a worker killed): fall back for good
        _BROKEN = True
        shutdown()
        return [func(*job) for job in jobs]
