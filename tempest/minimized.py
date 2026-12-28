"""Whether the user really minimized a window.

On X11, Qt calls a window minimized whenever the window manager has put it away. Mutter and
Muffin (Cinnamon) also do that on switching to another workspace, and on Show Desktop. A
minimized window has _NET_WM_STATE_HIDDEN while the desktop isn't being shown."""

from __future__ import annotations

import ctypes
import ctypes.util

from PyQt6.QtGui import QGuiApplication

ANY_TYPE = 0


class _X11:
    def __init__(self):
        x = ctypes.CDLL(ctypes.util.find_library("X11") or "libX11.so.6")      # OSError without it
        ptr, ulong, long = ctypes.c_void_p, ctypes.c_ulong, ctypes.c_long
        x.XOpenDisplay.restype, x.XOpenDisplay.argtypes = ptr, [ctypes.c_char_p]
        x.XDefaultRootWindow.restype, x.XDefaultRootWindow.argtypes = ulong, [ptr]
        x.XInternAtom.restype, x.XInternAtom.argtypes = ulong, [ptr, ctypes.c_char_p, ctypes.c_int]
        x.XGetWindowProperty.argtypes = [
            ptr, ulong, ulong, long, long, ctypes.c_int, ulong, ctypes.POINTER(ulong),
            ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ulong), ctypes.POINTER(ulong), ctypes.POINTER(ptr)]
        x.XFree.argtypes = [ptr]
        self.x, self.dpy = x, x.XOpenDisplay(None)
        if not self.dpy:
            raise OSError("no X display")
        self.root = x.XDefaultRootWindow(self.dpy)

    def atom(self, name: str) -> int:
        return self.x.XInternAtom(self.dpy, name.encode(), 0)

    def values(self, window: int, name: str) -> list[int]:
        """A property that is a list of 32-bit values (which Xlib hands over as longs)."""
        kind, count, left = ctypes.c_ulong(), ctypes.c_ulong(), ctypes.c_ulong()
        bits, data = ctypes.c_int(), ctypes.c_void_p()
        failed = self.x.XGetWindowProperty(self.dpy, window, self.atom(name), 0, 64, 0, ANY_TYPE, kind,
                                           bits, count, left, data)
        if failed or not data:
            return []
        try:
            return list((ctypes.c_ulong * count.value).from_address(data.value)) if bits.value == 32 else []
        finally:
            self.x.XFree(data)

    def minimized(self, window: int) -> bool:
        hidden = self.atom("_NET_WM_STATE_HIDDEN") in self.values(window, "_NET_WM_STATE")
        return hidden and self.values(self.root, "_NET_SHOWING_DESKTOP") != [1]


_x11: _X11 | None = None


def by_user(window: int) -> bool:
    """For a window Qt says is minimized. False if X11 can't tell: it then stays on the taskbar."""
    global _x11
    if QGuiApplication.platformName() != "xcb":
        return True
    try:
        _x11 = _x11 or _X11()
    except OSError:
        return False
    return _x11.minimized(window)
