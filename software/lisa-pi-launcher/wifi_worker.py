"""Runs wifi.py's calls on one background thread, so the picker's loop never waits for NetworkManager.

The main loop asks with request_*() (they return at once) and collects answers with poll() once a frame. Requests
run one at a time, in the order made; a status or scan request that is already waiting is not queued twice. Whatever
a backend call raises becomes the answer for "unavailable", and the thread goes on to the next request.
"""

import threading
from collections import deque
from dataclasses import dataclass

import wifi


@dataclass(frozen=True)
class WifiEvent:
    kind: str  # "status", "scan", "connect" or "forget"
    payload: object  # a Status, a list of Networks, or a Result


class WifiWorker:
    def __init__(self, backend=wifi):
        self._backend = backend
        self._lock = threading.Condition()
        self._requests: deque[tuple] = deque()
        self._events: list[WifiEvent] = []
        self._stop = False
        self._thread = threading.Thread(target=self._run, name="wifi-worker", daemon=True)
        self._thread.start()

    # -- the main loop's side ------------------------------------------------------------------------------

    def request_status(self) -> None:
        self._request(("status",), collapse=True)

    def request_scan(self) -> None:
        self._request(("scan",), collapse=True)

    def request_connect(self, ssid: str, password: str | None) -> None:
        self._request(("connect", ssid, password))

    def request_forget(self, ssid: str) -> None:
        self._request(("forget", ssid))

    def poll(self) -> list[WifiEvent]:
        with self._lock:
            events, self._events = self._events, []
        return events

    def close(self) -> None:
        with self._lock:
            self._stop = True
            self._requests.clear()
            self._lock.notify()
        self._thread.join(timeout=0.5)

    # -- the thread ------------------------------------------------------------------------------------------

    def _request(self, request: tuple, collapse: bool = False) -> None:
        with self._lock:
            if self._stop or (collapse and request in self._requests):
                return
            self._requests.append(request)
            self._lock.notify()

    def _run(self) -> None:
        while True:
            with self._lock:
                while not self._requests and not self._stop:
                    self._lock.wait()
                if self._stop:
                    return
                request = self._requests.popleft()
            event = self._answer(request)
            with self._lock:
                if not self._stop:
                    self._events.append(event)

    def _answer(self, request: tuple) -> WifiEvent:
        kind = request[0]
        try:
            if kind == "status":
                return WifiEvent(kind, self._backend.status())
            if kind == "scan":
                return WifiEvent(kind, self._backend.scan())
            if kind == "connect":
                return WifiEvent(kind, self._backend.connect(request[1], request[2]))
            return WifiEvent(kind, self._backend.forget(request[1]))
        except Exception:  # noqa: BLE001 - a broken backend must never end the thread
            if kind == "status":
                return WifiEvent(kind, wifi.Status("unavailable"))
            if kind == "scan":
                return WifiEvent(kind, [])
            return WifiEvent(kind, wifi.Result(False, "unavailable"))
