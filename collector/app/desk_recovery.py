"""The Now panel's recovery screens (plan.md M28, step 4): R1 last night's sleep score as a
ring, R2 the night itself, R3 HRV against your usual range. The hub paints each one's
picture (app/paint_recovery.py) and places the words here.

When they show (decided 2026-12-14): from 05:00 to 10:00 after a night with the COROS on,
from the moment that night's score is in.
"""

from __future__ import annotations

import hashlib
import json
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from . import running
from .desk_pieces import absent, caps, label
from .desk_running import CLOCK_ADVANCE
from .panel_text import latin1
from .sources import coros, coros_fitness, coros_sleep
from .store import Store

FROM_HOUR, UNTIL_HOUR = 5, 10
NIGHTS = 14       # R3's window
SHORT_NIGHTS = 7  # its shortest, while the watch is new
CHART = (36, 684)  # R2's and R3's left and right edge (the painter and the light share it)
LANES = {"awake": 296, "rem": 366, "light": 438, "deep": 510}  # R2: each stage's height
PATH_POINTS = 64   # as many as a panel keeps (panels/firmware/main/desk_piece.h)
MIN_POINTS = 5    # R2: fewer readings of HRV in the night are no line
MIN_NIGHTS = 3    # fewer nights of HRV are no picture yet
GREEN, AMBER, BLUE, QUIET = "9ff0c4", "ffb547", "8fb8ff", "9a9fb8"


def _last_night(store: Store, zone: ZoneInfo, now: datetime) -> dict[str, Any] | None:
    local = now.astimezone(zone)
    if not FROM_HOUR <= local.hour < UNTIL_HOUR:
        return None
    today = local.date()
    night = next((n for n in coros_sleep.nights(store, today)
                  if n["day"] == today.isoformat()), None)
    return night if night and night["score"] else None


def _screen(store: Store, kind: str, night: dict[str, Any], shows: Any,
            labels: list[dict[str, Any]]) -> dict[str, Any]:
    """`of` changes with what the picture shows, so it is painted again only then; the
    painter reads the nights themselves, which would only fill the panel's answer."""
    of = hashlib.sha256(json.dumps(shows, sort_keys=True).encode()).hexdigest()[:12]
    return {"kind": kind, "stale": bool(coros.load(store).get("error")), "present": True,
            "day": night["day"], "of": of, "labels": labels}


def hours(minutes: int) -> str:
    return f"{minutes // 60}:{minutes % 60:02d}"


def _row(stats: list[tuple[Any, str]]) -> list[dict[str, Any]]:
    """The foot's figures, those that are known, in columns of a quarter."""
    out = []
    for i, (value, unit) in enumerate([s for s in stats if s[0] is not None][:4]):
        x = 36 + i * 158
        out += [label(str(value), x, 580, width=156, font="52"),
                caps(unit, x, 644, width=174, colour=QUIET)]
    return out


def _recovered(night: dict[str, Any]) -> tuple[str | None, str]:
    known = night["recovery_pct"] is not None
    return (f"{night['recovery_pct']}%" if known else None, "Recovered")


def recovery_screen(store: Store, zone: ZoneInfo, now: datetime) -> dict[str, Any]:
    """R1: the sleep score as a ring of light."""
    night = _last_night(store, zone, now)
    if night is None:
        return absent("recovery")
    rest = coros_fitness.latest(store, now.astimezone(zone).date(), back=1)["resting_hr"]
    labels = [
        caps("Last night", 36, 24, width=300),
        label(str(night["score"]), 360, 232, width=320, font="clock", align="centre"),
        label("sleep score", 360, 352, width=260, font="28", align="centre", colour="c9c6d6"),
        *_row([(night["hrv_ms"], "HRV ms"),
               (round(rest) if rest is not None else None, "Rest HR"),
               (hours(night["asleep_min"]) if night["asleep_min"] else None, "Slept"),
               _recovered(night)]),
    ]
    return _screen(store, "recovery", night, night["score"], labels)


def _stage(night: dict[str, Any], stage: str) -> str | None:
    minutes = sum(s["minutes"] for s in night["stages"] if s["stage"] == stage)
    return hours(minutes) if minutes else None


def course(stages: list[dict[str, Any]]) -> list[list[int]]:
    """Where each stage starts and its height, and the night's end: the way the panel's light
    walks. A time without a stage (the watch off) stays at the height before it."""
    left, right = CHART
    total = sum(s["minutes"] for s in stages) or 1
    points: list[list[int]] = []
    at = 0
    for s in stages:
        lane = LANES.get(s["stage"]) or (points[-1][1] if points else LANES["light"])
        if not points or points[-1][1] != lane:
            points.append([round(left + at / total * (right - left)), lane])
        at += s["minutes"]
    points = points[:PATH_POINTS - 1]
    return [*points, [right, points[-1][1]]] if points else []


