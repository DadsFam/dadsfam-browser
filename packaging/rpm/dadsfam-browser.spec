%global debug_package %{nil}
%global __brp_mangle_shebangs_exclude_from ^/usr/share/dadsfam-browser/

Name:           dadsfam-browser
Version:        %{?dfb_version}%{!?dfb_version:2.1.0}
Release:        1
Summary:        Fast, private and secure web browser by DadsFam
License:        MPL-2.0
URL:            https://www.dadsfam.co.za
Source0:        %{name}-%{version}.tar.gz
ExclusiveArch:  x86_64

BuildRequires:  gcc
BuildRequires:  python3
BuildRequires:  librsvg2-tools
Requires:       alsa-lib
Requires:       bash
Requires:       coreutils
Requires:       curl
Requires:       findutils
Requires:       gawk
Requires:       gnupg2
Requires:       grep
Requires:       openssl
Requires:       gtk3
Requires:       polkit
Requires:       sed
Requires:       systemd
Requires:       util-linux
Requires:       xz
Recommends:     zenity

%description
DadsFam Browser is a calm web browser for the whole family. Adverts, trackers and
scam sites are blocked from the first click, and it keeps itself up to date.

It is built on Mozilla's open source browser engine, which is downloaded from
Mozilla and must pass Mozilla's signature and checksum checks before it is used.
DadsFam is not part of, or endorsed by, Mozilla.

%prep
%setup -q

%build
./packaging/stage.sh stage build

%install
mkdir -p %{buildroot}
cp -a stage/. %{buildroot}/

%post
systemctl daemon-reload >/dev/null 2>&1 || :
if [ -x /usr/sbin/restorecon ]; then /usr/sbin/restorecon -R /opt/dadsfam-browser /usr/libexec/dadsfam-browser >/dev/null 2>&1 || :; fi
# an update that is running now started with the old version: let the new one do it
systemctl stop dadsfam-browser-update.service >/dev/null 2>&1 || :
systemctl reset-failed dadsfam-browser-update.service >/dev/null 2>&1 || :
systemctl enable dadsfam-browser-update.timer >/dev/null 2>&1 || :
systemctl start dadsfam-browser-update.timer >/dev/null 2>&1 || :
if [ -e /opt/dadsfam-browser/engine ] || [ -e /opt/dadsfam-browser/engine.old ]; then
  /usr/libexec/dadsfam-browser/update-engine --relayer >/dev/null 2>&1 || :
fi
systemctl start --no-block dadsfam-browser-update.service >/dev/null 2>&1 || :
touch --no-create /usr/share/icons/hicolor >/dev/null 2>&1 || :
gtk-update-icon-cache -q /usr/share/icons/hicolor >/dev/null 2>&1 || :
update-desktop-database -q /usr/share/applications >/dev/null 2>&1 || :

%preun
if [ "$1" = 0 ]; then
  systemctl disable --now dadsfam-browser-update.timer >/dev/null 2>&1 || :
  systemctl stop dadsfam-browser-update.service >/dev/null 2>&1 || :
fi

%postun
systemctl daemon-reload >/dev/null 2>&1 || :
if [ "$1" = 0 ]; then
  # the engine is downloaded, so no package owns it. People's own profiles stay where they are.
  rm -rf --one-file-system /opt/dadsfam-browser || :
  gtk-update-icon-cache -q /usr/share/icons/hicolor >/dev/null 2>&1 || :
  update-desktop-database -q /usr/share/applications >/dev/null 2>&1 || :
fi

%files
%license LICENSE NOTICE.txt
%doc README.md
%dir /opt/dadsfam-browser
/usr/bin/dadsfam-browser
/usr/libexec/dadsfam-browser/
/usr/lib/systemd/system/dadsfam-browser-update.service
/usr/lib/systemd/system/dadsfam-browser-update.timer
/usr/lib/systemd/system/dadsfam-browser-check@.service
/usr/share/applications/dadsfam-browser.desktop
/usr/share/dadsfam-browser/
/usr/share/icons/hicolor/*/apps/dadsfam-browser.*
/usr/share/metainfo/za.co.dadsfam.browser.metainfo.xml
/usr/share/polkit-1/actions/za.co.dadsfam.browser.policy

%changelog
* Sun Dec 20 2026 DadsFam - 2.1.0-1
- The Downloads and Home buttons on the rail work again, also with the keyboard
- DadsFam Browser updates itself from its GitHub page, after checking DadsFam's signature, with the system's password window
- Menus, Settings, the About window and Help speak DadsFam: sentence case, our help page, no Mozilla VPN, email masks,
  link previews or sign-in prompts
* Wed Dec 16 2026 DadsFam - 2.0.0-1
- A window, menu, icons and pages of our own
- Safer updates: every engine is started once before it is used, downloads go on where they stopped,
  an open browser is never disturbed
- Engine updates work again on computers where the newer tar refused to run in the update service
