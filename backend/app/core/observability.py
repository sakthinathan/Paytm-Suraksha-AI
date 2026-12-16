from collections import Counter, defaultdict
from threading import Lock


class RequestMetrics:
    """Low-cardinality counters; never labels requests with IDs, users, or raw paths."""

    def __init__(self) -> None:
        self._counters: Counter[tuple[str, str]] = Counter()
        self._latency_count: Counter[str] = Counter()
        self._latency_sum: defaultdict[str, float] = defaultdict(float)
        self._lock = Lock()

    def increment(self, name: str, label: str = "all") -> None:
        with self._lock:
            self._counters[(name, label)] += 1

    def observe_latency(self, route: str, seconds: float) -> None:
        with self._lock:
            self._latency_count[route] += 1
            self._latency_sum[route] += seconds

    def render_prometheus(self) -> str:
        with self._lock:
            counters = list(self._counters.items())
            counts = list(self._latency_count.items())
            sums = list(self._latency_sum.items())
        lines = [
            "# HELP suraksha_http_requests_total Completed HTTP requests.",
            "# TYPE suraksha_http_requests_total counter",
        ]
        lines.extend(
            f'suraksha_http_requests_total{{kind="{name}",result="{label}"}} {value}'
            for (name, label), value in sorted(counters)
        )
        lines.extend(
            [
                "# HELP suraksha_http_request_duration_seconds_sum Total request duration.",
                "# TYPE suraksha_http_request_duration_seconds_sum counter",
            ]
        )
        lines.extend(
            f'suraksha_http_request_duration_seconds_sum{{route="{route}"}} {value:.6f}'
            for route, value in sorted(sums)
        )
        lines.extend(
            [
                "# HELP suraksha_http_request_duration_seconds_count Request duration observations.",
                "# TYPE suraksha_http_request_duration_seconds_count counter",
            ]
        )
        lines.extend(
            f'suraksha_http_request_duration_seconds_count{{route="{route}"}} {value}'
            for route, value in sorted(counts)
        )
        return "\n".join(lines) + "\n"

    def reset(self) -> None:
        with self._lock:
            self._counters.clear()
            self._latency_count.clear()
            self._latency_sum.clear()
