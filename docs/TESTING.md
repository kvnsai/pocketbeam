# Testing and Validation

The repository does not currently contain a committed automated test suite.
Use focused commands and browser smoke tests for changed behavior.

## Fast checks

```bash
python -m compileall -q server
node --check frontend/app.js
bash -n install.sh uninstall.sh
python -m server.main --help
```

## Baseline smoke test

1. Start with temporary storage:

   ```bash
   WIFI_SHARE_STORAGE="$(mktemp -d)" python -m server.main --port 9000
   ```

2. Open the loopback dashboard.
3. Confirm pairing details and QR are visible.
4. Connect a client using the LAN address.
5. Upload several files from each side.
6. Select and download multiple files.
7. Select and delete files.
8. Stop the client session from each side in separate tests.
9. Let the heartbeat timeout expire and confirm token/QR rotation.

## Storage tests

Copy an unmanaged file into storage:

```bash
cp example.txt "$WIFI_SHARE_STORAGE/"
```

Expected result:

- The next scan renames it with an internal ID.
- It appears in both file lists.

Copy a directory:

```bash
cp -R example-directory "$WIFI_SHARE_STORAGE/"
```

Expected result:

- A ZIP appears in managed storage.
- Archive paths include the directory root.
- The original copied directory is gone.
- Failed archive/deletion does not silently remove source files.

## CLI tests

```bash
pocketbeam --help
pocketbeam --version
pocketbeam --port 18080
pocketbeam --port 70000  # must fail validation
```

Confirm `/api/status` and the QR URL use the actual selected port.

## Installer tests

Always use isolated overrides:

```bash
TEST_DIR="$(mktemp -d)"
POCKETBEAM_INSTALL_DIR="$TEST_DIR/app" \
POCKETBEAM_BIN_DIR="$TEST_DIR/bin" \
POCKETBEAM_DATA_DIR="$TEST_DIR/data" \
./install.sh
```

Then verify:

- The launcher exists and is executable.
- `pocketbeam --help` works.
- Storage is created.
- Uninstall preserves data.
- `--remove-data` removes data.

## Change-specific tests

### Backend route

Test:

- Successful authenticated request.
- Missing authentication.
- Wrong credential.
- Loopback restriction for admin routes.
- Invalid IDs or paths.

### Frontend

Test:

- Desktop and narrow mobile widths.
- Loopback/admin controls.
- LAN/client controls.
- Empty file list.
- Multiple selections and select-all.
- Error messages.

### Storage

Test:

- Small and large files.
- Duplicate display names.
- Nested directories.
- Empty selections.
- Failure near the size limit.
