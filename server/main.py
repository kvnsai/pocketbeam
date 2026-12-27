import asyncio
import argparse
import logging
import secrets
import time
from threading import Lock
from contextlib import asynccontextmanager, suppress
from io import BytesIO
from urllib.parse import urlencode

import qrcode
from fastapi import FastAPI, UploadFile, File, Form, Header, HTTPException, Request
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from qrcode.image.svg import SvgPathImage

from .auth import AuthManager
from .config import (
    FRONTEND_DIR,
    STORAGE_DIR,
    TOKEN_TTL_SECONDS,
    HEARTBEAT_INTERVAL_SECONDS,
    SESSION_IDLE_TIMEOUT_SECONDS,
    STORAGE_SCAN_INTERVAL_SECONDS,
    UPLOAD_STALE_SECONDS,
    UPLOAD_CLEANUP_INTERVAL_SECONDS,
    HOST,
    PORT,
    DEFAULT_CHUNK_BYTES,
    DEFAULT_UPLOAD_CONCURRENCY,
    DOWNLOAD_TICKET_TTL_SECONDS,
    MAX_UPLOAD_BYTES,
)
from .network import get_lan_ip
from .transfer import (
    save_uploads,
    save_directory_archive,
    list_files,
    download_response,
    delete_file,
    delete_files,
    download_files_response,
    synchronize_storage,
    initialize_chunked_upload,
    get_chunked_upload_status,
    save_upload_chunk,
    complete_chunked_upload,
    abort_chunked_upload,
    cleanup_stale_uploads,
    upload_progress_snapshot,
)

logger = logging.getLogger(__name__)

async def scan_storage_periodically() -> None:
    while True:
        await asyncio.sleep(STORAGE_SCAN_INTERVAL_SECONDS)
        result = await asyncio.to_thread(synchronize_storage)
        for error in result["errors"]:
            logger.error("Storage synchronization failed: %s", error)

async def cleanup_uploads_periodically() -> None:
    while True:
        await asyncio.sleep(UPLOAD_CLEANUP_INTERVAL_SECONDS)
        result = await asyncio.to_thread(cleanup_stale_uploads, UPLOAD_STALE_SECONDS)
        for error in result["errors"]:
            logger.error("Stale upload cleanup failed: %s", error)

@asynccontextmanager
async def lifespan(_: FastAPI):
    result = await asyncio.to_thread(synchronize_storage)
    for error in result["errors"]:
        logger.error("Storage synchronization failed: %s", error)
    cleanup_result = await asyncio.to_thread(cleanup_stale_uploads, UPLOAD_STALE_SECONDS)
    for error in cleanup_result["errors"]:
        logger.error("Stale upload cleanup failed: %s", error)
    scan_task = asyncio.create_task(scan_storage_periodically())
    cleanup_task = asyncio.create_task(cleanup_uploads_periodically())
    try:
        yield
    finally:
        scan_task.cancel()
        cleanup_task.cancel()
        with suppress(asyncio.CancelledError):
            await scan_task
        with suppress(asyncio.CancelledError):
            await cleanup_task

app = FastAPI(title="PocketBeam", version="1.0.0", lifespan=lifespan)
app.state.port = PORT
auth = AuthManager(TOKEN_TTL_SECONDS, SESSION_IDLE_TIMEOUT_SECONDS)
STORAGE_DIR.mkdir(parents=True, exist_ok=True)

class PairRequest(BaseModel):
    token: str

class FileSelection(BaseModel):
    file_ids: list[str]

class UploadInitRequest(BaseModel):
    filename: str
    total_size: int
    chunk_size: int = DEFAULT_CHUNK_BYTES
    file_sha256: str | None = None
    upload_id: str | None = None

class DownloadTicketResponse(BaseModel):
    ticket: str
    url: str

class TransferProgressRequest(BaseModel):
    transfer_id: str
    kind: str
    filename: str
    transferred: int
    total: int
    speed_bps: float = 0
    eta_seconds: float | None = None
    complete: bool = False

