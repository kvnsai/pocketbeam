# PocketBeam Developer Guide

Welcome to PocketBeam development. These documents are ordered so a beginner
can first run the project, then understand one area at a time.

## Start here

1. [Development overview](DEVELOPMENT.md) — project purpose, structure, and
   contribution workflow.
2. [Local setup](SETUP.md) — create an environment and run PocketBeam.
3. [Architecture](ARCHITECTURE.md) — understand the request and data flow.
4. [Backend](BACKEND.md) — learn how FastAPI routes and services fit together.
5. [Frontend](FRONTEND.md) — learn how the browser dashboard works.

## Features by area

- [Authentication and sessions](AUTHENTICATION.md)
- [Files and storage](STORAGE.md)
- [API reference](API.md)
- [Security model](SECURITY.md)
- [Testing and validation](TESTING.md)
- [Installer and CLI](INSTALLER.md)
- [Configuration](CONFIGURATION.md)
- [Original project plan](PROJECT_PLAN.md)

## Release packaging

- [Portable installer ZIP](PACKAGING.md)
- [Debian package](PACKAGING_DEB.md)
- [RPM package](PACKAGING_RPM.md)
- [Containerized DEB/RPM builds](PACKAGING_CONTAINERS.md)

## Recommended reading path

If this is your first contribution:

1. Follow [SETUP.md](SETUP.md).
2. Start PocketBeam and pair a second device or browser.
3. Upload, list, download, and delete a small test file.
4. Read [ARCHITECTURE.md](ARCHITECTURE.md).
5. Select the frontend or backend guide for the area you want to change.
6. Read [TESTING.md](TESTING.md) before submitting changes.

## Documentation conventions

- Paths are relative to the repository root unless stated otherwise.
- `server` refers to the computer running PocketBeam.
- `client` refers to the browser on another device.
- `admin` refers to the loopback-only server dashboard.
- Configuration values beginning with `WIFI_SHARE_` are environment variables.
