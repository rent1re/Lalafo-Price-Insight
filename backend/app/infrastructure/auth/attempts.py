import time
from collections import defaultdict
from threading import Lock
from app.application.ports import LoginAttempts


class InMemoryLoginAttempts(LoginAttempts):
    """After `limit` failures within `window` seconds the key is blocked until they age out.

    Kept in process memory: enough for one demo instance, reset on restart.
    """

    def __init__(self, limit: int = 5, window: float = 900, clock=time.monotonic):
        self.limit, self.window, self.clock = limit, window, clock
        self.failures: dict[str, list[float]] = defaultdict(list)
        self.lock = Lock()

    def _recent(self, key: str) -> list[float]:
        cutoff = self.clock() - self.window
        recent = [t for t in self.failures.get(key, []) if t > cutoff]
        self.failures[key] = recent
        return recent

    def blocked(self, key: str) -> bool:
        with self.lock:
            return len(self._recent(key)) >= self.limit

    def failed(self, key: str) -> None:
        with self.lock:
            self._recent(key).append(self.clock())

    def reset(self, key: str) -> None:
        with self.lock:
            self.failures.pop(key, None)
