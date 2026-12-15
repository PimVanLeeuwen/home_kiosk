"""Training load and fitness for the Running page's tiles and the Home card (plan.md M28, COROS
step 3b).

The load is the hub's own, so runs from both watches count: each run's Banister TRIMP from its
heart rate over time (or its average when that is all it has), against a resting heart rate from
COROS's daily figures and the highest heart rate seen in a run over the past year. The tile shows
the last 7 days against the 4 weeks' weekly average (acute against chronic). Nothing to enter:
without COROS's resting heart rate, or without four weeks of runs, there is no load yet.

Fitness is COROS's own (VO2max, predicted race times), with how it moved over six weeks.
"""

from __future__ import annotations

import json
import math
from collections.abc import Callable
from datetime import date, timedelta
from typing import Any

from .sources import coros_fitness, runs
from .store import Store

ACUTE_DAYS = 7
CHRONIC_DAYS = 28
MAX_HR_DAYS = 365     # the highest heart rate seen in this time is the maximum
RESTING_BACK = 30     # COROS's newest resting heart rate within this many days
GAP_CAP_S = 300       # a gap between heart-rate samples counts as at most this long (a pause)
MIN_RESERVE = 20      # beats between resting and maximum, or the figures make no sense
CHANGE_DAYS = 42      # fitness changes are against six weeks before
CHART_DAYS = 42       # the load chart: fitness and fatigue over six weeks
FITNESS_DAYS = 42     # fitness: the daily load's slow average (exponential)
FATIGUE_DAYS = 7      # fatigue: its quick one
WARM_DAYS = CHART_DAYS + FITNESS_DAYS  # the averages start this far back, so they have settled
# Acute against chronic: under 0.8 the load is easing off, up to 1.3 it builds safely, above
# 1.5 it rises faster than the body is used to.
WORDS = ((0.8, "easing off"), (1.3, "building"), (1.5, "high"), (math.inf, "too much too soon"))
RACE_METRES = {"5k": 5000, "10k": 10000, "half": 21097.5, "marathon": 42195}
RACE_ORDER = ("half", "10k", "5k", "marathon")  # without Runna's race, the first COROS has


def _rate(bpm: float, rest: float, top: float) -> float:
    """TRIMP a minute at this heart rate (Banister, the men's weighting)."""
    reserve = min(max((bpm - rest) / (top - rest), 0.0), 1.0)
    return reserve * 0.64 * math.exp(1.92 * reserve)


def trimp(duration_s: float | None, avg_hr: float | None, heart: list[list[float]],
          rest: float, top: float) -> float | None:
    """One run's load: the heart rate's TRIMP rate over its samples, each weighted by the time
    to the next (a pause capped), over the run's moving time. None without a heart rate."""
    if not duration_s:
        return None
    if len(heart) >= 2:
        total = weight = 0.0
        for i, (at, bpm) in enumerate(heart):
            gap = (heart[i + 1][0] - at) if i + 1 < len(heart) else (at - heart[i - 1][0])
            gap = min(max(gap, 0), GAP_CAP_S)
            total += _rate(bpm, rest, top) * gap
            weight += gap
        if weight:
            return round(total / weight * duration_s / 60, 1)
    if avg_hr:
        return round(_rate(avg_hr, rest, top) * duration_s / 60, 1)
    return None


def _year(store: Store, today: date) -> list[dict[str, Any]]:
    """The past year's runs, newest first, with their heart rate over time for the chart's
    days only (the rest for the maximum alone); no routes."""
    runs.ensure_tables(store)
    year = (today - timedelta(days=MAX_HR_DAYS)).isoformat()
    month = (today - timedelta(days=WARM_DAYS + 1)).isoformat()  # a day spare for the zone
    with store.connect() as conn:
        rows = conn.execute("SELECT start, duration_s, avg_hr, max_hr, CASE WHEN start >= ? "
                            "THEN heart ELSE '[]' END AS heart FROM run WHERE start >= ? "
                            "ORDER BY start DESC", (month, year)).fetchall()
    return [dict(r) | {"heart": json.loads(r["heart"])} for r in rows]


def word(ratio: float) -> str:
    return next(w for limit, w in WORDS if ratio < limit)


