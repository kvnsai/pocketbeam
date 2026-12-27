import re
import os
import json
import math
import hashlib
import shutil
import uuid
import zipfile
from threading import Lock
from tempfile import SpooledTemporaryFile
from pathlib import Path
from time import time
from fastapi import UploadFile, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from .config import (
    STORAGE_DIR,
    UPLOAD_TMP_DIR,
    UPLOAD_DB_PATH,
    CHUNK_SIZE,
    MAX_UPLOAD_BYTES,
)
from .upload_store import UploadStore

ID_RE = re.compile(r"^[0-9a-f]{32}$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
STORAGE_LOCK = Lock()
UPLOAD_LOCK = Lock()
upload_store = UploadStore(UPLOAD_DB_PATH)
ARCHIVE_TEMP_PREFIX = ".wifi-share-archive-"
MAX_CHUNK_BYTES = 64 * 1024**2

def safe_filename(name: str) -> str:
    # Strip any client-supplied path and remove control characters.
    name = name.replace("\\", "/").split("/")[-1]
    name = "".join(ch for ch in name if ch.isprintable())
    name = name.strip().strip(".")
    if not name:
        name = "uploaded-file"
    return name[:180]

def _validate_sha256(checksum: str | None) -> str | None:
    if checksum is None or checksum == "":
        return None
    normalized = checksum.strip().lower()
    if not SHA256_RE.fullmatch(normalized):
        raise HTTPException(400, "Invalid SHA-256 checksum")
    return normalized

def _upload_meta_path(upload_id: str) -> Path:
    return UPLOAD_TMP_DIR / upload_id / "meta.json"

def _upload_chunks_dir(upload_id: str) -> Path:
    return UPLOAD_TMP_DIR / upload_id / "chunks"

def _upload_dir(upload_id: str) -> Path:
    return UPLOAD_TMP_DIR / upload_id

def _load_upload_meta(upload_id: str) -> dict:
    if not ID_RE.fullmatch(upload_id):
        raise HTTPException(404, "Upload not found")
    meta_path = _upload_meta_path(upload_id)
    if not meta_path.is_file():
        db_meta = upload_store.get_upload(upload_id)
        if not db_meta:
            raise HTTPException(404, "Upload not found")
        return db_meta
    try:
        return json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        raise HTTPException(409, "Upload metadata is corrupted") from None

def _write_upload_meta(upload_id: str, payload: dict) -> None:
    upload_dir = _upload_dir(upload_id)
    upload_dir.mkdir(parents=True, exist_ok=True)
    tmp_path = upload_dir / "meta.json.tmp"
    tmp_path.write_text(json.dumps(payload), encoding="utf-8")
    tmp_path.replace(_upload_meta_path(upload_id))

def _update_upload_meta_activity(upload_id: str) -> None:
    with UPLOAD_LOCK:
        meta = _load_upload_meta(upload_id)
        meta["updated_at"] = int(time())
        _write_upload_meta(upload_id, meta)

def _chunk_filename(index: int) -> str:
    return f"{index:08d}.part"

def _uploaded_chunk_indexes(upload_id: str) -> list[int]:
    db_indexes = upload_store.received_chunks(upload_id)
    if db_indexes:
        return db_indexes
    indexes: list[int] = []
    chunks_dir = _upload_chunks_dir(upload_id)
    if not chunks_dir.is_dir():
        return indexes
    for path in chunks_dir.iterdir():
        if not path.is_file() or not path.name.endswith(".part"):
            continue
        prefix = path.name[:-5]
        if prefix.isdigit():
            indexes.append(int(prefix))
    return sorted(set(indexes))

def _upload_status(upload_id: str, meta: dict) -> dict:
    uploaded = _uploaded_chunk_indexes(upload_id)
    chunk_count = meta["chunk_count"]
    uploaded_set = set(uploaded)
    missing = [idx for idx in range(chunk_count) if idx not in uploaded_set]
    return {
        "upload_id": upload_id,
        "filename": meta["filename"],
        "total_size": meta["total_size"],
        "chunk_size": meta["chunk_size"],
        "chunk_count": chunk_count,
        "uploaded_chunks": uploaded,
        "missing_chunks": missing,
    }

def initialize_chunked_upload(
    filename: str,
    total_size: int,
    chunk_size: int,
    expected_sha256: str | None = None,
    upload_id: str | None = None,
    owner: str | None = None,
) -> dict:
    if total_size <= 0:
        raise HTTPException(400, "File size must be greater than zero")
    if total_size > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "File exceeds configured upload limit")
    if chunk_size <= 0:
        raise HTTPException(400, "Chunk size must be greater than zero")
    if chunk_size > MAX_CHUNK_BYTES:
        raise HTTPException(400, f"Chunk size must be at most {MAX_CHUNK_BYTES} bytes")
    safe_name = safe_filename(filename)
    normalized_sha = _validate_sha256(expected_sha256)
    chunk_count = math.ceil(total_size / chunk_size)
    meta_payload = {
        "filename": safe_name,
        "total_size": total_size,
        "chunk_size": chunk_size,
        "chunk_count": chunk_count,
        "expected_sha256": normalized_sha,
        "created_at": int(time()),
        "updated_at": int(time()),
    }

    UPLOAD_TMP_DIR.mkdir(parents=True, exist_ok=True)
    with UPLOAD_LOCK:
        if upload_id:
            meta = _load_upload_meta(upload_id)
            for key in ("filename", "total_size", "chunk_size", "expected_sha256"):
                if meta.get(key) != meta_payload.get(key):
                    raise HTTPException(
                        409,
                        "Existing upload metadata does not match this file. Start a new upload.",
                    )
            upload_store.touch(upload_id)
            return _upload_status(upload_id, meta)

        while True:
            created_id = uuid.uuid4().hex
            upload_dir = _upload_dir(created_id)
            if not upload_dir.exists():
                break
        _upload_chunks_dir(created_id).mkdir(parents=True, exist_ok=True)
        _write_upload_meta(created_id, meta_payload)
        upload_store.create_upload(
            created_id,
            meta_payload["filename"],
            meta_payload["total_size"],
            meta_payload["chunk_size"],
            meta_payload["chunk_count"],
            meta_payload["expected_sha256"],
            owner,
        )
        return _upload_status(created_id, meta_payload)

