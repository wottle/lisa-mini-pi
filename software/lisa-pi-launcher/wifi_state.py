"""What the Wi-Fi screen shows and how its keys behave, with no display and no pygame.

The launcher turns pygame events into handle_key()/handle_button() calls and carries out the WifiActions they
return (the Wi-Fi calls go through wifi_worker.WifiWorker); results come back through set_status(),
set_networks(), on_connect_result() and on_forget_result().
"""

from dataclasses import dataclass
from enum import Enum, auto

from wifi import Network, Result, Status

PASSWORD_MIN = 8
PASSWORD_MAX = 63


class WifiPhase(Enum):
    LIST = auto()
    PASSWORD = auto()
    CONNECTING = auto()


@dataclass(frozen=True)
class WifiAction:
    kind: str  # "scan", "status", "connect", "forget" or "close"
    ssid: str = ""
    password: str | None = None


class TextInput:
    """A line of text typed by the keyboard (or the on-screen one), shown as stars until toggled."""

    def __init__(self, max_length: int = PASSWORD_MAX, masked: bool = True):
        self.max_length = max_length
        self.masked = masked
        self.text = ""

    def type_text(self, characters: str) -> None:
        for ch in characters:
            if 32 <= ord(ch) <= 126 and len(self.text) < self.max_length:
                self.text += ch

    def backspace(self) -> None:
        self.text = self.text[:-1]

    def clear(self) -> None:
        self.text = ""

    def toggle_mask(self) -> None:
        self.masked = not self.masked

    def shown(self) -> str:
        return "*" * len(self.text) if self.masked else self.text