class TransferRegistry:
    def __init__(self):
        self._lock = Lock()
        self._transfers: dict[str, dict] = {}

    def update(self, payload: TransferProgressRequest, source: str) -> None:
        if payload.total < 0 or payload.transferred < 0 or payload.transferred > payload.total:
            raise HTTPException(400, "Invalid transfer progress")
        key = payload.transfer_id
        with self._lock:
            self._transfers[key] = {
                "id": key,
                "kind": payload.kind,
                "filename": payload.filename,
                "source": source,
                "transferred": payload.transferred,
                "total": payload.total,
                "percent": (
                    round(payload.transferred / payload.total * 100, 1)
                    if payload.total else 0
                ),
                "speed_bps": payload.speed_bps,
                "eta_seconds": payload.eta_seconds,
                "updated_at": time.time(),
                "complete": payload.complete,
            }

    def remove(self, transfer_id: str) -> None:
        with self._lock:
            self._transfers.pop(transfer_id, None)

    def snapshot(self) -> list[dict]:
        now = time.time()
        with self._lock:
            retained = {}
            for key, value in self._transfers.items():
                if value["complete"] and now - value["updated_at"] > 15:
                    continue
                if not value["complete"] and now - value["updated_at"] > 120:
                    continue
                retained[key] = value
            self._transfers = retained
            return [dict(value) for value in retained.values()]

    def snapshot_with_uploads(self, owner: str | None = None) -> list[dict]:
        browser_records = self.snapshot()
        if owner is not None:
            browser_records = [
                record for record in browser_records
                if record["source"] == owner
            ]
        merged = {record["id"]: record for record in browser_records}
        for record in upload_progress_snapshot(owner):
            browser_record = merged.get(record["id"])
            if browser_record:
                record["speed_bps"] = browser_record.get("speed_bps", 0)
                record["eta_seconds"] = browser_record.get("eta_seconds")
                record["complete"] = browser_record.get("complete", False)
                record["updated_at"] = max(
                    record["updated_at"],
                    browser_record.get("updated_at", record["updated_at"]),
                )
            merged[record["id"]] = record
        return sorted(
            merged.values(),
            key=lambda record: record["updated_at"],
            reverse=True,
        )

transfers = TransferRegistry()

def report_chunk_transfer(upload_id: str, owner: str, complete: bool = False) -> None:
    status = get_chunked_upload_status(upload_id)
    uploaded = set(status["uploaded_chunks"])
    transferred = sum(
        min(
            status["chunk_size"],
            status["total_size"] - index * status["chunk_size"],
        )
        for index in uploaded
    )
    transferred = min(transferred, status["total_size"])
    percent = (
        round(transferred / status["total_size"] * 100, 1)
        if status["total_size"] else 0
    )
    transfers.update(
        TransferProgressRequest(
            transfer_id=upload_id,
            kind="upload",
            filename=status["filename"],
            transferred=transferred,
            total=status["total_size"],
            speed_bps=0,
            eta_seconds=None,
            complete=complete,
        ),
        owner,
    )

class DownloadTicketStore:
    def __init__(self):
        self._lock = Lock()
        self._tickets: dict[str, dict] = {}

    def issue(
        self,
        scope: str,
        file_ids: list[str],
        session_token: str | None = None,
    ) -> str:
        token = secrets.token_urlsafe(24)
        with self._lock:
            self._tickets[token] = {
                "scope": scope,
                "file_ids": list(dict.fromkeys(file_ids)),
                "session_token": session_token,
                "expires_at": time.time() + DOWNLOAD_TICKET_TTL_SECONDS,
            }
        return token

    def get(self, token: str, scope: str) -> dict:
        with self._lock:
            self._tickets = {
                key: value
                for key, value in self._tickets.items()
                if value["expires_at"] >= time.time()
            }
            payload = self._tickets.get(token)
        if not payload or payload["scope"] != scope:
            raise HTTPException(404, "Download ticket not found")
        if payload["expires_at"] < time.time():
            raise HTTPException(410, "Download ticket expired")
        payload["expires_at"] = time.time() + DOWNLOAD_TICKET_TTL_SECONDS
        return payload

