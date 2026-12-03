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


def make_item(tmp_path, probes, window=None, monkeypatch=None):
    clips = tuple({"camera": cam, "start": stamp(1000), "end": stamp(1070)} for cam in probes)
    for cam in probes:
        (tmp_path / f"event-x_{cam}.mp4").write_bytes(b"x")
    monkeypatch.setattr(items, "_probe", lambda path: probes[path.stem.split("_")[1]])
    monkeypatch.setattr(items, "event_window", lambda _id: window)
    return items.Item("event-x", "reject", 1, tmp_path, {}, tuple(probes), clips)


def test_cameras_trimmed_to_the_part_both_show(monkeypatch, tmp_path) -> None:
    item = make_item(tmp_path, {"cam1": (0.0, 70.0), "cam2": (0.0, 62.0)}, None, monkeypatch)
    assert item.cut("cam1") == (0.0, 62.0)
    assert item.cut("cam2") == (0.0, 62.0)


def test_event_window_narrows_the_cut(monkeypatch, tmp_path) -> None:
    item = make_item(tmp_path, {"cam1": (0.0, 70.0), "cam2": (0.0, 70.0)}, (1015.0, 1040.0), monkeypatch)
    assert item.cut("cam1") == (15.0, 25.0)
    assert item.cut("cam2") == (15.0, 25.0)


def test_shifted_old_clips_are_aligned_by_their_start_times(monkeypatch, tmp_path) -> None:
    item = make_item(tmp_path, {"cam1": (2.0, 68.0), "cam2": (8.0, 62.0)}, None, monkeypatch)
    assert item.cut("cam1") == (6.0, 62.0)
    assert item.cut("cam2") == (0.0, 62.0)


def test_event_before_the_footage_is_clamped(monkeypatch, tmp_path) -> None:
    item = make_item(tmp_path, {"cam1": (0.0, 70.0), "cam2": (0.0, 70.0)}, (990.0, 1040.0), monkeypatch)
    assert item.cut("cam1") == (0.0, 40.0)


def test_no_overlap_means_no_cut(monkeypatch, tmp_path) -> None:
    item = make_item(tmp_path, {"cam1": (0.0, 70.0)}, (2000.0, 2010.0), monkeypatch)
    assert item.cut("cam1") is None
    assert item.cut("cam2") is None


def test_proxy_name_marks_a_cut(monkeypatch, tmp_path, settings) -> None:
    item = make_item(tmp_path, {"cam1": (0.0, 70.0)}, None, monkeypatch)
    assert item.proxy("cam1").name == "event-x_cam1_cut.mp4"
    monkeypatch.setattr(items, "_probe", lambda path: None)
    assert item.proxy("cam1").name == "event-x_cam1.mp4"
