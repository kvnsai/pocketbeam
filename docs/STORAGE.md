# Files and Storage

## Storage location

The default source-run location is `storage/`. The installer launcher sets the
location to the user's PocketBeam data directory unless `WIFI_SHARE_STORAGE`
overrides it.

The storage directory must be writable by the PocketBeam process.

## Managed file format

PocketBeam renames each managed file:

```text
<32 lowercase hex characters>__<safe download name>
```

Example:

```text
f6a24e0f7e6b4b8c8b28db55f3ca4d81__report.pdf
```

The first part is the public file ID. The second part is displayed to users and
used as the download name.

## Upload streaming

Uploaded files are copied in 1 MiB chunks. The byte count is checked while
reading:

- Individual file uploads use `MAX_UPLOAD_BYTES`.
- Browser directory totals also use `MAX_UPLOAD_BYTES`.

Partial files are deleted if an upload fails.

## Safe filenames

`safe_filename()`:

1. Replaces Windows path separators conceptually with `/`.
2. Keeps only the final path component.
3. Removes non-printable characters.
4. Removes leading/trailing dots and spaces.
5. Falls back to `uploaded-file`.
6. Limits names to 180 characters.

This is defense-in-depth; file IDs are still the only accepted route lookup.

## Browser directory archives

The server page selects a directory using browser file inputs. The browser sends:

- Each file as a multipart `files` field.
- Each relative path as a `relative_paths` field.

`save_directory_archive()` validates that:

- Files exist.
- Paths and files have matching counts.
- All paths belong to one root directory.
- Archive paths are not traversal components.

The ZIP uses:

```text
ZIP_DEFLATED
compresslevel=9
allowZip64=True
```

## Manual storage synchronization

`synchronize_storage()` processes top-level entries:

| Entry | Result |
| --- | --- |
| Managed regular file | Kept and listed |
| Unmanaged regular file | Assigned a new ID and renamed |
| Directory | Recursively archived and then removed |
| Symbolic link | Skipped and reported as an error |
| Temporary archive | Removed |

Scans run:

- At startup.
- At the configured interval.
- On every file-list request.

Incomplete chunked uploads are stored under the upload temporary directory and
are removed automatically when they exceed `WIFI_SHARE_UPLOAD_STALE_SECONDS`.
Upload metadata and received-chunk records are persisted in the SQLite database
configured by `WIFI_SHARE_UPLOAD_DB`, allowing resume state to survive server
restarts when the browser retains the upload ID.

The lock is process-local and prevents simultaneous sync passes within one
PocketBeam process.

## Directory removal safety

The temporary ZIP is written next to the source directory. After archive
creation:

1. The temporary file is renamed to its managed final name.
2. The original directory is removed.
3. If removal fails, the new archive is removed.
4. The original directory remains for a later retry.

## Bulk ZIP downloads

Bulk downloads are built in a spooled temporary file:

- Small results stay in memory.
- Large results spill to disk after 8 MiB.
- The ZIP uses compression level 9.
- Duplicate display names get `-1`, `-2`, and so on.

The temporary response body is streamed rather than held as a complete in-memory
byte string.

## Concurrency considerations

The current storage lock protects synchronization scans, not all unrelated
upload/delete operations. For beginner changes, avoid long-running filesystem
operations in `server/main.py`; keep them in `transfer.py` and consider how a
concurrent refresh could observe partial state.
