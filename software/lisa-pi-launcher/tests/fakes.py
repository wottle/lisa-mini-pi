"""Stand-ins the Wi-Fi tests use: a fake nmcli (an executable script) and, from the worker's tests on, a fake backend."""

import json
import os
import stat
import sys
from pathlib import Path

_SCRIPT = '''#!@PYTHON@
import json, os, sys, time
here = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(here, "argv.log"), "a") as log:
    log.write(json.dumps(sys.argv[1:]) + "\\n")
responses = json.load(open(os.path.join(here, "responses.json")))
line = " ".join(sys.argv[1:])
counts_path = os.path.join(here, "counts.json")
counts = json.load(open(counts_path)) if os.path.exists(counts_path) else {}
for key, answer in responses.items():
    if line.startswith(key):
        if isinstance(answer, list):
            n = counts.get(key, 0)
            counts[key] = n + 1
            json.dump(counts, open(counts_path, "w"))
            answer = answer[min(n, len(answer) - 1)]
        time.sleep(answer.get("sleep", 0))
        with open(os.path.join(here, "env.log"), "a") as seen:
            seen.write(os.environ.get("LC_ALL", "") + "\\n")
        sys.stdout.buffer.write(bytes.fromhex(answer.get("out_hex", "")))
        sys.stdout.write(answer.get("out", ""))
        sys.stderr.write(answer.get("err", ""))
        sys.exit(answer.get("rc", 0))
sys.stderr.write("unmatched")
sys.exit(1)
'''


def make_fake_nmcli(tmp_path: Path, responses: dict[str, dict]) -> Path:
    """An executable that logs its argv (one JSON line each in tmp_path/argv.log) and answers by the first key of
    `responses` that is a prefix of the space-joined arguments: {"out": str, "err": str, "rc": int, "sleep": float}
    (defaults "", "", 0, 0); a list of such answers is used one per call, the last one repeating. No key matches:
    exit 1 with "unmatched" on stderr."""
    (tmp_path / "responses.json").write_text(json.dumps(responses))
    script = tmp_path / "fake-nmcli"
    script.write_text(_SCRIPT.replace("@PYTHON@", sys.executable))
    script.chmod(script.stat().st_mode | stat.S_IXUSR)
    return script


def read_argv_log(tmp_path: Path) -> list[list[str]]:
    log = tmp_path / "argv.log"
    if not log.exists():
        return []
    return [json.loads(line) for line in log.read_text().splitlines()]


class FakeBackend:
    """The four functions of wifi.py, recording what was asked, able to be slow or to raise."""

    def __init__(self, status=None, networks=None, connect_result=None, forget_result=None, delay=0.0, raises=None):
        import wifi
        self.wifi = wifi
        self._status = status or wifi.Status("disconnected")
        self.networks = list(networks or [])
        self.connect_result = connect_result or wifi.Result(True)
        self.forget_result = forget_result or wifi.Result(True)
        self.delay = delay
        self.raises = raises
        self.scan_failure = None
        self.calls: list[tuple] = []

    def _enter(self, *call):
        import time
        self.calls.append(call)
        if self.delay:
            time.sleep(self.delay)
        if self.raises:
            raise self.raises

    def set_status(self, status):
        self._status = status

    def status(self, timeout=4.0):
        self._enter("status")
        return self._status

    def scan(self, timeout=12.0):
        self._enter("scan")
        return self.scan_failure or list(self.networks)

    def connect(self, ssid, password, timeout=30.0):
        self._enter("connect", ssid, password)
        return self.connect_result

    def forget(self, ssid, timeout=8.0):
        self._enter("forget", ssid)
        return self.forget_result


def wait_for(condition, timeout=3.0):
    import time
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if condition():
            return True
        time.sleep(0.005)
    return condition()
