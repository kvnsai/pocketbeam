# PocketBeam Configuration

Configuration is read from environment variables by `server/config.py` when the
Python process starts.

## Reference

| Variable | Type | Default | Meaning |
| --- | --- | --- | --- |
| `WIFI_SHARE_HOST` | string | `0.0.0.0` | Bind address |
| `WIFI_SHARE_PORT` | integer | `8080` | Default CLI port |
| `WIFI_SHARE_STORAGE` | path | project `storage/` | Shared files |
| `WIFI_SHARE_UPLOAD_TMP` | path | storage parent `uploads` dir | Temporary chunk upload workspace |
| `WIFI_SHARE_UPLOAD_DB` | path | upload tmp `pocketbeam.sqlite3` | Persistent upload metadata and resume state |
| `WIFI_SHARE_CHUNK_BYTES` | integer | 8 MiB | Default upload chunk size |
| `WIFI_SHARE_UPLOAD_CONCURRENCY` | integer | 1 | Parallel chunk workers per file |
| `WIFI_SHARE_UPLOAD_STALE_SECONDS` | integer | 86400 | Incomplete upload lifetime in seconds |
| `WIFI_SHARE_UPLOAD_CLEANUP_INTERVAL` | integer | 300 | Cleanup scan interval in seconds |
| `WIFI_SHARE_MAX_UPLOAD` | integer | 20 GiB | Upload limit in bytes |
| `WIFI_SHARE_HEARTBEAT_INTERVAL` | integer | 5 | Browser heartbeat seconds |
| `WIFI_SHARE_SESSION_TIMEOUT` | integer | 20 | Idle timeout seconds |
| `WIFI_SHARE_STORAGE_SCAN_INTERVAL` | integer | 10 | Scan interval, minimum 1 |

## CLI precedence

`--port` overrides `WIFI_SHARE_PORT` for one invocation:

```bash
WIFI_SHARE_PORT=9000 pocketbeam --port 9100
```

PocketBeam starts on port `9100`.

`--host` similarly overrides `WIFI_SHARE_HOST`.

## Storage path

Source run:

```bash
WIFI_SHARE_STORAGE=/tmp/pocketbeam-storage python -m server.main
```

Installed command:

```bash
WIFI_SHARE_STORAGE="$HOME/BeamFiles" pocketbeam
```

The launcher already sets a per-user storage location when the environment
variable is not present.

## Timing values

The session timeout should be greater than the heartbeat interval. A typical
relationship is:

```text
session timeout >= 3 × heartbeat interval
```

This reduces expiration caused by a slow device or temporarily delayed browser
request.

## Recommended development command

```bash
WIFI_SHARE_STORAGE=/tmp/pocketbeam-dev \
WIFI_SHARE_PORT=9000 \
WIFI_SHARE_SESSION_TIMEOUT=60 \
python -m server.main
```

Restart PocketBeam after changing environment configuration.
