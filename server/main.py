import asyncio
import argparse
import logging
from contextlib import asynccontextmanager, suppress
from pathlib import Path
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
    HOST,
    PORT,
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
)

logger = logging.getLogger(__name__)

async def scan_storage_periodically() -> None:
    while True:
        await asyncio.sleep(STORAGE_SCAN_INTERVAL_SECONDS)
        result = await asyncio.to_thread(synchronize_storage)
        for error in result["errors"]:
            logger.error("Storage synchronization failed: %s", error)

@asynccontextmanager
async def lifespan(_: FastAPI):
    result = await asyncio.to_thread(synchronize_storage)
    for error in result["errors"]:
        logger.error("Storage synchronization failed: %s", error)
    scan_task = asyncio.create_task(scan_storage_periodically())
    try:
        yield
    finally:
        scan_task.cancel()
        with suppress(asyncio.CancelledError):
            await scan_task

app = FastAPI(title="PocketBeam", version="1.0.0", lifespan=lifespan)
app.state.port = PORT
auth = AuthManager(TOKEN_TTL_SECONDS, SESSION_IDLE_TIMEOUT_SECONDS)
STORAGE_DIR.mkdir(parents=True, exist_ok=True)

class PairRequest(BaseModel):
    token: str

class FileSelection(BaseModel):
    file_ids: list[str]

def require_local_admin(request: Request) -> None:
    if request.client is None or request.client.host not in ("127.0.0.1", "::1"):
        raise HTTPException(403, "Admin view is available only on the server computer")

def require_session(authorization: str | None):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Missing session credential")
    token = authorization[7:].strip()
    if not auth.is_authenticated(token):
        raise HTTPException(401, "Invalid or expired session")
    return token

@app.get("/api/status")
def status():
    return {
        **auth.status(),
        "server_ip": get_lan_ip(),
        "port": app.state.port,
        "max_upload_bytes": MAX_UPLOAD_BYTES,
        "heartbeat_interval": HEARTBEAT_INTERVAL_SECONDS,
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

@app.get("/api/admin/download/{file_id}")
def admin_download(file_id: str, request: Request):
    require_local_admin(request)
    return download_response(file_id)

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

@app.get("/api/files")
def files(authorization: str | None = Header(default=None)):
    require_session(authorization)
    return {"files": list_files()}

@app.get("/api/download/{file_id}")
def download(file_id: str, authorization: str | None = Header(default=None)):
    require_session(authorization)
    return download_response(file_id)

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
