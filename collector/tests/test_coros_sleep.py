"""Sleep from COROS: the overview, last night's stages and HRV. Made-up nights in the shape
COROS's MCP answers with (2026-12-18)."""

from __future__ import annotations

import json
from datetime import date, timedelta

import pytest

from app.sources import coros, coros_sleep

from .test_coros import NOW as POLL_NOW
from .test_coros import FakeCoros, signed_in

OVERVIEW = """Sleep Overview
========================
Note: each record below is dated by its wake-up day.

2026-10-23
Sleep detail for this day is not available yet.

2026-10-24
Sleep Score: 0
Sleep detail for this day is not available yet.

2026-10-25
Sleep Score: 64
Daily Sleep: 4h 5min (incl. naps)
Main Sleep (asleep): 4h 5min
Main Sleep Period (incl. awake): 4h 20min
Deep Sleep Ratio: 20%
Light Sleep Ratio: 60%
REM Ratio: 14%
Awake Ratio: 6%
Awake Time: 15 min
Awake Count (>5 min): 1
Main Sleep Window: 2026-10-25 02:10 - 2026-10-25 06:30
Naps Total: 0 min

2026-10-26
Sleep Score: 83
Daily Sleep: 7h 40min (incl. naps)
Main Sleep (asleep): 7h 20min
Main Sleep Period (incl. awake): 7h 35min
Deep Sleep Ratio: 22%
Light Sleep Ratio: 52%
REM Ratio: 23%
Awake Ratio: 3%
Awake Time: 15 min
Main Sleep Window: 2026-10-25 23:30 - 2026-10-26 07:05
Naps Total: 20 min
"""

STAGES = """Sleep stages, wake-up day 2026-10-26
Main sleep 2026-10-25 23:30:00 – 2026-10-26 07:05:00 (+01:00, 7h35m)
  23:30:00–23:35:00 awake 5m
  23:35:00–00:20:00 light 45m
  00:20:00–01:30:00 deep 1h10m
  01:30:00–02:00:00 rem 30m
  02:00:00–07:05:00 light 5h5m
Nap 2026-10-26 13:00:00 – 2026-10-26 13:20:00 (+01:00, 20m)
  13:00:00–13:20:00 light 20m
"""

# Two points in the night (23:30 and 00:40 local) and one from the afternoon after it.
HRV = """Sleep HRV — 2026-10-25 to 2026-10-26
HRV Assessment — Last 2 days
2026-10-26:
  HRV Avg: 41 ms — Normal
  Normal Range: 36 - 48 ms
  Baseline: 42 ms
2026-10-25:
  HRV Avg: 38 ms
Sleep HRV Time Series — Last 2 days
2026-10-26:
  timestamp=1792967400, timezone=4, hrv=35 ms, status=4, confidence=100000
  timestamp=1792971600, timezone=4, hrv=52 ms, status=4, confidence=100000
  timestamp=1793023200, timezone=4, hrv=99 ms, status=4, confidence=100000
"""

TODAY = date(2026, 10, 26)


def test_durations():
    assert coros_sleep.minutes("6h 10min") == 370
    assert coros_sleep.minutes("45 min") == 45
    assert coros_sleep.minutes("5h") == 300
    assert coros_sleep.minutes("n/a") is None


def test_the_overview_by_wake_up_day_without_the_nights_not_in_yet():
    nights = coros_sleep.overview(OVERVIEW)

    assert list(nights) == ["2026-10-25", "2026-10-26"]
    assert nights["2026-10-26"] == {
        "score": 83, "deep_pct": 22, "light_pct": 52, "rem_pct": 23, "awake_pct": 3,
        "asleep_min": 440, "in_bed_min": 455, "awake_min": 15, "naps_min": 20,
        "bed_at": "2026-10-25 23:30", "woke_at": "2026-10-26 07:05"}


def test_the_main_sleeps_stages_without_the_nap():
    steps = coros_sleep.stages(STAGES)

    assert [s["stage"] for s in steps] == ["awake", "light", "deep", "rem", "light"]
    assert steps[2] == {"start": "00:20", "stage": "deep", "minutes": 70}
    assert sum(s["minutes"] for s in steps) == 455


