# PocketBeam Backend

The backend uses Python 3.11+, FastAPI, and plain filesystem services.

## File roles

### `server/main.py`

This is the composition root. It:

- Creates the FastAPI application.
- Registers routes.
- Applies client and admin authentication.
- Generates pairing QR images.
- Starts background storage scanning.
- Parses CLI options.

Read this file from top to bottom to find the public endpoint inventory.

### `server/auth.py`

Owns pairing and active-session state. It must be the only place that mutates
pairing/session fields.

### `server/transfer.py`

Owns all storage-file behavior. It contains the sanitization and ZIP rules
that protect storage paths.

### `server/config.py`

Reads configuration at import time. Changing an environment variable after the
process starts does not update the current process.

### `server/network.py`

Attempts best-effort LAN IPv4 discovery without sending PocketBeam data. It uses
a UDP socket route lookup and falls back to `127.0.0.1`.

## Route categories

### Public/status

`/api/status` and `/api/pair` do not require a session bearer token.

### Client routes

Client routes call `require_session(...)`. A failure raises HTTP 401 before file
logic runs.

### Admin routes

Admin routes call `require_local_admin(request)`. This must happen before upload,
list, download, delete, or session-stop logic.

## Add a route safely

1. Decide whether the route is public, client, or admin.
2. Place it in the matching section of `server/main.py`.
3. Add the client or loopback guard first.
4. Put filesystem logic in `server/transfer.py`, not in the route.
5. Return a small JSON response or a streaming/file response.
6. Add the frontend call and update [API.md](API.md).
7. Add a focused verification command or test.

Example guard pattern:

```python
@app.get("/api/admin/example")
def admin_example(request: Request):
    require_local_admin(request)
    return {"ok": True}
```

## Synchronous and asynchronous work

Upload functions are asynchronous because `UploadFile.read()` is asynchronous.
Filesystem listing and ZIP creation are synchronous. The periodic scanner moves
synchronous storage work to a worker thread.

Keep long blocking work off the main async event loop.

## Error handling

Use `HTTPException` for expected request errors:

- `400` for invalid input or empty selection.
- `401` for missing, invalid, or expired session credentials.
- `403` for remote admin access.
- `404` for missing or invalid file IDs.
- `409` when pairing is unavailable.
- `413` for upload limits.

Do not replace detailed errors with generic success responses.

## CLI entry point

The CLI is implemented in `parse_args()`:

```bash
python -m server.main --help
python -m server.main --port 9000
python -m server.main --host 0.0.0.0
```

Runtime port values go into `app.state.port` so:

- `/api/status`
- Pairing URL generation
- QR generation

all reflect the actual Uvicorn port.

Continue with [AUTHENTICATION.md](AUTHENTICATION.md) and [STORAGE.md](STORAGE.md).
