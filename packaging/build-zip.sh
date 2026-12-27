#!/usr/bin/env bash

set -euo pipefail

if [[ $# -ne 1 ]]; then
  echo "Usage: $0 <version>" >&2
  exit 2
fi

VERSION="$1"
if [[ ! "$VERSION" =~ ^[0-9][0-9A-Za-z.+~-]*$ ]]; then
  echo "Invalid version: $VERSION" >&2
  exit 2
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
DIST_DIR="$ROOT_DIR/dist"
TEMP_DIR="$(mktemp -d)"
STAGING_DIR="$TEMP_DIR/pocketbeam"
ARCHIVE_NAME="pocketbeam-${VERSION}-installer.zip"
CHECKSUM_NAME="${ARCHIVE_NAME}.sha256"

cleanup() {
  rm -rf "$TEMP_DIR"
}
trap cleanup EXIT

mkdir -p "$DIST_DIR" "$STAGING_DIR"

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
  tar -C "$STAGING_DIR" -xf -

if [[ -f "$STAGING_DIR/packaging/build-zip.sh" ]]; then
  chmod +x "$STAGING_DIR/install.sh" "$STAGING_DIR/uninstall.sh"
  chmod +x "$STAGING_DIR/packaging/build-zip.sh" \
    "$STAGING_DIR/packaging/build-deb.sh" \
    "$STAGING_DIR/packaging/build-rpm.sh"
fi

rm -f "$DIST_DIR/$ARCHIVE_NAME" "$DIST_DIR/$CHECKSUM_NAME"

(
  cd "$TEMP_DIR"
  zip -qr "$DIST_DIR/$ARCHIVE_NAME" pocketbeam
)

(
  cd "$DIST_DIR"
  sha256sum "$ARCHIVE_NAME" > "$CHECKSUM_NAME"
)

echo "Created $DIST_DIR/$ARCHIVE_NAME"
echo "Created $DIST_DIR/$CHECKSUM_NAME"
