"""Runs from COROS FIT files (plan.md M28, COROS beside the Apple Watch). The files are written
by `fit_writer`; the route is made up: a line in the North Sea."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import fitdecode
import pytest

from app.sources import coros_fit, runs

from .fit_writer import build, fit_time, semicircles
from .test_runs import START, workout

EVER = "2000-01-01T00:00:00+00:00"
METRES_PER_S = 1000 / 330  # 5:30 a km
LAPS = [("warmup", 0, 300), ("active", 300, 1500), ("cooldown", 1500, 1720)]


def record(t: int, position: bool = True) -> list[tuple[int, str, object]]:
    at, metres = START + timedelta(seconds=t), t * METRES_PER_S
    fields = [(253, "uint32", fit_time(at))]
    if position:
        fields += [(0, "sint32", semicircles(52.5 + metres / 111_195)),
                   (1, "sint32", semicircles(3.5))]
    return fields + [
        (78, "uint32", round((4.0 + 500) * 5)),  # enhanced altitude: 4 m
        (3, "uint8", 140 + t // 120), (4, "uint8", 86),  # 86 strides a minute: 172 steps
        (5, "uint32", round(metres * 100)), (6, "uint16", round(METRES_PER_S * 1000)),
        (7, "uint16", 250)]


def fit_file(sport: int = 1, sub_sport: int = 0, positions: bool = True,
             product_name: str = "PACE 4 Pro", odd_field: bool = False) -> bytes:
    file_id = [(0, "enum", 4), (1, "uint16", 294), (2, "uint16", 1), (3, "uint32z", 12345),
               (4, "uint32", fit_time(START)), (8, "string:16", product_name)]
    if odd_field:
        file_id.append((200, "uint32/1", 7))  # as the PACE 4 Pro writes one
    messages = [("file_id", file_id)]
    messages += [("record", record(t, positions)) for t in range(0, 1721, 10)]
    for intensity, a, b in LAPS:
        messages.append(("lap", [
            (253, "uint32", fit_time(START + timedelta(seconds=b))),
            (2, "uint32", fit_time(START + timedelta(seconds=a))),
            (7, "uint32", (b - a) * 1000), (8, "uint32", (b - a) * 1000),
            (9, "uint32", round((b - a) * METRES_PER_S * 100)),
            (15, "uint8", 150), (16, "uint8", 165), (17, "uint8", 86), (19, "uint16", 250),
            (23, "enum", ["active", "rest", "warmup", "cooldown"].index(intensity))]))
    messages.append(("session", [
        (253, "uint32", fit_time(START + timedelta(seconds=1720))),
        (2, "uint32", fit_time(START)), (5, "enum", sport), (6, "enum", sub_sport),
        (7, "uint32", 1720_000), (8, "uint32", 1700_000),
        (9, "uint32", round(1720 * METRES_PER_S * 100)), (11, "uint16", 390),
        (16, "uint8", 148), (17, "uint8", 171), (18, "uint8", 86), (20, "uint16", 248),
        (22, "uint16", 14), (23, "uint16", 13)]))
    return build(messages)


def test_a_coros_run_reads_like_a_health_run_and_more():
    run = coros_fit.parse(fit_file(), "label-1")
    assert run["id"] == "label-1" and run["source"] == "coros"
    assert run["device"] == "COROS PACE 4 Pro"
    assert run["start"] == START.astimezone(UTC).isoformat()
    assert datetime.fromisoformat(run["end"]) - START == timedelta(seconds=1720)
    assert run["duration_s"] == 1700.0  # the timer: pauses left out, as Health does
    assert run["distance_m"] == pytest.approx(5212.1, abs=0.1)
    assert (run["elevation_up_m"], run["elevation_down_m"]) == (14.0, 13.0)
    assert (run["avg_hr"], run["max_hr"], run["energy_kcal"]) == (148.0, 171.0, 390.0)
    assert (run["cadence_spm"], run["power_w"]) == (172, 248.0)
    assert not run["indoor"] and run["temperature_c"] is None

    first, last = run["route"][0], run["route"][-1]
    assert first == [52.5, 3.5, 4.0, 0, pytest.approx(3.03, abs=0.01)]
    assert last[3] == 1720 and last[0] == pytest.approx(52.5 + 1720 * METRES_PER_S / 111_195,
                                                        abs=1e-5)
    assert run["heart"][:2] == [[0, 140.0], [10, 140.0]] and run["heart"][-1] == [1720, 154.0]

    assert [(lap["intensity"], lap["start_s"], lap["seconds"]) for lap in run["laps"]] == [
        ("warmup", 0, 300.0), ("active", 300, 1200.0), ("cooldown", 1500, 220.0)]
    assert run["laps"][1]["cadence_spm"] == 172
    assert run["laps"][1]["metres"] == pytest.approx(3636.4, abs=0.1)
    assert (run["laps"][1]["avg_hr"], run["laps"][1]["power_w"]) == (150.0, 250.0)


def test_a_treadmill_run_is_inside_and_has_no_route():
    run = coros_fit.parse(fit_file(sub_sport=1, positions=False), "label-2")
    assert run["indoor"] and run["route"] == [] and run["heart"]
    trail = coros_fit.parse(fit_file(sub_sport=3), "label-3")
    assert trail["name"] == "Trail Run" and not trail["indoor"]


def test_a_file_without_a_product_name_names_the_maker():
    assert coros_fit.parse(fit_file(product_name=""), "x")["device"] == "COROS"


def test_a_ride_is_not_a_run():
    assert coros_fit.parse(fit_file(sport=2), "ride") is None


def test_a_damaged_file_is_an_error():
    data = bytearray(fit_file())
    data[200] ^= 0xFF
    with pytest.raises(fitdecode.FitError):
        coros_fit.parse(bytes(data), "broken")
    with pytest.raises(fitdecode.FitError):
        coros_fit.parse(b"not a fit file", "broken")


def test_a_field_of_the_wrong_size_does_not_lose_the_run():
    run = coros_fit.parse(fit_file(odd_field=True), "odd")
    assert run is not None and run["device"] == "COROS PACE 4 Pro"
    assert run["distance_m"] == coros_fit.parse(fit_file(), "plain")["distance_m"]


def test_a_coros_run_is_kept_with_its_laps_and_wins_over_health(store):
    runs.receive(store, {"data": {"workouts": [workout("health1")]}})
    runs.ensure_tables(store)
    with store.connect() as conn:
        assert runs.keep(conn, coros_fit.parse(fit_file(), "label-1"), START.isoformat())
    listed = runs.since(store, EVER)
    assert [(r["id"], r["source"], r["cadence_spm"], r["power_w"]) for r in listed] == [
        ("label-1", "coros", 172.0, 248.0)]
    one = runs.one(store, "label-1")
    assert [lap["intensity"] for lap in one["laps"]] == ["warmup", "active", "cooldown"]
    assert one["route"] and one["splits"][0]["km"] == 1
    assert one["bests"]["5k"] == pytest.approx(1650, abs=10)


def test_a_health_run_has_no_laps(store):
    runs.receive(store, {"data": {"workouts": [workout()]}})
    one = runs.one(store, "w1")
    assert one["laps"] == [] and one["cadence_spm"] is None and one["power_w"] is None


def test_old_tables_get_the_coros_columns(store):
    with store.connect() as conn:
        conn.execute(runs.TABLES)
    runs.ensure_tables(store)
    with store.connect() as conn:
        names = {r["name"] for r in conn.execute("PRAGMA table_info(run)").fetchall()}
    assert {"source", "device", "laps", "cadence_spm", "power_w"} <= names