def load(store: Store, today: date,
         day_of: Callable[[str], date]) -> dict[str, Any] | None:
    """The last 7 days' load against the 4 weeks' weekly average, or None when the hub cannot
    tell yet. `day_of(start)` gives a run's local day."""
    rest = coros_fitness.latest(store, today, RESTING_BACK)["resting_hr"]
    if rest is None:
        return None
    year = _year(store, today)
    top = max((r["max_hr"] or max((b for _, b in r["heart"]), default=0) for r in year),
              default=0)
    if top - rest < MIN_RESERVE:
        return None
    first = today - timedelta(days=CHRONIC_DAYS - 1)
    acute_from = today - timedelta(days=ACUTE_DAYS - 1)
    acute = chronic = earlier = 0.0
    counted = without = 0
    daily: dict[date, float] = {}
    for r in year:
        day = day_of(r["start"])
        if day > today or (today - day).days >= WARM_DAYS:
            continue
        one = trimp(r["duration_s"], r["avg_hr"], r["heart"], rest, top)
        if one is not None:
            daily[day] = daily.get(day, 0.0) + one
        if day < first:
            continue
        if one is None:
            without += 1
            continue
        counted += 1
        chronic += one
        if day >= acute_from:
            acute += one
        else:
            earlier += one
    if not earlier:  # all of it in the last week: no four weeks to hold it against
        return None
    weekly = chronic / (CHRONIC_DAYS / 7)
    ratio = round(acute / weekly, 2)
    return {"ratio": ratio, "word": word(ratio), "week": round(acute), "weekly": round(weekly),
            "runs": counted, "without_hr": without, "resting_hr": rest, "max_hr": top,
            "chart": chart(daily, today)}


def chart(daily: dict[date, float], today: date) -> dict[str, list[float]]:
    """Fitness and fatigue for each of the last six weeks' days, oldest first, and each day's
    load: exponential averages of the daily load over 42 and 7 days (Banister's model)."""
    fit = tired = 0.0
    out: dict[str, list[float]] = {"fitness": [], "fatigue": [], "day": []}
    for back in range(WARM_DAYS - 1, -1, -1):
        one = daily.get(today - timedelta(days=back), 0.0)
        fit += (one - fit) / FITNESS_DAYS
        tired += (one - tired) / FATIGUE_DAYS
        if back < CHART_DAYS:
            out["fitness"].append(round(fit, 1))
            out["fatigue"].append(round(tired, 1))
            out["day"].append(round(one))
    return out


def _race(race: dict[str, Any] | None, predictions: dict[str, int]) -> str | None:
    """Runna's race distance when COROS predicts it, else the first COROS has."""
    metres = (race or {}).get("distance_m")
    if metres:
        for name, distance in RACE_METRES.items():
            if abs(metres - distance) <= distance * 0.05 and name in predictions:
                return name
    return next((name for name in RACE_ORDER if name in predictions), None)


def _back_then(store: Store, day: date) -> dict[str, Any]:
    """The newest VO2max and predictions on or in the two weeks before `day`."""
    kept = [d for d in coros_fitness.days(store, day - timedelta(days=14))
            if d["day"] <= day.isoformat()]
    return {"vo2max": next((d["vo2max"] for d in reversed(kept) if d["vo2max"] is not None),
                           None),
            "predictions": next((d["predictions"] for d in reversed(kept) if d["predictions"]),
                                {})}


def fitness(store: Store, today: date, race: dict[str, Any] | None) -> dict[str, Any] | None:
    """COROS's VO2max and predicted race time, each with its change over six weeks; None
    until COROS has given either."""
    now = coros_fitness.latest(store, today)
    then = _back_then(store, today - timedelta(days=CHANGE_DAYS))
    name = _race(race, now["predictions"])
    if now["vo2max"] is None and name is None:
        return None
    seconds = now["predictions"][name] if name else None
    before = then["predictions"].get(name) if name else None
    return {
        "vo2max": now["vo2max"],
        "vo2max_change": (round(now["vo2max"] - then["vo2max"], 1)
                          if now["vo2max"] is not None and then["vo2max"] is not None else None),
        "race": {"name": name, "seconds": seconds,
                 "change_s": seconds - before if before is not None else None} if name else None,
    }
