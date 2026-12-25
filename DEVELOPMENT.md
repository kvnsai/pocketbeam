# PocketBeam Developer Documentation

## Overview

PocketBeam is a FastAPI application with a framework-free browser frontend. A
single Python process serves static assets, pairing and transfer APIs, and the
shared-file storage service.

The current model supports one active client session at a time. Pairing and
session state is intentionally in memory.

## Repository layout

```text
.
├── frontend/
│   ├── app.js
│   ├── index.html
│   └── style.css
├── server/
│   ├── auth.py
│   ├── config.py
│   ├── main.py
│   ├── network.py
│   └── transfer.py
├── storage/
├── DEVELOPMENT.md
├── README.md
├── install.sh
├── uninstall.sh
└── requirements.txt
```

## Technology

- Python 3.11+
- FastAPI and Starlette
- Uvicorn
- `python-multipart` for multipart uploads
- `qrcode` for SVG pairing codes
- Browser HTML, CSS, and JavaScript
- Python standard-library ZIP support

## Local development

Create an isolated environment and run the server from the repository root:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m server.main
```

Open `http://127.0.0.1:8080` for the server dashboard.

Useful validation commands:

```bash
python -m compileall -q server
node --check frontend/app.js
bash -n install.sh
```

## Runtime configuration

Configuration is read from the environment in `server/config.py`.

| Variable | Default | Notes |
| --- | --- | --- |
| `WIFI_SHARE_HOST` | `0.0.0.0` | Address passed to Uvicorn |
| `WIFI_SHARE_PORT` | `8080` | HTTP port |
| `WIFI_SHARE_STORAGE` | `<repo>/storage` | Persistent file directory |
| `WIFI_SHARE_MAX_UPLOAD` | 2 GiB | Limit checked per file and directory upload |
| `WIFI_SHARE_HEARTBEAT_INTERVAL` | 5 seconds | Returned by `/api/status` |
| `WIFI_SHARE_SESSION_TIMEOUT` | 20 seconds | Session expiration threshold |
| `WIFI_SHARE_STORAGE_SCAN_INTERVAL` | 10 seconds | Minimum accepted value is 1 |

`install.sh` sets `WIFI_SHARE_STORAGE` in the generated launcher to the
per-user data directory unless the user overrides it.

## Architecture

### `server/main.py`

Defines the FastAPI application, routes, authentication boundaries, QR
generation, startup lifespan, and periodic storage scanner.

Application startup:

1. Creates the configured storage directory.
2. Synchronizes manually added storage content.
3. Starts an asynchronous periodic storage scan.
4. Accepts HTTP requests through Uvicorn.

Application shutdown cancels the storage scan task cleanly.

### `server/auth.py`

`AuthManager` owns:

- Secure eight-character pairing token generation.
- Five-minute pairing expiration.
- Single active-session enforcement.
- Per-session bearer tokens.
- Heartbeat tracking.
- Stale-session expiration.
- Manual client or server disconnection.

The lock protects all state transitions. The pairing token is invalidated after
successful pairing. Session expiration or disconnection creates a new pairing
token immediately.

### `server/transfer.py`

Implements all storage operations:

- Filename sanitization.
- Streaming multi-file uploads.
- Browser directory ZIP creation.
- Manual file adoption.
- Manual directory synchronization and removal.
- File lookup/listing/deletion.
- Single-file responses.
- Multi-file ZIP responses.

Managed storage files use:

```text
<32-character-uuid-hex>__<original-name>
```

The UUID is the public file ID. The suffix is the download filename.

Uploads stream in 1 MiB chunks and are removed if the size limit is exceeded or
the operation fails.

### `frontend/`

The browser application:

- Detects admin access by probing `/api/admin/pairing`.
- Uses `sessionStorage` for the client bearer token.
- Starts authenticated heartbeat requests after pairing.
- Uses `XMLHttpRequest` for upload progress.
- Presents the same list-selection behavior for client and admin APIs.
- Uses client-side DOM construction rather than HTML injection.

The server page includes admin-only uploads and directory controls. The client
page supports multiple-file uploads but not folder uploads.

## Security model

PocketBeam is designed for a trusted private LAN and is not an internet-facing
service.

### Admin access

Endpoints under `/api/admin` require the request source address to be:

- `127.0.0.1`, or
- `::1`

This means opening the dashboard through the loopback URL exposes controls that
are unavailable when opened through the LAN address.

### Client access

File APIs require:

```http
Authorization: Bearer <session-token>
```

The pairing token is exchanged for a cryptographically random session token.
Clients cannot perform file operations with the pairing token itself.

### File safety

- Uploaded paths are reduced to sanitized basenames.
- Directory-relative paths are validated and normalized.
- File IDs are restricted to 32 lowercase hexadecimal characters.
- ZIP archive member names preserve the selected directory structure without
  accepting absolute paths.
- Storage synchronization skips symbolic links.
- No storage endpoint accepts an arbitrary filesystem path.

## Heartbeat lifecycle

