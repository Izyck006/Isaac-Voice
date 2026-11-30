"""Cancellation generations, expiring concrete selections, exclusive audio ownership."""
import threading
import time
from dataclasses import dataclass, field
from uuid import uuid4


@dataclass
class Result:
    status: str
    message: str
    data: dict = field(default_factory=dict)
    error_code: str | None = None
    request_id: str = field(default_factory=lambda: uuid4().hex)


class Gate:
    def __init__(self, clock=time.monotonic):
        self.generation = 0
        self.pending = None
        self.blocked = False
        self.clock = clock

    def cancel(self):
        self.generation += 1
        self.pending = None

    def check(self, generation):
        if self.blocked or generation != self.generation:
            raise PermissionError("Cancelled, muted or expired session")

    def offer(self, candidates, operation):
        self.pending = (self.clock() + 30, self.generation, candidates, operation)

    def select(self, index):
        pending, self.pending = self.pending, None
        if not pending or self.clock() > pending[0]:
            raise ValueError("Selection expired; repeat the command")
        self.check(pending[1])
        if not 0 <= index < len(pending[2]):
            raise ValueError("Select one of the displayed targets")
        return pending[2][index], pending[3]


class AudioLease:
    def __init__(self):
        self.owner = None
        self.lock = threading.Lock()

    def acquire(self, owner):
        with self.lock:
            if self.owner is not None:
                raise RuntimeError("Another audio session still owns the microphone")
            self.owner = owner

    def release(self, owner):
        with self.lock:
            if self.owner == owner:
                self.owner = None
