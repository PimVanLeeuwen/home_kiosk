"""Sleep from COROS (2026-12-18): each night's sleep score, time asleep, stage shares, sleep
window and HRV, and last night's stages for the hypnogram.

COROS's MCP answers as text dated by the wake-up day ("the night of D is D+1"), so a row's
`day` is the morning it ended. The reader looks for the figures by their names, as
coros_fitness does, and logs an answer it cannot read by its shape only, never a figure.

Read with the COROS poll once you are awake: every half hour until last night's score is in,
then not again that day. Kept per night in SQLite (`coros_sleep`), on the NAS only.
"""

from __future__ import annotations

import json
import re
from collections.abc import Awaitable, Callable
from datetime import date, datetime, timedelta
from typing import Any

from ..store import Store
from . import coros_fitness

EVERY = timedelta(minutes=30)
NIGHTS = 7  # the overview read each time: a night that synced late is still filled in

TABLE = """
CREATE TABLE IF NOT EXISTS coros_sleep (
    day TEXT PRIMARY KEY,        -- the wake-up day
    score INTEGER,
    asleep_min INTEGER,
    in_bed_min INTEGER,
    deep_pct INTEGER,
    light_pct INTEGER,
    rem_pct INTEGER,
    awake_pct INTEGER,
    awake_min INTEGER,
    naps_min INTEGER,
    bed_at TEXT,                 -- local "YYYY-MM-DD HH:MM"
    woke_at TEXT,
    hrv_ms INTEGER,
    stages TEXT NOT NULL DEFAULT '[]'
)
"""

HEADING = re.compile(r"^\s*(\d{4})-(\d{2})-(\d{2})\s*:?\s*$")
DURATION = re.compile(r"(?:(\d+)\s*h)?\s*(?:(\d+)\s*min)?", re.IGNORECASE)
WINDOW = re.compile(r"main sleep window\s*:\s*(\d{4}-\d{2}-\d{2} \d{2}:\d{2})\s*[-–]\s*"
                    r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2})", re.IGNORECASE)
FIELDS = {
    "score": re.compile(r"sleep score\s*:\s*(\d{1,3})", re.IGNORECASE),
    "deep_pct": re.compile(r"deep sleep ratio\s*:\s*(\d{1,3})\s*%", re.IGNORECASE),
    "light_pct": re.compile(r"light sleep ratio\s*:\s*(\d{1,3})\s*%", re.IGNORECASE),
    "rem_pct": re.compile(r"\brem ratio\s*:\s*(\d{1,3})\s*%", re.IGNORECASE),
    "awake_pct": re.compile(r"awake ratio\s*:\s*(\d{1,3})\s*%", re.IGNORECASE),
}
TIMES = {
    "asleep_min": re.compile(r"main sleep \(asleep\)\s*:\s*([^\n]+)", re.IGNORECASE),
    "in_bed_min": re.compile(r"main sleep period[^:]*:\s*([^\n]+)", re.IGNORECASE),
    "awake_min": re.compile(r"awake time\s*:\s*([^\n]+)", re.IGNORECASE),
    "naps_min": re.compile(r"naps total\s*:\s*([^\n]+)", re.IGNORECASE),
}
STAGE = re.compile(r"(\d{2}:\d{2})(?::\d{2})?\s*[–-]\s*\d{2}:\d{2}(?::\d{2})?\s+"
                   r"(awake|light|deep|rem|off|active|unclear)\s+(?:(\d+)\s*h\s*)?(\d+)\s*m",
                   re.IGNORECASE)
HRV = re.compile(r"hrv avg\s*:\s*(\d{1,3})\s*ms", re.IGNORECASE)


def ensure_tables(store: Store) -> None:
    with store.connect() as conn:
        conn.execute(TABLE)


def minutes(text: str) -> int | None:
    """"6h 10min", "45 min", "5h" as minutes; None without a figure."""
    found = DURATION.search(text.strip())
    if not found or not (found.group(1) or found.group(2)):
        return None
    return int(found.group(1) or 0) * 60 + int(found.group(2) or 0)


def overview(text: str) -> dict[str, dict[str, Any]]:
    """Each wake-up day's figures from `querySleepOverview`. A day COROS has no detail for
    yet (no score, or a score of 0) is left out."""
    nights: dict[str, dict[str, Any]] = {}
    day, block = None, []

    def close() -> None:
        if day is None:
            return
        part = "\n".join(block)
        night: dict[str, Any] = {}
        for key, pattern in FIELDS.items():
            found = pattern.search(part)
            night[key] = int(found.group(1)) if found else None
        for key, pattern in TIMES.items():
            found = pattern.search(part)
            night[key] = minutes(found.group(1)) if found else None
        window = WINDOW.search(part)
        night["bed_at"], night["woke_at"] = (window.groups() if window else (None, None))
        if night["score"]:
            nights[day] = night

    for line in coros_fitness.lines(text).splitlines():
        heading = HEADING.match(line)
        if heading:
            close()
            day, block = "-".join(heading.groups()), []
        elif day:
            block.append(line)
    close()
    return nights


