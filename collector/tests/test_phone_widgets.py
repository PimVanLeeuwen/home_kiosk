"""The Claude app's Home Screen widgets (`/api/widget/*`). Made-up runs, news and holdings."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime

import pytest
from fastapi.testclient import TestClient

from app import main, phone_widgets, running, widget_api
from app.news import headlines
from app.sources import runna, runs
from tests.test_runna import FEED
from tests.test_running import ZONE, run_on

NOW = datetime(2026, 10, 29, 18, 0, tzinfo=UTC)
LINK = "https://hub.example.ts.net/now/running"

PORTFOLIO = {
    "as_of": "2026-12-18T15:50:04Z", "stale": False, "currency": "EUR",
    "total_value": 7735.24, "invested": 5625.65, "gain_abs": 3020.8, "cash": 11.85,
    "change": {"day_abs": 35.4, "day_pct": 0.46, "month_pct": -0.52, "year_pct": 17.83,
               "all_pct": 75.87},
    "history": [{"d": "2026-11-19", "v": 1000.0}, {"d": "2026-11-20", "v": 1012.5},
                {"d": "2026-11-21", "v": 990.0}],
    "holdings": [
        {"symbol": "XDWT.L", "name": "World IT", "value": 1430.15, "day_pct": 0.55,
         "weight_pct": 18.46},
        {"symbol": "AMZN", "name": "Amazon", "value": 246.7, "day_pct": 2.17, "weight_pct": 3.19},
        {"symbol": "TSM", "name": "TSMC", "value": 655.1, "day_pct": -0.93, "weight_pct": 8.47},
        {"symbol": "ASML.AS", "name": "ASML", "value": 1297.0, "day_pct": 0.34,
         "weight_pct": 16.77},
        {"symbol": "CASH", "name": "Cash", "value": 11.85, "day_pct": None, "weight_pct": 0.2},
    ],
}

HEADLINES = {
    "as_of": "2026-12-18T16:14:58Z", "stale": True,
    "items": [{"id": f"a{i}", "group": "Tech", "title": f"Story {i}", "source": "The Verge",
               "url": f"https://news.example/{i}", "published": "2026-12-18T15:18:04Z",
               "image": "lead" if i == 0 else None, "sources": [{}, {}] if i == 0 else []}
              for i in range(25)],
}

SPOTLIGHT = {
    "as_of": "2026-12-18T15:50:04Z", "stale": False, "symbol": "AMZN", "name": "Amazon.com",
    "exchange": "NASDAQ", "price": 265.06, "currency": "USD", "day_abs": 5.63, "day_pct": 2.17,
    "history": [{"d": "2025-12-19", "v": 200.0}, {"d": "2026-06-19", "v": 210.0},
                {"d": "2026-12-18", "v": 250.0}],
}


@pytest.fixture
def client(store):
    main.app.state.store = store
    main.app.state.config = {}
    return TestClient(main.app)


def test_times_become_unix_milliseconds():
    assert phone_widgets.ms("2026-12-18T15:50:04Z") == 1797609004000
    assert phone_widgets.ms("2026-12-18T16:50:04+01:00") == 1797609004000
    assert phone_widgets.ms(None) is None and phone_widgets.ms("not a time") is None


def test_the_portfolio_in_percentages_only():
    out = phone_widgets.portfolio(PORTFOLIO, "/money/portfolio")

    assert out["updatedAt"] == 1797609004000 and out["stale"] is False
    assert out["change"] == {"dayPct": 0.46, "monthPct": -0.52, "yearPct": 17.83,
                             "allTimePct": 75.87}
    assert out["history"] == [{"date": "2026-11-19", "pct": 0.0},
                              {"date": "2026-11-20", "pct": 1.25},
                              {"date": "2026-11-21", "pct": -1.0}]
    assert [h["ticker"] for h in out["holdings"]] == ["XDWT", "ASML", "TSM", "AMZN", "CASH"]
    assert [h["ticker"] for h in out["movers"]] == ["AMZN", "TSM", "XDWT"]
    text = json.dumps(out)
    for amount in ("7735", "5625", "3020", "1430", "35.4", "11.85", "currency"):
        assert amount not in text


def test_headlines_with_their_topic_picture_and_at_most_twenty():
    out = phone_widgets.headlines(HEADLINES, "https://hub.example.ts.net", "/read/news")

    assert out["stale"] is True and len(out["items"]) == phone_widgets.MAX_HEADLINES
    first = out["items"][0]
    assert first == {"id": "a0", "title": "Story 0", "source": "The Verge",
                     "url": "https://news.example/0", "publishedAt": 1797607084000,
                     "topic": "Tech", "moreSources": 2,
                     "image": "https://hub.example.ts.net/api/news/headlines/a0/image/lead"}
    assert out["items"][1]["image"] is None


def test_the_spotlight_with_its_year():
    out = phone_widgets.spotlight(SPOTLIGHT, "/money/portfolio")

    assert out["ticker"] == "AMZN" and out["dayPct"] == 2.17 and out["yearPct"] == 25.0
    assert out["history"][-1] == {"date": "2026-12-18", "price": 250.0}


def test_the_running_widgets_without_a_route(store):
    days = [date(2026, 10, 27), date(2026, 10, 29), date(2025, 12, 31)]
    runs.receive(store, {"data": {"workouts": [run_on(d, f"r{i}", 8.04)
                                               for i, d in enumerate(days)]}})
    store.put_cache(runna.CACHE_KEY,
                    runna.plan(runna.parse(FEED, ZONE), date(2026, 10, 26)).model_dump(mode="json"))
    overview = running.overview(store, ZONE, NOW)
    starts = [r["start"] for r in runs.since(store, "2025-01-01T00:00:00+00:00")]

    out = phone_widgets.running(overview, starts, ZONE, date(2026, 10, 29), LINK)

    assert out["week"]["distanceKm"] == 16.08 and len(out["week"]["days"]) == 7
    assert out["lastRun"]["distanceKm"] == 8.04 and out["lastRun"]["url"] == LINK
    assert out["lastRun"]["durationS"] == 1716
    assert out["year"] == {"year": 2026, "distanceKm": 16.1, "runs": 2,
                           "runDays": ["2026-10-27", "2026-10-29"]}
    assert out["next"]["name"] and out["next"]["distanceKm"] is not None
    assert "route" not in json.dumps(out) and "heart" not in json.dumps(out)


@pytest.mark.parametrize("path", ["headlines", "portfolio", "spotlight"])
def test_a_cold_start_is_stale_and_empty_never_an_error(client, path):
    resp = client.get(f"/api/widget/{path}")

    assert resp.status_code == 200
    assert resp.json()["stale"] is True and resp.json()["updatedAt"] is None


def test_no_runs_yet_is_an_empty_week_not_an_error(client):
    resp = client.get("/api/widget/running")

    assert resp.status_code == 200
    assert resp.json()["lastRun"] is None and resp.json()["next"] is None


@pytest.mark.parametrize("path", ["running", "headlines", "portfolio", "spotlight"])
def test_read_only(client, path):
    assert client.post(f"/api/widget/{path}", json={}).status_code == 405


def test_served_from_the_cache_with_links_on_the_hubs_https_name(client, store):
    store.put_cache("portfolio", PORTFOLIO)
    store.put_cache(headlines.CACHE_KEY, HEADLINES)

    port = client.get("/api/widget/portfolio",
                      headers={"x-forwarded-host": "hub.example.ts.net"}).json()
    news = client.get("/api/widget/headlines").json()

    assert port["url"] == "https://hub.example.ts.net/money/portfolio"
    assert news["url"] == "http://testserver/read/news"
    assert news["items"][0]["image"].startswith("http://testserver/api/news/headlines/a0/")


def test_a_payload_that_does_not_fit_is_stale_not_an_error(client, store, monkeypatch):
    store.put_cache("spotlight", SPOTLIGHT)

    def broken(*_args):
        raise KeyError("v")

    monkeypatch.setattr(widget_api.phone_widgets, "spotlight", broken)
    resp = client.get("/api/widget/spotlight")

    assert resp.status_code == 200 and resp.json()["stale"] is True


def test_every_answer_is_small(client, store):
    store.put_cache("portfolio", PORTFOLIO)
    store.put_cache(headlines.CACHE_KEY, HEADLINES)
    store.put_cache("spotlight", SPOTLIGHT)
    for path in ("running", "headlines", "portfolio", "spotlight"):
        assert len(client.get(f"/api/widget/{path}").content) < 100_000
