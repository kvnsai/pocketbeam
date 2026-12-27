#!/usr/bin/env bash

set -euo pipefail

SOURCE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
INSTALL_DIR="${POCKETBEAM_INSTALL_DIR:-${XDG_DATA_HOME:-$HOME/.local/share}/pocketbeam}"
BIN_DIR="${POCKETBEAM_BIN_DIR:-$HOME/.local/bin}"
DATA_DIR="${POCKETBEAM_DATA_DIR:-$INSTALL_DIR/data}"
COMMAND_PATH="$BIN_DIR/pocketbeam"

if [[ -n "${PYTHON:-}" ]]; then
  python_command="$PYTHON"
else
  python_command="$(command -v python3 || true)"
fi

if [[ -z "$python_command" ]]; then
  echo "PocketBeam requires Python 3.11 or newer." >&2
  exit 1
fi

if ! "$python_command" -c \
  'import sys; raise SystemExit(sys.version_info < (3, 11))'; then
  echo "PocketBeam requires Python 3.11 or newer; found $("$python_command" --version 2>&1)." >&2
  exit 1
fi

# Reinstall in-place: remove the previous application, launcher, and virtual
# environment, while preserving shared files and other data.
if [[ -x "$INSTALL_DIR/uninstall.sh" ]]; then
  echo "Removing previous PocketBeam installation..."
  POCKETBEAM_INSTALL_DIR="$INSTALL_DIR" \
  POCKETBEAM_BIN_DIR="$BIN_DIR" \
  POCKETBEAM_DATA_DIR="$DATA_DIR" \
    "$INSTALL_DIR/uninstall.sh"
elif [[ -e "$COMMAND_PATH" || -d "$INSTALL_DIR/server" || -d "$INSTALL_DIR/frontend" || -d "$INSTALL_DIR/venv" ]]; then
  echo "Removing previous PocketBeam files..."
  rm -f "$COMMAND_PATH"
  rm -rf "$INSTALL_DIR/server" "$INSTALL_DIR/frontend" "$INSTALL_DIR/venv"
  rm -f "$INSTALL_DIR/requirements.txt" "$INSTALL_DIR/uninstall.sh"
fi

mkdir -p "$INSTALL_DIR" "$BIN_DIR" "$DATA_DIR/storage"
cp -R "$SOURCE_DIR/server" "$SOURCE_DIR/frontend" "$INSTALL_DIR/"
cp "$SOURCE_DIR/requirements.txt" "$SOURCE_DIR/uninstall.sh" "$INSTALL_DIR/"
chmod +x "$INSTALL_DIR/uninstall.sh"

if ! "$python_command" -m venv "$INSTALL_DIR/venv"; then
  echo "Could not create the virtual environment. Install your system's Python venv package and retry." >&2
  exit 1
fi

"$INSTALL_DIR/venv/bin/python" -m pip install --upgrade --disable-pip-version-check \
  -r "$INSTALL_DIR/requirements.txt"

{
  printf '#!/usr/bin/env bash\n'
  printf 'set -euo pipefail\n\n'
  printf 'INSTALL_DIR=%q\n' "$INSTALL_DIR"
  printf 'DATA_DIR=%q\n' "$DATA_DIR"
  printf 'export WIFI_SHARE_STORAGE="${WIFI_SHARE_STORAGE:-$DATA_DIR/storage}"\n\n'
  printf 'cd "$INSTALL_DIR"\n'
  printf 'exec "$INSTALL_DIR/venv/bin/python" -m server.main "$@"\n'
} > "$COMMAND_PATH"
chmod +x "$COMMAND_PATH"

echo
echo "PocketBeam installed successfully."
echo "Start it with: pocketbeam"
echo "Shared storage: $DATA_DIR/storage"

case ":$PATH:" in
  *":$BIN_DIR:"*) ;;
  *)
    echo
    echo "Add $BIN_DIR to PATH before using the command:"
    echo "  export PATH=\"$BIN_DIR:\$PATH\""
    echo "To make it permanent, add that line to your shell profile."
    ;;
esac
