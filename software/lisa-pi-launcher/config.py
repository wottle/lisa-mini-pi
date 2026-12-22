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
    # Optional. The entry is hidden unless this path exists, or all of these paths (see available()).
    only_if: str | list[str] | None = None
    # Optional. The command restarts the whole Pi, so choosing the entry asks
    # for confirmation first and it can never be the auto-start system.
    restarts: bool = False


def expand_home(arg):
    """Expand ~ and $HOME so config.json names no particular user."""
    return os.path.expandvars(os.path.expanduser(arg)) if isinstance(arg, str) else arg


_REQUIRED_FIELDS = ("id", "name", "subtitle", "icon", "command")


def only_if_paths(only_if) -> list[str]:
    """`only_if` as a list: none, one path or several."""
    if only_if is None:
        return []
    return [only_if] if isinstance(only_if, str) else list(only_if)


def available(systems: list[SystemEntry]) -> list[SystemEntry]:
    """The entries that should be shown on this machine: all of them, minus
    any with an `only_if` path missing. config.json stays identical on every
    Pi; a card for something that is not installed here simply does not appear."""
    return [s for s in systems if all(os.path.exists(path) for path in only_if_paths(s.only_if))]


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
        if only_if is not None:
            paths = only_if_paths(only_if) if isinstance(only_if, (str, list)) else []
            if not paths or not all(isinstance(path, str) and path for path in paths):
                raise ValueError(f"system entry {entry['id']!r} 'only_if' must be a path string or a list of them")
        restarts = entry.get("restarts", False)
        if not isinstance(restarts, bool):
            raise ValueError(f"system entry {entry['id']!r} 'restarts' must be true or false")
        systems.append(SystemEntry(
            id=entry["id"],
            name=entry["name"],
            subtitle=entry["subtitle"],
            icon=entry["icon"],
            command=[expand_home(a) for a in entry["command"]],
            only_if=[expand_home(path) for path in only_if] if isinstance(only_if, list) else expand_home(only_if),
            restarts=restarts,
        ))
    return systems
