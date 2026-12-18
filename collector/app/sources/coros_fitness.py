"""COROS's daily figures (plan.md M28, COROS step 3a): resting heart rate by day, and the
fitness COROS works out (VO2max, running level, threshold pace, predicted race times).

COROS's MCP answers these as text, and its documentation shows no example, so the reader is
forgiving: it looks for the figures by their names, in text or in JSON. When an answer gives
nothing it can read, the log gets the answer's shape with every digit masked, so the reader can
be fixed without a health figure reaching the log.

Kept per day in SQLite (`coros_day`), on the NAS only: the load (resting heart rate), the
Running page's tiles and the fitness trend read them.
"""

from __future__ import annotations

import json
import logging
import re
from datetime import date, timedelta
from typing import Any

from ..store import Store

log = logging.getLogger(__name__)

EVERY_HOURS = 3  # COROS's figures change once or twice a day; reading them is free

TABLE = """
CREATE TABLE IF NOT EXISTS coros_day (
    day TEXT PRIMARY KEY,
    resting_hr REAL,
    vo2max REAL,
    level REAL,
    threshold_s_per_km INTEGER,
    predictions TEXT NOT NULL DEFAULT '{}'
)
"""

RACES = {
    "5k": r"\b5\s?(?:k|km)\b",
    "10k": r"\b10\s?(?:k|km)\b",
    "half": r"half[\s-]?marathon",
    "marathon": r"(?<!half )(?<!half-)(?<!half)\bmarathon",
}
GAP = r"[^\d\n]{0,40}?"  # between a figure's name and the figure, on one line
TIME = r"(\d{1,2}:\d{2}(?::\d{2})?)"
VO2MAX = re.compile(r"vo2\s*max" + GAP + r"(\d{2}(?:[.,]\d+)?)", re.IGNORECASE)
LEVEL = re.compile(r"running\s+(?:level|fitness|performance)" + GAP + r"(\d{1,3}(?:[.,]\d+)?)",
                   re.IGNORECASE)
THRESHOLD = re.compile(r"threshold\s+pace" + GAP + r"(\d{1,2}):(\d{2})(\s*/\s*mi)?",
                       re.IGNORECASE)
DAY = re.compile(r"(\d{4})[-/.]?(\d{2})[-/.]?(\d{2})")
BPM = re.compile(r"(\d{2,3})(?:\.\d+)?\s*(?:bpm|beats)", re.IGNORECASE)
NUMBER_AFTER = re.compile(r"(?:resting|rhr|value|heart)" + GAP + r"(\d{2,3})\b", re.IGNORECASE)
RESTING = re.compile(r"resting|\brhr\b", re.IGNORECASE)


def ensure_tables(store: Store) -> None:
    with store.connect() as conn:
        conn.execute(TABLE)


def masked(text: str, most: int = 300) -> str:
    """An answer's shape for the log: every digit a #."""
    return re.sub(r"\d", "#", " ".join(text.split()))[:most]


def lines(text: str) -> str:
    """The answer as plain lines: JSON is flattened to "key: value", one object a line."""
    try:
        data = json.loads(text)
    except ValueError:
        return text
    out: list[str] = []

    def words(key: Any) -> str:  # "thresholdPace" reads as "threshold Pace"
        return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", str(key))

    def walk(item: Any, prefix: str = "") -> None:
        if isinstance(item, dict):
            flat = all(not isinstance(v, dict | list) for v in item.values())
            if flat:
                out.append(", ".join(f"{prefix}{words(k)}: {v}" for k, v in item.items()))
            else:
                for k, v in item.items():
                    if isinstance(v, dict | list):
                        walk(v, f"{words(k)} ")
                    else:
                        out.append(f"{words(k)}: {v}")
        elif isinstance(item, list):
            for v in item:
                walk(v, prefix)
        else:
            out.append(f"{prefix}{item}")

    walk(data)
    return "\n".join(out)


def seconds(clock: str) -> int:
    """"1:47:30" or "22:15" as seconds."""
    parts = [int(p) for p in clock.split(":")]
    if len(parts) == 3:
        return parts[0] * 3600 + parts[1] * 60 + parts[2]
    return parts[0] * 60 + parts[1]


def _number(found: re.Match[str] | None) -> float | None:
    return float(found.group(1).replace(",", ".")) if found else None


