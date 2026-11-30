"""The Proxmox host, the second home server (Proxmox VE on a laptop), read from the
node_exporter on the host itself (Debian's prometheus-node-exporter, port 9100).

Only what a laptop on mains needs next to the NAS: CPU, memory, temperatures and the
battery. The Prometheus parser and the CPU helpers are nas.py's. As for the NAS, the
previous CPU counters are kept in the cache table, and 24 hours of samples in
`proxmox_sample` for the page's charts.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import httpx

from ..models import Proxmox, ProxmoxBattery, ProxmoxPoint, ProxmoxTemp
from ..store import Store
from .nas import _cpu_temp, _cpu_totals, _first, parse_metrics

Metrics = dict[str, list[tuple[dict[str, str], float]]]

CACHE_KEY = "proxmox"
COUNTER_KEY = "proxmox_counters"
TIMEOUT_SECONDS = 10
RETENTION = timedelta(hours=24)
HISTORY_BUCKET_MINUTES = 10

TABLES = """
CREATE TABLE IF NOT EXISTS proxmox_sample (
    ts       TEXT PRIMARY KEY,
    cpu_pct  REAL,
    ram_pct  REAL,
    cpu_temp REAL,
    battery  REAL
);
"""

# hwmon chip names as the kernel gives them, and what the page calls them.
CHIP_NAMES = {"coretemp": "CPU", "nvme": "SSD", "acpitz": "Board", "iwlwifi": "Wi-Fi",
              "pch": "Chipset"}


def ensure_tables(store: Store) -> None:
    with store.connect() as conn:
        conn.executescript(TABLES)


def settings(cfg: dict[str, Any]) -> dict[str, Any]:
    proxmox = cfg.get("proxmox") or {}
    host = proxmox.get("host") or ""
    port = int(proxmox.get("port") or 9100)
    return {"enabled": bool(host), "url": f"http://{host}:{port}/metrics",
            "name": proxmox.get("name") or "Proxmox host"}


def _chip_label(chip_name: str) -> str:
    """CPU, SSD and the like for known chips (`pch_cometlake` is the Chipset)."""
    for prefix, label in CHIP_NAMES.items():
        if chip_name == prefix or chip_name.startswith(f"{prefix}_"):
            return label
    return chip_name


def temps(metrics: Metrics) -> list[ProxmoxTemp]:
    """The hottest reading per sensor chip, CPU first, the rest by name.

    The CPU is the package sensor (or the hottest core), as on the NAS page.
    """
    names = {lbl.get("chip"): lbl.get("chip_name") or lbl.get("chip", "")
             for lbl, _ in metrics.get("node_hwmon_chip_names", [])}
    hottest: dict[str, float] = {}
    for lbl, value in metrics.get("node_hwmon_temp_celsius", []):
        chip = lbl.get("chip", "")
        label = _chip_label(names.get(chip) or chip)
        if label == "CPU" or value <= 0:  # 0 °C is an unused sensor slot
            continue
        hottest[label] = max(value, hottest.get(label, value))
    out = [ProxmoxTemp(name=name, celsius=round(c, 1)) for name, c in sorted(hottest.items())]
    if (cpu := _cpu_temp(metrics)) is not None:
        out.insert(0, ProxmoxTemp(name="CPU", celsius=round(cpu, 1)))
    return out


def _supplies(metrics: Metrics) -> dict[str, dict[str, str]]:
    """Each power supply's string fields (type, status) from node_power_supply_info."""
    return {lbl["power_supply"]: lbl for lbl, _ in metrics.get("node_power_supply_info", [])
            if "power_supply" in lbl}


def _value(metrics: Metrics, supply: str, *names: str) -> float | None:
    """The first of `names` the supply reports (node_exporter versions differ in units)."""
    for name in names:
        if (value := _first(metrics, f"node_power_supply_{name}", power_supply=supply)) is not None:
            return value
    return None


