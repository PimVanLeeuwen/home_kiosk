"""One run, one row, whichever way it came (COROS beside the Apple Watch, plan.md M28,
2026-12-14): copies of a run overlap in time, the copy with the most detail is kept and the
others become aliases. The routes are made up: lines in the North Sea."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.sources import runs

from .test_runs import START, renamed_copy, stamp, workout

EVER = "2000-01-01T00:00:00+00:00"
NOW = START.isoformat()


def coros(rid="coros1", start=START, seconds=1716, metres=5150.0, route=True):
    """A run as the COROS source hands it over: the shape `runs.parse` gives, from a FIT file."""
    points = [[52.5 + i * 0.0001, 3.5, 2.0, i * 10, 3.0] for i in range(172)] if route else []
    return {"id": rid, "source": "coros", "device": "COROS PACE 4 Pro",
            "start": start.astimezone(UTC).isoformat(),
            "end": (start + timedelta(seconds=seconds)).astimezone(UTC).isoformat(),
            "name": "Run", "indoor": False, "duration_s": float(seconds), "distance_m": metres,
            "elevation_up_m": 14.0, "elevation_down_m": 13.0, "energy_kcal": 390.0,
            "avg_hr": 147.0, "max_hr": 170.0, "temperature_c": None, "humidity": None,
            "route": points, "heart": [[0, 120.0], [1, 121.0]]}


def keep(store, run):
    runs.ensure_tables(store)
    with store.connect() as conn:
        return runs.keep(conn, run, NOW)


def kept(store):
    return [(r["id"], r["source"]) for r in runs.since(store, EVER)]


def test_runs_kept_before_came_from_health(store):
    with store.connect() as conn:
        conn.execute(runs.TABLES)
        conn.execute("INSERT INTO run (id, start, end, name, indoor, duration_s, route, heart, "
                     "received_at) VALUES ('old', ?, ?, 'Run', 0, 60, '[]', '[]', ?)",
                     (NOW, NOW, NOW))
    runs.ensure_tables(store)
    run = runs.since(store, EVER)[0]
    assert (run["source"], run["device"]) == ("health", None)


def test_a_coros_run_replaces_its_copy_from_health(store):
    # COROS also writes the run to Health, without a route; Health's copy came first.
    runs.receive(store, {"data": {"workouts": [renamed_copy("health1")]}})
    assert keep(store, coros()) is True
    assert kept(store) == [("coros1", "coros")]
    # Health sends its copy again: still one run.
    assert runs.receive(store, {"data": {"workouts": [renamed_copy("health1")]}}) == {
        "kept": 0, "skipped": 1, "failed": 0}
    assert kept(store) == [("coros1", "coros")]


def test_health_copy_after_a_coros_run_is_one_run(store):
    keep(store, coros())
    # Even a Health copy with a route: the COROS run has the most detail.
    assert runs.receive(store, {"data": {"workouts": [workout("health1")]}})["kept"] == 0
    assert kept(store) == [("coros1", "coros")]
    assert runs.one(store, "coros1")["device"] == "COROS PACE 4 Pro"


def test_both_watches_on_one_run_count_once(store):
    # The Apple Watch started 40 s later and measured 2% more: one run, the COROS one.
    runs.receive(store, {"data": {"workouts": [workout(
        "watch1", start=stamp(START + timedelta(seconds=40)),
        end=stamp(START + timedelta(seconds=1700)), distance={"qty": 5.25, "units": "km"})]}})
    keep(store, coros())
    assert kept(store) == [("coros1", "coros")]


def test_an_apple_watch_run_stays_as_runs_are_today(store):
    runs.receive(store, {"data": {"workouts": [workout()]}})
    keep(store, coros("coros1", start=START + timedelta(days=1)))
    assert kept(store) == [("coros1", "coros"), ("w1", "health")]
    assert runs.one(store, "w1")["route"]


def test_runs_that_only_touch_are_two(store):
    # A warm-up recorded on its own, ending as the run starts: two runs.
    keep(store, coros("warmup", start=START - timedelta(seconds=600), seconds=600))
    keep(store, coros())
    assert {r for r, _ in kept(store)} == {"warmup", "coros1"}


def test_a_short_run_inside_a_long_one_is_a_copy(store):
    # A watch stopped early: its 10 minutes lie wholly inside the other's half hour.
    keep(store, coros())
    runs.receive(store, {"data": {"workouts": [workout(
        "watch1", start=stamp(START + timedelta(minutes=5)),
        end=stamp(START + timedelta(minutes=15)), duration=600)]}})
    assert kept(store) == [("coros1", "coros")]


def test_copies_kept_before_become_aliases(store):
    runs.receive(store, {"data": {"workouts": [workout()]}})
    with store.connect() as conn:  # a copy kept before the hub knew about them
        conn.execute("INSERT INTO run (id, start, end, name, indoor, duration_s, distance_m, "
                     "route, heart, received_at, bests_checked) SELECT 'copy1', start, end, "
                     "name, indoor, 1716.0, distance_m, '[]', '[]', received_at, 1 FROM run")
    assert runs.drop_copies(store) == 1
    # The dropped copy sent again stays out.
    assert runs.receive(store, {"data": {"workouts": [renamed_copy("copy1")]}})["kept"] == 0
    assert kept(store) == [("w1", "health")]


def test_an_alias_follows_the_run_it_lost_to(store):
    runs.receive(store, {"data": {"workouts": [renamed_copy("health1")]}})
    runs.receive(store, {"data": {"workouts": [workout("health2")]}})  # beats health1
    keep(store, coros())  # beats health2, and so health1 too
    with store.connect() as conn:
        aliases = dict(conn.execute("SELECT id, run_id FROM run_alias").fetchall())
    assert aliases == {"health1": "coros1", "health2": "coros1"}
    assert kept(store) == [("coros1", "coros")]


def test_the_same_run_sent_again_replaces_itself(store):
    keep(store, coros())
    assert keep(store, coros(metres=5160.0)) is True
    assert [r["distance_m"] for r in runs.since(store, EVER)] == [5160.0]


def test_the_overlap_rule():
    def at(start, seconds):
        begin = datetime(2026, 12, 14, 7, 0, tzinfo=UTC) + timedelta(seconds=start)
        return {"start": begin.isoformat(), "end": (begin + timedelta(seconds=seconds)).isoformat()}

    assert runs._same_run(at(0, 1800), at(60, 1800))
    assert runs._same_run(at(0, 1800), at(300, 600))  # wholly inside
    assert runs._same_run(at(0, 1000), at(500, 1000))  # exactly half
    assert not runs._same_run(at(0, 1000), at(501, 1000))
    assert not runs._same_run(at(0, 600), at(600, 600))  # only touching
    assert not runs._same_run(at(0, 0), at(0, 0))  # no time at all: not a run to match
