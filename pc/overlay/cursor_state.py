import threading
import time


class CursorState:
    def __init__(self, max_trail_age=5.0):
        self._lock = threading.Lock()
        self._cursor = None
        self._trail = []
        self._visible = False
        self._max_age = max_trail_age

    def update(self, cursor):
        with self._lock:
            t = time.monotonic()
            self._cursor = cursor
            self._visible = cursor is not None
            if cursor is not None:
                self._trail.append((cursor[0], cursor[1], t))
            cutoff = t - self._max_age
            self._trail = [p for p in self._trail if p[2] >= cutoff]

    def snapshot(self):
        with self._lock:
            return self._cursor, list(self._trail), self._visible
