# PocketBeam API Reference

## Authentication categories

- **None:** open public endpoint.
- **Pairing:** JSON body containing the current pairing token.
- **Bearer:** `Authorization: Bearer <session-token>`.
- **Loopback:** caller must be `127.0.0.1` or `::1`.

## Public and client endpoints

| Method | Path | Auth | Request | Response |
| --- | --- | --- | --- | --- |
| GET | `/api/status` | None | — | pairing status, server IP, port, limits |
| POST | `/api/pair` | Pairing | `{"token":"XXXX-XXXX"}` | `session_token` |
| POST | `/api/heartbeat` | Bearer | — | `{"connected":true}` |
| POST | `/api/upload` | Bearer | multipart `files` fields | uploaded file records |
| GET | `/api/files` | Bearer | — | `{"files":[...]}` |
| GET | `/api/download/{id}` | Bearer | — | selected file |
| POST | `/api/download` | Bearer | file-selection JSON | ZIP archive |
| DELETE | `/api/files/{id}` | Bearer | — | deletion result |
| DELETE | `/api/files` | Bearer | file-selection JSON | deletion count |
| POST | `/api/disconnect` | Bearer | — | disconnection result |

## Admin endpoints

| Method | Path | Request | Response |
| --- | --- | --- | --- |
| GET | `/api/admin/pairing` | — | token, expiry, client URL |
| GET | `/api/admin/pairing/qr` | — | SVG QR image |
| POST | `/api/admin/upload` | multipart `files` | uploaded records |
| POST | `/api/admin/directory` | multipart files and paths | created ZIP record |
| GET | `/api/admin/files` | — | all shared files |
| GET | `/api/admin/download/{id}` | — | selected file |
| POST | `/api/admin/download` | file-selection JSON | ZIP archive |
| DELETE | `/api/admin/files/{id}` | — | deletion result |
| DELETE | `/api/admin/files` | file-selection JSON | deletion count |
| POST | `/api/admin/disconnect` | — | session-stop result |

Every admin endpoint requires a loopback client.

## File record

```json
{
  "id": "f6a24e0f7e6b4b8c8b28db55f3ca4d81",
  "name": "report.pdf",
  "size": 12345
}
```

## File selection

Bulk download and delete routes accept:

```json
{
  "file_ids": [
    "f6a24e0f7e6b4b8c8b28db55f3ca4d81",
    "8ca91e3f1de04bafbd1d92d9de72c0aa"
  ]
}
```

IDs must:

- Be unique for the operation or will be de-duplicated.
- Match the managed 32-character hexadecimal format.
- Refer to an existing file.

## Multipart directory upload

`/api/admin/directory` sends parallel repeated fields in selection order:

```text
files=<UploadFile>
relative_paths=Project/example.txt
files=<UploadFile>
relative_paths=Project/nested/example.txt
```

The backend requires the same number of file and path fields and one common
root directory.

## Error status summary

| Status | Common reason |
| --- | --- |
| 400 | Empty selection, invalid directory paths |
| 401 | Missing/invalid/expired bearer session |
| 403 | Admin request from a non-loopback address |
| 404 | Invalid or missing file ID |
| 409 | QR requested while a client is paired |
| 413 | Configured upload limit exceeded |
