"""Sleep from COROS (2026-12-18): each night's sleep score, time asleep, stage shares, sleep
window and HRV, and last night's stages for the hypnogram. For the panel's recovery screens
(2026-12-23) also HRV's normal range, the HRV through each night, and COROS's recovery as it
stood when the night came in.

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
from datetime import UTC, date, datetime, timedelta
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
# Added 2026-12-23; a night from before has none.
ADDED = {
    "hrv_low": "INTEGER",        # the normal range, once COROS has nights enough for one
    "hrv_high": "INTEGER",
    "hrv_base": "INTEGER",
    "hrv_points": "TEXT NOT NULL DEFAULT '[]'",  # [minutes after bed_at, ms] through the night
    "recovery_pct": "INTEGER",
}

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
HRV = {
    "hrv_ms": re.compile(r"hrv avg\s*:\s*(\d{1,3})\s*ms", re.IGNORECASE),
    "hrv_low": re.compile(r"normal range\s*:\s*(\d{1,3})\s*[-–]", re.IGNORECASE),
    "hrv_high": re.compile(r"normal range\s*:\s*\d{1,3}\s*[-–]\s*(\d{1,3})", re.IGNORECASE),
    "hrv_base": re.compile(r"baseline\s*:\s*(\d{1,3})\s*ms", re.IGNORECASE),
}
# A raw point; its timezone counts quarters of an hour from UTC.
POINT = re.compile(r"timestamp=(\d+),\s*timezone=(-?\d+),\s*hrv=(\d{1,3})\s*ms", re.IGNORECASE)
RECOVERY = re.compile(r"^\s*recovery\s*:\s*(\d{1,3})\s*%", re.IGNORECASE | re.MULTILINE)


def ensure_tables(store: Store) -> None:
    with store.connect() as conn:
        conn.execute(TABLE)
        have = {r["name"] for r in conn.execute("PRAGMA table_info(coros_sleep)")}
        for column, kind in ADDED.items():
            if column not in have:
                conn.execute(f"ALTER TABLE coros_sleep ADD COLUMN {column} {kind}")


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


def hrv(text: str) -> dict[str, dict[str, Any]]:
    """Each night's average HRV, normal range and baseline from `querySleepHrv`'s assessment,
    and its raw points as (local time, ms), by wake-up day."""
    out: dict[str, dict[str, Any]] = {}
    day = None
    for line in coros_fitness.lines(text).splitlines():
        if heading := HEADING.match(line):
            day = "-".join(heading.groups())
            continue
        if day is None:
            continue
        night = out.setdefault(day, dict.fromkeys(HRV) | {"points": []})
        if point := POINT.search(line):
            stamp, quarters, value = (int(g) for g in point.groups())
            at = datetime.fromtimestamp(stamp, UTC) + timedelta(minutes=15 * quarters)
            night["points"].append((at.strftime("%Y-%m-%d %H:%M"), value))
            continue
        for key, pattern in HRV.items():
            if found := pattern.search(line):
                night[key] = int(found.group(1))
    return out


def through(points: list[tuple[str, int]], bed_at: str | None,
            woke_at: str | None) -> list[list[int]]:
    """The points within the main sleep, as [minutes after going to bed, ms]: COROS also
    lists the day's own."""
    if not bed_at or not woke_at:
        return []
    bed = datetime.fromisoformat(bed_at)
    return [[int((datetime.fromisoformat(at) - bed).total_seconds() // 60), value]
            for at, value in points if bed_at <= at <= woke_at]


def recovery(text: str) -> int | None:
    """COROS's recovery now, in percent, from `queryEvoLab`'s recovery section."""
    found = RECOVERY.search(coros_fitness.lines(text))
    return int(found.group(1)) if found and int(found.group(1)) <= 100 else None


def keep(store: Store, nights: dict[str, dict[str, Any]], today: date,
         today_stages: list[dict[str, Any]], hrvs: dict[str, dict[str, Any]],
         recovered: int | None = None) -> None:
    """The overview's nights, every night's HRV, and last night's stages and recovery; a
    figure not found leaves what a night already had."""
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
        for day, night in hrvs.items():
            row = conn.execute("SELECT bed_at, woke_at FROM coros_sleep WHERE day = ?",
                               (day,)).fetchone()
            points = through(night["points"], *row) if row else []
            conn.execute(
                f"INSERT INTO coros_sleep (day, hrv_points, {', '.join(HRV)}) "
                "VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(day) DO UPDATE SET hrv_points = "
                "CASE WHEN excluded.hrv_points = '[]' THEN hrv_points "
                "ELSE excluded.hrv_points END, "
                + ", ".join(f"{c} = coalesce(excluded.{c}, {c})" for c in HRV),
                (day, json.dumps(points), *(night[c] for c in HRV)))
        if today_stages or recovered is not None:
            conn.execute(
                "INSERT INTO coros_sleep (day, stages, recovery_pct) VALUES (?, ?, ?) "
                "ON CONFLICT(day) DO UPDATE SET "
                "stages = CASE WHEN excluded.stages = '[]' THEN stages ELSE excluded.stages END, "
                "recovery_pct = coalesce(excluded.recovery_pct, recovery_pct)",
                (today.isoformat(), json.dumps(today_stages), recovered))


def nights(store: Store, since: date) -> list[dict[str, Any]]:
    """The kept nights from `since` on, oldest first."""
    ensure_tables(store)
    with store.connect() as conn:
        rows = conn.execute("SELECT * FROM coros_sleep WHERE day >= ? ORDER BY day",
                            (since.isoformat(),)).fetchall()
    return [dict(r) | {"stages": json.loads(r["stages"]),
                       "hrv_points": json.loads(r["hrv_points"])} for r in rows]


def has_score(store: Store, day: date) -> bool:
    ensure_tables(store)
    with store.connect() as conn:
        row = conn.execute("SELECT score FROM coros_sleep WHERE day = ?",
                           (day.isoformat(),)).fetchone()
    return bool(row and row["score"])


Call = Callable[[str, dict[str, Any]], Awaitable[str]]


async def read(call: Call, store: Store, state: dict[str, Any], today: date,
               now: datetime) -> dict[str, str]:
    """Reads the week's sleep and HRV, last night's stages and the recovery now, unless last
    night is in or the last read was under half an hour ago. `call` runs a COROS tool and gives
    its text (an empty text for a tool that failed). Returns the state to save."""
    if has_score(store, today):
        return {}
    if state.get("sleep_at") and now < datetime.fromisoformat(state["sleep_at"]) + EVERY:
        return {}
    texts = {
        "overview": await call("querySleepOverview", {"days": NIGHTS}),
        "stages": await call("querySleepStages", {"days": 1}),
        "hrv": await call("querySleepHrv", {"days": NIGHTS}),
        "recovery": await call("queryEvoLab", {"section": "recovery"}),
    }
    found = overview(texts["overview"])
    steps = stages(texts["stages"])
    hrvs = hrv(texts["hrv"])
    recovered = recovery(texts["recovery"])
    coros_fitness.read_logged("sleep overview", texts["overview"],
                              bool(found) or "not available" in texts["overview"].lower())
    coros_fitness.read_logged("sleep stages", texts["stages"], bool(steps))
    coros_fitness.read_logged("sleep HRV", texts["hrv"],
                              any(n["hrv_ms"] is not None for n in hrvs.values()))
    coros_fitness.read_logged("recovery", texts["recovery"], recovered is not None)
    keep(store, found, today, steps, hrvs, recovered)
    return {"sleep_at": now.isoformat()}
