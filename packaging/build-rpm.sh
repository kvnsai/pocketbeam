#!/usr/bin/env bash

set -euo pipefail

if [[ $# -ne 1 ]]; then
  echo "Usage: $0 <version>" >&2
  exit 2
fi

VERSION="$1"
if [[ ! "$VERSION" =~ ^[0-9][0-9A-Za-z._+~]*$ ]]; then
  echo "Invalid RPM version: $VERSION" >&2
  exit 2
fi

if ! command -v rpmbuild >/dev/null 2>&1; then
  echo "rpmbuild is required. Run this script on RPM-based Linux or in the Fedora container." >&2
  exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
DIST_DIR="$ROOT_DIR/dist"
RPM_TOPDIR="${POCKETBEAM_RPM_TOPDIR:-$HOME/rpmbuild}"
SOURCE_DIR="$(mktemp -d)"
SOURCE_NAME="pocketbeam-${VERSION}"

cleanup() {
  rm -rf "$SOURCE_DIR"
}
trap cleanup EXIT

mkdir -p \
  "$DIST_DIR" \
  "$RPM_TOPDIR"/{BUILD,BUILDROOT,RPMS,SOURCES,SPECS,SRPMS}

mkdir -p "$SOURCE_DIR/pocketbeam"
tar \
  --exclude=.git \
  --exclude=.venv \
  --exclude=dist \
  --exclude=storage \
  --exclude=uploads \
  --exclude='__pycache__' \
  -C "$ROOT_DIR" \
  -cf - \
  . |
  tar -C "$SOURCE_DIR/pocketbeam" -xf -

tar \
  -czf "$RPM_TOPDIR/SOURCES/pocketbeam-${VERSION}.tar.gz" \
  -C "$SOURCE_DIR" \
  pocketbeam

cat > "$RPM_TOPDIR/SPECS/pocketbeam.spec" <<EOF
Name:           pocketbeam
Version:        $VERSION
Release:        1%{?dist}
Summary:        Private local-network file sharing
License:        Unknown
URL:            https://github.com/kvnsai/pocketbeam
Source0:        %{name}-%{version}.tar.gz
BuildArch:      noarch

Requires:       python3 >= 3.11
Requires:       python3-pip
Requires:       python3-virtualenv

%description
PocketBeam shares files directly between devices on a trusted Wi-Fi or LAN.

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
export WIFI_SHARE_STORAGE="\${WIFI_SHARE_STORAGE:-/var/lib/pocketbeam/storage}"
cd /opt/pocketbeam
exec /opt/pocketbeam/venv/bin/python -m server.main "\$@"
SCRIPT
chmod 0755 %{buildroot}/usr/bin/pocketbeam

%post
python3 -m venv /opt/pocketbeam/venv
/opt/pocketbeam/venv/bin/python -m pip install --disable-pip-version-check \
  -r /opt/pocketbeam/requirements.txt

%preun
if [ "\$1" -eq 0 ]; then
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
* Thu Dec 26 2026 PocketBeam Maintainers <noreply@example.invalid> - $VERSION-1
- Packaged release $VERSION
EOF

rpmbuild \
  --define "_topdir $RPM_TOPDIR" \
  -bb "$RPM_TOPDIR/SPECS/pocketbeam.spec"

mapfile -t PACKAGES < <(
  find "$RPM_TOPDIR/RPMS" -type f -name "pocketbeam-${VERSION}-*.rpm" -print
)

if [[ ${#PACKAGES[@]} -eq 0 ]]; then
  echo "RPM build completed but no matching package was found." >&2
  exit 1
fi

for package in "${PACKAGES[@]}"; do
  cp -f "$package" "$DIST_DIR/"
done

for package in "$DIST_DIR"/pocketbeam-"${VERSION}"-*.rpm; do
  [[ -f "$package" ]] || continue
  basename="$package"
  sha256sum "$basename" > "${basename}.sha256"
  echo "Created $basename"
  echo "Created ${basename}.sha256"
done
