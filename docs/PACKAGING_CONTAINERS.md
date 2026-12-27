# Containerized PocketBeam Package Builds

Use containers to build Debian and RPM packages without installing each
distribution's build toolchain on the host. Examples below use Podman, but
`podman` can be replaced with `docker`.

## Layout

Run all commands from the PocketBeam repository root. The generated packages are
written to `dist/`.

```bash
mkdir -p dist
```

Mount the repository read-only where practical and copy generated output into
`dist`.

## Debian build container

Run an Ubuntu container:

```bash
podman run --rm -it \
  -v "$PWD:/src:ro,Z" \
  -v "$PWD/dist:/dist:Z" \
  ubuntu:24.04 bash
```

Inside the container:

```bash
apt-get update
apt-get install -y dpkg-dev python3 python3-venv

VERSION=1.0.0
PKG=/tmp/pocketbeam-deb
mkdir -p "$PKG"/{DEBIAN,opt/pocketbeam,usr/bin,var/lib/pocketbeam/storage}

cp -R /src/server /src/frontend "$PKG/opt/pocketbeam/"
cp /src/requirements.txt "$PKG/opt/pocketbeam/"

cat > "$PKG/DEBIAN/control" <<EOF
Package: pocketbeam
Version: $VERSION
Section: net
Priority: optional
Architecture: all
Depends: python3 (>= 3.11), python3-venv, python3-pip
Maintainer: PocketBeam Maintainers <noreply@example.invalid>
Homepage: https://github.com/kvnsai/pocketbeam
Description: Private local-network file sharing
 PocketBeam shares files directly between devices on a trusted local network.
EOF

cat > "$PKG/DEBIAN/postinst" <<'EOF'
#!/usr/bin/env bash
set -e
python3 -m venv /opt/pocketbeam/venv
/opt/pocketbeam/venv/bin/python -m pip install --disable-pip-version-check \
  -r /opt/pocketbeam/requirements.txt
mkdir -p /var/lib/pocketbeam/storage
exit 0
EOF
chmod 755 "$PKG/DEBIAN/postinst"

cat > "$PKG/usr/bin/pocketbeam" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
export WIFI_SHARE_STORAGE="${WIFI_SHARE_STORAGE:-/var/lib/pocketbeam/storage}"
cd /opt/pocketbeam
exec /opt/pocketbeam/venv/bin/python -m server.main "$@"
EOF
chmod 755 "$PKG/usr/bin/pocketbeam"

dpkg-deb --build "$PKG" "/dist/pocketbeam_${VERSION}_all.deb"
exit
```

## RPM build container

Run a Fedora container:

```bash
podman run --rm -it \
  -v "$PWD:/src:ro,Z" \
  -v "$PWD/dist:/dist:Z" \
  fedora:latest bash
```

Inside the container:

```bash
dnf install -y rpm-build rpmdevtools tar python3
rpmdev-setuptree

cd /tmp
rm -rf /tmp/pocketbeam
cp -a /src /tmp/pocketbeam
tar \
  --exclude=.git \
  --exclude=.venv \
  --exclude=storage \
  --exclude=uploads \
  --exclude=dist \
  --exclude='__pycache__' \
  -czf "$HOME/rpmbuild/SOURCES/pocketbeam-1.0.0.tar.gz" \
  -C /tmp pocketbeam
```

Create the spec using [PACKAGING_RPM.md](PACKAGING_RPM.md), copy it to
`~/rpmbuild/SPECS/pocketbeam.spec`, and build:

```bash
rpmbuild -ba "$HOME/rpmbuild/SPECS/pocketbeam.spec"
cp "$HOME"/rpmbuild/RPMS/noarch/pocketbeam-*.rpm /dist/
exit
```

## Build both packages non-interactively

The repository scripts accept the release version and write artifacts to
`dist/` inside the repository:

```bash
podman run --rm \
  -v "$PWD:/src:ro,Z" \
  -v "$PWD/dist:/dist:Z" \
  ubuntu:24.04 bash -c '
    apt-get update &&
    apt-get install -y dpkg-dev python3 python3-venv &&
    /src/packaging/build-deb.sh 1.0.0
  '

podman run --rm \
  -v "$PWD:/src:ro,Z" \
  -v "$PWD/dist:/dist:Z" \
  fedora:latest bash -c '
    dnf install -y rpm-build rpmdevtools python3 &&
    /src/packaging/build-rpm.sh 1.0.0
  '
```

For automation, create two shell scripts that contain the commands above and
invoke containers without `-it`:

```bash
podman run --rm \
  -v "$PWD:/src:ro,Z" \
  -v "$PWD/dist:/dist:Z" \
  ubuntu:24.04 bash /src/packaging/build-deb.sh

podman run --rm \
  -v "$PWD:/src:ro,Z" \
  -v "$PWD/dist:/dist:Z" \
  fedora:latest bash /src/packaging/build-rpm.sh
```

Do not mount Docker or Podman sockets inside build containers.

## Verification matrix

Test generated packages in clean containers or VMs matching the target
distribution:

```bash
podman run --rm -it ubuntu:24.04 bash
podman run --rm -it fedora:latest bash
```

Verify in each target:

- Package installation.
- `pocketbeam --help`.
- `pocketbeam --version`.
- `pocketbeam --port 9000`.
- Upload, list, download, and delete operations.
- Upgrade from the previous version.
- Removal while preserving `/var/lib/pocketbeam/storage`.

## Release recommendations

- Build from a tagged Git commit.
- Pin container image digests for fully reproducible releases.
- Include `.sha256` checksums with every package.
- Keep package version and PocketBeam `--version` synchronized.
- Test upgrades, not only fresh installs.
- Sign DEB/RPM repository metadata if distributing a package repository.
- Keep shared files outside `/opt/pocketbeam`.
