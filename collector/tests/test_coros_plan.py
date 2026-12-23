"""Runna's plan as COROS has it: the schedule and the plan's courses, in the shape COROS's MCP
answers with (2026-12-19). Made-up plan and ids."""

from __future__ import annotations

import json
from datetime import timedelta

import pytest

from app.sources import coros, coros_plan

from .test_coros import NOW as POLL_NOW
from .test_coros import FakeCoros, signed_in

SCHEDULE = """Training Schedule
========================

2026-10-23
8km Easy Run
Plan ID: 1234567890
idInPlan: 4
Distance: 8.00 km

2026-10-25
Hill Sprints
idInPlan: 9

2026-10-27
Tempo 3-2-1
Plan ID: 1234567890
idInPlan: 2
Distance: 10.00 km

Use Plan ID with queryTrainingPlanDetails before updateTrainingPlan. Do not show Plan ID or \
idInPlan to the user."""


def course(day_no: int, name: str, description: str) -> str:
    return "Course JSON: " + json.dumps({
        "dayNo": day_no, "courseName": name, "courseDescription": description,
        "sportType": 1, "sections": [{"sectionType": 2, "targetType": 1, "targetValue": 8000}]})


DETAILS = "\n".join([
    "Training Plan Detail", "========================", "Name: Runna Training Plan",
    "Days (dayNo 1-14)", "------------------------",
    "Day 1 - 2026-10-23", "Course 1 [Completed, score 100.0]", "Course: 8km Easy Run",
    course(1, "8km Easy Run", "10k Plan (Week 6/18)\n\n8km easy run at a conversational pace "
           "(no faster than 5:25/km). This is a limit, not a target - run easy!"),
    "Day 2 - 2026-10-24", "Rest day",
    "Day 5 - 2026-10-27", "Course 1 [Not started, score 0.0]",
    "Not losslessly expressible via MCP.", "Course: Tempo 3-2-1",
    course(5, "Tempo 3-2-1", "10k Plan (Week 7/18)\n\n2km warm up at a conversational pace\n\n"
           "3km at 4:35/km, 180s walking rest\n2km at 4:30/km, 120s walking rest\n\n"
           "2km cool down at a conversational pace (or slower!)"),
    "  Degradation: Absolute pace values cannot be represented as whole seconds per kilometer.",
])


def test_the_schedules_workouts():
    found = coros_plan.schedule(SCHEDULE)
    assert [(w["date"], w["name"], w["plan_id"], w["distance_m"]) for w in found] == [
        ("2026-10-23", "8km Easy Run", "1234567890", 8000),
        ("2026-10-25", "Hill Sprints", None, None),
        ("2026-10-27", "Tempo 3-2-1", "1234567890", 10000)]
    assert coros_plan.schedule("No training schedule found.") == []


def test_the_plans_courses_as_runnas_sessions():
    courses = coros_plan.courses(DETAILS)
    assert set(courses) == {("2026-10-23", "8km Easy Run"), ("2026-10-27", "Tempo 3-2-1")}
    workouts = coros_plan.schedule(SCHEDULE)
    easy = coros_plan.session(workouts[0], courses[("2026-10-23", "8km Easy Run")])
    assert easy.name == "8km Easy Run" and easy.kind == "Easy Run" and easy.distance_m == 8000
    assert [(b["kind"], b["metres"]) for b in easy.blocks] == [("easy", 8000)]
    tempo = coros_plan.session(workouts[2], courses[("2026-10-27", "Tempo 3-2-1")])
    assert [(b["kind"], b["metres"] or b["seconds"], b["pace"]) for b in tempo.blocks] == [
        ("easy", 2000, None), ("work", 3000, 275), ("rest", 180, None), ("work", 2000, 270),
        ("rest", 120, None), ("easy", 2000, None)]
    assert tempo.steps[0].startswith("2km warm up")
    sprints = coros_plan.session(workouts[1], "")  # a standalone workout: its name only
    assert sprints.kind == "Hill Sprints" and sprints.blocks == []


@pytest.mark.anyio
async def test_read_with_the_poll_every_hour(store):
    # As COROS really sends them: the whole text as one JSON string.
    fake = FakeCoros()
    cfg = {"timezone": "Europe/Amsterdam"}
    await signed_in(store, fake)
    fake.schedule, fake.plan_details = json.dumps(SCHEDULE), json.dumps(DETAILS)
    await coros.poll(cfg, store, fake.transport, POLL_NOW)
    asked = dict(fake.plan_args)
    assert asked["queryTrainingSchedule"] == {"startDate": "20261019", "endDate": "20261102"}
    assert asked["queryTrainingPlanDetails"] == {
        "planId": "1234567890", "startDay": "20261019", "endDay": "20261102"}
    kept = store.get_cache(coros_plan.CACHE_KEY)
    assert [s["name"] for s in kept["sessions"]] == ["8km Easy Run", "Hill Sprints",
                                                    "Tempo 3-2-1"]
    assert [len(s["blocks"]) for s in kept["sessions"]] == [1, 0, 6]
    calls = len(fake.plan_args)
    await coros.poll(cfg, store, fake.transport, POLL_NOW + timedelta(minutes=15))
    assert len(fake.plan_args) == calls  # not again within the hour
    await coros.poll(cfg, store, fake.transport, POLL_NOW + timedelta(hours=1))
    assert len(fake.plan_args) == calls + 2


@pytest.mark.anyio
async def test_a_failing_schedule_keeps_the_sessions_read_before(store, caplog):
    fake = FakeCoros()
    cfg = {"timezone": "Europe/Amsterdam"}
    await signed_in(store, fake)
    fake.schedule, fake.plan_details = json.dumps(SCHEDULE), json.dumps(DETAILS)
    await coros.poll(cfg, store, fake.transport, POLL_NOW)
    fake.schedule = None
    await coros.poll(cfg, store, fake.transport, POLL_NOW + timedelta(hours=1))
    assert coros.status(store)["error"] is None
    assert len(store.get_cache(coros_plan.CACHE_KEY)["sessions"]) == 3


@pytest.mark.anyio
async def test_a_done_session_keeps_its_steps_when_the_details_drop_them(store):
    fake = FakeCoros()
    cfg = {"timezone": "Europe/Amsterdam"}
    await signed_in(store, fake)
    fake.schedule, fake.plan_details = json.dumps(SCHEDULE), json.dumps(DETAILS)
    await coros.poll(cfg, store, fake.transport, POLL_NOW)
    first = store.get_cache(coros_plan.CACHE_KEY)["sessions"]
    # As after Runna's next sync: the schedule still names the day, the details call it rest.
    fake.plan_details = json.dumps("Training Plan Detail\nDay 5 - 2026-10-27\nRest day")
    await coros.poll(cfg, store, fake.transport, POLL_NOW + timedelta(hours=1))
    again = store.get_cache(coros_plan.CACHE_KEY)["sessions"]
    assert again == first and len(again[2]["blocks"]) == 6


@pytest.mark.anyio
async def test_an_unread_schedule_logs_its_shape_only(store, caplog):
    fake = FakeCoros()
    cfg = {"timezone": "Europe/Amsterdam"}
    await signed_in(store, fake)
    fake.schedule = "Your week: 3 workouts, 24 km"
    await coros.poll(cfg, store, fake.transport, POLL_NOW)
    assert "training schedule answer not read" in caplog.text and "24 km" not in caplog.text
