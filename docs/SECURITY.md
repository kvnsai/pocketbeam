# Security Model

PocketBeam is for a trusted private network. It is not hardened for public
internet use.

## Trust boundaries

- The local server computer is trusted to administer PocketBeam.
- Connected LAN clients are trusted with shared-file operations.
- Browser filenames and directory paths are untrusted.
- Files copied into storage are trusted local administrator input.

## Admin isolation

`require_local_admin()` accepts only `127.0.0.1` and `::1`.

Opening the same application through the LAN IP intentionally disables the
server pairing panel and file-management APIs.

## Session security

- Pairing tokens use a cryptographically secure random generator.
- Session tokens are separate from pairing tokens.
- Constant-time comparison is used for credential checks.
- Pairing tokens are single-use.
- Client sessions expire after heartbeat inactivity.

## Filesystem protections

- IDs must match a strict hexadecimal format.
- Filenames are sanitized.
- Route handlers never use a user-provided path as the direct storage path.
- Directory archive paths reject traversal components.
- Symbolic links are skipped during directory synchronization.
- Failed uploads and archives are removed.

## Missing security controls

PocketBeam does not currently provide:

- HTTPS/TLS.
- End-to-end encryption.
- Device user accounts.
- Audit logging for file operations.
- Malware scanning.
- Rate limiting.
- CSRF tokens.
- Storage quota enforcement.

## Safe operation

- Do not port-forward port 8080 or the selected server port.
- Keep the firewall restricted to a private network profile.
- Do not use PocketBeam on an untrusted guest network if client isolation is
  disabled.
- Treat every shared file as potentially sensitive to another connected client.
- Stop the client session when a transfer is complete.

## If adding a new admin feature

Every new server-management route must:

1. Accept a `Request`.
2. Call `require_local_admin(request)` as its first operation.
3. Avoid relying only on frontend hiding.
4. Avoid accepting unrestricted paths.
5. Document the endpoint in [API.md](API.md).
