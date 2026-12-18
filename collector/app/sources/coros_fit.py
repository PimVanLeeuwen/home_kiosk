"""A run from a COROS FIT file (plan.md M28, COROS beside the Apple Watch): the shape
`runs.parse` gives a Health workout, plus what only the watch's own file has (laps, cadence,
power, heart rate per second), ready for `runs.keep`.

The FIT file comes from COROS's MCP (`downloadActivityFitFiles`); the run's id comes from the
file itself (`file_key`), so a file downloaded twice is the same run. Like a Health run, the
route and heart rate stay on the NAS and are never logged.
"""

from __future__ import annotations

import io
from datetime import UTC, datetime, timedelta
from typing import Any

import fitdecode

# FIT positions are semicircles: 2^31 of them make 180 degrees.
DEGREES_PER_SEMICIRCLE = 180 / 2**31
# Sub-sports that mean the run was inside (treadmill, indoor running, track is outside).
INDOOR = {"treadmill", "indoor_running", "virtual_activity"}


def _when(value: Any) -> datetime | None:
    if not isinstance(value, datetime):
        return None
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def _num(value: Any, digits: int = 1) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return round(float(value), digits)


def _spm(message: dict[str, Any]) -> float | None:
    """FIT keeps a run's cadence per foot (strides a minute); steps a minute are twice that.
    On a running session fitdecode names the field `avg_running_cadence`."""
    strides = _num(message.get("avg_running_cadence", message.get("avg_cadence")))
    return round(strides * 2) if strides else None


def _values(frame: Any) -> dict[str, Any]:
    return {f.name: f.value for f in frame.fields if f.value is not None}


def messages(data: bytes) -> dict[str, list[dict[str, Any]]]:
    """The file's data messages by name ("session", "lap", "record", ...). A damaged file
    (a wrong checksum) raises `fitdecode.FitError`. A field whose size does not fit its type,
    as the PACE 4 Pro writes one, is read as bytes instead of failing the whole file: the
    fallback fitdecode, fitparse and GoldenCheetah share."""
    out: dict[str, list[dict[str, Any]]] = {}
    with fitdecode.FitReader(io.BytesIO(data), check_crc=fitdecode.CrcCheck.RAISE,
                             error_handling=fitdecode.ErrorHandling.IGNORE) as fit:
        for frame in fit:
            if frame.frame_type == fitdecode.FIT_FRAME_DATA:
                out.setdefault(frame.name, []).append(_values(frame))
    return out


def device(file_id: dict[str, Any]) -> str:
    """The watch as the file names it: "COROS PACE 4 Pro" when it gives a product name."""
    maker = str(file_id.get("manufacturer") or "").upper() or "COROS"
    name = str(file_id.get("product_name") or "").strip()
    if not name:
        return maker
    return name if name.upper().startswith(maker) else f"{maker} {name}"


def _route(records: list[dict[str, Any]], start: datetime) -> list[list[float]]:
    """[latitude, longitude, altitude, seconds from the start, speed] for every record with a
    position, as a Health route."""
    out = []
    for r in records:
        at, lat, lon = _when(r.get("timestamp")), r.get("position_lat"), r.get("position_long")
        if at is None or not isinstance(lat, int) or not isinstance(lon, int):
            continue
        altitude = r.get("enhanced_altitude", r.get("altitude"))
        speed = r.get("enhanced_speed", r.get("speed"))
        out.append([round(lat * DEGREES_PER_SEMICIRCLE, 6), round(lon * DEGREES_PER_SEMICIRCLE, 6),
                    _num(altitude) or 0.0, round((at - start).total_seconds()),
                    round(float(speed or 0), 2)])
    return out


def _heart(records: list[dict[str, Any]], start: datetime) -> list[list[float]]:
    """[seconds from the start, beats a minute] for every record with a heart rate."""
    out = []
    for r in records:
        at, bpm = _when(r.get("timestamp")), _num(r.get("heart_rate"))
        if at is not None and bpm:
            out.append([round((at - start).total_seconds()), bpm])
    return out


def _laps(laps: list[dict[str, Any]], start: datetime) -> list[dict[str, Any]]:
    out = []
    for lap in laps:
        began = _when(lap.get("start_time"))
        if began is None:
            continue
        out.append({
            "start_s": round((began - start).total_seconds()),
            "seconds": _num(lap.get("total_timer_time", lap.get("total_elapsed_time"))),
            "metres": _num(lap.get("total_distance")),
            "avg_hr": _num(lap.get("avg_heart_rate")),
            "max_hr": _num(lap.get("max_heart_rate")),
            "cadence_spm": _spm(lap),
            "power_w": _num(lap.get("avg_power")),
            # active, rest, warmup, cooldown: how the watch saw the step, when it followed a
            # workout.
            "intensity": lap.get("intensity") if isinstance(lap.get("intensity"), str) else None,
        })
    return out


def file_key(file_id: dict[str, Any]) -> str | None:
    """A run's id from its file alone: the watch's serial number and when the file was made,
    the same however often the file is downloaded."""
    made, serial = _when(file_id.get("time_created")), file_id.get("serial_number")
    if made is None or serial is None:
        return None
    return f"coros-{serial}-{round(made.timestamp())}"


def parse(data: bytes, run_id: str | None = None) -> dict[str, Any] | None:
    """The run in a COROS FIT file, as `runs.keep` takes it, or None when the file holds no
    run (a ride, a walk). Without `run_id` the id comes from the file (`file_key`). A damaged
    file raises `fitdecode.FitError`."""
    found = messages(data)
    session = (found.get("session") or [None])[0]
    if session is None or session.get("sport") != "running":
        return None
    start = _when(session.get("start_time"))
    if start is None:
        raise fitdecode.FitError("the session has no start")
    elapsed = _num(session.get("total_elapsed_time")) or 0.0
    timer = _num(session.get("total_timer_time")) or elapsed
    records = found.get("record") or []
    route = _route(records, start)
    sub = session.get("sub_sport")
    file_id = (found.get("file_id") or [{}])[0]
    run_id = run_id or file_key(file_id) or f"coros-{round(start.timestamp())}"
    return {
        "id": str(run_id),
        "source": "coros",
        "device": device(file_id),
        "start": start.astimezone(UTC).isoformat(),
        "end": (start + timedelta(seconds=elapsed)).astimezone(UTC).isoformat(),
        "name": "Trail Run" if sub == "trail" else "Run",
        "indoor": sub in INDOOR or not route,
        "duration_s": timer,
        "distance_m": _num(session.get("total_distance")),
        "elevation_up_m": _num(session.get("total_ascent")),
        "elevation_down_m": _num(session.get("total_descent")),
        "energy_kcal": _num(session.get("total_calories")),
        "avg_hr": _num(session.get("avg_heart_rate")),
        "max_hr": _num(session.get("max_heart_rate")),
        # The wrist's own thermometer reads the skin's warmth, not the weather's: left out.
        "temperature_c": None,
        "humidity": None,
        "cadence_spm": _spm(session),
        "power_w": _num(session.get("avg_power")),
        "route": route,
        "heart": _heart(records, start),
        "laps": _laps(found.get("lap") or [], start),
    }
