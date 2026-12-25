# PocketBeam Development Overview

## What PocketBeam is

PocketBeam is a Python and browser application for sharing files between
devices connected to the same trusted Wi-Fi or LAN. It deliberately uses a
small architecture:

- FastAPI serves the HTTP API.
- Static HTML, CSS, and JavaScript implement the dashboards.
- The filesystem is the persistent store.
- Pairing and client-session state stays in memory.

No database, frontend build step, or cloud service is required.

## Read this first

Begin with [SETUP.md](SETUP.md) if you need to run PocketBeam locally. Then read
[ARCHITECTURE.md](ARCHITECTURE.md) to understand how the pieces connect.

## Repository layout

```text
.
├── docs/
│   ├── README.md              # Developer documentation index
│   ├── DEVELOPMENT.md         # This overview
│   ├── ARCHITECTURE.md
│   ├── AUTHENTICATION.md
│   ├── BACKEND.md
│   ├── CONFIGURATION.md
│   ├── FRONTEND.md
│   ├── INSTALLER.md
│   ├── SECURITY.md
│   ├── SETUP.md
│   ├── STORAGE.md
│   ├── TESTING.md
│   └── packaging guides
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
├── README.md                  # User guide
├── install.sh
├── requirements.txt
└── uninstall.sh
```

## Main responsibilities

| Area | Primary files | Guide |
| --- | --- | --- |
| HTTP routes and application startup | `server/main.py` | [Backend](BACKEND.md) |
| Pairing and session lifecycle | `server/auth.py` | [Authentication](AUTHENTICATION.md) |
| Uploads, ZIPs, and filesystem state | `server/transfer.py` | [Storage](STORAGE.md) |
| Environment configuration | `server/config.py` | [Configuration](CONFIGURATION.md) |
| Browser behavior | `frontend/app.js` | [Frontend](FRONTEND.md) |
| Dashboard structure | `frontend/index.html` | [Frontend](FRONTEND.md) |
| Styling | `frontend/style.css` | [Frontend](FRONTEND.md) |
| User installation | `install.sh`, `uninstall.sh` | [Installer](INSTALLER.md) |

## Important product decisions

- Exactly one client session is active at a time.
- Pairing codes are short-lived and single-use.
- The server dashboard is available only through loopback.
- Files are shared through one storage directory.
- Clients may upload multiple files, but only the server dashboard supports
  folder selection.
- Server-side folder inputs are converted to ZIP archives at compression level 9.
- Shared files can be downloaded or deleted individually or in bulk.
- Directly copied files are adopted during storage scans.
- Directly copied directories are archived and then removed after success.

## Making a change

1. Identify the relevant area using the guide index.
2. Reproduce the existing behavior.
3. Make the smallest complete change.
4. Keep security checks at the route or service boundary.
5. Add or run focused tests for the changed behavior.
6. Run the syntax and smoke checks in [TESTING.md](TESTING.md).
7. Update user and developer documentation when behavior changes.

## Change safety checklist

- Do not expose `/api/admin` routes outside loopback.
- Do not accept arbitrary filesystem paths from requests.
- Stream file uploads; do not read a large upload into memory.
- Keep client and server bulk-file actions consistent.
- Do not remove a source directory until its ZIP is complete.
- Keep environment-variable and CLI behavior synchronized.
- Preserve shared data during normal upgrades and uninstall.
- Avoid enabling multiple Uvicorn workers while session state is in memory.

## Current limitations

- One active client session.
- No HTTPS.
- No persistent session state.
- No resumable uploads or downloads.
- No antivirus scanning or storage quota.
- No cross-process session coordination.
- No client-side directory upload.

For intended trust boundaries and abuse cases, read [SECURITY.md](SECURITY.md).
