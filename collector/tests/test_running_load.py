"""Training load and COROS's fitness for the tiles (plan.md M28, COROS step 3b). Made-up runs."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from app import running, running_load
from app.sources import coros_fitness, runs
from tests.test_running import run_on

ZONE = ZoneInfo("Europe/Amsterdam")
NOW = datetime(2026, 10, 29, 18, 0, tzinfo=UTC)
TODAY = date(2026, 10, 29)
NO_FITNESS = {"vo2max": None, "level": None, "threshold_s_per_km": None, "predictions": {}}


def day_of(start: str) -> date:
    return datetime.fromisoformat(start).astimezone(ZONE).date()


def keep_runs(store, days, **over):
    workouts = [run_on(d, f"r{i}") | {"heartRateData": []} | over for i, d in enumerate(days)]
    runs.receive(store, {"data": {"workouts": workouts}})


def resting(store, bpm=50.0, on=TODAY):
    coros_fitness.keep(store, on, NO_FITNESS, {on.isoformat(): bpm})


def test_a_runs_load_from_its_heart_rate_over_time():
    def load(heart, avg=150):
        return running_load.trimp(1800, avg, heart, 50, 190)

    # The same heart rate throughout is the same load as its average.
    assert load([[t, 150.0] for t in range(0, 1800, 60)]) == load([])
    # A hard second half weighs more than the average says (TRIMP rises faster than linear).
    assert load([[t, 120.0 if t < 900 else 180.0] for t in range(0, 1800, 60)]) > load([])
    # A long gap between samples (a pause) counts as five minutes at most.
    paused = [[0, 120.0], [60, 120.0], [3660, 180.0], [3720, 180.0]]
    capped = [[0, 120.0], [60, 120.0], [360, 180.0], [420, 180.0]]
    assert load(paused) == pytest.approx(load(capped))
    assert running_load.trimp(1800, None, [], 50, 190) is None
    assert running_load.trimp(0, 150, [], 50, 190) is None


def test_the_words_for_the_ratio():
    assert [running_load.word(r) for r in (0.6, 0.8, 1.29, 1.3, 1.5, 2.0)] == [
        "easing off", "building", "building", "high", "too much too soon", "too much too soon"]


def test_the_last_week_against_the_four_before(store):
    keep_runs(store, [date(2026, 10, 12), date(2026, 10, 14), date(2026, 10, 16),
                      date(2026, 10, 19), date(2026, 10, 21), date(2026, 10, 24),
                      date(2026, 10, 27), date(2026, 10, 29)])
    resting(store, on=TODAY - timedelta(days=3))
    got = running_load.load(store, TODAY, day_of)
    # Three of the eight equal runs in the last 7 days, against two a week over four weeks.
    assert got["ratio"] == 1.5 and got["word"] == "too much too soon"
    assert got["runs"] == 8 and got["without_hr"] == 0
    assert got["resting_hr"] == 50 and got["max_hr"] == 171  # the year's highest
    assert got["weekly"] == round(got["week"] / 1.5)


def test_no_load_without_corosss_resting_heart_rate_or_four_weeks(store):
    keep_runs(store, [date(2026, 10, 12), date(2026, 10, 27)])
    assert running_load.load(store, TODAY, day_of) is None  # no resting heart rate yet
    resting(store, on=TODAY - timedelta(days=40))
    assert running_load.load(store, TODAY, day_of) is None  # too old to go by
    resting(store)
    assert running_load.load(store, TODAY, day_of) is not None


def test_only_the_last_week_has_runs_so_no_load_yet(store):
    keep_runs(store, [date(2026, 10, 27), date(2026, 10, 29)])
    resting(store)
    assert running_load.load(store, TODAY, day_of) is None


def test_a_run_without_heart_rate_is_left_out_and_counted(store):
    keep_runs(store, [date(2026, 10, 12), date(2026, 10, 27)])
    runs.receive(store, {"data": {"workouts": [
        run_on(date(2026, 10, 28), "bare") | {"heartRateData": [], "avgHeartRate": None}]}})
    resting(store)
    got = running_load.load(store, TODAY, day_of)
    assert got["runs"] == 2 and got["without_hr"] == 1


def test_fitness_with_its_change_over_six_weeks(store):
    assert running_load.fitness(store, TODAY, None) is None
    six_weeks = TODAY - timedelta(days=43)
    coros_fitness.keep(store, six_weeks, NO_FITNESS | {
        "vo2max": 50.9, "predictions": {"half": 6580, "10k": 2950}}, {})
    coros_fitness.keep(store, TODAY, NO_FITNESS | {
        "vo2max": 52.4, "predictions": {"half": 6450, "10k": 2900}}, {})
    got = running_load.fitness(store, TODAY, None)
    assert got["vo2max"] == 52.4 and got["vo2max_change"] == 1.5
    assert got["race"] == {"name": "half", "seconds": 6450, "change_s": -130}
    # Runna's race picks the distance.
    ten = running_load.fitness(store, TODAY, {"distance_m": 10000, "name": "Race"})
    assert ten["race"] == {"name": "10k", "seconds": 2900, "change_s": -50}


def test_fitness_without_six_weeks_before_has_no_change(store):
    coros_fitness.keep(store, TODAY, NO_FITNESS | {"vo2max": 52.4}, {})
    assert running_load.fitness(store, TODAY, None) == {
        "vo2max": 52.4, "vo2max_change": None, "race": None}


def test_the_overview_carries_both(store):
    view = running.overview(store, ZONE, NOW)
    assert view["load"] is None and view["fitness"] is None


def test_the_chart_has_fitness_and_fatigue_over_six_weeks(store):
    keep_runs(store, [date(2026, 10, 12), date(2026, 10, 14), date(2026, 10, 16),
                      date(2026, 10, 27), date(2026, 10, 29)])
    resting(store)
    chart = running_load.load(store, TODAY, day_of)["chart"]
    assert len(chart["fitness"]) == len(chart["fatigue"]) == len(chart["day"]) == 42
    assert chart["day"][-1] > 0 and chart["day"][-2] == 0  # today's run, none yesterday
    # Fatigue answers quickly, fitness slowly: after today's run fatigue is the higher one.
    assert chart["fatigue"][-1] > chart["fitness"][-1] > 0
    assert chart["fitness"][0] == 0  # nothing yet six weeks ago


def test_the_averages_by_hand():
    today = date(2026, 10, 29)
    chart = running_load.chart({today: 70.0}, today)
    assert chart["fatigue"][-1] == 10.0 and chart["fitness"][-1] == round(70 / 42, 1)
