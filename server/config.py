from pathlib import Path
import os

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"
STORAGE_DIR = Path(os.getenv("WIFI_SHARE_STORAGE", BASE_DIR / "storage"))
UPLOAD_TMP_DIR = Path(
    os.getenv("WIFI_SHARE_UPLOAD_TMP", STORAGE_DIR.parent / "uploads")
)
UPLOAD_DB_PATH = Path(
    os.getenv("WIFI_SHARE_UPLOAD_DB", UPLOAD_TMP_DIR / "pocketbeam.sqlite3")
)
HOST = os.getenv("WIFI_SHARE_HOST", "0.0.0.0")
PORT = int(os.getenv("WIFI_SHARE_PORT", "8080"))
TOKEN_TTL_SECONDS = 300
HEARTBEAT_INTERVAL_SECONDS = int(os.getenv("WIFI_SHARE_HEARTBEAT_INTERVAL", "5"))
SESSION_IDLE_TIMEOUT_SECONDS = int(os.getenv("WIFI_SHARE_SESSION_TIMEOUT", "120"))
STORAGE_SCAN_INTERVAL_SECONDS = max(
    1, int(os.getenv("WIFI_SHARE_STORAGE_SCAN_INTERVAL", "10"))
)
DEFAULT_CHUNK_BYTES = int(os.getenv("WIFI_SHARE_CHUNK_BYTES", str(8 * 1024**2)))
DEFAULT_UPLOAD_CONCURRENCY = max(
    1, int(os.getenv("WIFI_SHARE_UPLOAD_CONCURRENCY", "1"))
)
UPLOAD_STALE_SECONDS = max(
    1, int(os.getenv("WIFI_SHARE_UPLOAD_STALE_SECONDS", str(24 * 3600)))
)
UPLOAD_CLEANUP_INTERVAL_SECONDS = max(
    30, int(os.getenv("WIFI_SHARE_UPLOAD_CLEANUP_INTERVAL", "300"))
)
MAX_UPLOAD_BYTES = int(os.getenv("WIFI_SHARE_MAX_UPLOAD", str(20 * 1024**3)))
DOWNLOAD_TICKET_TTL_SECONDS = int(
    os.getenv("WIFI_SHARE_DOWNLOAD_TICKET_TTL", str(24 * 3600))
)
CHUNK_SIZE = 1024 * 1024