1. Client pairs and receives a session token.
2. The browser starts a periodic `/api/heartbeat` request.
3. Every successful heartbeat updates `last_seen_at`.
4. Any authenticated operation can trigger stale-session expiration.
5. Once the inactivity threshold passes, the session is cleared and a new
   pairing token is generated.
6. A `pagehide` best-effort disconnect is sent when the tab closes.
7. Clients detect server termination on their next heartbeat and return to the
   pairing screen.

Browsers may suspend background tabs or block unload requests, so the timeout
is the authoritative closed-tab detection mechanism.

## Storage synchronization

`synchronize_storage()` is serialized with a process-local lock and runs:

- During application startup.
- Periodically from the lifespan task.
- Whenever either file-list endpoint calls `list_files()`.

Behavior for each top-level storage entry:

| Entry | Behavior |
| --- | --- |
| Managed `<uuid>__<name>` file | Keep unchanged and list it |
| Unmanaged regular file | Rename with a new internal ID and list it |
| Directory | ZIP recursively, then remove only after success |
| Symbolic link | Skip and report an error |
| Temporary archive | Remove stale temporary file |

Directory archives are completed under a temporary filename before the final
managed name appears. If deleting the original directory fails after archive
creation, the archive is removed so the original directory remains available
for a later retry.

Directory synchronization uses `ZIP_DEFLATED` with compression level 9.

## API reference

### Public/status

| Method | Path | Authentication | Purpose |
| --- | --- | --- | --- |
| GET | `/api/status` | None | Server and pairing status |
| POST | `/api/pair` | Pairing token in JSON | Create a client session |

### Client

| Method | Path | Authentication | Purpose |
| --- | --- | --- | --- |
| POST | `/api/heartbeat` | Bearer | Keep session alive |
| POST | `/api/upload` | Bearer | Upload one or more files |
| GET | `/api/files` | Bearer | List shared files |
| GET | `/api/download/{id}` | Bearer | Download one file |
| POST | `/api/download` | Bearer | ZIP selected files |
| DELETE | `/api/files/{id}` | Bearer | Delete one file |
| DELETE | `/api/files` | Bearer | Delete selected files |
| POST | `/api/disconnect` | Bearer | End client session |

Selection request body:

```json
{
  "file_ids": ["32-character-id", "32-character-id"]
}
```

### Server dashboard

| Method | Path | Authentication | Purpose |
| --- | --- | --- | --- |
| GET | `/api/admin/pairing` | Loopback | Pairing token and client URL |
| GET | `/api/admin/pairing/qr` | Loopback | QR SVG |
| POST | `/api/admin/upload` | Loopback | Upload multiple files |
| POST | `/api/admin/directory` | Loopback | Compress uploaded directory |
| GET | `/api/admin/files` | Loopback | List shared files |
| GET | `/api/admin/download/{id}` | Loopback | Download one file |
| POST | `/api/admin/download` | Loopback | ZIP selected files |
| DELETE | `/api/admin/files/{id}` | Loopback | Delete one file |
| DELETE | `/api/admin/files` | Loopback | Delete selected files |
| POST | `/api/admin/disconnect` | Loopback | Stop client session |

## Installer

`install.sh`:

1. Requires Python 3.11+.
2. Copies `server`, `frontend`, and `requirements.txt`.
3. Creates `$INSTALL_DIR/venv`.
4. Installs requirements.
5. Creates `$BIN_DIR/pocketbeam`.
6. Writes the configured installation and data paths into that launcher.
7. Prints PATH guidance if necessary.
8. Copies `uninstall.sh` into the installation directory.

Installer overrides are useful for testing:

```bash
POCKETBEAM_INSTALL_DIR=/tmp/pocketbeam/app \
POCKETBEAM_BIN_DIR=/tmp/pocketbeam/bin \
POCKETBEAM_DATA_DIR=/tmp/pocketbeam/data \
./install.sh
```

The default uninstaller removes only application code, the virtual environment,
and the launcher. It preserves the data directory. `--remove-data` explicitly
removes that directory.

## Command-line interface

`python -m server.main` accepts the installed command's CLI options:

```text
pocketbeam --help
pocketbeam --port 9000
pocketbeam --host 0.0.0.0 --port 9000
pocketbeam --version
```

The parsed runtime port is stored on `app.state.port` so status responses and
QR URLs remain consistent with `uvicorn`'s selected port. Valid explicit ports
are 1024 through 65535.

## Change guidelines

- Preserve the loopback boundary on all admin routes.
- Use `UploadFile.read()` streaming rather than loading uploads into memory.
- Validate file IDs and never construct storage paths directly from request
  filenames.
- Keep directory synchronization failure-safe: do not remove source content
  unless the final archive exists and is valid.
- Keep client and server bulk-file behavior aligned.
- Update both `README.md` and this document when user-facing or architectural
  behavior changes.

## Known design limits

- One client session.
- In-memory pairing/session state.
- No persistence database.
- No HTTPS.
- No resumable transfers.
- No antivirus scanning or quota enforcement.
- No automatic upload virus isolation.
- Multiple server worker processes would have separate authentication state and
  must not be enabled without redesign.
