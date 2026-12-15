"""The fitness trend (plan.md M28, COROS step 3c): COROS's figures by week and easy pace at the
same heart rate from both watches. Made-up runs."""

from __future__ import annotations

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from app import running, running_trend
from app.sources import coros_fitness, runs
from tests.test_running import run_on

ZONE = ZoneInfo("Europe/Amsterdam")
TODAY = date(2026, 10, 29)  # a Thursday
NO_FITNESS = {"vo2max": None, "level": None, "threshold_s_per_km": None, "predictions": {}}


def day_of(start: str) -> date:
    return datetime.fromisoformat(start).astimezone(ZONE).date()


def keep(store, rows):
    """(day, id, km, average heart rate, indoor) as runs of 1716 s."""
    runs.receive(store, {"data": {"workouts": [
        run_on(day, wid, km) | {"avgHeartRate": {"qty": bpm, "units": "bpm"}, "isIndoor": indoor}
        for day, wid, km, bpm, indoor in rows]}})


def test_easy_pace_at_the_same_heart_rate_by_week(store):
    keep(store, [
        (date(2026, 10, 5), "a", 5.2, 141, False),   # easy: 330 s a km
        (date(2026, 10, 7), "b", 6.0, 165, False),   # hard: left out
        (date(2026, 10, 12), "c", 5.5, 139, False),  # easy: 312
        (date(2026, 10, 14), "d", 5.0, 140, False),  # easy: 343, the week's median is 328
        (date(2026, 10, 16), "e", 6.2, 170, False),
        (date(2026, 10, 21), "f", 5.6, 140, True),   # indoors: no pace to trust
        (date(2026, 10, 26), "g", 2.0, 140, False),  # too short
        (date(2026, 10, 27), "h", 5.6, 142, False),  # easy: 306
    ])
    got = running_trend.easy(store, TODAY, day_of)
    assert got["bpm"] == 140
    assert got["weeks"] == [["2026-10-05", 330, 1], ["2026-10-12", 328, 2],
                            ["2026-10-26", 306, 1]]


def test_too_few_runs_is_no_easy_pace(store):
    keep(store, [(date(2026, 10, 12), "a", 5.2, 141, False), (date(2026, 10, 14), "b", 5, 140,
                                                              False)])
    assert running_trend.easy(store, TODAY, day_of) is None


def test_corosss_figures_as_each_weeks_last(store):
    coros_fitness.keep(store, date(2026, 10, 13), NO_FITNESS | {"vo2max": 51.0}, {})
    coros_fitness.keep(store, date(2026, 10, 15), NO_FITNESS | {
        "vo2max": 51.4, "threshold_s_per_km": 270}, {})
    coros_fitness.keep(store, date(2026, 10, 28), NO_FITNESS | {"vo2max": 52.0}, {})
    coros_fitness.keep(store, date(2026, 1, 5), NO_FITNESS | {"vo2max": 48.0}, {})  # too old
    got = running_trend.coros(store, TODAY)
    assert got["vo2max"] == [["2026-10-12", 51.4], ["2026-10-26", 52.0]]
    assert got["threshold_s_per_km"] == [["2026-10-12", 270]]


def test_the_overview_has_no_trend_without_anything_to_draw(store):
    view = running.overview(store, ZONE, datetime(2026, 10, 29, 18, 0, tzinfo=UTC))
    assert view["trend"] is None
    coros_fitness.keep(store, TODAY, NO_FITNESS | {"vo2max": 52.0}, {})
    trend = running.overview(store, ZONE, datetime(2026, 10, 29, 18, 0, tzinfo=UTC))["trend"]
    assert trend == {"since": "2026-05-04", "vo2max": [["2026-10-26", 52.0]], "threshold": [],
                     "easy": None}