download_tickets = DownloadTicketStore()

def require_local_admin(request: Request) -> None:
    if request.client is None or request.client.host not in ("127.0.0.1", "::1"):
        raise HTTPException(403, "Admin view is available only on the server computer")

def require_session(authorization: str | None):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Missing session credential")
    token = authorization[7:].strip()
    if not auth.touch_session(token):
        raise HTTPException(401, "Invalid or expired session")
    return token

@app.get("/api/status")
def status():
    return {
        **auth.status(),
        "server_ip": get_lan_ip(),
        "port": app.state.port,
        "default_chunk_bytes": DEFAULT_CHUNK_BYTES,
        "default_upload_concurrency": DEFAULT_UPLOAD_CONCURRENCY,
        "max_upload_bytes": MAX_UPLOAD_BYTES,
        "heartbeat_interval": HEARTBEAT_INTERVAL_SECONDS,
        "active_transfers": transfers.snapshot_with_uploads(),
    }

@app.get("/api/admin/pairing")
def admin_pairing(request: Request):
    require_local_admin(request)
    details = auth.pairing_details()
    details["client_url"] = (
        f"http://{get_lan_ip()}:{app.state.port}/?{urlencode({'token': details['token']})}"
        if details["token"]
        else ""
    )
    return details

@app.get("/api/admin/pairing/qr")
def admin_pairing_qr(request: Request):
    require_local_admin(request)
    details = auth.pairing_details()
    if not details["token"]:
        raise HTTPException(409, "Pairing is unavailable while a client is connected")

    client_url = (
        f"http://{get_lan_ip()}:{app.state.port}/?{urlencode({'token': details['token']})}"
    )
    qr = qrcode.make(client_url, image_factory=SvgPathImage)
    output = BytesIO()
    qr.save(output)
    return Response(
        content=output.getvalue(),
        media_type="image/svg+xml",
        headers={"Cache-Control": "no-store"},
    )

@app.post("/api/admin/upload")
async def admin_upload(request: Request, files: list[UploadFile] = File(...)):
    require_local_admin(request)
    return {"files": await save_uploads(files)}

@app.post("/api/admin/uploads/init")
def admin_uploads_init(payload: UploadInitRequest, request: Request):
    require_local_admin(request)
    return initialize_chunked_upload(
        filename=payload.filename,
        total_size=payload.total_size,
        chunk_size=payload.chunk_size,
        expected_sha256=payload.file_sha256,
        upload_id=payload.upload_id,
        owner="admin",
    )

@app.get("/api/admin/uploads/{upload_id}")
def admin_uploads_status(upload_id: str, request: Request):
    require_local_admin(request)
    return get_chunked_upload_status(upload_id)

@app.put("/api/admin/uploads/{upload_id}/chunks/{chunk_index}")
async def admin_upload_chunk(upload_id: str, chunk_index: int, request: Request):
    require_local_admin(request)
    data = await request.body()
    result = await asyncio.to_thread(save_upload_chunk, upload_id, chunk_index, data)
    await asyncio.to_thread(report_chunk_transfer, upload_id, "server")
    return result

@app.post("/api/admin/uploads/{upload_id}/complete")
async def admin_upload_complete(upload_id: str, request: Request):
    require_local_admin(request)
    result = await asyncio.to_thread(complete_chunked_upload, upload_id)
    await asyncio.to_thread(report_chunk_transfer, upload_id, "server", True)
    return result

@app.delete("/api/admin/uploads/{upload_id}")
def admin_upload_abort(upload_id: str, request: Request):
    require_local_admin(request)
    abort_chunked_upload(upload_id)
    transfers.remove(upload_id)
    return {"aborted": True}

@app.post("/api/admin/directory")
async def admin_directory(
    request: Request,
    files: list[UploadFile] = File(...),
    relative_paths: list[str] = Form(...),
):
    require_local_admin(request)
    return await save_directory_archive(files, relative_paths)