def stages(text: str) -> list[dict[str, Any]]:
    """The main sleep's stages from `querySleepStages`, in order: start ("HH:MM"), stage and
    minutes. Naps, listed under their own heading, are left out."""
    out: list[dict[str, Any]] = []
    in_main = False
    for line in coros_fitness.lines(text).splitlines():
        if line.lower().lstrip().startswith("main sleep"):
            in_main = True
            continue
        found = STAGE.search(line)
        if found and in_main:
            out.append({"start": found.group(1), "stage": found.group(2).lower(),
                        "minutes": int(found.group(3) or 0) * 60 + int(found.group(4))})
        elif line.strip() and not found and out:
            in_main = False  # the next heading (a nap) ends the main sleep
    return out


def hrv(text: str) -> int | None:
    """The night's average HRV from `querySleepHrv`'s assessment, not from its raw points."""
    found = HRV.search(coros_fitness.lines(text))
    return int(found.group(1)) if found else None


def keep(store: Store, nights: dict[str, dict[str, Any]], today: date,
         today_stages: list[dict[str, Any]], today_hrv: int | None) -> None:
    """The overview's nights, and last night's stages and HRV; a figure not found leaves
    what a night already had."""
    ensure_tables(store)
    columns = ("score", "asleep_min", "in_bed_min", "deep_pct", "light_pct", "rem_pct",
               "awake_pct", "awake_min", "naps_min", "bed_at", "woke_at")
    with store.connect() as conn:
        for day, night in nights.items():
            conn.execute(
                f"INSERT INTO coros_sleep (day, {', '.join(columns)}) "
                f"VALUES (?, {', '.join('?' for _ in columns)}) ON CONFLICT(day) DO UPDATE SET "
                + ", ".join(f"{c} = coalesce(excluded.{c}, {c})" for c in columns),
                (day, *(night[c] for c in columns)))
        if today_stages or today_hrv is not None:
            conn.execute(
                "INSERT INTO coros_sleep (day, stages, hrv_ms) VALUES (?, ?, ?) "
                "ON CONFLICT(day) DO UPDATE SET "
                "stages = CASE WHEN excluded.stages = '[]' THEN stages ELSE excluded.stages END, "
                "hrv_ms = coalesce(excluded.hrv_ms, hrv_ms)",
                (today.isoformat(), json.dumps(today_stages), today_hrv))


def nights(store: Store, since: date) -> list[dict[str, Any]]:
    """The kept nights from `since` on, oldest first."""
    ensure_tables(store)
    with store.connect() as conn:
        rows = conn.execute("SELECT * FROM coros_sleep WHERE day >= ? ORDER BY day",
                            (since.isoformat(),)).fetchall()
    return [dict(r) | {"stages": json.loads(r["stages"])} for r in rows]


def has_score(store: Store, day: date) -> bool:
    ensure_tables(store)
    with store.connect() as conn:
        row = conn.execute("SELECT score FROM coros_sleep WHERE day = ?",
                           (day.isoformat(),)).fetchone()
    return bool(row and row["score"])


Call = Callable[[str, dict[str, Any]], Awaitable[str]]


async def read(call: Call, store: Store, state: dict[str, Any], today: date,
               now: datetime) -> dict[str, str]:
    """Reads the week's sleep and last night's stages and HRV, unless last night is in or the
    last read was under half an hour ago. `call` runs a COROS tool and gives its text (an
    empty text for a tool that failed). Returns the state to save."""
    if has_score(store, today):
        return {}
    if state.get("sleep_at") and now < datetime.fromisoformat(state["sleep_at"]) + EVERY:
        return {}
    texts = {
        "overview": await call("querySleepOverview", {"days": NIGHTS}),
        "stages": await call("querySleepStages", {"days": 1}),
        "hrv": await call("querySleepHrv", {"days": 1}),
    }
    found = overview(texts["overview"])
    steps = stages(texts["stages"])
    average = hrv(texts["hrv"])
    coros_fitness.read_logged("sleep overview", texts["overview"],
                              bool(found) or "not available" in texts["overview"].lower())
    coros_fitness.read_logged("sleep stages", texts["stages"], bool(steps))
    coros_fitness.read_logged("sleep HRV", texts["hrv"], average is not None)
    keep(store, found, today, steps, average)
    return {"sleep_at": now.isoformat()}
