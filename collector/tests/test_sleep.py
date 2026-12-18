"""The Sleep page's nights and the sleep widget. Made-up nights."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app import main, phone_widgets, sleep
from app.sources import coros, coros_sleep

from .test_coros_sleep import HRV, OVERVIEW, STAGES

TODAY = date(2026, 10, 26)
NOW = datetime(2026, 10, 26, 9, 0, tzinfo=UTC)
ZONE = ZoneInfo("Europe/Amsterdam")


@pytest.fixture
def slept(store):
    coros_sleep.keep(store, coros_sleep.overview(OVERVIEW), TODAY,
                     coros_sleep.stages(STAGES), coros_sleep.hrv(HRV))
    coros.save(store, {"refresh_token": "r", "sleep_at": "2026-10-26T08:30:00+00:00"})
    return store


@pytest.fixture
def client(slept):
    main.app.state.store = slept
    main.app.state.config = {"timezone": "Europe/Amsterdam"}
    return TestClient(main.app)


def test_last_night_the_nights_and_the_weeks_average(slept):
    view = sleep.view(slept, TODAY, NOW)

    assert view["as_of"] == "2026-10-26T08:30:00+00:00" and view["stale"] is False
    assert view["last"]["day"] == "2026-10-26" and view["last"]["last_night"] is True
    assert view["last"]["score"] == 83 and len(view["last"]["stages"]) == 5
    assert [n["day"] for n in view["nights"]] == ["2026-10-25", "2026-10-26"]
    assert view["average"] == {"nights": 2, "score": 74, "asleep_min": 342, "hrv_ms": 41}


def test_before_last_night_syncs_the_newest_night_shows(slept):
    view = sleep.view(slept, date(2026, 10, 27), NOW)

    assert view["last"]["day"] == "2026-10-26" and view["last"]["last_night"] is False


def test_nothing_yet_and_a_failing_poll_is_stale(store):
    coros.save(store, {"refresh_token": "r", "error": "querySleepOverview failed"})

    view = sleep.view(store, TODAY, NOW)

    assert view["last"] is None and view["nights"] == [] and view["stale"] is True
    assert view["average"]["score"] is None


def test_the_widget_in_milliseconds_with_the_hypnograms_offsets(slept):
    out = phone_widgets.sleep(sleep.view(slept, TODAY, NOW), ZONE, "/now/sleep")

    night = out["lastNight"]
    assert out["updatedAt"] == 1793003400000 and night["score"] == 83
    assert night["bedAt"] == int(datetime(2026, 10, 25, 23, 30, tzinfo=ZONE).timestamp() * 1000)
    assert night["wokeAt"] - night["bedAt"] == 455 * 60_000
    assert [s["startMin"] for s in night["stages"]] == [0, 5, 50, 120, 150]
    assert out["nights"][-1] == {"date": "2026-10-26", "score": 83, "asleepMin": 440,
                                 "hrvMs": 41}


def test_both_endpoints_are_read_only_and_small(client, slept):
    today = datetime.now(UTC).astimezone(ZONE).date()
    night = coros_sleep.overview(OVERVIEW)["2026-10-26"]
    coros_sleep.keep(slept, {today.isoformat(): night}, today, coros_sleep.stages(STAGES), 41)

    page = client.get("/api/sleep")
    widget = client.get("/api/widget/sleep",
                        headers={"x-forwarded-host": "hub.example.ts.net"})

    assert page.status_code == 200 and page.json()["last"]["score"] == 83
    assert widget.json()["url"] == "https://hub.example.ts.net/now/sleep"
    assert len(widget.content) < 100_000
    assert client.post("/api/sleep", json={}).status_code == 405
    assert client.post("/api/widget/sleep", json={}).status_code == 405
    assert "token" not in json.dumps(page.json())


def test_the_widget_before_any_night_is_empty_not_an_error(store):
    main.app.state.store, main.app.state.config = store, {}

    resp = TestClient(main.app).get("/api/widget/sleep")

    assert resp.status_code == 200 and resp.json()["lastNight"] is None
