"""Runna's plan as COROS has it (2026-12-19): the sessions Runna puts on the watch, read from
COROS's training schedule. Once a run is done, Runna's own feed can replace that day's session
with the run itself, named as Strava named it ("Afternoon Run", a COMPLETED_NON_PLAN_WORKOUT);
COROS keeps the planned session ("8km Easy Run"), so a run is still held against its steps.

COROS's MCP answers as text, sent as one JSON string (`coros_fitness.lines` undoes that). The
schedule lists each day's workouts with their Plan ID; the plan's details carry each course as
JSON, whose description is Runna's own (its first line the plan's week, then the steps), so
`runna.blocks` reads it. Read with the COROS poll every hour, from a week back to a week ahead,
and kept as the `coros_plan` cache.
"""

from __future__ import annotations

import json
import re
from collections.abc import Awaitable, Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any

from ..panel_text import latin1
from ..store import Store
from . import coros_fitness, runna

CACHE_KEY = "coros_plan"
EVERY = timedelta(hours=1)
BACK_DAYS = 7
AHEAD_DAYS = 7  # with BACK_DAYS within the 28 days a plan's details may span

DAY = re.compile(r"^(\d{4})-(\d\d)-(\d\d)$")
PLAN_ID = re.compile(r"^Plan ID:\s*(\d+)", re.IGNORECASE)
DISTANCE = re.compile(r"^Distance:\s*(.+)$", re.IGNORECASE)
DETAIL_DAY = re.compile(r"^Day \d+ - (\d{4}-\d\d-\d\d)$")
COURSE_JSON = re.compile(r"^Course JSON:\s*(\{.*\})\s*$")
LEADING_DISTANCE = re.compile(r"^\d+(?:[.,]\d+)?\s*(?:km|mi|m)\s+", re.IGNORECASE)

Call = Callable[[str, dict[str, Any]], Awaitable[str]]


def schedule(text: str) -> list[dict[str, Any]]:
    """The schedule's workouts: {date, name, plan_id, distance_m}. Each starts with its date
    on a line of its own and its name on the next."""
    out: list[dict[str, Any]] = []
    lines = [line.strip() for line in coros_fitness.lines(text).splitlines()]
    for i, line in enumerate(lines):
        if not DAY.match(line) or i + 1 >= len(lines) or not lines[i + 1]:
            continue
        workout: dict[str, Any] = {"date": line, "name": lines[i + 1], "plan_id": None,
                                   "distance_m": None}
        for after in lines[i + 2:]:
            if not after or DAY.match(after):
                break
            if found := PLAN_ID.match(after):
                workout["plan_id"] = found.group(1)
            elif found := DISTANCE.match(after):
                workout["distance_m"] = runna.metres(found.group(1))
        out.append(workout)
    return out


def courses(text: str) -> dict[tuple[str, str], str]:
    """A plan's details as {(date, course name): description}."""
    out: dict[tuple[str, str], str] = {}
    day = None
    for line in (line.strip() for line in coros_fitness.lines(text).splitlines()):
        if found := DETAIL_DAY.match(line):
            day = found.group(1)
        elif day and (found := COURSE_JSON.match(line)):
            try:
                course = json.loads(found.group(1))
            except ValueError:
                continue
            if isinstance(course, dict) and course.get("courseName"):
                out[(day, str(course["courseName"]))] = str(course.get("courseDescription") or "")
    return out


def session(workout: dict[str, Any], description: str) -> runna.Session:
    """A COROS workout in the shape of Runna's sessions: "8km Easy Run" of kind "Easy Run"."""
    name = workout["name"]
    _, _, steps = runna._steps(description)
    return runna.Session(
        uid=f"COROS-{workout['date']}-{name}", date=workout["date"], time=None,
        name=latin1(name), kind=latin1(LEADING_DISTANCE.sub("", name)) or None,
        distance_m=workout["distance_m"] or runna.metres(name), estimate=None, estimate_s=None,
        steps=[latin1(s) for s in steps], race=bool(runna.RACE.search(name)),
        blocks=runna.blocks(description))


async def read(call: Call, store: Store, state: dict[str, Any], today: date,
               now: datetime) -> dict[str, str]:
    """Reads the schedule from a week back to a week ahead, and the details of each plan in it,
    unless the last read was under an hour ago. `call` runs a COROS tool and gives its text (an
    empty text for a tool that failed). Returns the state to save."""
    if state.get("plan_at") and now < datetime.fromisoformat(state["plan_at"]) + EVERY:
        return {}
    first, last = today - timedelta(days=BACK_DAYS), today + timedelta(days=AHEAD_DAYS)
    window = {"startDate": first.strftime("%Y%m%d"), "endDate": last.strftime("%Y%m%d")}
    listed = await call("queryTrainingSchedule", window)
    workouts = schedule(listed)
    coros_fitness.read_logged("training schedule", listed,
                              bool(workouts) or "no training schedule" in listed.lower())
    if not listed:
        return {}  # the tool failed: keep the sessions read before
    described: dict[tuple[str, str], str] = {}
    for plan_id in sorted({w["plan_id"] for w in workouts if w["plan_id"]}):
        details = await call("queryTrainingPlanDetails", {
            "planId": plan_id, "startDay": window["startDate"], "endDay": window["endDate"]})
        read_now = courses(details)
        coros_fitness.read_logged("training plan", details, bool(read_now))
        described |= read_now
    # A done day is a rest day in the details after Runna's next sync, though the schedule still
    # names it: its steps are the ones read before.
    before = {(s["date"], s["name"]): s
              for s in (store.get_cache(CACHE_KEY) or {}).get("sessions") or []}
    sessions = []
    for w in workouts:
        found = session(w, described.get((w["date"], w["name"]), ""))
        kept = before.get((found.date, found.name))
        if kept and not found.blocks:
            found = found.model_copy(update={"steps": kept["steps"], "blocks": kept["blocks"]})
        sessions.append(found)
    store.put_cache(CACHE_KEY, {"as_of": now.astimezone(UTC).isoformat(),
                                "sessions": [s.model_dump() for s in sessions]})
    return {"plan_at": now.isoformat()}
