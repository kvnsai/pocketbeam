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

`XMLHttpRequest` is used because its `upload.onprogress` event provides upload
progress. Files are appended with the field name `files` to match the FastAPI
endpoint.

### Downloads

The frontend:

1. Fetches the response with credentials when needed.
2. Converts it to a Blob.
3. Creates an object URL.
4. Clicks a temporary anchor.
5. Revokes the URL.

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
- Naming a multipart field `file` instead of the current `files`.
- Clearing the wrong client/server selection set.
- Forgetting to refresh the file list after upload/delete.

## Validation

```bash
node --check frontend/app.js
```

Browser integration should be tested after changing selectors, IDs, or request
payloads.