@app.post("/api/admin/disconnect")
def admin_disconnect(request: Request):
    require_local_admin(request)
    auth.disconnect_admin()
    return {"disconnected": True}

@app.get("/api/admin/files")
def admin_files(request: Request):
    require_local_admin(request)
    return {"files": list_files()}

@app.get("/api/admin/transfers")
def admin_transfers(request: Request):
    require_local_admin(request)
    return {"transfers": transfers.snapshot_with_uploads()}

@app.post("/api/admin/transfers/progress")
def admin_transfer_progress(payload: TransferProgressRequest, request: Request):
    require_local_admin(request)
    transfers.update(payload, "server")
    return {"tracked": True}

@app.get("/api/admin/download/{file_id}")
def admin_download(file_id: str, request: Request):
    require_local_admin(request)
    return download_response(file_id)

@app.post("/api/admin/download-ticket", response_model=DownloadTicketResponse)
def admin_download_ticket(payload: FileSelection, request: Request):
    require_local_admin(request)
    ticket = download_tickets.issue("admin", payload.file_ids)
    return {
        "ticket": ticket,
        "url": f"/api/admin/download/by-ticket/{ticket}",
    }

@app.get("/api/admin/download/by-ticket/{ticket}")
def admin_download_ticket_use(ticket: str, request: Request):
    require_local_admin(request)
    payload = download_tickets.get(ticket, "admin")
    file_ids = payload["file_ids"]
    if len(file_ids) == 1:
        return download_response(file_ids[0])
    return download_files_response(file_ids)

@app.post("/api/admin/download")
def admin_download_selected(payload: FileSelection, request: Request):
    require_local_admin(request)
    return download_files_response(payload.file_ids)

@app.delete("/api/admin/files")
def admin_remove_selected(payload: FileSelection, request: Request):
    require_local_admin(request)
    return delete_files(payload.file_ids)

@app.delete("/api/admin/files/{file_id}")
def admin_remove(file_id: str, request: Request):
    require_local_admin(request)
    delete_file(file_id)
    return {"deleted": 1}

@app.post("/api/pair")
def pair(payload: PairRequest):
    session_token = auth.pair(payload.token)
    if not session_token:
        raise HTTPException(401, "Invalid, expired, or unavailable pairing token")
    return {"session_token": session_token}

@app.post("/api/upload")
async def upload(
    files: list[UploadFile] = File(...),
    authorization: str | None = Header(default=None)
):
    require_session(authorization)
    return {"files": await save_uploads(files)}

@app.post("/api/uploads/init")
def uploads_init(payload: UploadInitRequest, authorization: str | None = Header(default=None)):
    require_session(authorization)
    return initialize_chunked_upload(
        filename=payload.filename,
        total_size=payload.total_size,
        chunk_size=payload.chunk_size,
        expected_sha256=payload.file_sha256,
        upload_id=payload.upload_id,
        owner="client",
    )

@app.get("/api/uploads/{upload_id}")
def uploads_status(upload_id: str, authorization: str | None = Header(default=None)):
    require_session(authorization)
    return get_chunked_upload_status(upload_id)

@app.put("/api/uploads/{upload_id}/chunks/{chunk_index}")
async def upload_chunk(
    upload_id: str,
    chunk_index: int,
    request: Request,
    authorization: str | None = Header(default=None),
):
    require_session(authorization)
    data = await request.body()
    result = await asyncio.to_thread(save_upload_chunk, upload_id, chunk_index, data)
    await asyncio.to_thread(report_chunk_transfer, upload_id, "client")
    return result

@app.post("/api/uploads/{upload_id}/complete")
async def upload_complete(upload_id: str, authorization: str | None = Header(default=None)):
    require_session(authorization)
    result = await asyncio.to_thread(complete_chunked_upload, upload_id)
    await asyncio.to_thread(report_chunk_transfer, upload_id, "client", True)
    return result