def slept_screen(store: Store, zone: ZoneInfo, now: datetime) -> dict[str, Any]:
    """R2: the night's stages as layers of light, HRV through the night above them."""
    night = _last_night(store, zone, now)
    if night is None or not night["stages"] or not night["asleep_min"]:
        return absent("slept")
    slept = hours(night["asleep_min"])
    width = round(sum(CLOCK_ADVANCE[c] for c in slept))
    window = (f" · {night['bed_at'][11:]} to {night['woke_at'][11:]}"
              if night["bed_at"] and night["woke_at"] else "")
    labels = [
        caps(f"Last night{window}", 36, 24, width=640),
        label(slept, 36, 66, width=width + 20, font="clock"),
        label("slept", 36 + width + 12, 146, width=200, font="40", colour="c9c6d6"),
        *_row([(_stage(night, "deep"), "Deep"), (_stage(night, "rem"), "REM"),
               (night["hrv_ms"], "HRV ms"), _recovered(night)]),
    ]
    if len(night["hrv_points"]) >= MIN_POINTS:
        labels.append(caps("HRV", 684, 190, width=100, align="right", colour="6f9c86"))
    return _screen(store, "slept", night, [night["stages"], night["hrv_points"]],
                   labels) | {"path": course(night["stages"])}


def nights_of_hrv(store: Store, today: date) -> tuple[int, list[dict[str, Any]]]:
    """R3's window in days, and its nights with HRV: two weeks, or as long as there are
    nights for while the watch is new."""
    found = [n for n in coros_sleep.nights(store, today - timedelta(days=NIGHTS - 1))
             if n["hrv_ms"] is not None and n["day"] <= today.isoformat()]
    if not found:
        return SHORT_NIGHTS, []
    span = (today - date.fromisoformat(found[0]["day"])).days + 1
    return max(SHORT_NIGHTS, min(NIGHTS, span)), found


def verdict(night: dict[str, Any], session: dict[str, Any] | None) -> tuple[str, str]:
    """One plain sentence on last night's HRV, tied to today's session, and its colour."""
    low, high = night["hrv_low"], night["hrv_high"]
    if low is None or high is None:
        return "COROS is still learning your range", QUIET
    # A session with a pace to hold is a hard one.
    hard = bool(session) and any(b.get("pace") for b in session.get("blocks") or [])
    if night["hrv_ms"] < low:
        return ("Below your usual range: go easier than planned" if hard
                else "Below your usual range: take today easy"), AMBER
    where = "In" if night["hrv_ms"] <= high else "Above"
    line = f"{where} your usual range"
    if hard and session:
        line += f": ready for {latin1(session['name'])}"
    return line, GREEN if where == "In" else BLUE


def hrv_screen(store: Store, zone: ZoneInfo, now: datetime) -> dict[str, Any]:
    """R3: two weeks of HRV as stars on a glass band, your usual range."""
    night = _last_night(store, zone, now)
    if night is None or night["hrv_ms"] is None:
        return absent("hrv")
    today = now.astimezone(zone).date()
    span, nights = nights_of_hrv(store, today)
    if len(nights) < MIN_NIGHTS:
        return absent("hrv")
    planned = running.overview(store, zone, now)["today"]
    line, colour = verdict(night, None if planned["ran"] else planned["session"])
    figure = str(night["hrv_ms"])
    width = round(sum(CLOCK_ADVANCE[c] for c in figure))
    first = today - timedelta(days=span - 1)
    labels = [
        caps("HRV · two weeks" if span == NIGHTS else f"HRV · {span} nights", 36, 24, width=400),
        label(figure, 36, 66, width=width + 20, font="clock"),
        label("ms", 36 + width + 12, 146, width=120, font="40", colour="c9c6d6"),
        label(line, 36, 214, font="28", colour=colour, lines=2),
        label(first.strftime("%-d %b"), 36, 664, width=200, colour=QUIET),
        label("today", 684, 664, width=200, align="right", colour=QUIET),
    ]
    if night["hrv_low"] is not None and night["hrv_high"] is not None:
        labels.append(label(f"your range {night['hrv_low']} to {night['hrv_high']} ms", 360, 664,
                            width=300, align="centre", colour="6f9c86"))
    shows = [span, [[n["day"], n["hrv_ms"]] for n in nights], night["hrv_low"], night["hrv_high"]]
    return _screen(store, "hrv", night, shows, labels)
