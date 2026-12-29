# MP Tempest

Qt display for a Tempest weather station, fed by its hub's UDP broadcasts. Part of the MP
series: **follow `docs/MP-STYLE.md`** for look, menus, shortcuts, settings, tests, packaging
and release. This file only adds what is specific to this repo.

## Commands

- Run from source: `./mp-tempest` or `make run`
- Without a station: `python3 -m tests.fake_hub` and `./mp-tempest --profile fake --port 50333`
- Tests: `make test`; lint: `make lint`; README images: `make screenshots` (re-run after a
  visible UI change)
- Packages: `make deb`, `make rpm` (output in `dist/`). Windows zip and Apple Silicon `.dmg`:
  CI only, optional for a release (`.github/workflows/bundles.yml`, `backfill.yml`)

## Layout

- `station.py`: `parse_packet` / `parse_message` (pure; trust nothing in a packet), `Source`
  (picks a station, notices silence; the signals the window uses) and `Station(Source)`
  (QUdpSocket, retries the port)
- `online.py`: `OnlineStation(Source)`, the same reports from Tempest's servers: REST
  `/stations/{id}` for the device, then the WebSocket. Token in the keyring (`credentials.py`)
- `today.py`: `Today`, rain and peak gust since local midnight (no Qt)
- `units.py`: metric values to text (no Qt); everything is stored in metric
- `widgets.py`: `CompassRose`, `ElidedLabel`, `TemperatureHud`, `StackingBox` (label above the
  value when `MainWindow._fit_width` finds the window too narrow)
- `tray.py`: the tray icon, there while the app runs; a click shows or hides the window; painted, so it needs no SVG plugin
- `minimized.py`: tells a real minimize from a workspace switch or Show Desktop on X11, where Qt
  reports all three alike (checked under Muffin in Xephyr)
- `autostart.py`: Start at login; the file in `~/.config/autostart` is the state, there is no setting
- `app.py`, `setup_dialog.py`, `settings.py`: the GUI

## Specific to this app

- `theme.py`, `style.py`, `settings_base.py`, `helpmenu.py`, `updates.py`, `credentials.py`, `ruff.toml`,
  `docs/MP-STYLE.md` and `tests/test_vendored.py` are vendored from `../mp-common`: never
  edit them here. Change mp-common, then `make sync-common`.
- Named "MP Tempest" (`mp-tempest`, package `tempest`), like MP Chat an exception to the
  two-noun rule.
- `main()` turns off quit-on-last-window-closed (a dialog closed while in the tray would end the
  app); the main window's `closed` signal ends it instead.
- It only listens, so there is `--port` but no `--host`.
- Source (Setup) is `local` by default or `online`. Online needs a personal access token: the
  API answers 401 to everything without one, and a token reads only its own account's stations.
  QtWebSockets is imported lazily: it's a separate Debian package (a Recommends), and local
  mode must work without it. Its tests skip without it; pip's PyQt6 has it.
- Rain: UDP has no daily total. `Today` adds up `obs_st` field 12, once per report time, and
  is saved whenever it changes, not only on closing.
- "Peak gust" is today's highest, at the user's request, and includes `rapid_wind` speeds so
  that Wind never reads higher than Peak gust.
- The window is narrow: `bundles.yml` accepts a 200 px wide window (300 in the other apps),
  and the status-bar message is elided so it can't widen the window.
