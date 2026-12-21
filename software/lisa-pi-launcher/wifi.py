"""The launcher's one way to talk to NetworkManager: nmcli, in terse mode, one call at a time.

No pygame in here. Every call has a time limit (a process that does not end is killed), runs no shell, and hands
each name and password to nmcli as one argument of its own. The command is taken from the NMCLI environment
variable at call time (default "nmcli"), which is how the tests put a fake in its place.

What the callers rely on: status() and scan() never raise (an unusable nmcli is "unavailable" and an empty list);
connect() and forget() answer with a Result whose reason is one of "wrong password", "not found", "timed out",
"refused", "unavailable". A connect that does not succeed deletes the profile NetworkManager made for it.

The password is on nmcli's command line for the length of the call (nmcli, run without a terminal, takes it no other
way that is known to work), so `ps` shows it for a moment; on this one-user kiosk that is accepted. It is never
logged and never put in the environment.
"""

import logging
import os
import subprocess
from dataclasses import dataclass

log = logging.getLogger("wifi")


@dataclass(frozen=True)
class Network:
    ssid: str
    signal: int
    security: str  # "open", "wpa-psk" or "other" (WEP, WPA-Enterprise: shown, not connectable here)


@dataclass(frozen=True)
class Status:
    state: str  # "connected", "disconnected", "no-adapter" or "unavailable" (NetworkManager or nmcli not there)
    ssid: str = ""
    signal: int = 0


@dataclass(frozen=True)
class Result:
    ok: bool
    reason: str = ""


class _TimedOut(Exception):
    pass


def nmcli_command() -> str:
    return os.environ.get("NMCLI") or "nmcli"


def split_terse(line: str) -> list[str]:
    """Splits an `nmcli -t` line on its unescaped colons, undoing the escapes (`\\:` and `\\\\`)."""
    fields, current, i = [], [], 0
    while i < len(line):
        ch = line[i]
        if ch == "\\" and i + 1 < len(line):
            current.append(line[i + 1])
            i += 2
            continue
        if ch == ":":
            fields.append("".join(current))
            current = []
        else:
            current.append(ch)
        i += 1
    fields.append("".join(current))
    return fields


def _run(args: list[str], timeout: float) -> tuple[int, str, str]:
    """(return code, stdout, stderr). 127 when nmcli cannot be started; raises _TimedOut when it takes too long
    (subprocess.run has killed it by then)."""
    try:
        done = subprocess.run([nmcli_command(), *args], capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise _TimedOut() from None
    except OSError as error:
        return 127, "", str(error)
    return done.returncode, done.stdout, done.stderr


def _security(field: str) -> str:
    text = field.strip()
    if text in ("", "--"):
        return "open"
    if "802.1X" in text or "EAP" in text:
        return "other"
    if "WPA" in text:
        return "wpa-psk"
    return "other"


def _rows(output: str) -> list[list[str]]:
    return [split_terse(line) for line in output.splitlines() if line.strip()]


def scan(timeout: float = 12.0) -> list[Network]:
    try:
        code, out, _ = _run(["-t", "-f", "IN-USE,SSID,SIGNAL,SECURITY", "device", "wifi", "list", "--rescan", "yes"], timeout)
    except _TimedOut:
        return []
    if code != 0:
        return []
    best: dict[str, Network] = {}
    for row in _rows(out):
        if len(row) < 4 or not row[1]:
            continue
        try:
            signal = int(row[2])
        except ValueError:
            signal = 0
        network = Network(row[1], signal, _security(row[3]))
        if row[1] not in best or signal > best[row[1]].signal:
            best[row[1]] = network
    return sorted(best.values(), key=lambda n: (-n.signal, n.ssid.lower()))


def status(timeout: float = 4.0) -> Status:
    try:
        code, out, _ = _run(["-t", "-f", "TYPE,STATE,CONNECTION", "device"], timeout)
    except _TimedOut:
        return Status("unavailable")
    if code != 0:
        return Status("unavailable")
    wifi_rows = [row for row in _rows(out) if len(row) >= 3 and row[0] == "wifi"]
    if not wifi_rows:
        return Status("no-adapter")
    connected = [row for row in wifi_rows if row[1] == "connected"]
    if not connected:
        return Status("disconnected")
    ssid, signal = connected[0][2], 0
    try:
        code, out, _ = _run(["-t", "-f", "IN-USE,SSID,SIGNAL,SECURITY", "device", "wifi", "list", "--rescan", "no"], timeout)
        if code == 0:
            for row in _rows(out):
                if len(row) >= 3 and row[0] == "*":
                    signal = int(row[2]) if row[2].isdigit() else 0
                    break
    except _TimedOut:
        pass
    return Status("connected", ssid, signal)


def _reason(error_text: str) -> str:
    low = error_text.lower()
    if "not running" in low or "could not create nmclient" in low:
        return "unavailable"
    if "secrets were required" in low or "wrong password" in low:
        return "wrong password"
    if "no network with ssid" in low:
        return "not found"
    return "refused"


def _wifi_profiles(timeout: float = 8.0) -> dict[str, str] | None:
    """{uuid: name} of the saved Wi-Fi connections; None when the list cannot be read."""
    try:
        code, out, _ = _run(["-t", "-f", "UUID,TYPE,NAME", "connection", "show"], timeout)
    except _TimedOut:
        return None
    if code != 0:
        return None
    return {row[0]: row[2] for row in _rows(out) if len(row) >= 3 and row[1] == "802-11-wireless"}


def _delete_by_uuid(uuid: str) -> bool:
    try:
        code, _, _ = _run(["connection", "delete", "uuid", uuid], 8.0)
    except _TimedOut:
        return False
    return code == 0


def _delete_new_profiles(before: dict[str, str] | None) -> None:
    """Removes the Wi-Fi profiles that exist now and did not before a failed attempt: the ones it made. Nothing is
    ever deleted by a name (an SSID is whatever an access point says it is, and could equal the name of a wired or
    an older saved connection), and nothing at all when the list before could not be read."""
    if before is None:
        return
    after = _wifi_profiles()
    if after is None:
        return
    for uuid in after.keys() - before.keys():
        _delete_by_uuid(uuid)


def connect(ssid: str, password: str | None, timeout: float = 30.0) -> Result:
    before = _wifi_profiles()
    args = ["--wait", str(max(1, int(timeout))), "device", "wifi", "connect", ssid]
    if password is not None:
        args += ["password", password]
    try:
        code, _, err = _run(args, timeout)
    except _TimedOut:
        _delete_new_profiles(before)
        return Result(False, "timed out")
    if code == 0:
        return Result(True)
    reason = "unavailable" if code == 127 else _reason(err)
    log.debug("connect to %r failed: %s", ssid, reason)
    if reason != "unavailable":
        _delete_new_profiles(before)
    return Result(False, reason)


def forget(ssid: str, timeout: float = 8.0) -> Result:
    """Deletes the saved Wi-Fi connection(s) called `ssid`, found by their UUIDs among the Wi-Fi ones only."""
    profiles = _wifi_profiles(timeout)
    if profiles is None:
        return Result(False, "unavailable")
    matches = [uuid for uuid, name in profiles.items() if name == ssid]
    if not matches:
        return Result(False, "not found")
    if all([_delete_by_uuid(uuid) for uuid in matches]):
        return Result(True)
    return Result(False, "refused")
