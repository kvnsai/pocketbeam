# Building a PocketBeam Debian Package

PocketBeam can be distributed as a `.deb` package for Debian, Ubuntu, and
derivative distributions.

The package:

- Installs application code under `/opt/pocketbeam`.
- Creates the CLI at `/usr/bin/pocketbeam`.
- Keeps shared files under `/var/lib/pocketbeam/storage`.
- Leaves shared data in place when the package is removed.

## Prerequisites

```bash
sudo apt update
sudo apt install -y build-essential devscripts python3 python3-venv
```

For repeatable builds, prefer the Podman/Docker workflow in
[PACKAGING_CONTAINERS.md](PACKAGING_CONTAINERS.md).

## 1. Create package files

The repository includes a host-side build script:

```bash
./packaging/build-deb.sh 1.0.0
```

The script requires `dpkg-deb` and creates:

- `dist/pocketbeam_1.0.0_all.deb`
- `dist/pocketbeam_1.0.0_all.deb.sha256`

The manual form is:

```bash
VERSION=1.0.0
BUILD_DIR="$(pwd)/.package/deb"

rm -rf "$BUILD_DIR"
mkdir -p \
  "$BUILD_DIR/DEBIAN" \
  "$BUILD_DIR/opt/pocketbeam" \
  "$BUILD_DIR/usr/bin" \
  "$BUILD_DIR/var/lib/pocketbeam/storage"
```

Copy runtime files:

```bash
cp -R server frontend "$BUILD_DIR/opt/pocketbeam/"
cp requirements.txt "$BUILD_DIR/opt/pocketbeam/"
```

## 2. Add package metadata

```bash
cat > "$BUILD_DIR/DEBIAN/control" <<EOF
Package: pocketbeam
Version: $VERSION
Section: net
Priority: optional
Architecture: all
Depends: python3 (>= 3.11), python3-venv, python3-pip
Maintainer: PocketBeam Maintainers <noreply@example.invalid>
Homepage: https://github.com/kvnsai/pocketbeam
Description: Private local-network file sharing
 PocketBeam shares files directly between devices on a trusted Wi-Fi or LAN.
EOF
```

Replace the maintainer address before publishing an official package.

## 3. Add maintainer scripts

Post-install script:

```bash
cat > "$BUILD_DIR/DEBIAN/postinst" <<'EOF'
#!/usr/bin/env bash
set -e

python3 -m venv /opt/pocketbeam/venv
/opt/pocketbeam/venv/bin/python -m pip install --disable-pip-version-check \
  -r /opt/pocketbeam/requirements.txt
chmod 755 /opt/pocketbeam/venv/bin/python
mkdir -p /var/lib/pocketbeam/storage
exit 0
EOF
chmod 755 "$BUILD_DIR/DEBIAN/postinst"
```

Pre-removal script:

```bash
cat > "$BUILD_DIR/DEBIAN/prerm" <<'EOF'
#!/usr/bin/env bash
set -e
rm -rf /opt/pocketbeam/venv
exit 0
EOF
chmod 755 "$BUILD_DIR/DEBIAN/prerm"
```

The launcher:

```bash
cat > "$BUILD_DIR/usr/bin/pocketbeam" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail

export WIFI_SHARE_STORAGE="${WIFI_SHARE_STORAGE:-/var/lib/pocketbeam/storage}"
cd /opt/pocketbeam
exec /opt/pocketbeam/venv/bin/python -m server.main "$@"
EOF
chmod 755 "$BUILD_DIR/usr/bin/pocketbeam"
```

## 4. Build and inspect

```bash
dpkg-deb --build "$BUILD_DIR" "pocketbeam_${VERSION}_all.deb"
dpkg-deb --info "pocketbeam_${VERSION}_all.deb"
dpkg-deb --contents "pocketbeam_${VERSION}_all.deb"
```

Check maintainer scripts and file permissions with:

```bash
lintian "pocketbeam_${VERSION}_all.deb"
```

`lintian` reports policy warnings; review them before publishing.

## 5. Install and test

```bash
sudo apt install "./pocketbeam_${VERSION}_all.deb"
pocketbeam --help
pocketbeam --version
pocketbeam --port 9000
```

Remove the package while preserving shared files:

```bash
sudo apt remove pocketbeam
```

Purge with shared data:

```bash
sudo apt remove pocketbeam
sudo rm -rf /var/lib/pocketbeam
```

Do not run destructive data deletion automatically in `postrm` unless the
package policy and user expectation explicitly require it.

## Releasing

Upload the `.deb` to:

<https://github.com/kvnsai/pocketbeam/releases>

Include a SHA-256 checksum and installation instructions.
