# Building a PocketBeam RPM Package

PocketBeam can be packaged for Fedora, RHEL, Rocky Linux, AlmaLinux, openSUSE,
and other RPM-based distributions.

## Prerequisites

```bash
sudo dnf install -y rpm-build rpmdevtools python3
```

Set up an RPM build tree:

```bash
rpmdev-setuptree
```

For repeatable builds, use the container workflow in
[PACKAGING_CONTAINERS.md](PACKAGING_CONTAINERS.md).

## 1. Create the source archive

The repository includes a host-side build script:

```bash
./packaging/build-rpm.sh 1.0.0
```

The script requires `rpmbuild` and creates one or more versioned RPM files
under `dist/`, plus `.sha256` files beside them.

Set `POCKETBEAM_RPM_TOPDIR` to override the default `$HOME/rpmbuild` directory.

The manual form is:

Build from the repository parent:

```bash
VERSION=1.0.0
rm -rf /tmp/pocketbeam
cp -a /src /tmp/pocketbeam
tar \
  --exclude=.git \
  --exclude=.venv \
  --exclude=storage \
  --exclude=uploads \
  --exclude=dist \
  --exclude='__pycache__' \
  -czf "$HOME/rpmbuild/SOURCES/pocketbeam-${VERSION}.tar.gz" \
  -C /tmp pocketbeam
```

## 2. Create the spec file

```bash
cat > "$HOME/rpmbuild/SPECS/pocketbeam.spec" <<'EOF'
Name:           pocketbeam
Version:        1.0.0
Release:        1%{?dist}
Summary:        Private local-network file sharing
License:        GPL-3.0-or-later
URL:            https://github.com/kvnsai/pocketbeam
Source0:        %{name}-%{version}.tar.gz
BuildArch:      noarch

Requires:       python3 >= 3.11
Requires:       python3-virtualenv

%description
PocketBeam shares files directly between devices connected to the same trusted
Wi-Fi or local network.

%prep
%autosetup -n pocketbeam

%install
install -d %{buildroot}/opt/pocketbeam
install -d %{buildroot}/usr/bin
install -d %{buildroot}/var/lib/pocketbeam/storage

cp -a server frontend requirements.txt %{buildroot}/opt/pocketbeam/

cat > %{buildroot}/usr/bin/pocketbeam <<'SCRIPT'
#!/usr/bin/env bash
set -euo pipefail
export WIFI_SHARE_STORAGE="${WIFI_SHARE_STORAGE:-/var/lib/pocketbeam/storage}"
cd /opt/pocketbeam
exec /opt/pocketbeam/venv/bin/python -m server.main "$@"
SCRIPT
chmod 0755 %{buildroot}/usr/bin/pocketbeam

%post
python3 -m venv /opt/pocketbeam/venv
/opt/pocketbeam/venv/bin/python -m pip install --disable-pip-version-check \
  -r /opt/pocketbeam/requirements.txt

%preun
if [ "$1" -eq 0 ]; then
  rm -rf /opt/pocketbeam/venv
fi

%files
%dir /opt/pocketbeam
/opt/pocketbeam/server
/opt/pocketbeam/frontend
/opt/pocketbeam/requirements.txt
/usr/bin/pocketbeam
%dir /var/lib/pocketbeam
%dir /var/lib/pocketbeam/storage

%changelog
* Thu Dec 25 2026 PocketBeam Maintainers <noreply@example.invalid> - 1.0.0-1
- Initial RPM package
EOF
```

Before release, replace the maintainer email, package license, date, and version
with accurate project metadata.

## 3. Install build dependencies and build

```bash
sudo dnf builddep "$HOME/rpmbuild/SPECS/pocketbeam.spec"
rpmbuild -ba "$HOME/rpmbuild/SPECS/pocketbeam.spec"
```

The resulting RPM is normally:

```text
~/rpmbuild/RPMS/noarch/pocketbeam-1.0.0-1.noarch.rpm
```

## 4. Inspect and test

```bash
rpm -qip "$HOME"/rpmbuild/RPMS/noarch/pocketbeam-*.rpm
rpm -qlp "$HOME"/rpmbuild/RPMS/noarch/pocketbeam-*.rpm
rpm -Vp "$HOME"/rpmbuild/RPMS/noarch/pocketbeam-*.rpm

sudo dnf install "$HOME"/rpmbuild/RPMS/noarch/pocketbeam-*.rpm
pocketbeam --help
pocketbeam --port 9000
```

Uninstall:

```bash
sudo dnf remove pocketbeam
```

The package should preserve `/var/lib/pocketbeam/storage`. Remove it only after
backing up or confirming users no longer need the shared files.

## Packaging notes

Package Python dependencies in the virtual environment at install time in this
simple initial package. Production repositories generally prefer distribution
Python RPMs and a fully native dependency list. If internet access is
unavailable during RPM installation, the post-install step cannot download
dependencies and must be replaced with vendored wheels or native RPM
dependencies.
