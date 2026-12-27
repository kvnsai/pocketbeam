import sqlite3
import time
from pathlib import Path
from threading import Lock


class UploadStore:
    def __init__(self, database_path: Path):
        self.database_path = database_path
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = Lock()
        self._connect().close()
        self.initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(
            self.database_path,
            timeout=30,
            check_same_thread=False,
        )
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA busy_timeout=30000")
        connection.execute("PRAGMA synchronous=NORMAL")
        return connection

    def initialize(self) -> None:
        with self._lock:
            connection = self._connect()
            try:
                connection.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS uploads (
                        upload_id TEXT PRIMARY KEY,
                        filename TEXT NOT NULL,
                        total_size INTEGER NOT NULL,
                        chunk_size INTEGER NOT NULL,
                        chunk_count INTEGER NOT NULL,
                        expected_sha256 TEXT,
                        owner TEXT,
                        status TEXT NOT NULL DEFAULT 'uploading',
                        created_at INTEGER NOT NULL,
                        updated_at INTEGER NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS chunks (
                        upload_id TEXT NOT NULL,
                        chunk_index INTEGER NOT NULL,
                        received_bytes INTEGER NOT NULL,
                        sha256 TEXT,
                        updated_at INTEGER NOT NULL,
                        PRIMARY KEY (upload_id, chunk_index),
                        FOREIGN KEY (upload_id) REFERENCES uploads(upload_id)
                            ON DELETE CASCADE
                    );

                    CREATE INDEX IF NOT EXISTS idx_uploads_updated
                        ON uploads(updated_at);
                    """
                )
                connection.commit()
            finally:
                connection.close()

    def create_upload(
        self,
        upload_id: str,
        filename: str,
        total_size: int,
        chunk_size: int,
        chunk_count: int,
        expected_sha256: str | None,
        owner: str | None,
    ) -> None:
        now = int(time.time())
        with self._lock:
            connection = self._connect()
            try:
                connection.execute(
                    """
                    INSERT INTO uploads (
                        upload_id, filename, total_size, chunk_size, chunk_count,
                        expected_sha256, owner, status, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, 'uploading', ?, ?)
                    """,
                    (
                        upload_id,
                        filename,
                        total_size,
                        chunk_size,
                        chunk_count,
                        expected_sha256,
                        owner,
                        now,
                        now,
                    ),
                )
                connection.commit()
            finally:
                connection.close()

    def get_upload(self, upload_id: str) -> dict | None:
        with self._lock:
            connection = self._connect()
            try:
                row = connection.execute(
                    "SELECT upload_id, filename, total_size, chunk_size, "
                    "chunk_count, expected_sha256, owner, status, created_at, updated_at "
                    "FROM uploads WHERE upload_id = ?",
                    (upload_id,),
                ).fetchone()
            finally:
                connection.close()
        if not row:
            return None
        return {
            "upload_id": row[0],
            "filename": row[1],
            "total_size": row[2],
            "chunk_size": row[3],
            "chunk_count": row[4],
            "expected_sha256": row[5],
            "owner": row[6],
            "status": row[7],
            "created_at": row[8],
            "updated_at": row[9],
        }

    def received_chunks(self, upload_id: str) -> list[int]:
        with self._lock:
            connection = self._connect()
            try:
                rows = connection.execute(
                    "SELECT chunk_index FROM chunks "
                    "WHERE upload_id = ? ORDER BY chunk_index",
                    (upload_id,),
                ).fetchall()
            finally:
                connection.close()
        return [row[0] for row in rows]

    def mark_chunk(
        self,
        upload_id: str,
        chunk_index: int,
        received_bytes: int,
        sha256: str | None = None,
    ) -> None:
        now = int(time.time())
        with self._lock:
            connection = self._connect()
            try:
                connection.execute(
                    "INSERT INTO chunks "
                    "(upload_id, chunk_index, received_bytes, sha256, updated_at) "
                    "VALUES (?, ?, ?, ?, ?) "
                    "ON CONFLICT(upload_id, chunk_index) DO UPDATE SET "
                    "received_bytes=excluded.received_bytes, "
                    "sha256=excluded.sha256, updated_at=excluded.updated_at",
                    (upload_id, chunk_index, received_bytes, sha256, now),
                )
                connection.execute(
                    "UPDATE uploads SET status='uploading', updated_at=? "
                    "WHERE upload_id=?",
                    (now, upload_id),
                )
                connection.commit()
            finally:
                connection.close()

    def touch(self, upload_id: str) -> None:
        now = int(time.time())
        with self._lock:
            connection = self._connect()
            try:
                connection.execute(
                    "UPDATE uploads SET updated_at=? WHERE upload_id=?",
                    (now, upload_id),
                )
                connection.commit()
            finally:
                connection.close()

    def mark_completed(self, upload_id: str) -> None:
        now = int(time.time())
        with self._lock:
            connection = self._connect()
            try:
                connection.execute(
                    "UPDATE uploads SET status='completed', updated_at=? "
                    "WHERE upload_id=?",
                    (now, upload_id),
                )
                connection.commit()
            finally:
                connection.close()

    def delete_upload(self, upload_id: str) -> None:
        with self._lock:
            connection = self._connect()
            try:
                connection.execute("PRAGMA foreign_keys=ON")
                connection.execute("DELETE FROM chunks WHERE upload_id=?", (upload_id,))
                connection.execute("DELETE FROM uploads WHERE upload_id=?", (upload_id,))
                connection.commit()
            finally:
                connection.close()

    def stale_upload_ids(self, stale_seconds: int) -> list[str]:
        cutoff = int(time.time()) - stale_seconds
        with self._lock:
            connection = self._connect()
            try:
                rows = connection.execute(
                    "SELECT upload_id FROM uploads "
                    "WHERE status='uploading' AND updated_at < ?",
                    (cutoff,),
                ).fetchall()
            finally:
                connection.close()
        return [row[0] for row in rows]

    def active_uploads(self) -> list[dict]:
        with self._lock:
            connection = self._connect()
            try:
                rows = connection.execute(
                    "SELECT u.upload_id, u.filename, u.total_size, u.chunk_size, "
                    "u.chunk_count, u.owner, u.status, u.updated_at, "
                    "COUNT(c.chunk_index) AS uploaded_count "
                    "FROM uploads u "
                    "LEFT JOIN chunks c ON c.upload_id = u.upload_id "
                    "WHERE u.status='uploading' "
                    "GROUP BY u.upload_id "
                    "ORDER BY u.updated_at DESC",
                ).fetchall()
            finally:
                connection.close()
        return [
            {
                "upload_id": row[0],
                "filename": row[1],
                "total_size": row[2],
                "chunk_size": row[3],
                "chunk_count": row[4],
                "owner": row[5],
                "status": row[6],
                "updated_at": row[7],
                "uploaded_chunks": row[8],
            }
            for row in rows
        ]
