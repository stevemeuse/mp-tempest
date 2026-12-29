# MP Tempest

A small desktop display for a **Tempest weather station** on Linux: outside temperature,
humidity, pressure, rain, wind speed, peak gust and a compass rose for the wind direction, in a narrow,
upright window. It hears the station's hub directly on the local network, so it needs no
account and no internet connection. Away from home, it can show your station from Tempest's
servers instead.

*Part of the MP series: [MP Rotor Control](https://github.com/stevemeuse/mp-rotor-control), [MP Power Meter](https://github.com/stevemeuse/mp-power-meter),
[MP Rig Display](https://github.com/stevemeuse/mp-rig-display), [MP Chat](https://github.com/stevemeuse/mp-chat). Shared code and style: [mp-common](https://github.com/stevemeuse/mp-common).*

| Full | Compact |
|---|---|
| ![Full layout](images/full.png) | ![Compact layout](images/compact.png) |

## Features

- Live wind speed and direction, every 3 seconds; everything else once a minute, as the
  station sends it
- Rain since midnight and the rain rate; the highest gust since midnight. Both are kept over a
  restart, but count only while MP Tempest is running (see [below](#the-tempest-protocol))
- Barometric pressure, adjusted to sea level once you enter the station's elevation
- US (°F, mph, inches) or metric (°C, km/h, mm) units
- A tray icon shows the temperature; click it to show or hide the window. It can start with
  just the icon, at login if you like
- Full and Compact layouts, each remembering its size; Always on top
- Shares the port, so other Tempest programs on the same computer keep working
- Or, set in Setup, your station from Tempest's servers, wherever you are: as often as from
  the hub, with a personal access token kept in the system keyring

## Install

Packages for Debian / Ubuntu / Mint / Raspberry Pi OS (`.deb`) and Fedora (`.rpm`) are on the
[Releases](https://github.com/stevemeuse/mp-tempest/releases) page:

    sudo apt install ./mp-tempest_*_all.deb
    sudo dnf install ./mp-tempest-*.noarch.rpm

If a firewall is on, allow the hub's packets in: `sudo ufw allow 50222/udp`, or on Fedora
`sudo firewall-cmd --permanent --add-port=50222/udp && sudo firewall-cmd --reload`.

**Windows (trial):** the same page has `mp-tempest-<version>-windows.zip` once the
Windows build has passed. Unzip it anywhere and run `mp-tempest.exe`. It isn't signed, so at the
SmartScreen warning choose *More info*, then *Run anyway*. If Windows Firewall asks, allow it
on private networks.

**macOS, Apple Silicon (trial):** the same page has `mp-tempest-<version>-macos-arm64.dmg`
once the Mac build has passed, for M-series Macs (not Intel). It isn't signed or notarized by
Apple, so macOS blocks the first start:

1. Open the `.dmg` and drag **MP Tempest** into **Applications**.
2. Open MP Tempest. macOS says it couldn't verify the app is free of malware: click
   **Done** (not *Move to Trash*).
3. Open **System Settings ▸ Privacy & Security**, scroll down to **Security**, and click
   **Open Anyway** beside the line about MP Tempest.
4. Confirm with your password or Touch ID, then click **Open**.

Each update needs steps 2–4 again. If macOS asks whether MP Tempest may find devices on your
local network, allow it.

### From source

    sudo apt install python3-pyqt6      # Fedora: python3-pyqt6
    # for online reports: python3-pyqt6.qtwebsockets python3-keyring (Fedora: python3-keyring)
    git clone https://github.com/stevemeuse/mp-tempest
    cd mp-tempest && ./mp-tempest

## Using it

The user guide (Help ▸ User guide, F1, or [docs/USER_GUIDE.md](docs/USER_GUIDE.md)) covers
every menu. Keys:

| Key | Action |
|---|---|
| Ctrl+, | Setup |
| Ctrl+Shift+R | Reconnect |
| Ctrl+M | Minimize to tray |
| Ctrl+Shift+1 / 2 | Full / Compact layout |
| F1 | User guide |
| Ctrl+Q | Quit |

Command line: `--port P` listens on another UDP port for this run only; `--profile NAME` runs a
second copy with its own settings (another station).

### The tray

While MP Tempest runs, the temperature is in the system tray, greyed when the station isn't being
heard. Click it to hide the window, and again to bring it back; right-click it for the other
readings and Quit.

- The window's **minimize button** hides it to the tray, off the screen and the taskbar. Turn off
  *Minimize button hides to the tray* in Setup to have the button minimize to the taskbar as usual;
  **Main ▸ Minimize to tray** (Ctrl+M) always uses the tray. On Wayland the button may always
  minimize to the taskbar.
- On X11, switching workspace or Show Desktop doesn't count as minimizing, so the window stays on
  the taskbar then.
- Hidden, it keeps listening, and keeps counting today's rain and peak gust.
- **Closing the window quits.** It doesn't go to the tray.
- *Start minimized to the tray* (Setup) starts with just the icon; with *Start at login*, the
  temperature is in the panel whenever you log in.
- GNOME has no tray without an extension such as *AppIndicator Support*. With no tray the
  minimize button minimizes as usual, and a start in the tray shows the window after 20 seconds,
  so the program can always be reached.

## The Tempest protocol

A Tempest hub broadcasts JSON to UDP port 50222 on the local network
([WeatherFlow's description](https://weatherflow.github.io/Tempest/api/udp/v171/)). MP Tempest
uses `rapid_wind` (wind now, every 3 seconds) and `obs_st` (the full report, every minute). It
never sends anything.

The packets have no daily totals, only the rain since the previous report. MP Tempest adds
that up from local midnight, so rain that falls while it isn't running is missed, and the
Tempest app's own figure can be higher.

Only the Tempest itself is supported, not the older Air and Sky sensors.

### Online

With Source set to Online in Setup, the reports come from Tempest's servers instead
([API](https://weatherflow.github.io/Tempest/api/)). Every request needs a personal access
token (tempestwx.com ▸ Settings ▸ Data Authorizations ▸ Create Token); without one the servers
refuse everything, and a token reads only its own account's stations. MP Tempest asks the REST
API which Tempest the station has (`/stations/{id}`), then listens on the WebSocket
(`listen_start`, `listen_rapid_start`), which sends the hub's own `rapid_wind` and `obs_st`
arrays, as often. The token is kept in the system keyring (python3-keyring), or for the session
only if there is none.

Online needs PyQt6's QtWebSockets, a separate package on Debian, Ubuntu and Raspberry Pi OS
(`python3-pyqt6.qtwebsockets`); the `.deb` recommends it. Without it, listening on the local
network still works.

## Building

    make install DESTDIR=/tmp/stage PREFIX=/usr    # the recipe both packages use
    make deb                                       # dist/mp-tempest_X.Y.Z_all.deb
    make rpm                                       # dist/mp-tempest-X.Y.Z-1.noarch.rpm

## Test

    make test                      # offscreen, with packets captured from a real station
                                   # (the WebSocket tests need python3-pyqt6.qtwebsockets)
    make lint                      # ruff
    make screenshots               # images/
    python3 -m tests.fake_hub      # made-up weather, for trying it without a station

## Problems

Please report them on [GitHub issues](https://github.com/stevemeuse/mp-tempest/issues).

## License

GNU GPL v3 or later; see [LICENSE](LICENSE). Not affiliated with or endorsed by
WeatherFlow-Tempest, Inc.
