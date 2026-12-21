"""Stand-ins the Wi-Fi tests use: a fake nmcli (an executable script) and, from the worker's tests on, a fake backend."""

import json
import os
import stat
import sys
from pathlib import Path

_SCRIPT = '''#!{python}
import json, os, sys, time
here = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(here, "argv.log"), "a") as log:
    log.write(json.dumps(sys.argv[1:]) + "\\n")
responses = json.load(open(os.path.join(here, "responses.json")))
line = " ".join(sys.argv[1:])
for key, answer in responses.items():
    if line.startswith(key):
        time.sleep(answer.get("sleep", 0))
        sys.stdout.write(answer.get("out", ""))
        sys.stderr.write(answer.get("err", ""))
        sys.exit(answer.get("rc", 0))
sys.stderr.write("unmatched")
sys.exit(1)
'''


def make_fake_nmcli(tmp_path: Path, responses: dict[str, dict]) -> Path:
    """An executable that logs its argv (one JSON line each in tmp_path/argv.log) and answers by the first key of
    `responses` that is a prefix of the space-joined arguments: {"out": str, "err": str, "rc": int, "sleep": float}
    (defaults "", "", 0, 0). No key matches: exit 1 with "unmatched" on stderr."""
    (tmp_path / "responses.json").write_text(json.dumps(responses))
    script = tmp_path / "fake-nmcli"
    script.write_text(_SCRIPT.format(python=sys.executable))
    script.chmod(script.stat().st_mode | stat.S_IXUSR)
    return script


def read_argv_log(tmp_path: Path) -> list[list[str]]:
    log = tmp_path / "argv.log"
    if not log.exists():
        return []
    return [json.loads(line) for line in log.read_text().splitlines()]
