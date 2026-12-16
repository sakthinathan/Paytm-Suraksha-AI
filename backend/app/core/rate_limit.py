from collections import OrderedDict
from threading import Lock
from time import monotonic


class FixedWindowLimiter:
    """Process-local per-IP limit; deploy an ingress limiter for distributed enforcement."""

    def __init__(self, max_clients: int = 10_000) -> None:
        self._entries: OrderedDict[tuple[str, str], tuple[int, int]] = OrderedDict()
        self._max_clients = max_clients
        self._lock = Lock()

    def allow(self, bucket: str, client: str, limit: int, window_seconds: int) -> tuple[bool, int]:
        now = monotonic()
        window_id = int(now // window_seconds)
        retry_after = max(1, int(window_seconds - (now % window_seconds)))
        key = (bucket, client)
        with self._lock:
            window, count = self._entries.get(key, (window_id, 0))
            if window != window_id:
                count = 0
            if count >= limit:
                self._entries.move_to_end(key)
                return False, retry_after
            self._entries[key] = (window_id, count + 1)
            self._entries.move_to_end(key)
            while len(self._entries) > self._max_clients:
                self._entries.popitem(last=False)
            return True, retry_after

    def reset(self) -> None:
        with self._lock:
            self._entries.clear()
