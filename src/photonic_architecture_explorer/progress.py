"""P13: progress and cancellation of a running design (one job per server thread).

`api.design` reports named stages; `parallel.pmap` reports finished work items and stops at the next item when the
job is cancelled. Outside a job (tests, scripts) every call is a no-op.
"""

from __future__ import annotations

import threading
import time
import uuid


class Cancelled(Exception):
    """The user cancelled the design; raised at the next stage or pool item."""


class Job:
    def __init__(self):
        self.id = uuid.uuid4().hex[:12]
        self.started = time.time()
        self.stage, self.stage_index, self.stages = '시작', 0, 0
        self.done, self.total = 0, 0
        self.cancelled = False
        self.state = 'running'          # running | done | cancelled | error
        self.result, self.error = None, None
        self.finished = None

    def snapshot(self):
        return {'job': self.id, 'state': self.state, 'stage': self.stage, 'stage_index': self.stage_index,
                'stages': self.stages, 'done': self.done, 'total': self.total,
                'elapsed_seconds': round((self.finished or time.time()) - self.started, 1)}


_local = threading.local()
STAGES = ('입력 확인', '반사면 Family 탐색', 'Lens Family 검토', '근접 Lens·기타 Family', '후보 정리', '손실 예산',
          'Lens 형상 공차', '배열 검토')


def current():
    return getattr(_local, 'job', None)


def bind(job):
    _local.job = job


def stage(name):
    job = current()
    if job is None:
        return
    if job.cancelled:
        raise Cancelled()
    job.stage = name
    job.stages = len(STAGES)
    job.stage_index = STAGES.index(name) + 1 if name in STAGES else job.stage_index
    job.done = job.total = 0


def add_work(n):
    job = current()
    if job is not None:
        job.total += n


def work_done():
    job = current()
    if job is None:
        return
    job.done += 1
    if job.cancelled:
        raise Cancelled()


def check():
    job = current()
    if job is not None and job.cancelled:
        raise Cancelled()
