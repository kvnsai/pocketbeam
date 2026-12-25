import re
import os
import shutil
import uuid
import zipfile
from threading import Lock
from tempfile import SpooledTemporaryFile
from pathlib import Path
from fastapi import UploadFile, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from .config import STORAGE_DIR, CHUNK_SIZE, MAX_UPLOAD_BYTES

ID_RE = re.compile(r"^[0-9a-f]{32}$")
STORAGE_LOCK = Lock()
ARCHIVE_TEMP_PREFIX = ".wifi-share-archive-"

def safe_filename(name: str) -> str:
    # Strip any client-supplied path and remove control characters.
    name = name.replace("\\", "/").split("/")[-1]
    name = "".join(ch for ch in name if ch.isprintable())
    name = name.strip().strip(".")
    if not name:
        name = "uploaded-file"
    return name[:180]

async def save_upload(upload: UploadFile) -> dict:
    STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    file_id = uuid.uuid4().hex
    original_name = safe_filename(upload.filename or "uploaded-file")
    destination = STORAGE_DIR / f"{file_id}__{original_name}"
    total = 0

    try:
        with destination.open("wb") as output:
            while chunk := await upload.read(CHUNK_SIZE):
                total += len(chunk)
                if total > MAX_UPLOAD_BYTES:
                    raise HTTPException(413, "File exceeds configured upload limit")
                output.write(chunk)
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    finally:
        await upload.close()

    return {"id": file_id, "name": original_name, "size": total}

async def save_uploads(uploads: list[UploadFile]) -> list[dict]:
    saved: list[dict] = []
    try:
        for upload in uploads:
            saved.append(await save_upload(upload))
    except Exception:
        for item in saved:
            delete_file(item["id"])
        raise
    return saved

def safe_archive_path(path: str) -> Path:
    parts = [safe_filename(part) for part in path.replace("\\", "/").split("/")]
    if not parts or any(part in ("", ".", "..") for part in parts):
        raise HTTPException(400, "Invalid directory file path")
    return Path(*parts)

async def save_directory_archive(
    uploads: list[UploadFile], relative_paths: list[str]
) -> dict:
    if not uploads:
        raise HTTPException(400, "Choose a directory containing files")
    if len(uploads) != len(relative_paths):
        raise HTTPException(400, "Directory path information is incomplete")

    archive_paths = [safe_archive_path(path) for path in relative_paths]
    roots = {path.parts[0] for path in archive_paths}
    if len(roots) != 1:
        raise HTTPException(400, "Files must belong to one directory")

    archive_name = safe_filename(next(iter(roots))) + ".zip"
    file_id = uuid.uuid4().hex
    destination = STORAGE_DIR / f"{file_id}__{archive_name}"
    total = 0
    STORAGE_DIR.mkdir(parents=True, exist_ok=True)

    try:
        with zipfile.ZipFile(
            destination,
            "w",
            compression=zipfile.ZIP_DEFLATED,
            compresslevel=9,
            allowZip64=True,
        ) as archive:
            for upload, archive_path in zip(uploads, archive_paths):
                with archive.open(archive_path.as_posix(), "w") as member:
                    file_total = 0
                    while chunk := await upload.read(CHUNK_SIZE):
                        file_total += len(chunk)
                        total += len(chunk)
                        if file_total > MAX_UPLOAD_BYTES or total > MAX_UPLOAD_BYTES:
                            raise HTTPException(
                                413, "Directory exceeds configured upload limit"
                            )
                        member.write(chunk)
                await upload.close()
    except Exception:
        destination.unlink(missing_ok=True)
        for upload in uploads:
            await upload.close()
        raise

    return {
        "id": file_id,
        "name": archive_name,
        "size": destination.stat().st_size,
        "uncompressed_size": total,
    }

def find_file(file_id: str) -> Path:
    if not ID_RE.fullmatch(file_id):
        raise HTTPException(404, "File not found")
    matches = list(STORAGE_DIR.glob(f"{file_id}__*"))
    if not matches or not matches[0].is_file():
        raise HTTPException(404, "File not found")
    return matches[0]

def _adopt_storage_file(path: Path) -> None:
    destination = STORAGE_DIR / f"{uuid.uuid4().hex}__{safe_filename(path.name)}"
    path.replace(destination)