def fitness(text: str) -> dict[str, Any]:
    """VO2max, running level, threshold pace (seconds a km) and predicted race times
    (seconds) from `queryEvoLab`'s overview; what is not found is None or left out."""
    plain = lines(text)
    threshold = THRESHOLD.search(plain)
    pace = None
    if threshold:
        pace = int(threshold.group(1)) * 60 + int(threshold.group(2))
        if threshold.group(3):  # a pace a mile
            pace = round(pace / 1.609344)
    predictions = {}
    for name, pattern in RACES.items():
        for line in plain.splitlines():
            found = re.search(pattern + GAP + TIME, line, re.IGNORECASE)
            if found and name not in predictions:
                predictions[name] = seconds(found.group(1))
    return {"vo2max": _number(VO2MAX.search(plain)), "level": _number(LEVEL.search(plain)),
            "threshold_s_per_km": pace, "predictions": predictions}


def resting(text: str, today: date) -> dict[str, float]:
    """Resting heart rate by day (ISO dates) from `queryDailyHealthData`'s heart rate: a line
    with a date and a figure, or a date on a line of its own (COROS's "--- 20261218 ---") with
    the day's resting line ("Test RHR: 52 bpm") below it; the day's other heart rates are left
    alone. A single figure without a date is today's."""
    out: dict[str, float] = {}
    plain = lines(text)
    under: date | None = None  # the day a heading names, for the lines below it
    for line in plain.splitlines():
        day, bpm = DAY.search(line), BPM.search(line) or NUMBER_AFTER.search(line)
        on = None
        if day:
            try:
                on = date(int(day.group(1)), int(day.group(2)), int(day.group(3)))
            except ValueError:
                continue
            if not bpm:
                under = on
                continue
        elif under and bpm and RESTING.search(line):
            on = under
        if on and bpm and 25 <= int(bpm.group(1)) <= 120 and on <= today:
            out[on.isoformat()] = float(bpm.group(1))
    if not out and not DAY.search(plain):
        figures = BPM.findall(plain)
        if len(figures) == 1 and 25 <= int(figures[0]) <= 120:
            out[today.isoformat()] = float(figures[0])
    return out


def keep(store: Store, today: date, fit: dict[str, Any], rest: dict[str, float]) -> None:
    """Today's fitness and the resting heart rates by day; a figure not found leaves what a
    day already had."""
    ensure_tables(store)
    with store.connect() as conn:
        for day, bpm in rest.items():
            conn.execute("INSERT INTO coros_day (day, resting_hr) VALUES (?, ?) "
                         "ON CONFLICT(day) DO UPDATE SET resting_hr = excluded.resting_hr",
                         (day, bpm))
        if any(fit[k] is not None for k in ("vo2max", "level", "threshold_s_per_km")) or (
                fit["predictions"]):
            conn.execute(
                "INSERT INTO coros_day (day, vo2max, level, threshold_s_per_km, predictions) "
                "VALUES (?, ?, ?, ?, ?) ON CONFLICT(day) DO UPDATE SET "
                "vo2max = coalesce(excluded.vo2max, vo2max), "
                "level = coalesce(excluded.level, level), "
                "threshold_s_per_km = coalesce(excluded.threshold_s_per_km, threshold_s_per_km),"
                " predictions = CASE WHEN excluded.predictions = '{}' THEN predictions "
                "ELSE excluded.predictions END",
                (today.isoformat(), fit["vo2max"], fit["level"], fit["threshold_s_per_km"],
                 json.dumps(fit["predictions"])))


def days(store: Store, since: date) -> list[dict[str, Any]]:
    """The kept days from `since` on, oldest first."""
    ensure_tables(store)
    with store.connect() as conn:
        rows = conn.execute("SELECT * FROM coros_day WHERE day >= ? ORDER BY day",
                            (since.isoformat(),)).fetchall()
    return [dict(r) | {"predictions": json.loads(r["predictions"])} for r in rows]


def latest(store: Store, today: date, back: int = 14) -> dict[str, Any]:
    """The newest of each figure within `back` days: what Settings and the tiles show."""
    found: dict[str, Any] = {"resting_hr": None, "vo2max": None, "level": None,
                             "threshold_s_per_km": None, "predictions": {}, "day": None}
    for row in reversed(days(store, today - timedelta(days=back))):
        for key in ("resting_hr", "vo2max", "level", "threshold_s_per_km"):
            if found[key] is None and row[key] is not None:
                found[key] = row[key]
        if not found["predictions"] and row["predictions"]:
            found["predictions"] = row["predictions"]
        found["day"] = found["day"] or row["day"]
    return found


def read_logged(what: str, text: str, got: bool) -> None:
    """Logs an answer that gave nothing readable, by its shape only."""
    if not got and text.strip():
        log.warning("coros: %s answer not read; its shape: %s", what, masked(text))
