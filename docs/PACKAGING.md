# Building PocketBeam Installer Archives

This guide creates the portable ZIP installer users can download from GitHub.

## Prerequisites

- Git
- `zip`
- A clean PocketBeam checkout
- Access to the GitHub repository and Releases

## 1. Prepare a release

Update the application version consistently:

- `server/main.py`
- `server.main` CLI `--version`
- packaging metadata

Validate the release:

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python -m compileall -q server
node --check frontend/app.js
bash -n install.sh
bash -n uninstall.sh
./.venv/bin/python -m server.main --help
```

Do not include the local virtual environment or shared storage in a release
archive.

## 2. Create the ZIP

The repository includes a script that performs the archive and checksum steps:

```bash
./packaging/build-zip.sh 1.0.0
```

The required argument is the release version. The output is:

- `dist/pocketbeam-1.0.0-installer.zip`
- `dist/pocketbeam-1.0.0-installer.zip.sha256`

The manual form is:

From the parent directory of the repository:

```bash
VERSION=1.0.0
zip -r "pocketbeam-${VERSION}-installer.zip" pocketbeam \
  -x 'pocketbeam/.venv/*' \
     'pocketbeam/.git/*' \
     'pocketbeam/storage/*' \
     'pocketbeam/uploads/*' \
     'pocketbeam/__pycache__/*' \
     'pocketbeam/**/__pycache__/*'
```

Keep the following in the archive:

```text
pocketbeam/
├── docs/
├── frontend/
├── server/
├── README.md
├── install.sh
├── requirements.txt
└── uninstall.sh
```

The scripts must remain executable:

```bash
chmod +x pocketbeam/install.sh pocketbeam/uninstall.sh
```

## 3. Test the archive

Extract and install in a temporary location:

```bash
TEST_DIR="$(mktemp -d)"
unzip "pocketbeam-${VERSION}-installer.zip" -d "$TEST_DIR"
cd "$TEST_DIR/pocketbeam"
./install.sh
pocketbeam --help
cd -
rm -rf "$TEST_DIR"
```

For a test that does not affect the current user's installation, set installer
overrides:

```bash
TEST_DIR="$(mktemp -d)"
POCKETBEAM_INSTALL_DIR="$TEST_DIR/app" \
POCKETBEAM_BIN_DIR="$TEST_DIR/bin" \
POCKETBEAM_DATA_DIR="$TEST_DIR/data" \
./install.sh
```

## 4. Generate a checksum

```bash
sha256sum "pocketbeam-${VERSION}-installer.zip" \
  > "pocketbeam-${VERSION}-installer.zip.sha256"
```

## 5. Publish to GitHub Releases

Tag and push the source:

```bash
git tag -a v1.0.0 -m "PocketBeam 1.0.0"
git push origin v1.0.0
```

Open:

<https://github.com/kvnsai/pocketbeam/releases/new>

Select the tag and upload:

- `pocketbeam-1.0.0-installer.zip`
- `pocketbeam-1.0.0-installer.zip.sha256`

The expected ZIP release URL is:

```text
https://github.com/kvnsai/pocketbeam/releases/download/v1.0.0/pocketbeam-1.0.0-installer.zip
```

## 6. User installation

Users can download the ZIP, extract it, and run:

```bash
unzip pocketbeam-1.0.0-installer.zip
cd pocketbeam
chmod +x install.sh
./install.sh
pocketbeam --help
```

See [PACKAGING_CONTAINERS.md](PACKAGING_CONTAINERS.md) for a reproducible build
environment and release automation starting point.
