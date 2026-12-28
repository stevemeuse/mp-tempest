# Windows and macOS builds (trial)

MP Tempest is a Linux app first (see `docs/MP-STYLE.md`). This folder bundles it with
PyInstaller for Windows and for Apple Silicon Macs, in CI only (the `windows` and `macos`
jobs in `.github/workflows/bundles.yml`, each running the tests first): nothing here is
used by the Linux packages.

- `mp-tempest.py`: the bundles' entry point (`python -m tempest`).
- `make_icon.py`: renders `data/mp-tempest.svg` to the `.exe` icon (`.ico`) or the `.app`
  icon (a `.png` that PyInstaller turns into `.icns`).

A release attaches each one only if its tests and its bundle both passed (they are
optional: a failure, or GitHub having no Mac free, leaves it out instead of stopping the
release). `backfill.yml` then tries again each night for 14 days, and attaches it to the
release when it builds:

- `mp-tempest-<version>-windows.zip`: unzip it anywhere and run `mp-tempest.exe`. Settings go in
  the registry (`HKCU\Software\mp-tempest`).
- `mp-tempest-<version>-macos-arm64.dmg`: `MP Tempest.app`, ad-hoc signed (Apple Silicon runs
  nothing unsigned) but not signed with a Developer ID or notarized, so Gatekeeper blocks
  the first start (see README). Settings go in `~/Library/Preferences`.

Not tried on real hardware yet: Windows Firewall, and the macOS Local Network permission, may
have to allow the app to hear the hub. On macOS, Qt moves menu
items it recognises (About, Quit, and likely Setup) into the app menu.
