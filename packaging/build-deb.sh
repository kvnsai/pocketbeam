#!/usr/bin/env bash

set -euo pipefail

if [[ $# -ne 1 ]]; then
  echo "Usage: $0 <version>" >&2
  exit 2
fi

VERSION="$1"
if [[ ! "$VERSION" =~ ^[0-9][0-9A-Za-z.+~-]*$ ]]; then
  echo "Invalid Debian version: $VERSION" >&2
  exit 2
fi

if ! command -v dpkg-deb >/dev/null 2>&1; then
  echo "dpkg-deb is required. Run this script on Debian/Ubuntu or in the Debian container." >&2
  exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
DIST_DIR="$ROOT_DIR/dist"
BUILD_DIR="$(mktemp -d)"
OUTPUT_NAME="pocketbeam_${VERSION}_all.deb"
CHECKSUM_NAME="${OUTPUT_NAME}.sha256"

cleanup() {
  rm -rf "$BUILD_DIR"
}
trap cleanup EXIT

mkdir -p \
  "$DIST_DIR" \
  "$BUILD_DIR/DEBIAN" \
  "$BUILD_DIR/opt/pocketbeam" \
  "$BUILD_DIR/usr/bin" \
  "$BUILD_DIR/var/lib/pocketbeam/storage"

cp -R "$ROOT_DIR/server" "$ROOT_DIR/frontend" "$BUILD_DIR/opt/pocketbeam/"
cp "$ROOT_DIR/requirements.txt" "$BUILD_DIR/opt/pocketbeam/"

cat > "$BUILD_DIR/DEBIAN/control" <<EOF
Package: pocketbeam
Version: $VERSION
Section: net
Priority: optional
Architecture: all
Depends: python3 (>= 3.11), python3-venv, python3-pip
Maintainer: PocketBeam Maintainers <noreply@example.invalid>
Homepage: https://github.com/kvnsai/pocketbeam
Description: Private local-network file sharing
 PocketBeam shares files directly between devices on a trusted Wi-Fi or LAN.
EOF

cat > "$BUILD_DIR/DEBIAN/postinst" <<'EOF'
#!/usr/bin/env bash
set -e

python3 -m venv /opt/pocketbeam/venv
/opt/pocketbeam/venv/bin/python -m pip install --disable-pip-version-check \
  -r /opt/pocketbeam/requirements.txt
mkdir -p /var/lib/pocketbeam/storage
exit 0
EOF
chmod 755 "$BUILD_DIR/DEBIAN/postinst"

cat > "$BUILD_DIR/DEBIAN/prerm" <<'EOF'
#!/usr/bin/env bash
set -e

rm -rf /opt/pocketbeam/venv
exit 0
EOF
chmod 755 "$BUILD_DIR/DEBIAN/prerm"

cat > "$BUILD_DIR/DEBIAN/postrm" <<'EOF'
#!/usr/bin/env bash
set -e

if [[ "${1:-}" == "purge" ]]; then
  rm -rf /var/lib/pocketbeam
fi
exit 0
EOF
chmod 755 "$BUILD_DIR/DEBIAN/postrm"

cat > "$BUILD_DIR/usr/bin/pocketbeam" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail

export WIFI_SHARE_STORAGE="${WIFI_SHARE_STORAGE:-/var/lib/pocketbeam/storage}"
cd /opt/pocketbeam
exec /opt/pocketbeam/venv/bin/python -m server.main "$@"
EOF
chmod 755 "$BUILD_DIR/usr/bin/pocketbeam"

rm -f "$DIST_DIR/$OUTPUT_NAME" "$DIST_DIR/$CHECKSUM_NAME"
dpkg-deb --build --root-owner-group "$BUILD_DIR" "$DIST_DIR/$OUTPUT_NAME"

(
  cd "$DIST_DIR"
  sha256sum "$OUTPUT_NAME" > "$CHECKSUM_NAME"
)

echo "Created $DIST_DIR/$OUTPUT_NAME"
echo "Created $DIST_DIR/$CHECKSUM_NAME"