def get_chunked_upload_status(upload_id: str) -> dict:
    meta = _load_upload_meta(upload_id)
    return _upload_status(upload_id, meta)

def save_upload_chunk(upload_id: str, chunk_index: int, data: bytes) -> dict:
    meta = _load_upload_meta(upload_id)
    if chunk_index < 0 or chunk_index >= meta["chunk_count"]:
        raise HTTPException(400, "Chunk index is out of range")

    expected_size = meta["chunk_size"]
    if chunk_index == meta["chunk_count"] - 1:
        remainder = meta["total_size"] % meta["chunk_size"]
        if remainder:
            expected_size = remainder
    if len(data) != expected_size:
        raise HTTPException(
            400,
            f"Chunk size mismatch for chunk {chunk_index}. Expected {expected_size} bytes.",
        )

    chunks_dir = _upload_chunks_dir(upload_id)
    chunks_dir.mkdir(parents=True, exist_ok=True)
    final_path = chunks_dir / _chunk_filename(chunk_index)
    tmp_path = chunks_dir / f"{_chunk_filename(chunk_index)}.tmp"
    tmp_path.write_bytes(data)
    tmp_path.replace(final_path)
    _update_upload_meta_activity(upload_id)
    upload_store.mark_chunk(upload_id, chunk_index, len(data))
    return {
        "upload_id": upload_id,
        "chunk_index": chunk_index,
        "received_bytes": len(data),
    }

