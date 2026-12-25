# PocketBeam Architecture

## System view

```text
Server browser                     Client browser
127.0.0.1                          LAN address
     │                                  │
     ├── /api/admin/*                   ├── /api/pair
     │                                  ├── /api/heartbeat
     │                                  ├── /api/files
     │                                  ├── /api/upload
     │                                  └── /api/download
     └──────────────┬───────────────────┘
                    │
              FastAPI application
                    │
          ┌─────────┼─────────┐
          │         │         │
      AuthManager  Transfer   Static files
                   service
                      │
               storage directory
```

## Request flow

### Pairing

1. The server page requests `/api/admin/pairing`.
2. The backend returns the short pairing token and LAN client URL.
3. `/api/admin/pairing/qr` creates an SVG for the URL.
4. The client opens the URL and submits `/api/pair`.
5. `AuthManager` validates the single-use token.
6. The browser receives a bearer session token and stores it in
   `sessionStorage`.

### Upload

1. The browser builds multipart `FormData`.
2. Uvicorn/FastAPI exposes each field as an `UploadFile`.
3. The transfer service reads each upload in 1 MiB chunks.
4. Each completed file is written as `<uuid>__<safe-name>`.
5. The file list is refreshed from the storage directory.

### Download

- One selected file is returned with `FileResponse`.
- Multiple files are streamed as a newly created ZIP response.
- Duplicate archive names receive numeric suffixes.

### Session expiry

1. The client posts to `/api/heartbeat`.
2. `last_seen_at` is updated.
3. Any server-side session access expires the session if the last heartbeat is
   older than the configured timeout.
4. Session expiry creates a new pairing token.

## Process model

PocketBeam currently expects one Uvicorn process. `AuthManager` and the storage
lock are process-local.

Do not increase workers to more than one without replacing:

- The in-memory session manager with shared state.
- The process-local lock with cross-process synchronization.

## Startup lifecycle

`server/main.py` uses a FastAPI lifespan:

1. Synchronize the storage directory.
2. Create the periodic scanner task.
3. Serve requests.
4. Cancel the scanner during shutdown.

The scanner performs filesystem work through `asyncio.to_thread` so directory
compression does not block the event loop.

## Persistence boundaries

| Data | Persistent? | Location |
| --- | --- | --- |
| Shared files | Yes | `WIFI_SHARE_STORAGE` |
| Pairing token | No | `AuthManager` memory |
| Client session | No | `AuthManager` memory |
| Browser session token | Tab lifetime | `sessionStorage` |

Next: [BACKEND.md](BACKEND.md).
