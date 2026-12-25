# Authentication and Session Lifecycle

PocketBeam has two credentials with different purposes.

## Pairing token

Example:

```text
A7K9-P2MX
```

Properties:

- Eight characters plus a hyphen.
- Generated using `secrets.choice`.
- Valid for five minutes.
- Single-use.
- Intended to establish a session, not authorize file requests.

## Session token

After a successful pair, the server creates a `secrets.token_urlsafe(32)`
token. The client sends it on protected requests:

```http
Authorization: Bearer <session-token>
```

The current frontend stores it in `sessionStorage`, so it normally survives
refreshes in the same tab but disappears when the tab's browser session ends.

## `Session` fields

```text
token
created_at
last_seen_at
```

`last_seen_at` drives expiration.

## Locking

`AuthManager` uses a `threading.Lock`. Every state transition must happen while
holding the lock to avoid races between pairing, heartbeat, expiration, and
manual disconnection.

## Pairing flow

1. `pairing_details()` expires stale state and returns a token.
2. The client posts the token to `/api/pair`.
3. `pair()` rejects the request if a client is active.
4. The pairing token is compared with `secrets.compare_digest`.
5. A new session token is created.
6. The pairing token becomes an empty string.

## Heartbeat flow

The browser posts to `/api/heartbeat` at the interval returned by
`/api/status`. A successful heartbeat updates `last_seen_at`.

The session expires if:

```text
current_time - last_seen_at > SESSION_IDLE_TIMEOUT_SECONDS
```

This check runs during status, pairing, authentication, heartbeat, and
disconnect operations, so it does not depend solely on the background scanner.

## Closing a tab

The frontend sends a best-effort `pagehide` disconnect using `keepalive`.
Browsers can terminate the page before delivery, so the heartbeat timeout is
the reliable fallback.

## Server-stop flow

The loopback-only `/api/admin/disconnect` route calls
`disconnect_admin()`, clears the current session, and creates a new token.

On its next heartbeat, the client receives HTTP 401, clears local session
storage, and returns to pairing.

## Beginner debugging checklist

If the client cannot pair:

1. Confirm the token is not expired.
2. Confirm another session is not active.
3. Refresh the server dashboard to obtain a new token.
4. Remove trailing spaces from manually entered tokens.
5. Confirm the request reached `/api/pair`.

If the server still shows a connected client:

1. Wait longer than `WIFI_SHARE_SESSION_TIMEOUT`.
2. Refresh the dashboard or status.
3. Use **Stop client session**.
