import hashlib
import hmac
import os
import time
from datetime import datetime

from .config import get_settings
from .store import db

TOKEN_TTL = 7200
MAX_TRIES = 5
LOCK_SECONDS = 900
OK_VERDICTS = ("agree", "valid")
LOCK_KEY = 0


class Locked(Exception):
    def __init__(self, seconds: int) -> None:
        super().__init__(f"locked for {seconds} s")
        self.seconds = seconds


def username_ok(username: str) -> bool:
    settings = get_settings()
    return bool(settings.admin_pass_hash) and username.lower() == settings.admin_username.lower()


def _hash(password: str, salt: bytes) -> str:
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32).hex()


def make_hash(password: str) -> str:
    salt = os.urandom(16)
    return f"{salt.hex()}${_hash(password, salt)}"


def _password_ok(password: str) -> bool:
    try:
        salt, expected = get_settings().admin_pass_hash.split("$")
        return hmac.compare_digest(_hash(password, bytes.fromhex(salt)), expected)
    except ValueError:
        return False


def _sign(expires: int) -> str:
    key = get_settings().token.encode()
    return hmac.new(key, f"admin:{expires}".encode(), hashlib.sha256).hexdigest()


def issue() -> str:
    expires = int(time.time()) + TOKEN_TTL
    return f"{expires}.{_sign(expires)}"


def token_ok(token: str) -> bool:
    settings = get_settings()
    expires, _, signature = token.partition(".")
    return bool(
        settings.admin_pass_hash
        and settings.token
        and expires.isdigit()
        and int(expires) > time.time()
        and hmac.compare_digest(signature, _sign(int(expires)))
    )


def login(username: str, password: str) -> str | None:
    now = time.time()
    with db() as connection:
        row = connection.execute("SELECT fails, locked_until FROM admin_tries WHERE user_id=?", (LOCK_KEY,)).fetchone()
        fails, locked_until = (row["fails"], row["locked_until"]) if row else (0, 0.0)
        if locked_until > now:
            raise Locked(int(locked_until - now))
        if username.strip().lower() == get_settings().admin_username.lower() and _password_ok(password):
            connection.execute("DELETE FROM admin_tries WHERE user_id=?", (LOCK_KEY,))
            return issue()
        fails += 1
        locked = now + LOCK_SECONDS if fails >= MAX_TRIES else 0.0
        connection.execute(
            "INSERT INTO admin_tries VALUES (?,?,?) ON CONFLICT(user_id) DO UPDATE SET "
            "fails=excluded.fails, locked_until=excluded.locked_until",
            (LOCK_KEY, 0 if locked else fails, locked),
        )
    return None


def ist_text(stamp: str) -> str:
    try:
        moment = datetime.fromisoformat(stamp)
    except (TypeError, ValueError):
        return "-"
    return f"{moment.day} {moment:%b %Y, %I:%M:%S %p}"


def team() -> list:
    with db() as connection:
        people = connection.execute("SELECT user_id, name, username, last_seen FROM visitors ORDER BY last_seen DESC").fetchall()
        counts = connection.execute(
            "SELECT user_id, kind, verdict, COUNT(*) AS n FROM reviews GROUP BY user_id, kind, verdict"
        ).fetchall()
    stats: dict = {}
    for row in counts:
        entry = stats.setdefault(row["user_id"], {"reject": 0, "bookmark": 0, "ok": 0, "bad": 0})
        entry[row["kind"]] += row["n"]
        entry["ok" if row["verdict"] in OK_VERDICTS else "bad"] += row["n"]
    empty = {"reject": 0, "bookmark": 0, "ok": 0, "bad": 0}
    return [
        {
            "id": row["user_id"],
            "name": row["name"],
            "username": row["username"],
            "last_seen_ist": ist_text(row["last_seen"]),
            "rejects": stats.get(row["user_id"], empty)["reject"],
            "bookmarks": stats.get(row["user_id"], empty)["bookmark"],
            "ok": stats.get(row["user_id"], empty)["ok"],
            "bad": stats.get(row["user_id"], empty)["bad"],
        }
        for row in people
    ]
