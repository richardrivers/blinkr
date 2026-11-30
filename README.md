# Blinkr 👁

A tiny, open source reminder to **blink**.

When we stare at screens we blink far less often than normal, which leads to
dry, tired eyes. Blinkr gently fades a semi-transparent eye into the centre of
every monitor every 5 seconds. The eye blinks once and fades away, nudging
you to blink with it.

- Single Python file, **no third-party dependencies** (uses the built-in `tkinter`)
- Runs on **Linux, macOS and Windows**
- Doesn't steal focus; on Windows clicks pass straight through the eye
- Configurable interval, duration, opacity and size

## Requirements

Python 3.8+ with Tk support.

| OS      | Notes |
|---------|-------|
| Windows | The python.org installer includes Tk. |
| macOS   | The python.org installer includes Tk. With Homebrew: `brew install python-tk` |
| Linux   | Install your distro's Tk package, e.g. `sudo apt install python3-tk` (Debian/Ubuntu), `sudo dnf install python3-tkinter` (Fedora), `sudo pacman -S tk` (Arch) |

## Run it

```sh
python3 blinkr.py
```

Or install it as a command:

```sh
pip install .        # or: pipx install .
blinkr
```

On Windows, use `pythonw blinkr.py` to run it without a console window.

Stop it with **Ctrl+C** in the terminal, or end the `blinkr` / `python` process.

## Options

```
blinkr [-i SECONDS] [-d SECONDS] [-o OPACITY] [-s PIXELS]

  -i, --interval   seconds between reminders       (default: 5)
  -d, --duration   seconds each reminder is shown  (default: 1.2)
  -o, --opacity    peak opacity, 0.05 – 1.0        (default: 0.6)
  -s, --size       eye width in px at 100% scale   (default: 160)
```

Example — a subtler reminder every 10 seconds:

```sh
blinkr --interval 10 --opacity 0.35
```

## Start automatically at login

- **Windows:** press `Win+R`, run `shell:startup`, and add a shortcut to
  `pythonw.exe C:\path\to\blinkr.py`.
- **macOS:** System Settings → General → Login Items, add a small script that runs `blinkr`.
- **Linux:** copy `blinkr.desktop` into `~/.config/autostart/` (edit the
  `Exec=` line if `blinkr` isn't on your `PATH`).

## Platform notes

- **Windows / macOS:** only the eye is drawn; the background is fully transparent.
- **Linux:** Tk can't do per-pixel transparency, so the eye sits on a small
  dark, semi-transparent rectangle. On Wayland desktops Blinkr runs through
  XWayland; centring and always-on-top work on GNOME and KDE.
- **Multi-monitor:** an eye appears in the centre of every connected display.
  Monitors are detected with `xrandr` on Linux, the Win32 API on Windows and
  `osascript` on macOS, and re-checked before each reminder so hot-plugged
  screens are picked up.

## How it works

A hidden Tk root runs a timer. Each tick creates a borderless, always-on-top
window centred on each monitor, animates its opacity (fade in → blink →
fade out) at ~60 fps on a canvas, then destroys it.

## License

MIT — see [LICENSE](LICENSE).
