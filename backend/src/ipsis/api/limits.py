"""RN-704: limit of requests per IP and per day.

The counter lives only in memory (it resets on restart) and keeps the IP, not the text (RN-701).
"""

import threading
from collections.abc import Callable
from datetime import date


class PerIPLimit:
    """Up to `limit` requests per IP on each day of `today()`."""

    def __init__(self, limit: int, today: Callable[[], date]) -> None:
        self.limit = limit
        self._today = today
        self._day: date | None = None
        self._counts: dict[str, int] = {}
        self._lock = threading.Lock()

    def register(self, ip: str) -> bool:
        """Counts the request; returns False if the IP is already over the day's limit."""
        with self._lock:
            day = self._today()
            if day != self._day:
                self._day, self._counts = day, {}
            n = self._counts.get(ip, 0) + 1
            self._counts[ip] = n
            return n <= self.limit
