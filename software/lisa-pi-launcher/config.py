"""Loads and validates the launcher's system list from config.json."""

import json
import os
from dataclasses import dataclass


@dataclass(frozen=True)
class SystemEntry:
    id: str
    name: str
    subtitle: str
    icon: str
    command: list[str]
    # Optional. The entry is hidden unless this path exists (see available()).
    only_if: str | None = None
    # Optional. The command restarts the whole Pi, so choosing the entry asks
    # for confirmation first and it can never be the auto-start system.
    restarts: bool = False


def expand_home(arg):
    """Expand ~ and $HOME so config.json names no particular user."""
    return os.path.expandvars(os.path.expanduser(arg)) if isinstance(arg, str) else arg


_REQUIRED_FIELDS = ("id", "name", "subtitle", "icon", "command")


def available(systems: list[SystemEntry]) -> list[SystemEntry]:
    """The entries that should be shown on this machine: all of them, minus
    any whose `only_if` path is missing. config.json stays identical on every
    Pi; a card for something that is not installed here simply does not appear."""
    return [s for s in systems if s.only_if is None or os.path.exists(s.only_if)]


def load_config(path: str) -> list[SystemEntry]:
    with open(path, "r") as f:
        data = json.load(f)

    systems_raw = data.get("systems")
    if not isinstance(systems_raw, list) or not systems_raw:
        raise ValueError(f"config.json at {path} has no non-empty 'systems' list")

    systems = []
    for entry in systems_raw:
        missing = [field for field in _REQUIRED_FIELDS if field not in entry]
        if missing:
            raise ValueError(f"system entry {entry} missing fields: {missing}")
        if not isinstance(entry["command"], list):
            raise ValueError(f"system entry {entry['id']!r} 'command' must be a list, not a shell string")
        only_if = entry.get("only_if")
        if only_if is not None and not (isinstance(only_if, str) and only_if):
            raise ValueError(f"system entry {entry['id']!r} 'only_if' must be a path string")
        restarts = entry.get("restarts", False)
        if not isinstance(restarts, bool):
            raise ValueError(f"system entry {entry['id']!r} 'restarts' must be true or false")
        systems.append(SystemEntry(
            id=entry["id"],
            name=entry["name"],
            subtitle=entry["subtitle"],
            icon=entry["icon"],
            command=[expand_home(a) for a in entry["command"]],
            only_if=expand_home(only_if),
            restarts=restarts,
        ))
    return systems
