import secrets
import string
import time
from dataclasses import dataclass
from threading import Lock

ALPHABET = string.ascii_uppercase + string.digits

@dataclass
class Session:
    token: str
    created_at: float
    last_seen_at: float

class AuthManager:
    """Single-client, in-memory pairing and session manager."""

    def __init__(self, ttl_seconds: int = 300, session_timeout_seconds: int = 20):
        self.ttl_seconds = ttl_seconds
        self.session_timeout_seconds = session_timeout_seconds
        self._lock = Lock()
        self.pairing_token = self._new_pairing_token()
        self.pairing_expires = time.time() + ttl_seconds
        self.session: Session | None = None

    @staticmethod
    def _new_pairing_token() -> str:
        # 8 characters; generated with a cryptographically secure RNG.
        raw = ''.join(secrets.choice(ALPHABET) for _ in range(8))
        return f"{raw[:4]}-{raw[4:]}"

    def _refresh_pairing_if_expired(self) -> None:
        if self.session is None and time.time() > self.pairing_expires:
            self._reset_pairing()

    def _reset_pairing(self) -> None:
        self.pairing_token = self._new_pairing_token()
        self.pairing_expires = time.time() + self.ttl_seconds

    def _expire_stale_session(self) -> None:
        if (
            self.session is not None
            and time.time() - self.session.last_seen_at > self.session_timeout_seconds
        ):
            self.session = None
            self._reset_pairing()

    def pairing_details(self) -> dict:
        with self._lock:
            self._expire_stale_session()
            self._refresh_pairing_if_expired()
            remaining = (
                max(0, int(self.pairing_expires - time.time()))
                if self.pairing_token
                else 0
            )
            return {"token": self.pairing_token, "expires_in": remaining}

    def pair(self, supplied_token: str) -> str | None:
        with self._lock:
            self._expire_stale_session()
            if self.session is not None:
                return None
            self._refresh_pairing_if_expired()
            if not secrets.compare_digest(
                supplied_token.strip().upper(), self.pairing_token
            ):
                return None

            session_token = secrets.token_urlsafe(32)
            now = time.time()
            self.session = Session(session_token, now, now)
            # Make pairing token single-use.
            self.pairing_token = ""
            return session_token

    def is_authenticated(self, supplied_token: str | None) -> bool:
        with self._lock:
            self._expire_stale_session()
            if not supplied_token or not self.session:
                return False
            return secrets.compare_digest(supplied_token, self.session.token)

    def touch_session(self, supplied_token: str | None) -> bool:
        with self._lock:
            self._expire_stale_session()
            if not supplied_token or not self.session:
                return False
            if not secrets.compare_digest(supplied_token, self.session.token):
                return False
            self.session.last_seen_at = time.time()
            return True

    def heartbeat(self, supplied_token: str | None) -> bool:
        return self.touch_session(supplied_token)

    def disconnect(self, supplied_token: str | None) -> bool:
        with self._lock:
            self._expire_stale_session()
            if not supplied_token or not self.session:
                return False
            if not secrets.compare_digest(supplied_token, self.session.token):
                return False
            self._end_session()
            return True

    def disconnect_admin(self) -> bool:
        with self._lock:
            self._expire_stale_session()
            if self.session is None:
                return False
            self._end_session()
            return True

    def _end_session(self) -> None:
        self.session = None
        self._reset_pairing()

    def status(self) -> dict:
        with self._lock:
            self._expire_stale_session()
            return {
                "paired": self.session is not None,
                "pairing_available": (
                    self.session is None and time.time() <= self.pairing_expires
                ),
            }