def _archive_storage_directory(directory: Path) -> None:
    file_id = uuid.uuid4().hex
    archive_name = f"{safe_filename(directory.name)}.zip"
    destination = STORAGE_DIR / f"{file_id}__{archive_name}"
    temporary = STORAGE_DIR / f"{ARCHIVE_TEMP_PREFIX}{file_id}.tmp"

    try:
        with zipfile.ZipFile(
            temporary,
            "w",
            compression=zipfile.ZIP_DEFLATED,
            compresslevel=9,
            allowZip64=True,
        ) as archive:
            for current, dir_names, file_names in os.walk(directory, followlinks=False):
                current_path = Path(current)
                relative_dir = current_path.relative_to(directory)
                archive_dir = Path(directory.name) / relative_dir
                archive.writestr(f"{archive_dir.as_posix().rstrip('/')}/", b"")

                dir_names[:] = [
                    name for name in dir_names
                    if not (current_path / name).is_symlink()
                ]
                for name in file_names:
                    source = current_path / name
                    if source.is_symlink():
                        continue
                    archive.write(source, (archive_dir / name).as_posix())

        temporary.replace(destination)
        try:
            shutil.rmtree(directory)
        except OSError:
            destination.unlink(missing_ok=True)
            raise
    finally:
        temporary.unlink(missing_ok=True)

def synchronize_storage() -> dict:
    STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    imported_files = 0
    archived_directories = 0
    errors: list[str] = []

    with STORAGE_LOCK:
        for path in list(STORAGE_DIR.iterdir()):
            if path.name.startswith(ARCHIVE_TEMP_PREFIX):
                if path.is_file():
                    path.unlink(missing_ok=True)
                continue
            if path.is_symlink():
                errors.append(f"Skipped symbolic link: {path.name}")
                continue
            try:
                if path.is_dir():
                    _archive_storage_directory(path)
                    archived_directories += 1
                elif path.is_file() and not (
                    "__" in path.name and ID_RE.fullmatch(path.name.split("__", 1)[0])
                ):
                    _adopt_storage_file(path)
                    imported_files += 1
            except OSError as error:
                errors.append(f"{path.name}: {error}")

    return {
        "imported_files": imported_files,
        "archived_directories": archived_directories,
        "errors": errors,
    }

def list_files() -> list[dict]:
    STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    synchronize_storage()
    results = []
    for path in STORAGE_DIR.iterdir():
        if not path.is_file() or "__" not in path.name:
            continue
        file_id, name = path.name.split("__", 1)
        if ID_RE.fullmatch(file_id):
            results.append({
                "id": file_id,
                "name": name,
                "size": path.stat().st_size
            })
    return sorted(results, key=lambda item: item["name"].lower())

def download_response(file_id: str) -> FileResponse:
    path = find_file(file_id)
    filename = path.name.split("__", 1)[1]
    return FileResponse(path, filename=filename, media_type="application/octet-stream")

def delete_file(file_id: str) -> None:
    find_file(file_id).unlink()

def delete_files(file_ids: list[str]) -> dict:
    unique_ids = list(dict.fromkeys(file_ids))
    paths = [find_file(file_id) for file_id in unique_ids]
    for path in paths:
        path.unlink()
    return {"deleted": len(paths)}

def download_files_response(file_ids: list[str]) -> StreamingResponse:
    unique_ids = list(dict.fromkeys(file_ids))
    if not unique_ids:
        raise HTTPException(400, "Select at least one file")

    paths = [find_file(file_id) for file_id in unique_ids]
    output = SpooledTemporaryFile(max_size=8 * 1024 * 1024, mode="w+b")
    with zipfile.ZipFile(
        output,
        "w",
        compression=zipfile.ZIP_DEFLATED,
        compresslevel=9,
        allowZip64=True,
    ) as archive:
        used_names: set[str] = set()
        for path in paths:
            filename = path.name.split("__", 1)[1]
            archive_name = filename
            suffix = 1
            while archive_name in used_names:
                archive_name = f"{Path(filename).stem}-{suffix}{Path(filename).suffix}"
                suffix += 1
            used_names.add(archive_name)
            archive.write(path, archive_name)
    output.seek(0)

    return StreamingResponse(
        output,
        media_type="application/zip",
        headers={
            "Content-Disposition": (
                f'attachment; filename="wifi-share-{len(unique_ids)}-files.zip"'
            )
        },
    )