def test_hrv_is_the_assessments_average_not_a_raw_point():
    found = coros_sleep.hrv(HRV)
    assert {k: v for k, v in found["2026-10-26"].items() if k != "points"} == {
        "hrv_ms": 41, "hrv_low": 36, "hrv_high": 48, "hrv_base": 42}
    assert found["2026-10-25"]["hrv_ms"] == 38 and found["2026-10-25"]["hrv_low"] is None
    assert coros_sleep.hrv(json.dumps(HRV)) == found  # as COROS sends it
    assert coros_sleep.hrv("No HRV for this night") == {}


def test_hrv_through_the_night_leaves_the_days_points_out():
    points = coros_sleep.hrv(HRV)["2026-10-26"]["points"]
    assert len(points) == 3
    kept = coros_sleep.through(points, "2026-10-25 23:30", "2026-10-26 07:05")
    assert kept == [[0, 35], [70, 52]]
    assert coros_sleep.through(points, None, None) == []


def test_recovery():
    assert coros_sleep.recovery("Recovery Status\n\nRecovery: 94%\nLevel: Fresh") == 94
    assert coros_sleep.recovery("No recovery data") is None


def test_kept_per_night_and_a_later_read_only_adds(store):
    coros_sleep.keep(store, coros_sleep.overview(OVERVIEW), TODAY,
                     coros_sleep.stages(STAGES), coros_sleep.hrv(HRV), 94)
    coros_sleep.keep(store, {}, TODAY, [], {})

    kept = coros_sleep.nights(store, TODAY - timedelta(days=7))
    assert [n["day"] for n in kept] == ["2026-10-25", "2026-10-26"]
    assert kept[1]["score"] == 83 and kept[1]["hrv_ms"] == 41 and len(kept[1]["stages"]) == 5
    assert kept[1]["hrv_low"] == 36 and kept[1]["hrv_high"] == 48 and kept[1]["hrv_base"] == 42
    assert kept[1]["hrv_points"] == [[0, 35], [70, 52]] and kept[1]["recovery_pct"] == 94
    assert kept[0]["stages"] == [] and kept[0]["hrv_ms"] == 38
    assert kept[0]["hrv_low"] is None and kept[0]["recovery_pct"] is None


def test_a_table_from_before_gets_the_new_columns(store):
    with store.connect() as conn:
        conn.execute(coros_sleep.TABLE)
        conn.execute("INSERT INTO coros_sleep (day, score, hrv_ms) VALUES ('2026-10-25', 64, 40)")
    kept = coros_sleep.nights(store, TODAY - timedelta(days=7))
    assert kept[0]["hrv_ms"] == 40 and kept[0]["hrv_points"] == []
    assert kept[0]["recovery_pct"] is None


@pytest.mark.anyio
async def test_read_with_the_poll_until_last_nights_score_is_in(store):
    fake = FakeCoros()
    cfg = {"timezone": "Europe/Amsterdam"}
    await signed_in(store, fake)
    fake.sleep["querySleepOverview"] = OVERVIEW.split("2026-10-26\n")[0]  # not synced yet

    await coros.poll(cfg, store, fake.transport, POLL_NOW)
    assert fake.sleep_calls == 3 and not coros_sleep.has_score(store, TODAY)
    await coros.poll(cfg, store, fake.transport, POLL_NOW + timedelta(minutes=15))
    assert fake.sleep_calls == 3  # not again within half an hour

    fake.sleep.update(querySleepOverview=OVERVIEW, querySleepStages=STAGES, querySleepHrv=HRV)
    await coros.poll(cfg, store, fake.transport, POLL_NOW + timedelta(minutes=30))
    assert fake.sleep_calls == 6 and coros_sleep.has_score(store, TODAY)
    assert coros_sleep.nights(store, TODAY)[0]["recovery_pct"] == 94
    await coros.poll(cfg, store, fake.transport, POLL_NOW + timedelta(hours=2))
    assert fake.sleep_calls == 6  # last night is in: not again today


@pytest.mark.anyio
async def test_a_failing_sleep_tool_is_no_poll_error_and_logs_no_figure(store, caplog):
    fake = FakeCoros()
    await signed_in(store, fake)
    fake.sleep.update(querySleepOverview="2026-10-26\nScore of 83 (beta)",
                      querySleepStages=None)

    await coros.poll({"timezone": "Europe/Amsterdam"}, store, fake.transport, POLL_NOW)

    assert coros.status(store)["error"] is None
    assert "sleep overview" in caplog.text and "83" not in caplog.text
