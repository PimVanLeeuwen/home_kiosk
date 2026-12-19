"""The running overview (plan.md M28, step 3): runs and Runna's plan together. Made-up runs."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app import main, running
from app.sources import coros_plan, runna, runs
from tests.test_coros_plan import SCHEDULE
from tests.test_runna import FEED
from tests.test_runs import workout
from tests.test_runs_merge import coros

ZONE = ZoneInfo("Europe/Amsterdam")
NOW = datetime(2026, 10, 29, 18, 0, tzinfo=UTC)  # a Thursday evening


def run_on(day: date, wid: str, km: float = 5.2) -> dict:
    start = datetime(day.year, day.month, day.day, 7, 0, tzinfo=UTC)
    stamp = lambda t: t.strftime("%Y-%m-%d %H:%M:%S +0000")  # noqa: E731
    return workout(wid, start=stamp(start), end=stamp(start + timedelta(seconds=1716)),
                   distance={"qty": km, "units": "km"})


@pytest.fixture
def house(store):
    days = [date(2026, 10, 12), date(2026, 10, 14), date(2026, 10, 16),   # three runs
            date(2026, 10, 19), date(2026, 10, 21), date(2026, 10, 24),   # three runs
            date(2026, 10, 27), date(2026, 10, 29)]                       # this week so far
    runs.receive(store, {"data": {"workouts": [run_on(d, f"r{i}") for i, d in enumerate(days)]}})
    plan = runna.plan(runna.parse(FEED, ZONE), date(2026, 10, 26))
    store.put_cache(runna.CACHE_KEY, plan.model_dump(mode="json"))
    return store


def test_the_week_against_the_plan_the_totals_and_the_streak(house):
    view = running.overview(house, ZONE, NOW)

    days = {d["date"]: d for d in view["week"]}
    assert days["2026-10-27"]["planned_m"] == 8000 and days["2026-10-27"]["done_m"] == 5200
    assert days["2026-10-27"]["sessions"] == ["Threshold Intervals"]
    assert len(days["2026-10-29"]["routes"]) == 1 and len(days["2026-10-29"]["routes"][0]) <= 40
    assert days["2026-10-28"]["routes"] == []
    totals = view["totals"]
    assert totals["week_m"] == 10400 and totals["last4_m"] == 8 * 5200
    assert totals["streak_weeks"] == 2  # this week is under way with two runs
    assert view["last"]["id"] == "r7" and view["last"]["route"][0][2] is None
    assert view["last"]["session"] == "Easy Run"  # the session of the day it was run
    assert view["bests"]["5k"]["seconds"] == pytest.approx(1650, abs=10)
    assert view["bests"]["longest"]["metres"] == 5200


def test_the_next_session_waits_for_todays_run(house):
    view = running.overview(house, ZONE, NOW)
    # Today's session (07:30) is done with today's run: the next one is the weekend's.
    assert view["today"]["ran"] and view["today"]["session"]["name"] == "Easy Run"
    assert view["next"]["name"] == "Race Pace Intervals"
    morning = running.overview(house, ZONE, datetime(2026, 10, 28, 6, 0, tzinfo=UTC))
    assert morning["next"]["name"] == "Easy Run"


def test_no_runs_and_no_plan_is_an_empty_overview(store):
    view = running.overview(store, ZONE, NOW)
    assert view["last"] is None and view["next"] is None and not view["has_plan"]
    assert view["totals"]["streak_weeks"] == 0 and len(view["week"]) == 7


def test_the_route(house):
    main.app.state.store = house
    main.app.state.config = {"timezone": "Europe/Amsterdam"}
    answer = TestClient(main.app).get("/api/runs/overview").json()
    assert len(answer["week"]) == 7 and "totals" in answer


def test_runnas_steps_as_blocks_in_both_repeat_forms():
    reps = ("Intervals • 5mi\n\n1mi warm up at a conversational pace, 90s walking rest\n\n"
            "3 reps of:\n• 0.75mi at 6:50/mi, 120s walking rest\n• 0.25mi at 6:20/mi\n\n"
            "1mi cool down at a conversational pace\n\n📲 View in the Runna app: https://x")
    kinds = [b["kind"] for b in runna.blocks(reps)]
    assert kinds == ["easy", "rest"] + ["work", "rest", "work"] * 3 + ["easy"]
    assert runna.blocks(reps)[2]["pace"] == 255  # 6:50/mi as seconds per km
    dashes = ("Tempo • 6.5mi\n\n1.25mi warm up\n\nRepeat the following 4x:\n----------\n"
              "0.5mi at 6:55/mi\n0.5mi at 8:05/mi\n----------\n\n90s walking rest\n\n"
              "1.25mi cool down")
    assert [b["kind"] for b in runna.blocks(dashes)] == ["easy"] + ["work"] * 8 + ["rest", "easy"]


def lap(metres, seconds, spm=170.0):
    return {"start_s": 0, "seconds": seconds, "metres": metres, "avg_hr": 150.0, "max_hr": 160.0,
            "cadence_spm": spm, "power_w": 250.0, "intensity": "active"}


# Runna's Threshold Intervals (27 October) as the watch lapped it: warm-up, then four times a
# 90 s rest and an 800 m rep at 4:05 a km, a last rest and the cool-down.
INTERVALS = ([lap(2000, 720)]
             + [lap(None, 90, 120.0), lap(800, 192)] * 4 + [lap(None, 90, 120.0), lap(1500, 540)])


def test_laps_against_runnas_steps_with_pace_and_stride():
    blocks = runna.parse(FEED, ZONE)[1].blocks
    laps, matched = running.laps_against(INTERVALS, blocks)
    assert matched and len(laps) == 11
    rep = laps[2]
    assert rep["step"] == "work" and rep["target_s_per_km"] == 245
    assert rep["pace_s_per_km"] == 240  # 800 m in 3:12
    assert rep["stride_m"] == pytest.approx(800 / (192 * 170 / 60), abs=0.01)
    assert laps[1]["step"] == "rest" and laps[1]["pace_s_per_km"] is None
    # The watch's short lap after the last step does not undo the match.
    laps, matched = running.laps_against(INTERVALS + [lap(20, 8)], blocks)
    assert matched and laps[-1]["step"] is None
    # Laps that are not the steps (auto laps per km): plain laps, no targets.
    laps, matched = running.laps_against([lap(1000, 300)] * 5, blocks)
    assert not matched and laps[0]["target_s_per_km"] is None and laps[0]["pace_s_per_km"] == 300


def test_the_last_run_the_day_after_keeps_its_session_and_form(store):
    run = coros(start=datetime(2026, 10, 27, 6, 0, tzinfo=UTC), seconds=3600,
                metres=8000.0) | {"laps": INTERVALS, "cadence_spm": 168.0, "power_w": 255.0}
    runs.ensure_tables(store)
    with store.connect() as conn:
        runs.keep(conn, run, NOW.isoformat())
    plan = runna.plan(runna.parse(FEED, ZONE), date(2026, 10, 28))
    store.put_cache(runna.CACHE_KEY, plan.model_dump(mode="json"))

    last = running.overview(store, ZONE, datetime(2026, 10, 28, 7, 0, tzinfo=UTC))["last"]
    assert last["session"] == "Threshold Intervals" and last["laps_matched"]
    assert last["laps"][2]["target_s_per_km"] == 245
    assert last["device"] == "COROS PACE 4 Pro" and last["power_w"] == 255.0
    assert last["stride_m"] == pytest.approx(8000 / (3600 * 168 / 60), abs=0.01)


def test_an_apple_watch_run_has_no_laps_or_form(house):
    last = running.overview(house, ZONE, NOW)["last"]
    assert last["laps"] == [] and not last["laps_matched"] and last["stride_m"] is None
    assert last["source"] == "health"


def test_a_non_plan_run_in_runnas_feed_takes_the_session_coros_has(store):
    """Runna's feed may show a done plan run as the run itself ("Afternoon Run", not part of
    the plan); COROS keeps the planned session, whose steps the laps are held against."""
    run = coros(start=datetime(2026, 10, 30, 13, 0, tzinfo=UTC), seconds=2580,
                metres=8037.0) | {"laps": [lap(8000, 2570), lap(37, 13)]}
    runs.ensure_tables(store)
    with store.connect() as conn:
        runs.keep(conn, run, NOW.isoformat())
    done = runna.Session(uid="COMPLETED_NON_PLAN_WORKOUT-strava-1", date="2026-10-30",
                         time="14:00", name="Afternoon Run", kind="Run", distance_m=None,
                         estimate=None, estimate_s=None,
                         blocks=[{"kind": "work", "metres": 8000.0, "seconds": None,
                                  "pace": None}] * 2)
    plan = runna.plan(runna.parse(FEED, ZONE) + [done], date(2026, 10, 31))
    store.put_cache(runna.CACHE_KEY, plan.model_dump(mode="json"))
    workouts = coros_plan.schedule(SCHEDULE.replace("2026-10-23", "2026-10-30"))
    easy = coros_plan.session(workouts[0], "10k Plan (Week 6/18)\n\n8km easy run at a "
                              "conversational pace (no faster than 5:25/km)")
    # Runna's feed has the 27th itself: COROS's copy of that day is left out.
    tempo = coros_plan.session(workouts[2], "")
    store.put_cache(coros_plan.CACHE_KEY, {"sessions": [easy.model_dump(), tempo.model_dump()]})

    view = running.overview(store, ZONE, datetime(2026, 10, 31, 9, 0, tzinfo=UTC))
    last = view["last"]
    assert last["session"] == "8km Easy Run" and last["laps_matched"]
    assert last["laps"][0]["step"] == "easy"
    days = {d["date"]: d for d in view["week"]}
    assert days["2026-10-30"]["sessions"] == ["8km Easy Run"]
    assert days["2026-10-30"]["planned_m"] == 8000
    assert days["2026-10-27"]["sessions"] == ["Threshold Intervals"]
    # The 27th, Runna's 3.1 mi on the 29th, the 30th and Sunday's 10 km.
    assert view["totals"]["week_planned_m"] == 8000 + 4989 + 8000 + 10000
