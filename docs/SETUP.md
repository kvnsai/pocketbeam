# Local Development Setup

## Requirements

- Python 3.11 or newer
- A POSIX shell on Linux or macOS
- Node.js for the optional JavaScript syntax check
- Two devices on the same LAN for a full transfer test

## Create the environment

From the repository root:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Activate it again in every new terminal:

```bash
source .venv/bin/activate
```

## Start PocketBeam

```bash
python -m server.main
```

To avoid the default port:

```bash
python -m server.main --port 9000
```

The terminal prints:

- The loopback server dashboard URL.
- The LAN client URL.
- The pairing token.

## First development smoke test

1. Open the loopback dashboard in a browser.
2. Confirm the QR code and pairing token appear.
3. Upload a small file from the server page.
4. Open the LAN URL from another browser/device.
5. Scan the QR or enter the token.
6. Confirm the file is visible and downloadable.
7. Upload a second file from the client.
8. Confirm both server and client lists update.
9. Select files and test bulk ZIP download and delete.
10. Stop the client session from the server dashboard.

## Use isolated storage

Avoid modifying the repository's normal storage during development:

```bash
mkdir -p /tmp/pocketbeam-dev-storage
WIFI_SHARE_STORAGE=/tmp/pocketbeam-dev-storage \
python -m server.main --port 9000
```

## Common setup problems

### `ModuleNotFoundError`

The virtual environment may not be active:

```bash
source .venv/bin/activate
pip install -r requirements.txt
```

### Client device cannot connect

- Confirm both devices are on the same LAN.
- Use the LAN URL printed by PocketBeam, not `127.0.0.1`.
- Allow the selected TCP port through the server firewall.
- Confirm guest Wi-Fi does not block device-to-device traffic.

### Port already in use

```bash
python -m server.main --port 9000
```

### QR contains the wrong port

Start from the module CLI rather than invoking Uvicorn directly. The parsed port
is placed on `app.state.port`, which is used for status and QR URLs.

Next: [ARCHITECTURE.md](ARCHITECTURE.md).
