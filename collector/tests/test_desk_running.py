"""The Now panel's run screens (plan.md M28, step 4). Made-up runs and plan."""

from __future__ import annotations

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from app import desk_running, paint_run, paint_runweek
from app.sources import runna, runs
from tests.test_runna import FEED
from tests.test_running import INTERVALS, run_on
from tests.test_runs_merge import coros

ZONE = ZoneInfo("Europe/Amsterdam")


def at(day: int, hour: int = 18) -> datetime:
    return datetime(2026, 10, day, hour, 0, tzinfo=UTC)


def plan(store, today=date(2026, 10, 26)):
    sessions = runna.parse(FEED, ZONE)
    store.put_cache(runna.CACHE_KEY, runna.plan(sessions, today).model_dump(mode="json"))


def test_the_last_run_for_two_days_with_its_route_for_the_light(store):
    runs.receive(store, {"data": {"workouts": [run_on(date(2026, 10, 27), "r1", 7.3)]}})

    screen = desk_running.run_screen(store, ZONE, at(27))
    texts = [label["text"] for label in screen["labels"]]
    assert screen["present"] and "7,3" in texts and "km" in texts and "/KM" in texts
    assert len(screen["path"]) == desk_running.PATH_POINTS
    x1, y1, x2, y2 = desk_running.ROUTE_BOX
    assert all(x1 - 1 <= x <= x2 + 1 and y1 - 1 <= y <= y2 + 1 for x, y in screen["path"])
    assert desk_running.run_screen(store, ZONE, at(28))["present"]       # the day after
    assert not desk_running.run_screen(store, ZONE, at(29))["present"]   # gone after two days
    assert paint_run.paint_run(paint_run.inputs(screen, at(27)), store).size == (720, 720)


def test_the_unit_follows_the_number_in_the_clock_font(store):
    runs.receive(store, {"data": {"workouts": [run_on(date(2026, 10, 27), "r1", 10.4)]}})
    labels = desk_running.run_screen(store, ZONE, at(27))["labels"]
    number = next(lb for lb in labels if lb["text"] == "10,4")
    unit = next(lb for lb in labels if lb["text"] == "km")
    width = sum(desk_running.CLOCK_ADVANCE[c] for c in "10,4")
    assert unit["x"] == number["x"] + round(width)


def test_the_week_with_a_plan_or_a_run_this_week(store):
    assert not desk_running.runweek_screen(store, ZONE, at(27))["present"]
    plan(store)
    runs.receive(store, {"data": {"workouts": [run_on(date(2026, 10, 27), "r1", 5.2)]}})

    screen = desk_running.runweek_screen(store, ZONE, at(28))
    texts = [label["text"] for label in screen["labels"]]
    assert screen["present"] and "5,2 km" in texts and "of 23,0 km planned by Runna" in texts
    assert [d["today"] for d in screen["week"]].index(True) == 2  # Wednesday
    assert screen["week"][1]["runs"] == ["r1"]
    picture = paint_runweek.paint_runweek(paint_runweek.inputs(screen, at(28)), store)
    assert picture.size == (720, 720)




def units(screen):
    return [lb["text"] for lb in screen["labels"] if lb["text"] in
            ("/KM", "TIME", "BPM", "CLIMB", "SPM", "WATTS")]


def test_a_coros_run_shows_cadence_and_power_instead_of_time(store):
    run = coros(start=datetime(2026, 10, 27, 6, 0, tzinfo=UTC), seconds=3600, metres=8000.0) | {
        "laps": INTERVALS, "cadence_spm": 171.6, "power_w": 254.4}
    runs.ensure_tables(store)
    with store.connect() as conn:
        runs.keep(conn, run, at(27).isoformat())
    screen = desk_running.run_screen(store, ZONE, at(27))
    texts = [lb["text"] for lb in screen["labels"]]
    assert units(screen) == ["/KM", "BPM", "SPM", "WATTS"]
    assert "172" in texts and "254" in texts
    # No laps or other bulk in the panel's answer.
    assert "laps" not in screen


def test_a_coros_run_without_power_keeps_its_climb(store):
    run = coros(start=datetime(2026, 10, 27, 6, 0, tzinfo=UTC)) | {"cadence_spm": 170.0}
    runs.ensure_tables(store)
    with store.connect() as conn:
        runs.keep(conn, run, at(27).isoformat())
    assert units(desk_running.run_screen(store, ZONE, at(27))) == ["/KM", "BPM", "SPM", "CLIMB"]


def test_an_apple_watch_run_keeps_todays_row(store):
    runs.receive(store, {"data": {"workouts": [run_on(date(2026, 10, 27), "r1", 7.3)]}})
    assert units(desk_running.run_screen(store, ZONE, at(27))) == ["/KM", "TIME", "BPM", "CLIMB"]
