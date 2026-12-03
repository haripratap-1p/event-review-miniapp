import json
import re
import sqlite3
import time
import uuid
from contextlib import closing

from .config import get_settings

REFRESH_SECONDS = 60
EVENT_ID = re.compile(r"(?:frisk-)?event-([0-9a-f-]{36})")
_state: dict = {"at": 0.0, "path": None, "windows": {}}


def _read(path) -> dict:
    windows: dict = {}
    try:
        with closing(sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=2)) as db:
            rows = db.execute("select payload from outbox").fetchall()
    except sqlite3.Error:
        return windows
    for (payload,) in rows:
        try:
            event = json.loads(payload)
            started, ended = float(event["started_at"]), float(event["ended_at"])
            key = str(uuid.uuid5(uuid.NAMESPACE_URL, event["id"]))
        except (KeyError, TypeError, ValueError):
            continue
        if str(event.get("type", "")).startswith("frisk") and 1e9 < started < ended:
            windows[key] = (started, ended)
    return windows


def event_window(item_id: str) -> tuple | None:
    path = get_settings().outbox_db
    match = EVENT_ID.fullmatch(item_id)
    if not path or not match:
        return None
    if _state["path"] != path or time.monotonic() - _state["at"] > REFRESH_SECONDS:
        _state.update(path=path, at=time.monotonic(), windows=_read(path))
    return _state["windows"].get(match[1])
