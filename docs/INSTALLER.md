# Installer, Uninstaller, and CLI

## Installation model

`install.sh` installs PocketBeam without root privileges by default:

- Installation: `~/.local/share/pocketbeam`
- Virtual environment: `~/.local/share/pocketbeam/venv`
- Shared data: `~/.local/share/pocketbeam/data`
- CLI: `~/.local/bin/pocketbeam`

XDG `DATA_HOME`, `POCKETBEAM_INSTALL_DIR`, `POCKETBEAM_BIN_DIR`, and
`POCKETBEAM_DATA_DIR` can override these paths.

## Installer sequence

1. Verify Python 3.11+.
2. Detect a previous installation and uninstall it safely.
3. Preserve shared data and temporary uploads unless explicitly configured otherwise.
4. Create clean installation, binary, and storage directories.
5. Copy backend and frontend code.
6. Copy requirements and uninstaller.
7. Create a new virtual environment.
8. Install Python requirements.
9. Generate the launcher.
10. Print storage and PATH information.

Running `./install.sh` again performs an upgrade/reinstall:

```bash
./install.sh
```

The previous launcher, server/frontend copy, and virtual environment are
removed before the new files are installed. Shared storage under `data/` is
preserved.

## Launcher

The launcher records absolute install and data paths at installation time. It:

1. Sets `WIFI_SHARE_STORAGE` when the user did not already set one.
2. Changes into the installation directory.
3. Starts `python -m server.main` with all CLI arguments.

This allows:

```bash
pocketbeam --help
pocketbeam --port 9000
```

## Uninstaller behavior

Default:

```bash
./uninstall.sh
```

Removes the command, application code, and virtual environment while preserving
shared files.

Explicit data deletion:

```bash
./uninstall.sh --remove-data
```

The uninstaller rejects unsafe root-like installation/data paths.

## Upgrade behavior

Running the installer over an existing installation:

- Replaces copied code.
- Keeps the current virtual environment.
- Reinstalls/updates declared requirements.
- Regenerates the launcher.
- Preserves data under the configured data path.

## Beginner installer debugging

If `venv` creation fails, install the operating system's Python venv package.

If `pocketbeam` is not found:

```bash
export PATH="$HOME/.local/bin:$PATH"
```

Add that line to the user's shell profile for persistence.

For package-distribution workflows, read the files under
[PACKAGING.md](PACKAGING.md).
