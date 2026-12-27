# PocketBeam

PocketBeam is a private, local-network file sharing application. Run it on one
computer, then connect from a phone, tablet, or another computer using only a
browser. Files are transferred directly over the local Wi-Fi/LAN; they are not
uploaded to a cloud service.

Source code and releases: [github.com/kvnsai/pocketbeam](https://github.com/kvnsai/pocketbeam)

## Before you begin

- Use Python 3.11 or newer on Linux or macOS.
- Connect the server computer and client device to the same Wi-Fi/LAN.
- Allow inbound TCP port `8080` through the server computer's private-network
  firewall.
- Use PocketBeam only on a trusted network. Transfers use HTTP, not HTTPS.

## Install

Download PocketBeam from the [GitHub repository](https://github.com/kvnsai/pocketbeam):

```bash
git clone https://github.com/kvnsai/pocketbeam.git
cd pocketbeam
```

Then run the installer:

```bash
chmod +x install.sh
./install.sh
```

The installer:

- Automatically uninstalls any previous PocketBeam installation while preserving shared files.
- Always creates a fresh virtual environment for the reinstalled application.
- Creates a private Python virtual environment.
- Installs PocketBeam and its dependencies.
- Adds the `pocketbeam` command to `~/.local/bin`.
- Stores application files under `~/.local/share/pocketbeam`.
- Creates shared storage at `~/.local/share/pocketbeam/data/storage`.

If the installer says `~/.local/bin` is not in your `PATH`, run the command it
prints and add it to your shell profile for future terminals.

## Start PocketBeam

From any directory, run:

```bash
pocketbeam
```

Keep the terminal open while sharing. Press `Ctrl+C` to stop PocketBeam.

Run on another port:

```bash
pocketbeam --port 9000
```

Show all command options:

```bash
pocketbeam --help
```

The terminal displays:

- A server dashboard URL, normally `http://127.0.0.1:8080`
- A LAN client URL
- The current pairing token

## Connect another device

1. Open `http://127.0.0.1:8080` on the server computer.
2. On the other device, scan the displayed QR code.
3. The client page opens with the pairing token already entered and connects
   automatically.
4. Alternatively, open the LAN URL shown in the terminal and enter the displayed
   token manually.

Only one client can be connected at a time. A pairing token expires after five
minutes, is single-use, and is replaced automatically when needed.

## Share files

### From the client

- Select one or more files and click **Upload files**.
- Large uploads are sent in 8 MB chunks and resume automatically if Wi-Fi drops.
- View, download, or delete shared files from **Available files**.
- Select multiple files with the checkboxes to download them as one ZIP or
  delete them together.
- Click **Disconnect** when finished.

Client folder upload is not supported.

### From the server

The loopback-only dashboard can:

- Upload multiple files directly.
- Use the same chunked/resumable upload flow for large files.
- Select a folder; PocketBeam compresses it with maximum ZIP compression and
  makes the ZIP available to the client.
- View all shared files.
- Download or delete individual files.
- Select multiple files for ZIP download or deletion.
- Stop the active client session.

### Add files outside the browser

Copy files directly into:

```text
~/.local/share/pocketbeam/data/storage
```

PocketBeam detects new files and adds them to the shared list. If a directory is
copied there, PocketBeam compresses it into a ZIP and removes the original
directory after the archive is successfully completed.

Storage is scanned at startup, every 10 seconds, and whenever a file-list
refresh occurs.

## Session behavior

Connected clients send a heartbeat every five seconds. If the client tab closes
or the device disappears, PocketBeam ends the session after approximately 20
seconds and creates a new token and QR code. Either side can also end a session
immediately with its stop/disconnect button.

Uploads are resumable. If a transfer is interrupted, PocketBeam reuses the saved
upload ID, checks which chunks already exist, and sends only missing chunks.
Chunk uploads are also authenticated requests, so active transfers refresh the
session during long uploads.


## Configuration

Set environment variables before starting `pocketbeam`.

| Variable | Default | Purpose |
| --- | --- | --- |
| `WIFI_SHARE_HOST` | `0.0.0.0` | Server bind address |
| `WIFI_SHARE_PORT` | `8080` | Server port |
| `WIFI_SHARE_STORAGE` | Installed data directory | Shared storage path |
| `WIFI_SHARE_UPLOAD_TMP` | storage parent `uploads` dir | Temporary chunk storage path |
| `WIFI_SHARE_UPLOAD_DB` | upload temp `pocketbeam.sqlite3` | Persistent upload metadata database |
| `WIFI_SHARE_CHUNK_BYTES` | `8388608` | Default chunk size in bytes (8 MB) |
| `WIFI_SHARE_UPLOAD_CONCURRENCY` | `1` | Number of parallel chunk workers |
| `WIFI_SHARE_UPLOAD_STALE_SECONDS` | `86400` | Age before incomplete uploads are cleaned |
| `WIFI_SHARE_UPLOAD_CLEANUP_INTERVAL` | `300` | Cleanup scan interval in seconds |
| `WIFI_SHARE_MAX_UPLOAD` | `21474836480` | Per-file/directory upload limit in bytes (20 GB) |
| `WIFI_SHARE_HEARTBEAT_INTERVAL` | `5` | Client heartbeat interval in seconds |
| `WIFI_SHARE_SESSION_TIMEOUT` | `120` | Inactive client timeout in seconds |
| `WIFI_SHARE_STORAGE_SCAN_INTERVAL` | `10` | Automatic storage scan interval in seconds |

Example:

```bash
WIFI_SHARE_PORT=9000 WIFI_SHARE_STORAGE="$HOME/SharedBeam" pocketbeam
```

The `--port` command option takes precedence over `WIFI_SHARE_PORT`.

## Uninstall

From the original project directory, remove PocketBeam but keep shared files:

```bash
./uninstall.sh
```

To remove PocketBeam and its shared data permanently:

```bash
./uninstall.sh --remove-data
```

The installed copy is also available at
`~/.local/share/pocketbeam/uninstall.sh`.

## Troubleshooting

- **The client cannot open the server:** verify both devices are on the same
  network and that port 8080 is allowed through the private-network firewall.
- **The QR opens but pairing fails:** refresh the server dashboard to obtain the
  latest token and scan it again.
- **The command is not found:** ensure `~/.local/bin` is in `PATH`.
- **Files copied into storage do not appear:** click **Refresh**, then wait for
  the next scan cycle. Files still being copied may not be adopted until the
  copy is complete.
- **Directory ZIPs take time:** compression happens locally and can take longer
  for large or already-compressed files.

## Security and limitations

- PocketBeam is intended only for trusted local networks.
- Do not port-forward PocketBeam to the internet.
- Server administration is available only from the server computer through
  `127.0.0.1` or `::1`.
- Pairing and client-session state is in memory and is reset on restart.
- Shared files remain until deleted.
- PocketBeam does not provide antivirus scanning, storage quotas, or end-to-end
  encryption.

For project internals, architecture, and development instructions, see
[docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).

For release and distribution packaging, see:

- [Developer documentation](docs/README.md)
- [Installer ZIP packaging](docs/PACKAGING.md)
- [Debian package creation](docs/PACKAGING_DEB.md)
- [RPM package creation](docs/PACKAGING_RPM.md)
- [Containerized DEB/RPM builds](docs/PACKAGING_CONTAINERS.md)

Build artifacts with a required version argument:

```bash
./packaging/build-zip.sh 1.2.3
./packaging/build-deb.sh 1.2.3
./packaging/build-rpm.sh 1.2.3
```

Generated files and SHA-256 checksums are written to `dist/`.
