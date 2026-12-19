#!/usr/bin/env python3
"""Asks one X11 window to close, politely: the same WM_DELETE_WINDOW message a window manager's close button sends.

    x11-close-window.py WINDOW_ID

Unlike `xdotool windowclose` (which destroys the window outright, whatever the program is doing) this lets the
program decide: Basilisk II turns it into the Mac's Power key press, and Mac OS asks the user whether to shut down.
Needs only Python 3 and libX11. Exit 0 if the message was sent, 1 if not."""
import ctypes
import sys


def main(argv):
    if len(argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    window = int(argv[1], 0)
    x11 = ctypes.CDLL("libX11.so.6")
    x11.XOpenDisplay.restype = ctypes.c_void_p
    x11.XInternAtom.restype = ctypes.c_ulong
    x11.XInternAtom.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
    x11.XSendEvent.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_long, ctypes.c_void_p]
    display = x11.XOpenDisplay(None)
    if not display:
        print("x11-close-window: cannot open the display", file=sys.stderr)
        return 1

    class ClientMessage(ctypes.Structure):
        _fields_ = [("type", ctypes.c_int), ("serial", ctypes.c_ulong), ("send_event", ctypes.c_int),
                    ("display", ctypes.c_void_p), ("window", ctypes.c_ulong), ("message_type", ctypes.c_ulong),
                    ("format", ctypes.c_int), ("data", ctypes.c_long * 5)]

    class Event(ctypes.Union):
        _fields_ = [("message", ClientMessage), ("pad", ctypes.c_long * 24)]

    event = Event()
    event.message.type = 33                                   # ClientMessage
    event.message.window = window
    event.message.message_type = x11.XInternAtom(display, b"WM_PROTOCOLS", 0)
    event.message.format = 32
    event.message.data[0] = x11.XInternAtom(display, b"WM_DELETE_WINDOW", 0)
    event.message.data[1] = 0                                 # CurrentTime
    # an empty event mask: delivered to the client that owns the window, whatever it selected
    sent = x11.XSendEvent(display, window, 0, 0, ctypes.byref(event))
    x11.XFlush(display)
    x11.XCloseDisplay(display)
    return 0 if sent else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
