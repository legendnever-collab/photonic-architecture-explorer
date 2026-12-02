"""P11: run independent design steps in worker processes.

The close-lens study designs every lens option (per manufacturing profile and side) and field-checks every lens
pair independently; these steps are pure functions of picklable inputs, so a process pool gives the same results in
the same order as the serial loop. Workers: environment variable PAE_WORKERS; otherwise
(CPU count − 1, at most 8) once a program entry point has called enable() (the Workspace server, the Windows
launcher, the fixture builder), and 1 for library use. 1, a single job or any pool failure runs serially in this
process. Workers use the spawn start method (the same on Windows and Linux): like any spawn pool, the calling
script must keep its work under `if __name__ == '__main__':`, which is why library use stays serial unless asked.
Each worker limits its BLAS threads to one.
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


def _init_worker():
    for key in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS'):
        os.environ.setdefault(key, '1')


def _pool():
    global _POOL
    with _LOCK:
        if _POOL is None:
            _POOL = cf.ProcessPoolExecutor(max_workers=workers(), mp_context=mp.get_context('spawn'),
                                           initializer=_init_worker)
            atexit.register(shutdown)
        return _POOL


def shutdown():
    global _POOL
    with _LOCK:
        if _POOL is not None:
            _POOL.shutdown(wait=False, cancel_futures=True)
            _POOL = None


def pmap(func, jobs):
    """[func(*job) for job in jobs], in worker processes when that can help. func must be a module-level function
    that returns its errors as values (an exception raised inside a worker is re-raised here)."""
    global _BROKEN
    jobs = list(jobs)
    if _BROKEN or len(jobs) <= 1 or workers() <= 1 or mp.parent_process() is not None:
        return [func(*job) for job in jobs]
    try:
        futures = [_pool().submit(func, *job) for job in jobs]
        return [f.result() for f in futures]
    except (cf.process.BrokenProcessPool, pickle.PicklingError, AttributeError, OSError, RuntimeError, TypeError):
        # the pool cannot run here (no spawn, an unpicklable argument, a worker killed): fall back for good
        _BROKEN = True
        shutdown()
        return [func(*job) for job in jobs]
