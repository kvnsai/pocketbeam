# PocketBeam Frontend

The frontend is plain HTML, CSS, and JavaScript. No bundler or package manager
is required.

## Files

- `frontend/index.html` defines the page structure and control IDs.
- `frontend/app.js` holds network and UI behavior.
- `frontend/style.css` provides layout and responsive styles.

## Admin versus client detection

On load, `loadStatus()` requests `/api/admin/pairing`:

- HTTP 200 means the browser is on the server computer.
- HTTP 403 means it is a client.

The client and admin controls are then shown or hidden. This is a UI convenience;
the backend remains the security authority.

## Session state

The client bearer token is read from:

```javascript
sessionStorage.getItem("wifiShareSession")
```

It is cleared on:

- Client disconnect.
- Server termination detected by heartbeat.
- Invalid file-list authentication.

## Main frontend flows

### Pairing

`pair()` posts JSON containing the token. On success it:

1. Stores the bearer token.
2. Shows the transfer panel.
3. Refreshes the shared file list.
4. Starts heartbeat requests.

### File list rendering

`renderFileList()` creates elements with DOM APIs and `textContent`. Avoid using
untrusted filenames in `innerHTML`.

Selections are stored separately:

- `selectedFiles` for the client.
- `selectedServerFiles` for the admin page.

### Uploads

The frontend uploads regular files in resumable chunks:

1. `POST /api/uploads/init` (or `/api/admin/uploads/init`).
2. `PUT /api/uploads/{id}/chunks/{index}` for missing chunks.
3. `POST /api/uploads/{id}/complete`.

Chunk retries use exponential backoff. Upload workers run in parallel using the
configured concurrency from `/api/status`, and the UI reports transferred bytes,
current throughput, and ETA.

Upload IDs are cached in `localStorage`, so interrupted transfers can continue
from the missing chunk list.

Directory uploads from the admin panel still use multipart form uploads.

### Downloads

The frontend requests a short-lived download ticket and then navigates the
browser to the returned URL. The backend streams the file response directly,
which avoids loading large downloads into JavaScript memory.

## Adding a control

1. Add a unique ID in `index.html`.
2. Add the lookup/listener in `app.js`.
3. Use the right endpoint and authentication mode.
4. Show success and failure messages in the existing message areas.
5. Add responsive CSS only when layout behavior needs it.
6. Verify the page with a client and loopback browser.

## Common mistakes

- Calling an admin endpoint without loopback access.
- Hiding an element but forgetting its backend permission.
- Mixing chunked upload routes with the legacy multipart endpoint unintentionally.
- Clearing the wrong client/server selection set.
- Forgetting to refresh the file list after upload/delete.

## Validation

```bash
node --check frontend/app.js
```

Browser integration should be tested after changing selectors, IDs, or request
payloads.
