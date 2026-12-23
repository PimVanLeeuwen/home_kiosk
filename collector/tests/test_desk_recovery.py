"""The Now panel's recovery screens (plan.md M28, step 4). Made-up nights."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from app import desk, desk_backgrounds, desk_recovery, paint_recovery
from app.sources import coros_fitness, coros_sleep, runna

from .test_coros_sleep import HRV, OVERVIEW, STAGES

ZONE = ZoneInfo("Europe/Amsterdam")
TODAY = date(2026, 10, 26)
MORNING = datetime(2026, 10, 26, 6, 30, tzinfo=UTC)  # 07:30 local
SCREENS = (desk_recovery.recovery_screen, desk_recovery.slept_screen, desk_recovery.hrv_screen)


def texts(screen):
    return [lb["text"] for lb in screen["labels"]]


def hrv(ms, low=None, high=None):
    return {"hrv_ms": ms, "hrv_low": low, "hrv_high": high, "hrv_base": None, "points": []}


@pytest.fixture
def slept(store):
    """Last night, and HRV for it and the four nights before."""
    coros_sleep.keep(store, coros_sleep.overview(OVERVIEW), TODAY, coros_sleep.stages(STAGES),
                     coros_sleep.hrv(HRV), 94)
    coros_sleep.keep(store, {}, TODAY, [], {
        (TODAY - timedelta(days=back)).isoformat(): hrv(40 + back) for back in range(2, 5)})
    coros_fitness.keep(store, TODAY, coros_fitness.fitness(""), {TODAY.isoformat(): 47})
    return store


def test_the_ring_shows_the_sleep_score_and_the_mornings_figures(slept):
    screen = desk_recovery.recovery_screen(slept, ZONE, MORNING)
    assert screen["present"] and not screen["stale"]
    assert texts(screen) == ["LAST NIGHT", "83", "sleep score", "41", "HRV MS", "47", "REST HR",
                             "7:20", "SLEPT", "94%", "RECOVERED"]


def test_the_night_with_its_window_and_stages(slept):
    screen = desk_recovery.slept_screen(slept, ZONE, MORNING)
    assert texts(screen) == ["LAST NIGHT · 23:30 TO 07:05", "7:20", "slept", "1:10", "DEEP",
                             "0:30", "REM", "41", "HRV MS", "94%", "RECOVERED"]


def test_the_lights_way_through_the_night(slept):
    path = desk_recovery.slept_screen(slept, ZONE, MORNING)["path"]
    lanes = desk_recovery.LANES
    # Awake, light, deep, REM, light, and the end at the right edge.
    assert [y for _, y in path] == [lanes[s] for s in ("awake", "light", "deep", "rem", "light",
                                                       "light")]
    assert path[0][0] == 36 and path[-1][0] == 684
    assert [x for x, _ in path] == sorted(x for x, _ in path)

    off = [{"stage": "deep", "minutes": 9}, {"stage": "off", "minutes": 9},
           {"stage": "light", "minutes": 9}]
    assert desk_recovery.course(off) == [[36, 510], [468, 438], [684, 438]]
    restless = [{"stage": s, "minutes": 1} for s in ("light", "awake")] * 60
    assert len(desk_recovery.course(restless)) == desk_recovery.PATH_POINTS
    assert desk_recovery.course([]) == []


def test_only_from_five_to_ten_after_a_night_with_a_score(slept, store):
    for make in SCREENS:
        assert make(slept, ZONE, MORNING)["present"]
        assert make(slept, ZONE, MORNING.replace(hour=4))["present"]        # 05:00 local
        assert not make(slept, ZONE, MORNING.replace(hour=3))["present"]
        assert not make(slept, ZONE, MORNING.replace(hour=9))["present"]    # 10:00 local
        # The day after, without a night: the watch was off, or it has not synced yet.
        assert not make(slept, ZONE, MORNING + timedelta(days=1))["present"]


def test_hrv_against_your_range(slept):
    screen = desk_recovery.hrv_screen(slept, ZONE, MORNING)
    assert texts(screen) == ["HRV · 7 NIGHTS", "41", "ms", "In your usual range", "20 Oct",
                             "today", "your range 36 to 48 ms"]
    # Two nights are no picture yet.
    with slept.connect() as conn:
        conn.execute("DELETE FROM coros_sleep WHERE day < '2026-10-25'")
    assert not desk_recovery.hrv_screen(slept, ZONE, MORNING)["present"]


def test_the_window_grows_to_two_weeks(slept):
    coros_sleep.keep(slept, {}, TODAY, [], {"2026-10-17": hrv(44), "2026-10-02": hrv(50)})
    assert desk_recovery.nights_of_hrv(slept, TODAY)[0] == 10
    coros_sleep.keep(slept, {}, TODAY, [], {"2026-10-13": hrv(44)})
    span, nights = desk_recovery.nights_of_hrv(slept, TODAY)
    assert span == 14 and nights[0]["day"] == "2026-10-13"


HARD = {"name": "Threshold Intervals", "blocks": [{"kind": "work", "pace": 245}]}
EASY = {"name": "Easy Run", "blocks": [{"kind": "easy", "pace": None}]}


@pytest.mark.parametrize(("ms", "session", "line"), [
    (41, HARD, "In your usual range: ready for Threshold Intervals"),
    (41, EASY, "In your usual range"),
    (36, None, "In your usual range"),  # the range's edge is in it
    (30, HARD, "Below your usual range: go easier than planned"),
    (30, None, "Below your usual range: take today easy"),
    (55, None, "Above your usual range"),
])
def test_one_plain_sentence_with_todays_session(ms, session, line):
    assert desk_recovery.verdict(hrv(ms, 36, 48), session)[0] == line


def test_no_range_yet_says_so():
    assert desk_recovery.verdict(hrv(41), HARD)[0] == "COROS is still learning your range"


def test_the_sentence_takes_todays_session_from_the_plan(slept):
    session = runna.Session(uid="UPCOMING_PLAN_WORKOUT-1", date=TODAY.isoformat(), time=None,
                            kind="Intervals", distance_m=8000, estimate=None, estimate_s=None,
                            **HARD)
    slept.put_cache(runna.CACHE_KEY, {"sessions": [session.model_dump()]})
    screen = desk_recovery.hrv_screen(slept, ZONE, MORNING)
    assert "In your usual range: ready for Threshold Intervals" in texts(screen)


def test_the_pictures_are_painted_again_only_when_they_change(slept):
    painters = (paint_recovery.paint_recovery, paint_recovery.paint_slept,
                paint_recovery.paint_hrv)
    for make, paint in zip(SCREENS, painters, strict=True):
        screen = make(slept, ZONE, MORNING)
        assert screen["kind"] in desk_backgrounds.PAINTERS
        shown = paint_recovery.inputs(screen, MORNING)
        assert shown == paint_recovery.inputs(make(slept, ZONE, MORNING), MORNING)
        assert paint(shown, slept).size == (720, 720)
    before = desk_recovery.recovery_screen(slept, ZONE, MORNING)["of"]
    with slept.connect() as conn:
        conn.execute("UPDATE coros_sleep SET score = 60 WHERE day = '2026-10-26'")
    assert desk_recovery.recovery_screen(slept, ZONE, MORNING)["of"] != before


def test_a_night_with_the_watch_off_for_a_while_still_paints(slept):
    with slept.connect() as conn:
        conn.execute("UPDATE coros_sleep SET stages = ? WHERE day = '2026-10-26'",
                     ('[{"start": "23:30", "stage": "off", "minutes": 30},'
                      ' {"start": "00:00", "stage": "deep", "minutes": 1}]',))
    screen = desk_recovery.slept_screen(slept, ZONE, MORNING)
    assert paint_recovery.paint_slept(paint_recovery.inputs(screen, MORNING), slept)


def test_on_the_now_panel_and_small(slept):
    answer = desk.answer({"timezone": "Europe/Amsterdam"}, slept, "now", MORNING)
    shown = {s["kind"]: s for s in answer["screens"] if s.get("present")}
    for kind in ("recovery", "slept", "hrv"):
        assert shown[kind]["background"].startswith(desk_backgrounds.PATH)
        assert len(str(shown[kind])) < 2900
        assert kind in desk.DROP_FIRST
