"""Sleep for the hub's Sleep page and the phone widget (2026-12-18), from the nights the COROS
poll keeps (sources/coros_sleep.py). Dates are wake-up days: "last night" is today's row.

Read from SQLite only, so it answers at once. `stale` is set while COROS's last poll failed;
`as_of` is when sleep was last read from COROS.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from .sources import coros, coros_sleep
from .store import Store

NIGHTS = 14
AVERAGE_NIGHTS = 7
FIELDS = ("day", "score", "asleep_min", "in_bed_min", "deep_pct", "light_pct", "rem_pct",
          "awake_pct", "awake_min", "naps_min", "bed_at", "woke_at", "hrv_ms")


def _average(values: list[int | None]) -> int | None:
    got = [v for v in values if v is not None]
    return round(sum(got) / len(got)) if got else None


def view(store: Store, today: date, now: datetime) -> dict[str, Any]:
    state = coros.load(store)
    nights = [n for n in coros_sleep.nights(store, today - timedelta(days=NIGHTS - 1))
              if n["score"]]
    last = nights[-1] if nights else None
    week = [n for n in nights if n["day"] > (today - timedelta(days=AVERAGE_NIGHTS)).isoformat()]
    return {
        "as_of": state.get("sleep_at") or now.isoformat(),
        "stale": bool(state.get("error")),
        "connected": bool(state.get("refresh_token")),
        # The newest night with a score: last night once it has synced, else the one before.
        "last": ({k: last[k] for k in FIELDS} | {"stages": last["stages"],
                                                 "last_night": last["day"] == today.isoformat()}
                 if last else None),
        "nights": [{k: n[k] for k in FIELDS} for n in nights],
        "average": {"nights": len(week), "score": _average([n["score"] for n in week]),
                    "asleep_min": _average([n["asleep_min"] for n in week]),
                    "hrv_ms": _average([n["hrv_ms"] for n in week])},
    }
