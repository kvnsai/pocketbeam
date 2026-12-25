from pathlib import Path
import os

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"
STORAGE_DIR = Path(os.getenv("WIFI_SHARE_STORAGE", BASE_DIR / "storage"))
HOST = os.getenv("WIFI_SHARE_HOST", "0.0.0.0")
PORT = int(os.getenv("WIFI_SHARE_PORT", "8080"))
TOKEN_TTL_SECONDS = 300
HEARTBEAT_INTERVAL_SECONDS = int(os.getenv("WIFI_SHARE_HEARTBEAT_INTERVAL", "5"))
SESSION_IDLE_TIMEOUT_SECONDS = int(os.getenv("WIFI_SHARE_SESSION_TIMEOUT", "45"))
STORAGE_SCAN_INTERVAL_SECONDS = max(
    1, int(os.getenv("WIFI_SHARE_STORAGE_SCAN_INTERVAL", "10"))
)
MAX_UPLOAD_BYTES = int(os.getenv("WIFI_SHARE_MAX_UPLOAD", str(2 * 1024**3)))
CHUNK_SIZE = 1024 * 1024