class WifiScreen:
    def __init__(self):
        self.phase = WifiPhase.LIST
        self.networks: list[Network] = []
        self.selected = 0
        self.status = Status("disconnected")
        self.message = ""
        self.password = TextInput()
        self.pending_ssid = ""
        self.keyboard_shown = False  # the on-screen keyboard (stage 2): only on the password step
        self.shift = False
        self.symbols = False
        self.scanning = False
        self.forget_pending: str | None = None  # the network FORGET asked about, until answered

    # -- opening, closing and what comes back -----------------------------------------------------------------

    def open(self) -> list[WifiAction]:
        self.phase = WifiPhase.LIST
        self.message = ""
        self.password.clear()
        self._hide_keyboard()
        self.forget_pending = None
        self.scanning = True
        return [WifiAction("scan"), WifiAction("status")]

    def close(self) -> None:
        self.phase = WifiPhase.LIST
        self.password.clear()
        self.message = ""
        self.forget_pending = None
        self._hide_keyboard()

    def _hide_keyboard(self) -> None:
        self.keyboard_shown = self.shift = self.symbols = False

    def set_status(self, status: Status) -> None:
        self.status = status
        if self.forget_pending is not None and status.ssid != self.forget_pending:
            self.forget_pending = None
            self.message = ""

    def on_scan_failed(self, result: Result) -> None:
        self.scanning = False
        self.message = result.reason.upper()

    def set_networks(self, networks: list[Network]) -> None:
        self.scanning = False
        current = self.networks[self.selected].ssid if 0 <= self.selected < len(self.networks) else None
        self.networks = list(networks)
        names = [n.ssid for n in self.networks]
        if current in names:
            self.selected = names.index(current)
        else:
            self.selected = max(0, min(self.selected, len(self.networks) - 1))

    def on_connect_result(self, result: Result) -> list[WifiAction]:
        if self.phase != WifiPhase.CONNECTING:
            return []
        if result.ok:
            self.phase = WifiPhase.LIST
            self.password.clear()
            self._hide_keyboard()
            self.message = f"CONNECTED TO {self.pending_ssid.upper()}"
            return [WifiAction("status")]
        if result.reason == "wrong password":
            self.phase = WifiPhase.PASSWORD
            self.message = "WRONG PASSWORD"
        else:
            self.phase = WifiPhase.LIST
            self._hide_keyboard()
            self.message = result.reason.upper()
        return []

    def on_forget_result(self, result: Result) -> list[WifiAction]:
        if result.ok:
            self.message = "FORGOTTEN"
            return [WifiAction("status")]
        self.message = result.reason.upper()
        return []

    # -- keys and buttons ------------------------------------------------------------------------------------------

    def handle_key(self, name: str, char: str = "") -> list[WifiAction]:
        """`name` is "up", "down", "enter", "escape", "backspace", "tab" or "text" (then `char` is the character)."""
        if self.phase == WifiPhase.CONNECTING:
            return []
        if self.forget_pending is not None:
            if name == "enter":
                return self._confirm_forget()
            if name == "escape":
                self._cancel_forget()
            return []
        if self.phase == WifiPhase.PASSWORD:
            return self._password_key(name, char)
        if name == "up":
            self.selected = max(0, self.selected - 1)
        elif name == "down":
            self.selected = max(0, min(len(self.networks) - 1, self.selected + 1))
        elif name == "enter":
            return self._choose()
        elif name == "escape":
            return [WifiAction("close")]
        elif name == "text" and char in ("f", "F"):
            return self._forget()
        return []

    def handle_button(self, name: str) -> list[WifiAction]:
        if self.phase == WifiPhase.CONNECTING:
            return []
        if self.forget_pending is not None:
            if name == "confirm":
                return self._confirm_forget()
            if name == "back":
                self._cancel_forget()
            return []
        if name == "back":
            return self.handle_key("escape")
        if name == "connect":
            return self.handle_key("enter")
        if name == "forget":
            return self._forget()
        if name == "show" and self.phase == WifiPhase.PASSWORD:
            self.password.toggle_mask()
        elif name == "keyboard" and self.phase == WifiPhase.PASSWORD:
            self.keyboard_shown = not self.keyboard_shown
        return []

    def handle_key_press(self, label: str) -> list[WifiAction]:
        """A key of the on-screen keyboard (wifi_view.keyboard_layout names them): a single character types it
        (a letter upper-cased while SHIFT is on, which then goes off), or "SHIFT", "123"/"ABC" (letters and
        symbols), "SPACE", "DEL" (delete a character), "ENTER". Only on the password step; the text goes where the keyboard's does."""
        if self.phase != WifiPhase.PASSWORD:
            return []
        if label == "SHIFT":
            self.shift = not self.shift
        elif label in ("123", "ABC"):
            self.symbols = not self.symbols
            self.shift = False
        elif label == "SPACE":
            self.password.type_text(" ")
        elif label == "DEL":
            self.password.backspace()
        elif label == "ENTER":
            return self._password_key("enter", "")
        elif len(label) == 1:
            self.password.type_text(label.upper() if self.shift and label.isalpha() else label)
            self.shift = False
        return []

    def _password_key(self, name: str, char: str) -> list[WifiAction]:
        if name == "text":
            self.password.type_text(char)
        elif name == "backspace":
            self.password.backspace()
        elif name == "tab":
            self.password.toggle_mask()
        elif name == "escape":
            self.phase = WifiPhase.LIST
            self.password.clear()
            self.message = ""
            self._hide_keyboard()
        elif name == "enter":
            if len(self.password.text) < PASSWORD_MIN:
                self.message = f"{PASSWORD_MIN} TO {PASSWORD_MAX} CHARACTERS"
                return []
            self.phase = WifiPhase.CONNECTING
            self.message = ""
            return [WifiAction("connect", self.pending_ssid, self.password.text)]
        return []

    def _choose(self) -> list[WifiAction]:
        if not self.networks:
            return []
        network = self.networks[self.selected]
        if self.status.state == "connected" and network.ssid == self.status.ssid:
            self.message = "ALREADY CONNECTED"
            return []
        self.message = ""
        self.pending_ssid = network.ssid
        if network.security == "open":
            self.phase = WifiPhase.CONNECTING
            return [WifiAction("connect", network.ssid, None)]
        if network.security == "wpa-psk":
            self.phase = WifiPhase.PASSWORD
            self.password.clear()
            self.password.masked = True
            return []
        self.message = "NOT SUPPORTED HERE"
        return []

    def _forget(self) -> list[WifiAction]:
        """Asks first: one stray F must not drop the network."""
        if self.status.state == "connected":
            self.forget_pending = self.status.ssid
            self.message = f"FORGET {self.status.ssid}? PRESS ENTER"
        return []

    def _confirm_forget(self) -> list[WifiAction]:
        ssid, self.forget_pending = self.forget_pending, None
        self.message = ""
        return [WifiAction("forget", ssid)]

    def _cancel_forget(self) -> None:
        self.forget_pending = None
        self.message = ""

    def view_key(self) -> tuple:
        """Everything the picture depends on. The password's length and mask, never its characters."""
        return (
            self.phase, tuple(self.networks), self.selected, self.status, self.message,
            len(self.password.text), self.password.masked, self.pending_ssid,
            self.keyboard_shown, self.shift, self.symbols, self.scanning, self.forget_pending,
        )
