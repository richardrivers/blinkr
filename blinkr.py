#!/usr/bin/env python3
"""
Blinkr - a tiny, cross-platform reminder to blink.

Every few seconds a semi-transparent eye fades in at the centre of
every monitor, blinks once, and fades away again.

Only the Python standard library (tkinter) is used, so it runs anywhere
Python 3.8+ with Tk is available: Linux, macOS and Windows.

    python blinkr.py                     # defaults: every 5 s, 60 % opacity
    python blinkr.py --interval 10 --opacity 0.4 --size 200

Stop it with Ctrl+C in the terminal (or end the process).
"""

from __future__ import annotations

import argparse
import math
import re
import signal
import subprocess
import sys
import tkinter as tk

__version__ = "1.0.0"

IS_WINDOWS = sys.platform.startswith("win")
IS_MAC = sys.platform == "darwin"

# Colour used as the "see-through" key on Windows. Must not appear in the eye.
WIN_KEY_COLOUR = "#010203"
# Background used where the OS can't do per-pixel transparency (Linux/X11).
FALLBACK_BG = "#1e1e1e"

SCLERA = "#f4f4f4"
OUTLINE = "#222222"
IRIS = "#7b4a24"
PUPIL = "#111111"
HIGHLIGHT = "#ffffff"

FRAME_MS = 16  # ~60 fps


# --------------------------------------------------------------------------- #
# Geometry
# --------------------------------------------------------------------------- #
def lid_half_height(x: float, half_w: float, half_h: float, openness: float) -> float:
    """Half-height of the almond-shaped eye opening at horizontal offset x."""
    t = max(0.0, 1.0 - (x / half_w) ** 2)
    return half_h * openness * t


def almond(cx, cy, half_w, half_h, openness, steps=40):
    """Polygon points for the eye opening (top edge then bottom edge)."""
    top, bottom = [], []
    for i in range(steps + 1):
        x = -half_w + 2 * half_w * i / steps
        h = lid_half_height(x, half_w, half_h, openness)
        top.append((cx + x, cy - h))
        bottom.append((cx + x, cy + h))
    return top + bottom[::-1]


def clipped_circle(cx, cy, r, half_w, half_h, openness, steps=48):
    """Circle points clamped so they never poke outside the eyelids."""
    pts = []
    for i in range(steps):
        a = 2 * math.pi * i / steps
        x = r * math.cos(a)
        y = r * math.sin(a)
        limit = lid_half_height(x, half_w, half_h, openness)
        y = max(-limit, min(limit, y))
        pts.append((cx + x, cy + y))
    return pts


def flat(points):
    return [c for p in points for c in p]


# --------------------------------------------------------------------------- #
# Screen helpers
# --------------------------------------------------------------------------- #
def _monitors_linux():
    out = subprocess.run(
        ["xrandr", "--query"], capture_output=True, text=True, timeout=2
    ).stdout
    found = re.findall(r" connected (?:primary )?(\d+)x(\d+)\+(\d+)\+(\d+)", out)
    return [(int(x), int(y), int(w), int(h)) for w, h, x, y in found]


def _monitors_windows():
    import ctypes
    from ctypes import wintypes

    class MONITORINFO(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD),
            ("rcMonitor", wintypes.RECT),
            ("rcWork", wintypes.RECT),
            ("dwFlags", wintypes.DWORD),
        ]

    user32 = ctypes.windll.user32
    monitors = []
    MonitorEnumProc = ctypes.WINFUNCTYPE(
        ctypes.c_int, wintypes.HMONITOR, wintypes.HDC,
        ctypes.POINTER(wintypes.RECT), wintypes.LPARAM,
    )

    def callback(hmon, _hdc, _rect, _data):
        info = MONITORINFO()
        info.cbSize = ctypes.sizeof(MONITORINFO)
        if user32.GetMonitorInfoW(hmon, ctypes.byref(info)):
            r = info.rcMonitor
            monitors.append((r.left, r.top, r.right - r.left, r.bottom - r.top))
        return 1

    user32.EnumDisplayMonitors(None, None, MonitorEnumProc(callback), 0)
    return monitors


_MAC_SCREENS_JXA = """
ObjC.import('AppKit');
var s = $.NSScreen.screens, out = [];
for (var i = 0; i < s.count; i++) {
  var f = s.objectAtIndex(i).frame;
  out.push([f.origin.x, f.origin.y, f.size.width, f.size.height].join(','));
}
out.join(';');
"""


