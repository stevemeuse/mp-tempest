# MP Tempest: User Guide

MP Tempest shows the weather from a Tempest weather station in a narrow, upright window.
It hears the station's hub directly on your network. There is nothing to log in to, and
it works without an internet connection. Away from home, it can get your station from
Tempest's servers instead: see [Online](#online).

## Getting started

Start MP Tempest on a computer on the same network as the hub. Wind appears within a few
seconds. Temperature, humidity and rain follow within a minute, because the station
reports those once a minute.

If the window stays at **Not connected**:

- The hub and the computer must be on the same network. Broadcasts don't cross routers,
  and a guest Wi-Fi network is usually separate too.
- A firewall may be blocking UDP port 50222. On Ubuntu and Mint:
  `sudo ufw allow 50222/udp`. On Fedora: `sudo firewall-cmd --permanent --add-port=50222/udp`,
  then `sudo firewall-cmd --reload`.

## What it shows

| Reading | Meaning |
|---|---|
| Outside | Temperature, updated once a minute |
| Humidity | Relative humidity, updated once a minute |
| Pressure | Barometric pressure, updated once a minute (Full layout only) |
| Rain today | Rain since midnight |
| Rain rate | Rain per hour, from the last minute's rain |
| Wind | Wind speed now, updated every 3 seconds |
| Peak gust | The highest gust since midnight |
| Compass rose | Where the wind is coming from now |

The compass arrow sits at the direction the wind comes **from** and points the way it
blows. With the arrow at the top, it's a north wind. The middle shows the same thing as a
compass point and in degrees, or **Calm** when there's no wind.

Grey values are the last ones heard before the station went quiet.

### Pressure

The station measures the pressure where it stands. Weather reports and the Tempest app adjust
theirs to sea level, so they read higher, by about 1 inch (34 hPa) for every 1000 feet (300 m). To
see the same figure, enter the **Station elevation** in Setup: the height of the ground above sea
level plus the station's height above the ground.

### Rain today and Peak gust

The hub sends only the rain since its last report, not a daily total, so MP Tempest adds it
up. The total is kept when you quit and start again on the same day, but **rain that falls
while MP Tempest isn't running is not counted**. The same goes for gusts. The Tempest app's
daily figures can therefore be higher.

## Menus

### Main

- **Setup…** (Ctrl+,): see below.
- **Reconnect** (Ctrl+Shift+R): start listening again.
- **Minimize to tray** (Ctrl+M): see [The tray icon](#the-tray-icon).
- **Quit** (Ctrl+Q).

### View

- **Full** (Ctrl+Shift+1): everything.
- **Compact** (Ctrl+Shift+2): a smaller window without the pressure, rain rate and status bar. The dot
  beside the temperature is green while the station is being heard, and red when it isn't.
- **Always on top**: keep the window above the others.
- **Theme**: System, Light or Dark, for the menus, dialogs and title bar.

Each layout remembers its own size. Make the window narrow and the labels move above their
values, so it can be narrower still. Right-clicking the window offers the layouts, Always on
top and Setup.

### The tray icon

While MP Tempest runs, the temperature is in the system tray, in the desktop's panel. The number is
grey when the station isn't being heard. Click it to hide the window, and again to bring it back.
Right-click it for the other readings and Quit. (On macOS, a click opens that menu, which can also
show and hide the window.)

The window's minimize button and **Main ▸ Minimize to tray** hide the window too, from the screen
and the taskbar. While it's hidden, MP Tempest keeps listening, and keeps counting rain and gusts.

To start with the window hidden every time, turn on **Start minimized to the tray** in Setup. With **Start at
login** as well, the temperature is in the panel whenever you log in. Closing the window
still quits.

GNOME has no tray unless you add an extension such as *AppIndicator Support*. Without a tray, the
window is minimized as usual instead.

### Help

- **User guide** (F1): this guide.
- **Check for updates…**: ask GitHub whether there is a newer version.
- **About MP Tempest**: the version and licence.

## Setup

- **Source**: *This network (the hub)*, the normal choice, or *Online (tempestwx.com)*: see
  [Online](#online).

For *This network*:

- **Station**: normally *The first one heard*. If there are two stations on your network,
  choose yours by the serial number on the station. Every station heard since start-up is
  listed.
- **UDP port**: 50222, where every hub sends. There's normally no reason to change it.

For *Online*:

- **Station ID**: the number at the end of your station's address on tempestwx.com.
- **Token**: your personal access token (see below).

For both:

- **Station elevation**: adjusts the pressure to sea level; at 0 it isn't adjusted. In feet or
  metres, following Units.
- **Units**: US (°F, mph, inches) or Metric (°C, km/h, mm).
- **Theme**: the same as View ▸ Theme.
- **Minimize button hides to the tray**: on unless you turn it off; then the button leaves the window
  on the taskbar, and only Main ▸ Minimize to tray uses the tray. (On Wayland desktops the button
  may always do that.)
- **Start at login**: start with your desktop. This is the same switch as the *MP Tempest* entry in
  the desktop's Startup Applications. (Linux only.)
- **Start minimized to the tray**: start as the tray icon, without the window.
- **Check GitHub for a newer version once a day**.

## Online

With **Source** set to *Online* in Setup, MP Tempest gets your station's reports from Tempest's
servers over the internet, so it works anywhere. They come as often as from the hub: the wind
every 3 seconds, the rest once a minute.

Tempest's servers need a **personal access token**: sign in at tempestwx.com, go to
**Settings ▸ Data Authorizations ▸ Create Token**, and paste the token into Setup. A token reads
only the stations of the account that made it, so this works for your own station, not for
someone else's. MP Tempest keeps the token in the system keyring (GNOME Keyring, KWallet). With
no keyring it is kept until you quit, and you are asked for it again next time.

If the status bar says so, online also needs `python3-pyqt6.qtwebsockets`:
`sudo apt install python3-pyqt6.qtwebsockets`.

As with the hub, today's rain and peak gust count only while MP Tempest is running.

## Two stations at once

`mp-tempest --profile cabin` runs a second copy with its own settings. Choose the other
station in its Setup. Its window title ends with `[cabin]`.
