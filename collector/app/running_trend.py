"""The fitness trend on the Running page (plan.md M28, COROS step 3c): COROS's VO2max and
threshold pace over the last half year, and the hub's own easy pace at the same heart rate.

Easy pace at the same heart rate is worked out from the runs of both watches: the outdoor runs of
3 km or more whose average heart rate is within a few beats of an easy one, as each week's
median pace. The easy heart rate is the half year's first quartile of the runs' averages (the
middle of the easier half), to 5 beats: one figure for the whole line. Getting fitter shows as
that pace getting faster at the same effort. Nothing to enter.
"""

from __future__ import annotations

import statistics
from collections.abc import Callable
from datetime import date, timedelta
from typing import Any

from .sources import coros_fitness, runs
from .store import Store

WEEKS = 26
EASY_BAND = 5         # beats either side of it
EASY_MIN_M = 3000     # shorter runs are mostly warm-up


def _monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def easy(store: Store, today: date, day_of: Callable[[str], date]) -> dict[str, Any] | None:
    """Each week's median pace (seconds a km) of the runs at an easy heart rate, oldest first:
    {bpm, weeks: [[monday, pace, runs]]}; None with too few runs to tell."""
    first = _monday(today) - timedelta(weeks=WEEKS - 1)
    runs.ensure_tables(store)
    with store.connect() as conn:
        rows = conn.execute("SELECT start, duration_s, distance_m, avg_hr FROM run "
                            "WHERE start >= ? AND indoor = 0 AND avg_hr IS NOT NULL "
                            "AND distance_m >= ? ORDER BY start",
                            ((first - timedelta(days=1)).isoformat(), EASY_MIN_M)).fetchall()
    kept = [(day, r) for r in rows if first <= (day := day_of(r["start"])) <= today]
    if len(kept) < 4:
        return None
    bpm = round(statistics.quantiles([r["avg_hr"] for _, r in kept], n=4)[0] / 5) * 5
    weeks: dict[date, list[float]] = {}
    for day, r in kept:
        if abs(r["avg_hr"] - bpm) <= EASY_BAND:
            weeks.setdefault(_monday(day), []).append(r["duration_s"] / (r["distance_m"] / 1000))
    if not weeks:
        return None
    return {"bpm": bpm, "weeks": [[monday.isoformat(), round(statistics.median(paces)), len(paces)]
                                  for monday, paces in sorted(weeks.items())]}


def coros(store: Store, today: date) -> dict[str, list[list[Any]]]:
    """COROS's VO2max and threshold pace as each week's last figure, oldest first."""
    first = _monday(today) - timedelta(weeks=WEEKS - 1)
    out: dict[str, dict[str, Any]] = {"vo2max": {}, "threshold_s_per_km": {}}
    for row in coros_fitness.days(store, first):
        monday = _monday(date.fromisoformat(row["day"])).isoformat()
        for key, series in out.items():
            if row[key] is not None:
                series[monday] = row[key]
    return {key: [[monday, value] for monday, value in sorted(series.items())]
            for key, series in out.items()}


def trend(store: Store, today: date, day_of: Callable[[str], date]) -> dict[str, Any] | None:
    """The fitness card's figures, or None while there is nothing to draw."""
    figures = coros(store, today)
    pace = easy(store, today, day_of)
    if not pace and not any(figures.values()):
        return None
    return {"since": (_monday(today) - timedelta(weeks=WEEKS - 1)).isoformat(),
            "vo2max": figures["vo2max"], "threshold": figures["threshold_s_per_km"],
            "easy": pace}