def complete_chunked_upload(upload_id: str) -> dict:
    meta = _load_upload_meta(upload_id)
    status = _upload_status(upload_id, meta)
    if status["missing_chunks"]:
        raise HTTPException(
            409,
            {
                "message": "Upload is incomplete",
                "missing_chunks": status["missing_chunks"],
            },
        )

    upload_dir = _upload_dir(upload_id)
    chunks_dir = _upload_chunks_dir(upload_id)
    assembled_tmp = upload_dir / "assembled.tmp"
    hasher = hashlib.sha256()
    written = 0

    try:
        with assembled_tmp.open("wb") as target:
            for idx in range(meta["chunk_count"]):
                chunk_path = chunks_dir / _chunk_filename(idx)
                chunk_data = chunk_path.read_bytes()
                target.write(chunk_data)
                hasher.update(chunk_data)
                written += len(chunk_data)
    except OSError:
        assembled_tmp.unlink(missing_ok=True)
        raise HTTPException(500, "Failed to assemble uploaded chunks") from None

    if written != meta["total_size"]:
        assembled_tmp.unlink(missing_ok=True)
        raise HTTPException(409, "Assembled file size does not match metadata")

    sha256 = hasher.hexdigest()
    expected = meta.get("expected_sha256")
    if expected and sha256 != expected:
        assembled_tmp.unlink(missing_ok=True)
        raise HTTPException(409, "SHA-256 checksum verification failed")

    STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    file_id = uuid.uuid4().hex
    destination = STORAGE_DIR / f"{file_id}__{meta['filename']}"
    assembled_tmp.replace(destination)
    shutil.rmtree(upload_dir, ignore_errors=True)
    upload_store.mark_completed(upload_id)
    return {
        "id": file_id,
        "name": meta["filename"],
        "size": destination.stat().st_size,
        "sha256": sha256,
    }

def abort_chunked_upload(upload_id: str) -> None:
    if not ID_RE.fullmatch(upload_id):
        raise HTTPException(404, "Upload not found")
    upload_dir = _upload_dir(upload_id)
    if not upload_dir.exists():
        if not upload_store.get_upload(upload_id):
            raise HTTPException(404, "Upload not found")
    shutil.rmtree(upload_dir, ignore_errors=True)
    upload_store.delete_upload(upload_id)

def cleanup_stale_uploads(stale_seconds: int) -> dict:
    UPLOAD_TMP_DIR.mkdir(parents=True, exist_ok=True)
    removed = 0
    errors: list[str] = []
    now = int(time())
    stale_ids = upload_store.stale_upload_ids(stale_seconds)
    for stale_id in stale_ids:
        upload_dir = _upload_dir(stale_id)
        shutil.rmtree(upload_dir, ignore_errors=True)
        upload_store.delete_upload(stale_id)
        removed += 1
    with UPLOAD_LOCK:
        for path in UPLOAD_TMP_DIR.iterdir():
            if not path.is_dir():
                continue
            meta_path = path / "meta.json"
            if not meta_path.is_file():
                try:
                    shutil.rmtree(path, ignore_errors=True)
                    removed += 1
                except OSError as error:
                    errors.append(f"{path.name}: {error}")
                continue
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
                last_seen = int(meta.get("updated_at") or meta.get("created_at") or 0)
                if last_seen <= 0 or now - last_seen >= stale_seconds:
                    shutil.rmtree(path, ignore_errors=True)
                    removed += 1
            except (OSError, ValueError, json.JSONDecodeError) as error:
                errors.append(f"{path.name}: {error}")
    return {"removed": removed, "errors": errors}

def upload_progress_snapshot(owner: str | None = None) -> list[dict]:
    now = int(time())
    records = []
    for upload in upload_store.active_uploads():
        if owner is not None and upload["owner"] != owner:
            continue
        uploaded_chunks = upload["uploaded_chunks"]
        transferred = uploaded_chunks * upload["chunk_size"]
        if uploaded_chunks >= upload["chunk_count"]:
            transferred = upload["total_size"]
        else:
            transferred = min(transferred, upload["total_size"])
        total = upload["total_size"]
        elapsed = max(1, now - upload["updated_at"])
        records.append({
            "id": upload["upload_id"],
            "kind": "upload",
            "filename": upload["filename"],
            "source": "server" if upload["owner"] == "admin" else "client",
            "transferred": transferred,
            "total": total,
            "percent": round(transferred / total * 100, 1) if total else 0,
            "speed_bps": 0,
            "eta_seconds": None,
            "updated_at": upload["updated_at"],
            "complete": False,
            "chunks": f"{uploaded_chunks}/{upload['chunk_count']}",
            "elapsed_seconds": elapsed,
        })
    return records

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