def _monitors_mac():
    out = subprocess.run(
        ["osascript", "-l", "JavaScript", "-e", _MAC_SCREENS_JXA],
        capture_output=True, text=True, timeout=5,
    ).stdout.strip()
    frames = [tuple(float(v) for v in s.split(",")) for s in out.split(";") if s]
    if not frames:
        return []
    # Cocoa's origin is the bottom-left of the main screen (frames[0]); Tk's
    # is its top-left, with y growing downwards.
    main_h = frames[0][3]
    return [(int(x), int(main_h - (y + h)), int(w), int(h)) for x, y, w, h in frames]


def monitor_geometries(root: tk.Tk):
    """Return a list of (x, y, width, height), one per connected monitor.

    Falls back to the single screen Tk reports if detection fails.
    """
    try:
        if IS_WINDOWS:
            monitors = _monitors_windows()
        elif IS_MAC:
            monitors = _monitors_mac()
        else:
            monitors = _monitors_linux()
    except Exception:
        monitors = []
    return monitors or [(0, 0, root.winfo_screenwidth(), root.winfo_screenheight())]


def enable_windows_dpi_awareness():
    if not IS_WINDOWS:
        return
    try:
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass


def make_click_through_windows(win: tk.Toplevel):
    """Let mouse clicks pass through the overlay and keep it off the taskbar."""
    if not IS_WINDOWS:
        return
    try:
        import ctypes

        GWL_EXSTYLE = -20
        WS_EX_LAYERED = 0x00080000
        WS_EX_TRANSPARENT = 0x00000020
        WS_EX_TOOLWINDOW = 0x00000080
        WS_EX_NOACTIVATE = 0x08000000
        user32 = ctypes.windll.user32
        hwnd = user32.GetParent(win.winfo_id()) or win.winfo_id()
        style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        style |= WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style)
    except Exception:
        pass