def battery(metrics: Metrics) -> ProxmoxBattery | None:
    """The laptop's battery and whether it is on mains; None without a battery."""
    info = _supplies(metrics)
    supplies = sorted(set(info) | {
        lbl.get("power_supply", "")
        for name in ("node_power_supply_online", "node_power_supply_capacity")
        for lbl, _ in metrics.get(name, [])
    })

    def kind(name: str) -> str:
        if t := info.get(name, {}).get("type"):
            return t
        if name.startswith("BAT"):
            return "Battery"
        return "Mains" if name.startswith(("AC", "ADP")) else ""

    bat = next((s for s in supplies if kind(s) == "Battery"), None)
    if bat is None:
        return None
    mains = next((s for s in supplies if kind(s) == "Mains"), None)
    online = _value(metrics, mains, "online") if mains else None

    full = _value(metrics, bat, "energy_full", "energy_full_watthour", "charge_full",
                  "charge_full_ampere")
    design = _value(metrics, bat, "energy_full_design", "energy_full_design_watthour",
                    "charge_full_design", "charge_full_design_ampere")
    charge = _value(metrics, bat, "capacity")
    power = _value(metrics, bat, "power_watt")
    return ProxmoxBattery(
        charge_pct=round(charge, 1) if charge is not None else None,
        ac_online=bool(online) if online is not None else None,
        status=info.get(bat, {}).get("status") or None,
        health_pct=round(full / design * 100, 1) if full and design else None,
        power_watts=round(power, 1) if power is not None else None,
    )


async def collect(cfg: dict[str, Any], store: Store) -> Proxmox:
    s = settings(cfg)
    now = datetime.now(UTC)
    async with httpx.AsyncClient() as client:
        resp = await client.get(s["url"], timeout=TIMEOUT_SECONDS)
        resp.raise_for_status()
    metrics = parse_metrics(resp.text)

    idle, total = _cpu_totals(metrics)
    previous = store.get_cache(COUNTER_KEY)
    cpu_pct = 0.0  # the first reading has nothing to compare with
    if previous and (total_delta := total - previous["cpu_total"]) > 0:
        busy = 1 - (idle - previous["cpu_idle"]) / total_delta
        cpu_pct = round(max(0.0, min(100.0, busy * 100)), 1)
    store.put_cache(COUNTER_KEY, {"ts": now.isoformat(), "cpu_idle": idle, "cpu_total": total})

    mem_total = _first(metrics, "node_memory_MemTotal_bytes") or 0.0
    mem_avail = _first(metrics, "node_memory_MemAvailable_bytes") or 0.0
    ram_pct = round((1 - mem_avail / mem_total) * 100, 1) if mem_total else 0.0
    boot = _first(metrics, "node_boot_time_seconds") or 0.0
    sensors = temps(metrics)
    cpu_temp = next((t.celsius for t in sensors if t.name == "CPU"), None)
    bat = battery(metrics)

    put_sample(store, now, cpu_pct, ram_pct, cpu_temp, bat.charge_pct if bat else None)
    uname = next(iter(metrics.get("node_uname_info", [])), ({}, 0.0))[0]
    return Proxmox(
        as_of=now,
        stale=False,
        host=uname.get("nodename") or s["name"],
        uptime_seconds=int(now.timestamp() - boot) if boot else 0,
        cpu_pct=cpu_pct,
        ram_pct=ram_pct,
        mem_total_bytes=int(mem_total) if mem_total else None,
        cpu_temp_c=cpu_temp,
        temps=sensors,
        battery=bat,
    )


def put_sample(store: Store, ts: datetime, cpu: float | None, ram: float | None,
               temp: float | None, battery: float | None) -> None:
    """Keep one reading for the charts and drop those older than a day."""
    with store.connect() as conn:
        conn.execute("INSERT INTO proxmox_sample (ts, cpu_pct, ram_pct, cpu_temp, battery) "
                     "VALUES (?, ?, ?, ?, ?) ON CONFLICT(ts) DO NOTHING",
                     (ts.isoformat(), cpu, ram, temp, battery))
        conn.execute("DELETE FROM proxmox_sample WHERE ts < ?", ((ts - RETENTION).isoformat(),))


def history(store: Store, now: datetime | None = None) -> list[ProxmoxPoint]:
    """24 hours of readings in 10-minute averages, oldest first."""
    since = (now or datetime.now(UTC)) - RETENTION
    with store.connect() as conn:
        rows = conn.execute("SELECT * FROM proxmox_sample WHERE ts >= ? ORDER BY ts",
                            (since.isoformat(),)).fetchall()

    buckets: dict[datetime, list[Any]] = {}
    for row in rows:
        t = datetime.fromisoformat(row["ts"])
        start = t.replace(minute=t.minute - t.minute % HISTORY_BUCKET_MINUTES, second=0,
                          microsecond=0)
        buckets.setdefault(start, []).append(row)

    def mean(items: list[Any], key: str) -> float | None:
        values = [i[key] for i in items if i[key] is not None]
        return round(sum(values) / len(values), 1) if values else None

    return [ProxmoxPoint(t=start, cpu=mean(items, "cpu_pct"), ram=mean(items, "ram_pct"),
                       temp=mean(items, "cpu_temp"), battery=mean(items, "battery"))
            for start, items in sorted(buckets.items())]
