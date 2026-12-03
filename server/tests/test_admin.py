import json
import time

import pytest
from conftest import TOKEN, init_data, sign

from event_review import admin
from event_review.config import get_settings

PASSWORD = "test-pass"
ITEM = "event-0a11partial"


@pytest.fixture
def configured(monkeypatch, settings):
    monkeypatch.setenv("EVENT_REVIEW_ADMIN_PASS_HASH", admin.make_hash(PASSWORD))
    get_settings.cache_clear()
    yield


def login(get, user: str = "haripratap", password: str = PASSWORD) -> tuple:
    status, data, _ = get("/api/admin/login", {}, {"user": user, "pass": password})
    return status, json.loads(data)


def as_admin(get, token: str, path: str) -> tuple:
    status, data, _ = get(path, {"X-Admin-Token": token})
    return status, json.loads(data)


def test_nobody_can_log_in_without_a_configured_hash(settings, get) -> None:
    assert login(get)[0] == 401


def test_login_needs_username_and_pass(configured, get) -> None:
    assert login(get, "haripratap", "wrong")[0] == 401
    assert login(get, "someone", PASSWORD)[0] == 401
    assert login(get, "HariPratap")[0] == 200
    assert get("/api/admin/login", {}, {"user": "haripratap"})[0] == 400
    assert get("/api/admin/login", {}, [1])[0] == 400


def test_admin_pages_need_a_valid_token(configured, get) -> None:
    assert get("/api/admin/team")[0] == 401
    assert get("/api/admin/team", {"X-Admin-Token": "1.2"})[0] == 401
    token = login(get)[1]["token"]
    assert as_admin(get, token, "/api/admin/team")[0] == 200
    assert as_admin(get, token + "0", "/api/admin/team")[0] == 401


def test_token_expires(configured, monkeypatch) -> None:
    token = admin.issue()
    assert admin.token_ok(token) and not admin.token_ok("") and not admin.token_ok(token + "0")
    monkeypatch.setattr(admin.time, "time", lambda: 9_999_999_999)
    assert not admin.token_ok(token)


def init_as(user_id: int, username: str) -> str:
    user = json.dumps({"id": user_id, "first_name": f"User{user_id}", "username": username})
    return sign({"auth_date": str(int(time.time())), "query_id": "q", "user": user}, TOKEN)


def test_a_telegram_user_with_a_token_is_not_admin(configured, get, api) -> None:
    token = login(get)[1]["token"]
    status, data, _ = get("/api/items?kind=reject", {"X-Init-Data": init_data(1), "X-Admin-Token": token})
    body = json.loads(data)
    assert body["admin_on"] is False and body["is_admin"] is False and "answers" not in body["items"][0]


def test_admin_inside_telegram_by_username_and_pass(configured, get) -> None:
    me = {"X-Init-Data": init_as(2, "HariPratap")}
    listing = json.loads(get("/api/items?kind=reject", me)[1])
    assert listing["is_admin"] is True and listing["admin_on"] is False
    status, data, _ = get("/api/admin/login", me, {"pass": "wrong"})
    assert status == 401
    status, data, _ = get("/api/admin/login", me, {"pass": PASSWORD})
    token = json.loads(data)["token"]
    with_token = {**me, "X-Admin-Token": token}
    assert json.loads(get("/api/items?kind=reject", with_token)[1])["admin_on"] is True
    assert get("/api/admin/team", with_token)[0] == 200
    status, _, _ = get("/api/review", with_token, {"id": ITEM, "verdict": "agree", "reasons": []})
    assert status == 200


def test_other_telegram_usernames_cannot_log_in(configured, get) -> None:
    other = {"X-Init-Data": init_as(3, "someone")}
    assert get("/api/admin/login", other, {"pass": PASSWORD})[0] == 403


def test_five_wrong_tries_lock_even_the_right_pass(configured, get) -> None:
    for _ in range(admin.MAX_TRIES):
        assert login(get, password="nope")[0] == 401
    status, body = login(get)
    assert status == 429 and "wait" in body["error"]


def answer(api, user: int, verdict: str, note: str = "") -> None:
    assert api("/api/review", user, {"id": ITEM, "verdict": verdict, "note": note, "reasons": []})[0] == 200


def test_admin_sees_all_answers_and_cannot_answer(configured, get, api) -> None:
    answer(api, 1, "agree", "looks right")
    answer(api, 2, "disagree")
    token = login(get)[1]["token"]
    status, body = as_admin(get, token, f"/api/item/{ITEM}")
    votes = body["votes"]
    assert status == 200 and votes["mine"] is None and (votes["ok"], votes["bad"]) == (1, 1)
    assert [(a["name"], a["verdict"]) for a in votes["all"]] == [("User1", "agree"), ("User2", "disagree")]
    listing = as_admin(get, token, "/api/items?kind=reject")[1]
    row = next(i for i in listing["items"] if i["id"] == ITEM)
    assert row["answers"] == 2 and row["split"] is True and listing["admin_on"] is True
    status, data, _ = get("/api/review", {"X-Admin-Token": token}, {"id": ITEM, "verdict": "agree"})
    assert status == 403 and "read-only" in json.loads(data)["error"]


def test_telegram_viewers_never_see_other_answers_early(configured, api) -> None:
    answer(api, 1, "agree")
    body = api(f"/api/item/{ITEM}", 2)[1]
    assert body["votes"]["ok"] is None and "all" not in body["votes"]


def test_team_counts_answers(configured, get, api) -> None:
    answer(api, 1, "agree")
    answer(api, 2, "disagree")
    api("/api/review", 1, {"id": "bookmark-75", "verdict": "valid", "note": "", "reasons": []})
    token = login(get)[1]["token"]
    people = {p["id"]: p for p in as_admin(get, token, "/api/admin/team")[1]["people"]}
    assert (people[1]["rejects"], people[1]["bookmarks"], people[1]["ok"], people[1]["bad"]) == (1, 1, 2, 0)
    assert (people[2]["rejects"], people[2]["ok"], people[2]["bad"]) == (1, 0, 1)
    assert people[1]["last_seen_ist"] != "-"


def test_cors_allows_the_admin_token_header(get) -> None:
    status, _, headers = get("/api/items?kind=reject", {"Origin": "https://haripratap-1p.github.io"})
    assert "X-Admin-Token" in headers["Access-Control-Allow-Headers"]
