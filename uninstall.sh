#!/usr/bin/env bash

set -euo pipefail

INSTALL_DIR="${POCKETBEAM_INSTALL_DIR:-${XDG_DATA_HOME:-$HOME/.local/share}/pocketbeam}"
BIN_DIR="${POCKETBEAM_BIN_DIR:-$HOME/.local/bin}"
DATA_DIR="${POCKETBEAM_DATA_DIR:-$INSTALL_DIR/data}"
COMMAND_PATH="$BIN_DIR/pocketbeam"
REMOVE_DATA=false

case "$INSTALL_DIR" in
  ""|"/"|"$HOME")
    echo "Unsafe PocketBeam installation directory: $INSTALL_DIR" >&2
    exit 1
    ;;
esac

usage() {
  cat <<EOF
Usage: ./uninstall.sh [--remove-data] [--help]

Remove PocketBeam while preserving shared files by default.

Options:
  --remove-data  Also permanently remove: $DATA_DIR
  -h, --help     Show this help message
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --remove-data)
      REMOVE_DATA=true
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
  shift
done

rm -f "$COMMAND_PATH"
rm -rf "$INSTALL_DIR/server" "$INSTALL_DIR/frontend" "$INSTALL_DIR/venv"
rm -f "$INSTALL_DIR/requirements.txt" "$INSTALL_DIR/uninstall.sh"

if "$REMOVE_DATA"; then
  case "$DATA_DIR" in
    ""|"/"|"$HOME"|"$INSTALL_DIR")
      echo "Unsafe PocketBeam data directory: $DATA_DIR" >&2
      exit 1
      ;;
  esac
  rm -rf "$DATA_DIR"
else
  echo "Shared data was preserved at: $DATA_DIR"
fi

rmdir "$INSTALL_DIR" 2>/dev/null || true
echo "PocketBeam has been uninstalled."