@app.delete("/api/uploads/{upload_id}")
def upload_abort(upload_id: str, authorization: str | None = Header(default=None)):
    require_session(authorization)
    abort_chunked_upload(upload_id)
    transfers.remove(upload_id)
    return {"aborted": True}

@app.get("/api/files")
def files(authorization: str | None = Header(default=None)):
    require_session(authorization)
    return {"files": list_files()}

@app.get("/api/transfers")
def client_transfers(authorization: str | None = Header(default=None)):
    require_session(authorization)
    return {"transfers": transfers.snapshot_with_uploads("client")}

@app.post("/api/transfers/progress")
def client_transfer_progress(
    payload: TransferProgressRequest,
    authorization: str | None = Header(default=None),
):
    require_session(authorization)
    transfers.update(payload, "client")
    return {"tracked": True}

@app.get("/api/download/{file_id}")
def download(file_id: str, authorization: str | None = Header(default=None)):
    require_session(authorization)
    return download_response(file_id)

@app.post("/api/download-ticket", response_model=DownloadTicketResponse)
def download_ticket(
    payload: FileSelection, authorization: str | None = Header(default=None)
):
    token = require_session(authorization)
    ticket = download_tickets.issue("client", payload.file_ids, session_token=token)
    return {
        "ticket": ticket,
        "url": f"/api/download/by-ticket/{ticket}",
    }

@app.get("/api/download/by-ticket/{ticket}")
def download_by_ticket(ticket: str):
    payload = download_tickets.get(ticket, "client")
    bound_token = payload["session_token"]
    if not auth.touch_session(bound_token):
        raise HTTPException(401, "Session ended or expired")
    file_ids = payload["file_ids"]
    if len(file_ids) == 1:
        return download_response(file_ids[0])
    return download_files_response(file_ids)

@app.delete("/api/files/{file_id}")
def remove(file_id: str, authorization: str | None = Header(default=None)):
    require_session(authorization)
    delete_file(file_id)
    return {"deleted": True}

@app.post("/api/download")
def download_selected(
    payload: FileSelection, authorization: str | None = Header(default=None)
):
    require_session(authorization)
    return download_files_response(payload.file_ids)

@app.delete("/api/files")
def remove_selected(
    payload: FileSelection, authorization: str | None = Header(default=None)
):
    require_session(authorization)
    return delete_files(payload.file_ids)

@app.post("/api/disconnect")
def disconnect(authorization: str | None = Header(default=None)):
    token = require_session(authorization)
    if not auth.disconnect(token):
        raise HTTPException(401, "Session already ended")
    return {"disconnected": True}

@app.post("/api/heartbeat")
def heartbeat(authorization: str | None = Header(default=None)):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Missing session credential")
    token = authorization[7:].strip()
    if not auth.heartbeat(token):
        raise HTTPException(401, "Session ended or expired")
    return {"connected": True}

@app.get("/")
def index():
    return FileResponse(FRONTEND_DIR / "index.html")

app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="pocketbeam",
        description="Share files privately between devices on the same local network.",
    )
    parser.add_argument(
        "-p",
        "--port",
        type=int,
        default=PORT,
        metavar="PORT",
        help=f"TCP port to use (default: {PORT}; valid range: 1024-65535)",
    )
    parser.add_argument(
        "--host",
        default=HOST,
        metavar="ADDRESS",
        help=f"address to bind (default: {HOST})",
    )
    parser.add_argument(
        "--version",
        action="version",
        version="PocketBeam 1.0.0",
    )
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        parser.error("port must be between 1024 and 65535")
    return args

if __name__ == "__main__":
    import uvicorn
    args = parse_args()
    app.state.port = args.port
    lan_ip = get_lan_ip()
    print("\\nPocketBeam server starting")
    print(f"Server dashboard: http://127.0.0.1:{args.port}")
    print(f"Client URL:       http://{lan_ip}:{args.port}")
    print(f"Pairing token:    {auth.pairing_details()['token']}")
    print("Keep this terminal open while sharing. Press Ctrl+C to stop.\\n")
    uvicorn.run(app, host=args.host, port=args.port)
