Name:           mp-tempest
Version:        0.0.3
Release:        1%{?dist}
Summary:        Desktop display for a Tempest weather station
License:        GPL-3.0-or-later
URL:            https://github.com/stevemeuse/mp-tempest
Source0:        %{url}/archive/v%{version}/%{name}-%{version}.tar.gz
BuildArch:      noarch
Packager:       Steve Meuse (N1JFU) <stevemeuse@users.noreply.github.com>

BuildRequires:  make
BuildRequires:  python3
Requires:       python3
%if 0%{?suse_version}
Requires:       python3-PyQt6
%else
Requires:       python3-pyqt6
%endif
# Online reports: the token in the keyring (QtWebSockets comes with Fedora's python3-pyqt6)
Recommends:     python3-keyring

%description
MP Tempest shows the outside temperature, humidity, rain, wind speed, peak
gust and wind direction from a Tempest weather station in a narrow, upright
window. It listens for the packets the station's hub broadcasts on the local
network, so it needs no account and no internet connection.

%prep
%autosetup

%build
# Nothing to build: pure Python.

%install
make install DESTDIR=%{buildroot} PREFIX=%{_prefix} PYTHON=%{__python3}
%if %{defined py_byte_compile}
%py_byte_compile %{__python3} %{buildroot}%{_datadir}/%{name}
%endif

%files
%license LICENSE
%doc README.md
%{_bindir}/%{name}
%{_datadir}/%{name}/
%{_datadir}/applications/%{name}.desktop
%{_datadir}/icons/hicolor/scalable/apps/%{name}.svg
%{_datadir}/metainfo/%{name}.metainfo.xml
%{_mandir}/man1/%{name}.1*

%changelog
* Tue Dec 29 2026 Steve Meuse (N1JFU) <stevemeuse@users.noreply.github.com> - 0.0.3-1
- Online reports (Setup > Source > Online): your station from Tempest's servers, wherever you are, as often as from the hub. Needs a personal access token from tempestwx.com (Settings > Data Authorizations), kept in the system keyring
- Online needs python3-pyqt6.qtwebsockets on Debian, Ubuntu and Raspberry Pi OS (recommended by the package); listening on the local network works without it
- Setup no longer cuts off the end of its notes

* Mon Dec 28 2026 Steve Meuse (N1JFU) <stevemeuse@users.noreply.github.com> - 0.0.2-1
- The tray icon now stays in the tray the whole time MP Tempest runs, not only while the window is hidden.
- Click the tray icon to hide the window, and again to bring it back. Its right-click menu has Hide window / Show window too.

* Mon Dec 28 2026 Steve Meuse (N1JFU) <stevemeuse@users.noreply.github.com> - 0.0.1-1
- First release: a narrow, upright window with the outside temperature, humidity, rain, wind and peak gust from a Tempest weather station, and a compass rose for the wind direction.
- Listens to the station's hub directly on the local network: no account, no internet connection.
- Rain and peak gust since midnight are kept when the program restarts.
- US or metric units (Main > Setup), and a smaller Compact layout (View > Compact).
- Main > Minimize to tray (Ctrl+M) leaves just the temperature in the system tray; Setup can start it that way.
- Main > Setup > Start at login starts it with your desktop.
- The window's minimize button also hides it to the tray, off the taskbar; Setup can turn that off.
- Barometric pressure in the Full layout; set the station's elevation in Setup to adjust it to sea level.
