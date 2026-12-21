"""wifi_worker.py: Wi-Fi calls on a background thread, results collected by the main loop."""

import time

import wifi
from tests.fakes import FakeBackend, wait_for
from wifi_worker import WifiEvent, WifiWorker


def collect(worker, count, timeout=3.0):
    events = []
    wait_for(lambda: (events.extend(worker.poll()), len(events) >= count)[1], timeout)
    return events


def test_poll_never_blocks_while_a_call_runs():
    worker = WifiWorker(FakeBackend(delay=1.0))
    try:
        worker.request_scan()
        start = time.monotonic()
        assert worker.poll() == []
        assert time.monotonic() - start < 0.05
    finally:
        worker.close()


def test_results_arrive_in_request_order():
    network = wifi.Network("HomeNet", 70, "wpa-psk")
    backend = FakeBackend(status=wifi.Status("connected", "HomeNet", 70), networks=[network],
                          connect_result=wifi.Result(False, "wrong password"))
    worker = WifiWorker(backend)
    try:
        worker.request_status()
        worker.request_scan()
        worker.request_connect("HomeNet", "secret123")
        worker.request_forget("HomeNet")
        events = collect(worker, 4)
    finally:
        worker.close()
    assert events == [
        WifiEvent("status", wifi.Status("connected", "HomeNet", 70)),
        WifiEvent("scan", [network]),
        WifiEvent("connect", wifi.Result(False, "wrong password")),
        WifiEvent("forget", wifi.Result(True)),
    ]
    assert ("connect", "HomeNet", "secret123") in backend.calls


def test_duplicate_status_requests_collapse():
    backend = FakeBackend(delay=0.2)
    worker = WifiWorker(backend)
    try:
        for _ in range(6):
            worker.request_status()
        wait_for(lambda: len(backend.calls) >= 1)
        time.sleep(0.7)
    finally:
        worker.close()
    assert len(backend.calls) <= 2


def test_a_backend_that_raises_gives_unavailable_events_and_the_worker_keeps_working():
    backend = FakeBackend(raises=RuntimeError("boom"))
    worker = WifiWorker(backend)
    try:
        worker.request_status()
        worker.request_connect("HomeNet", "secret123")
        worker.request_scan()
        events = collect(worker, 3)
        assert events == [
            WifiEvent("status", wifi.Status("unavailable")),
            WifiEvent("connect", wifi.Result(False, "unavailable")),
            WifiEvent("scan", wifi.Result(False, "unavailable")),
        ]
        backend.raises = None
        backend.set_status(wifi.Status("connected", "HomeNet", 50))
        worker.request_status()
        assert collect(worker, 1) == [WifiEvent("status", wifi.Status("connected", "HomeNet", 50))]
    finally:
        worker.close()


def test_close_stops_the_thread():
    worker = WifiWorker(FakeBackend())
    worker.close()
    assert not worker._thread.is_alive()
