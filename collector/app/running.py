"""The running overview (plan.md M28, step 3): the runs from Apple Health and Runna's plan put
together for the hub's Running page, its Home card and (step 4) the Now panel: the last run,
this week against the plan, the next session, the totals and the best efforts.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from . import running_load, running_trend
from .sources import coros_plan, runna, runs, streets
from .store import Store

STREAK_RUNS = 3      # a week counts towards the streak with this many runs
MINI_POINTS = 40     # a run's route in miniature, above its day in the week
LAST_POINTS = 300
SHORT_LAP_S = 60     # a last lap this short is the watch stopping after the workout's last step


def _local_day(start: str, zone: ZoneInfo) -> date:
    return datetime.fromisoformat(start).astimezone(zone).date()


def _monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def streak(days: list[date], today: date) -> int:
    """Weeks in a row with STREAK_RUNS runs or more, back from this week (or from last week
    while this one is still under way)."""
    per_week: dict[date, int] = {}
    for d in days:
        per_week[_monday(d)] = per_week.get(_monday(d), 0) + 1
    week = _monday(today)
    if per_week.get(week, 0) < STREAK_RUNS:
        week -= timedelta(days=7)
    count = 0
    while per_week.get(week, 0) >= STREAK_RUNS:
        count += 1
        week -= timedelta(days=7)
    return count


def bests(all_runs: list[dict[str, Any]]) -> dict[str, dict[str, Any] | None]:
    out: dict[str, dict[str, Any] | None] = {}
    for name in runs.BESTS:
        timed = [r for r in all_runs if r["bests"].get(name)]
        fastest = min(timed, key=lambda r: r["bests"][name], default=None)
        out[name] = ({"seconds": fastest["bests"][name], "start": fastest["start"],
                      "id": fastest["id"]} if fastest else None)
    with_distance = [r for r in all_runs if r["distance_m"]]
    longest = max(with_distance, key=lambda r: r["distance_m"], default=None)
    out["longest"] = ({"metres": longest["distance_m"], "start": longest["start"],
                       "id": longest["id"]} if longest else None)
    return out


def stride(metres: float | None, seconds: float | None, spm: float | None) -> float | None:
    """Metres per step: the distance over the steps taken."""
    if not metres or not seconds or not spm:
        return None
    return round(metres / (seconds * spm / 60), 2)


def laps_against(laps: list[dict[str, Any]],
                 blocks: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], bool]:
    """A run's laps with their pace and stride, each held against its step of Runna's session
    when the watch followed it: one lap per step (a short last lap left out of the count, as
    the watch adds one when it is stopped after the last step). Returns the laps and whether
    they matched the steps."""
    count = len(laps)
    if count == len(blocks) + 1 and (laps[-1].get("seconds") or 0) < SHORT_LAP_S:
        count -= 1
    matched = bool(blocks) and count == len(blocks)
    out = []
    for i, lap in enumerate(laps):
        metres, seconds = lap.get("metres"), lap.get("seconds")
        step = blocks[i] if matched and i < len(blocks) else None
        out.append(lap | {
            "pace_s_per_km": round(seconds / (metres / 1000)) if metres and seconds else None,
            "stride_m": stride(metres, seconds, lap.get("cadence_spm")),
            "step": step["kind"] if step else None,
            "target_s_per_km": step["pace"] if step else None,
        })
    return out, matched


def planned(plan: dict[str, Any], synced: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """Each day's sessions: Runna's from its feed, and COROS's copy of Runna's plan for a day
    the feed has none for. A run done outside the plan (a COMPLETED_NON_PLAN_WORKOUT, as the
    feed may show a plan run once it is done) is a run, not a session, and is left out."""
    out: dict[str, list[dict[str, Any]]] = {}
    for s in (plan.get("recent") or []) + (plan.get("sessions") or []):
        if "NON_PLAN" not in s["uid"]:
            out.setdefault(s["date"], []).append(s)
    from_feed = set(out)
    for s in synced.get("sessions") or []:
        if s["date"] not in from_feed:
            out.setdefault(s["date"], []).append(s)
    return out


def overview(store: Store, zone: ZoneInfo, now: datetime) -> dict[str, Any]:
    today = now.astimezone(zone).date()
    year_ago = (now - timedelta(days=400)).astimezone(UTC).isoformat()  # runs are kept in UTC
    all_runs = runs.since(store, year_ago)
    days = {r["id"]: _local_day(r["start"], zone) for r in all_runs}
    plan = store.get_cache(runna.CACHE_KEY) or {}
    by_day = planned(plan, store.get_cache(coros_plan.CACHE_KEY) or {})

    monday = _monday(today)
    week = []
    for i in range(7):
        day = monday + timedelta(days=i)
        ran = [r for r in all_runs if days[r["id"]] == day]
        week.append({
            "date": day.isoformat(),
            "planned_m": sum(s["distance_m"] or 0 for s in by_day.get(day.isoformat(), [])),
            "sessions": [s["name"] for s in by_day.get(day.isoformat(), [])],
            "done_m": sum(r["distance_m"] or 0 for r in ran),
            "routes": [one["route"] for r in reversed(ran)
                       if (one := runs.one(store, r["id"], MINI_POINTS)) and one["route"]],
            "runs": [r["id"] for r in reversed(ran)],
        })

    def total(first: date, last: date) -> float:
        return round(sum(r["distance_m"] or 0 for r in all_runs if first <= days[r["id"]] <= last))

    sessions = [s for day, on in sorted(by_day.items()) if day >= today.isoformat() for s in on]
    ran_today = any(days[r["id"]] == today for r in all_runs)
    # Today's session is next until today's run is in.
    upcoming = [s for s in sessions if s["date"] > today.isoformat()
                or (s["date"] == today.isoformat() and not ran_today)]
    last = runs.one(store, all_runs[0]["id"], LAST_POINTS) if all_runs else None
    if last:
        ran_on = days[last["id"]].isoformat()
        session = next(iter(by_day.get(ran_on, [])), None)
        last["session"] = session["name"] if session else None
        last["laps"], last["laps_matched"] = laps_against(
            last["laps"], (session or {}).get("blocks") or [])
        last["stride_m"] = stride(last["distance_m"], last["duration_s"], last["cadence_spm"])
        # When its area's streets were fetched, for the map under the route; None until then.
        kept = streets.fetched_for(store, streets.middle(last["route"])) if last["route"] else None
        last["streets_at"] = kept["fetched_at"] if kept else None
    since = datetime(today.year, 1, 1, tzinfo=zone).astimezone(UTC).isoformat()
    home = streets.at_home(store, since)
    return {
        "as_of": now.isoformat(),
        "stale": bool(plan.get("stale")),
        "has_plan": bool(plan),
        "last": last,
        "week": week,
        "totals": {
            "week_m": total(monday, today),
            "week_planned_m": round(sum(d["planned_m"] for d in week)),
            "last4_m": total(today - timedelta(days=27), today),
            "prev4_m": total(today - timedelta(days=55), today - timedelta(days=28)),
            "streak_weeks": streak(list(days.values()), today),
            "runs_this_year": sum(1 for d in days.values() if d.year == today.year),
            "year_m": round(sum(r["distance_m"] or 0 for r in all_runs
                                if days[r["id"]].year == today.year)),
        },
        "bests": bests(all_runs),
        "next": upcoming[0] if upcoming else None,
        "today": {"ran": ran_today,
                  "session": next((s for s in sessions if s["date"] == today.isoformat()), None)},
        "race": plan.get("race"),
        # COROS step 3b: the hub's load over both watches, and COROS's fitness; None until known.
        "load": running_load.load(store, today, lambda start: _local_day(start, zone)),
        "fitness": running_load.fitness(store, today, plan.get("race")),
        # COROS step 3c: VO2max and threshold pace over half a year, and easy pace at one
        # heart rate (both watches); None while there is nothing to draw.
        "trend": running_trend.trend(store, today, lambda start: _local_day(start, zone)),
        # Your streets (step 5): when home's streets were fetched (None until asked for in
        # Settings), and this year's runs outside the home area, which its map leaves out.
        "streets_at": (home["streets"] or {}).get("fetched_at"),
        "runs_elsewhere": home["elsewhere"],
    }
