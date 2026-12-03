import json
import sqlite3
import uuid
from datetime import datetime, timezone

import pytest

from event_review import event_window, items

OUTBOX_ID = "01a23a92-72bd-77b7-82f5-2e53cc3580a9"
EVENT_ID = "event-" + str(uuid.uuid5(uuid.NAMESPACE_URL, OUTBOX_ID))


def make_outbox(path, rows):
    db = sqlite3.connect(path)
    db.execute("create table outbox (n integer primary key, id text, payload text, sent integer)")
    for n, event in enumerate(rows, 1):
        db.execute("insert into outbox values (?, ?, ?, 1)", (n, event.get("id"), json.dumps(event)))
    db.commit()
    db.close()


@pytest.fixture
def outbox(tmp_path, monkeypatch, settings):
    path = tmp_path / "outbox.db"
    make_outbox(
        path,
        [
            {"id": OUTBOX_ID, "type": "frisk.yes", "started_at": 1796278963.3, "ended_at": 1796278978.9},
            {"id": "x1", "type": "obstruction.start", "started_at": 1796278000.0, "ended_at": 1796278100.0},
            {"id": "x2", "type": "frisk.miss", "started_at": 1796278000.0},
        ],
    )
    monkeypatch.setattr(type(settings), "outbox_db", property(lambda self: path), raising=False)
    monkeypatch.setattr(event_window, "_state", {"at": 0.0, "path": None, "windows": {}})
    return path


def test_window_found_by_mapped_id_only(outbox) -> None:
    assert event_window.event_window(EVENT_ID) == (1796278963.3, 1796278978.9)
    assert event_window.event_window("event-0a11partial") is None
    assert event_window.event_window("bookmark-75") is None


def test_missing_outbox_means_no_window(tmp_path, monkeypatch, settings) -> None:
    monkeypatch.setattr(type(settings), "outbox_db", property(lambda self: tmp_path / "none.db"), raising=False)
    monkeypatch.setattr(event_window, "_state", {"at": 0.0, "path": None, "windows": {}})
    assert event_window.event_window(EVENT_ID) is None


def stamp(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, timezone.utc).isoformat()


def test_cut_clamps_to_the_saved_clip(monkeypatch, tmp_path) -> None:
    clip = {"camera": "cam1", "start": stamp(1000), "end": stamp(1070)}
    item = items.Item("event-x", "reject", 1, tmp_path, {}, ("cam1",), (clip,))
    monkeypatch.setattr(items, "event_window", lambda _id: (1010.0, 1040.0))
    assert item.cut("cam1") == (10.0, 30.0)
    monkeypatch.setattr(items, "event_window", lambda _id: (990.0, 1040.0))
    assert item.cut("cam1") == (0.0, 40.0)
    monkeypatch.setattr(items, "event_window", lambda _id: (1060.0, 1090.0))
    assert item.cut("cam1") == (60.0, 10.0)
    monkeypatch.setattr(items, "event_window", lambda _id: (2000.0, 2010.0))
    assert item.cut("cam1") is None
    assert item.cut("cam2") is None


def test_no_window_keeps_plain_proxy_name(monkeypatch, tmp_path, settings) -> None:
    clip = {"camera": "cam1", "start": stamp(1000), "end": stamp(1070)}
    item = items.Item("event-x", "reject", 1, tmp_path, {}, ("cam1",), (clip,))
    monkeypatch.setattr(items, "event_window", lambda _id: None)
    assert item.proxy("cam1").name == "event-x_cam1.mp4"
    monkeypatch.setattr(items, "event_window", lambda _id: (1010.0, 1040.0))
    assert item.proxy("cam1").name == "event-x_cam1_event.mp4"