# --------------------------------------------------------------------------- #
# The app
# --------------------------------------------------------------------------- #
class Blinkr:
    def __init__(self, interval: float, duration: float, opacity: float, size: int):
        self.interval_ms = max(500, int(interval * 1000))
        self.duration_ms = max(300, int(duration * 1000))
        self.opacity = min(1.0, max(0.05, opacity))

        enable_windows_dpi_awareness()
        self.root = tk.Tk()
        self.root.withdraw()  # the root window is never shown
        self.root.title("Blinkr")

        # Scale with display DPI (macOS already works in logical points).
        scale = 1.0 if IS_MAC else max(1.0, self.root.winfo_fpixels("1i") / 96.0)
        self.w = int(size * scale)
        self.h = int(size * 0.62 * scale)

        self.overlays = []  # (window, canvas) per monitor while animating

        # Let Ctrl+C work: Tk's mainloop otherwise blocks Python signal handling.
        signal.signal(signal.SIGINT, lambda *_: self.quit())
        self._heartbeat()

    # -- lifecycle ---------------------------------------------------------- #
    def run(self):
        self.root.after(self.interval_ms, self.show)
        self.root.mainloop()

    def quit(self):
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def _heartbeat(self):
        self.root.after(250, self._heartbeat)

    # -- overlay window ----------------------------------------------------- #
    def _create_window(self, monitor):
        win = tk.Toplevel(self.root)
        win.overrideredirect(True)  # no title bar / borders
        win.attributes("-topmost", True)

        if IS_WINDOWS:
            bg = WIN_KEY_COLOUR
            win.configure(bg=bg)
            win.attributes("-transparentcolor", bg)
        elif IS_MAC:
            bg = "systemTransparent"
            win.configure(bg=bg)
            try:
                win.attributes("-transparent", True)
            except tk.TclError:
                bg = FALLBACK_BG
                win.configure(bg=bg)
        else:
            bg = FALLBACK_BG
            win.configure(bg=bg)
            try:
                win.attributes("-type", "splash")  # hint: no taskbar entry
            except tk.TclError:
                pass

        sx, sy, sw, sh = monitor
        x = sx + (sw - self.w) // 2
        y = sy + (sh - self.h) // 2
        win.geometry(f"{self.w}x{self.h}+{x}+{y}")

        canvas = tk.Canvas(
            win, width=self.w, height=self.h, bg=bg, highlightthickness=0, bd=0
        )
        canvas.pack(fill="both", expand=True)

        win.attributes("-alpha", 0.0)
        win.update_idletasks()
        make_click_through_windows(win)
        return win, canvas

    def show(self):
        # Schedule the next reminder first so timing stays regular.
        self.root.after(self.interval_ms, self.show)
        if self.overlays:  # previous reminder still animating
            return
        # Re-detect each time so plugging/unplugging monitors is picked up.
        for monitor in monitor_geometries(self.root):
            try:
                self.overlays.append(self._create_window(monitor))
            except tk.TclError:
                pass
        if self.overlays:
            self._animate(0)

    def _finish(self):
        for win, _ in self.overlays:
            try:
                win.destroy()
            except tk.TclError:
                pass
        self.overlays = []

    # -- animation ---------------------------------------------------------- #
    def _animate(self, elapsed_ms: int):
        if not self.overlays:
            return
        t = elapsed_ms / self.duration_ms
        if t >= 1.0:
            self._finish()
            return

        # Fade in over the first 20 %, out over the last 25 %.
        if t < 0.2:
            alpha = t / 0.2
        elif t > 0.75:
            alpha = (1.0 - t) / 0.25
        else:
            alpha = 1.0

        # One blink centred at t = 0.475: close, then reopen.
        blink_start, blink_end = 0.3, 0.65
        if blink_start <= t <= blink_end:
            p = (t - blink_start) / (blink_end - blink_start)
            openness = abs(math.cos(p * math.pi))  # 1 -> 0 -> 1
        else:
            openness = 1.0

        try:
            for win, canvas in self.overlays:
                win.attributes("-alpha", self.opacity * max(0.0, min(1.0, alpha)))
                self._draw_eye(canvas, openness)
        except tk.TclError:
            self._finish()
            return
        self.root.after(FRAME_MS, self._animate, elapsed_ms + FRAME_MS)

    def _draw_eye(self, c: tk.Canvas, openness: float):
        c.delete("all")
        cx, cy = self.w / 2, self.h / 2
        half_w = self.w * 0.44
        half_h = self.h * 0.40
        stroke = max(2, int(self.w / 45))
        steps = 40
        outline_pts = almond(cx, cy, half_w, half_h, openness, steps)
        top, bottom = outline_pts[: steps + 1], outline_pts[steps + 1 :]
        is_open = openness > 0.04

        if is_open:
            c.create_polygon(flat(outline_pts), fill=SCLERA, outline="", smooth=True)
            iris_r = half_h * 0.78
            c.create_polygon(
                flat(clipped_circle(cx, cy, iris_r, half_w, half_h, openness)),
                fill=IRIS, outline="",
            )
            c.create_polygon(
                flat(clipped_circle(cx, cy, iris_r * 0.45, half_w, half_h, openness)),
                fill=PUPIL, outline="",
            )
            if openness > 0.6:
                hr = iris_r * 0.18
                hx, hy = cx + iris_r * 0.35, cy - iris_r * 0.35
                c.create_oval(hx - hr, hy - hr, hx + hr, hy + hr, fill=HIGHLIGHT, outline="")

        # Upper lid is always drawn (it's the closed eye); lower lid when open.
        c.create_line(flat(top), fill=OUTLINE, width=stroke, smooth=True, capstyle="round")
        if is_open:
            c.create_line(flat(bottom), fill=OUTLINE, width=stroke, smooth=True, capstyle="round")

        # Eyelashes along the upper lid.
        for i in range(8, steps - 7, 6):  # 5 lashes, symmetric
            x, y = top[i]
            dx = (x - cx) / half_w
            length = self.h * 0.12
            c.create_line(
                x, y, x + dx * length * 0.6, y - length,
                fill=OUTLINE, width=stroke, capstyle="round",
            )


# --------------------------------------------------------------------------- #
def parse_args(argv=None):
    p = argparse.ArgumentParser(
        prog="blinkr", description="Shows a semi-transparent eye to remind you to blink."
    )
    p.add_argument("-i", "--interval", type=float, default=5.0,
                   help="seconds between reminders (default: 5)")
    p.add_argument("-d", "--duration", type=float, default=1.2,
                   help="seconds each reminder is visible (default: 1.2)")
    p.add_argument("-o", "--opacity", type=float, default=0.6,
                   help="peak opacity from 0.05 to 1.0 (default: 0.6)")
    p.add_argument("-s", "--size", type=int, default=160,
                   help="eye width in pixels at 100%% scaling (default: 160)")
    p.add_argument("-V", "--version", action="version", version=f"%(prog)s {__version__}")
    return p.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    if args.duration >= args.interval:
        args.duration = max(0.3, args.interval * 0.8)
    try:
        app = Blinkr(args.interval, args.duration, args.opacity, args.size)
    except tk.TclError as exc:
        sys.exit(f"blinkr: could not open a display: {exc}")
    app.run()


if __name__ == "__main__":
    main()
