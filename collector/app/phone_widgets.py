"""Home Screen widgets for the Claude app on the phone (`/api/widget/*`, widget_api.py).

Small, read-only JSON shaped for a widget runtime: `updatedAt` in Unix milliseconds,
raw numbers with the unit in the field name, short histories for sparklines, never
preformatted text. Built only from what the hub already holds (its caches and the runs
in SQLite), so an answer never waits on an outside service.

The portfolio and the spotlight carry percentages only, never amounts or quantities:
a widget sits on the Home Screen, where others can see it (as the desk panels, 2026-10-23).
Runs carry no route: routes never leave the NAS (plan.md M28). Sleep is a night's figures and
stages only (sleep.py).
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any
from zoneinfo import ZoneInfo

from .desk_stock import ticker

MAX_HEADLINES = 20
MOVERS = 3


def ms(value: str | None) -> int | None:
    """An ISO time as Unix milliseconds; None for nothing or something unreadable."""
    if not value:
        return None
    try:
        when = datetime.fromisoformat(value)
    except ValueError:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=UTC)
    return int(when.timestamp() * 1000)


def _km(metres: float | None, digits: int = 2) -> float | None:
    return round(metres / 1000, digits) if metres is not None else None


def _pct(value: float | None) -> float | None:
    return round(value, 2) if value is not None else None


def empty(**fields: Any) -> dict[str, Any]:
    """The answer before the hub has anything to show: stale, with empty fields."""
    return {"updatedAt": None, "stale": True, **fields}


# --- running ---------------------------------------------------------------------------


def _session(s: dict[str, Any] | None) -> dict[str, Any] | None:
    if not s:
        return None
    return {
        "date": s.get("date"),
        "name": s.get("name"),
        "kind": s.get("kind"),
        "distanceKm": _km(s.get("distance_m")),
        "estimateS": s.get("estimate_s"),
        "steps": (s.get("steps") or [])[:6],
        "race": bool(s.get("race")),
    }


def _last_run(last: dict[str, Any] | None, link: str) -> dict[str, Any] | None:
    if not last:
        return None
    return {
        "startedAt": ms(last.get("start")),
        "name": last.get("session") or last.get("name"),
        "distanceKm": _km(last.get("distance_m")),
        "durationS": round(last["duration_s"]) if last.get("duration_s") is not None else None,
        "paceSPerKm": last.get("pace_s_per_km"),
        "avgHr": last.get("avg_hr"),
        "cadenceSpm": last.get("cadence_spm"),
        "powerW": last.get("power_w"),
        "elevationUpM": last.get("elevation_up_m"),
        # One value per whole kilometre, in seconds: the split bars.
        "splitsS": [s["seconds"] for s in last.get("splits") or [] if s.get("seconds")],
        "device": last.get("device"),
        "url": link,
    }


def _form(load: dict[str, Any] | None) -> dict[str, Any] | None:
    if not load:
        return None
    chart = load.get("chart") or {}
    return {
        "word": load.get("word"),
        "ratio": load.get("ratio"),
        "load": load.get("week"),
        "usualLoad": load.get("weekly"),
        "restingHr": load.get("resting_hr"),
        # Daily, oldest first, as on the Running page's load chart.
        "days": chart.get("day") or [],
        "fitness": chart.get("fitness") or [],
        "fatigue": chart.get("fatigue") or [],
    }


def _bests(bests: dict[str, Any]) -> dict[str, Any]:
    def seconds(key: str) -> float | None:
        return (bests.get(key) or {}).get("seconds")

    return {
        "fiveKS": seconds("5k"),
        "tenKS": seconds("10k"),
        "halfS": seconds("half"),
        "longestKm": _km((bests.get("longest") or {}).get("metres")),
    }


def run_days(starts: list[str], zone: ZoneInfo, year: int) -> list[str]:
    """The days of `year` with a run, oldest first, as local dates (the year's dot grid)."""
    days = {datetime.fromisoformat(s).astimezone(zone).date() for s in starts}
    return sorted(d.isoformat() for d in days if d.year == year)


def running(overview: dict[str, Any], starts: list[str], zone: ZoneInfo, today: date,
            link: str) -> dict[str, Any]:
    """The running widgets: the next session, the week, the last run, form, the year."""
    totals = overview.get("totals") or {}
    week = overview.get("week") or []
    return {
        "updatedAt": ms(overview.get("as_of")),
        "stale": bool(overview.get("stale")),
        "today": {"date": today.isoformat(), "ran": bool((overview.get("today") or {}).get("ran"))},
        "next": _session(overview.get("next")),
        "week": {
            "distanceKm": _km(totals.get("week_m")),
            "plannedKm": _km(totals.get("week_planned_m")),
            "days": [{"date": d["date"], "doneKm": _km(d.get("done_m")),
                      "plannedKm": _km(d.get("planned_m")), "sessions": d.get("sessions") or []}
                     for d in week],
        },
        "last4WeeksKm": _km(totals.get("last4_m"), 1),
        "previous4WeeksKm": _km(totals.get("prev4_m"), 1),
        "streakWeeks": totals.get("streak_weeks"),
        "lastRun": _last_run(overview.get("last"), link),
        "form": _form(overview.get("load")),
        "year": {
            "year": today.year,
            "distanceKm": _km(totals.get("year_m"), 1),
            "runs": totals.get("runs_this_year"),
            "runDays": run_days(starts, zone, today.year),
        },
        "bests": _bests(overview.get("bests") or {}),
        "url": link,
    }


# --- headlines -------------------------------------------------------------------------


def headlines(cached: dict[str, Any] | None, origin: str, link: str) -> dict[str, Any]:
    """The hub's headlines (one story per group, the lead first), each with its picture."""
    if not cached:
        return empty(items=[], url=link)
    items = []
    for item in (cached.get("items") or [])[:MAX_HEADLINES]:
        size = item.get("image")
        items.append({
            "id": item.get("id"),
            "title": item.get("title"),
            "source": item.get("source"),
            "url": item.get("url"),
            "publishedAt": ms(item.get("published")),
            "topic": item.get("group"),
            "moreSources": len(item.get("sources") or []),
            # The hub's own stored copy, never the news site's original.
            "image": f"{origin}/api/news/headlines/{item['id']}/image/{size}" if size else None,
        })
    return {"updatedAt": ms(cached.get("as_of")), "stale": bool(cached.get("stale")),
            "items": items, "url": link}


# --- portfolio -------------------------------------------------------------------------


def _holding(h: dict[str, Any]) -> dict[str, Any]:
    return {
        "symbol": h.get("symbol"),
        "ticker": ticker(h.get("symbol") or ""),
        "name": h.get("name"),
        "weightPct": _pct(h.get("weight_pct")),
        "dayPct": _pct(h.get("day_pct")),
    }


def portfolio(cached: dict[str, Any] | None, link: str) -> dict[str, Any]:
    """Today's change, 30 days as a % line, the holdings by weight and the top movers."""
    if not cached:
        return empty(change=None, history=[], holdings=[], movers=[], url=link)
    change = cached.get("change") or {}
    history = [p for p in cached.get("history") or [] if p.get("v")]
    first = history[0]["v"] if history else None
    holdings = sorted((_holding(h) for h in cached.get("holdings") or []),
                      key=lambda h: -(h["weightPct"] or 0))
    moved = [h for h in holdings if h["dayPct"] is not None]
    return {
        "updatedAt": ms(cached.get("as_of")),
        "stale": bool(cached.get("stale")),
        "change": {
            "dayPct": _pct(change.get("day_pct")),
            "monthPct": _pct(change.get("month_pct")),
            "yearPct": _pct(change.get("year_pct")),
            "allTimePct": _pct(change.get("all_pct")),
        },
        # Each day's value as % against the first day, so no amount leaves the hub.
        "history": [{"date": p["d"], "pct": round((p["v"] / first - 1) * 100, 2)}
                    for p in history] if first else [],
        "holdings": holdings,
        "movers": sorted(moved, key=lambda h: -abs(h["dayPct"]))[:MOVERS],
        "url": link,
    }


def spotlight(cached: dict[str, Any] | None, link: str) -> dict[str, Any]:
    """The House panel's stock of the moment: its share price over a year, weekly."""
    if not cached:
        return empty(symbol=None, history=[], url=link)
    history = [{"date": p["d"], "price": p["v"]} for p in cached.get("history") or []
               if p.get("v")]
    first, last = (history[0]["price"], history[-1]["price"]) if history else (None, None)
    return {
        "updatedAt": ms(cached.get("as_of")),
        "stale": bool(cached.get("stale")),
        "symbol": cached.get("symbol"),
        "ticker": ticker(cached.get("symbol") or ""),
        "name": cached.get("name"),
        "exchange": cached.get("exchange"),
        "price": cached.get("price"),
        "currency": cached.get("currency"),
        "dayPct": _pct(cached.get("day_pct")),
        "yearPct": round((last / first - 1) * 100, 2) if first else None,
        "history": history,
        "url": link,
    }


# --- sleep -----------------------------------------------------------------------------


def local_ms(value: str | None, zone: ZoneInfo) -> int | None:
    """A local "YYYY-MM-DD HH:MM" (COROS's sleep window) as Unix milliseconds."""
    if not value:
        return None
    try:
        return int(datetime.fromisoformat(value).replace(tzinfo=zone).timestamp() * 1000)
    except ValueError:
        return None


def _stages(stages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """In order, each with its start as minutes after falling asleep: the hypnogram."""
    out, at = [], 0
    for s in stages:
        out.append({"stage": s["stage"], "startMin": at, "minutes": s["minutes"]})
        at += s["minutes"]
    return out


def sleep(view: dict[str, Any], zone: ZoneInfo, link: str) -> dict[str, Any]:
    """Last night (or the newest night in), the nights before it and the week's average."""
    last = view.get("last")
    average = view.get("average") or {}
    return {
        "updatedAt": ms(view.get("as_of")),
        "stale": bool(view.get("stale")),
        "lastNight": {
            "date": last["day"],
            "isLastNight": last["last_night"],
            "score": last["score"],
            "asleepMin": last["asleep_min"],
            "inBedMin": last["in_bed_min"],
            "deepPct": last["deep_pct"],
            "lightPct": last["light_pct"],
            "remPct": last["rem_pct"],
            "awakePct": last["awake_pct"],
            "awakeMin": last["awake_min"],
            "bedAt": local_ms(last["bed_at"], zone),
            "wokeAt": local_ms(last["woke_at"], zone),
            "hrvMs": last["hrv_ms"],
            "stages": _stages(last["stages"]),
        } if last else None,
        "nights": [{"date": n["day"], "score": n["score"], "asleepMin": n["asleep_min"],
                    "hrvMs": n["hrv_ms"]} for n in view.get("nights") or []],
        "average": {"nights": average.get("nights", 0), "score": average.get("score"),
                    "asleepMin": average.get("asleep_min"), "hrvMs": average.get("hrv_ms")},
        "url": link,
    }
