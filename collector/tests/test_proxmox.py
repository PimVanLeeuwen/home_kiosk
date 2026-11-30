from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient

from app.sources import proxmox

REAL_CLIENT = httpx.AsyncClient

# As Debian's prometheus-node-exporter reports a laptop on mains (labels trimmed).
METRICS = """
# HELP node_cpu_seconds_total Seconds the CPUs spent in each mode.
node_cpu_seconds_total{cpu="0",mode="idle"} 900
node_cpu_seconds_total{cpu="0",mode="user"} 100
node_boot_time_seconds 1.7e9
node_memory_MemTotal_bytes 16000000000
node_memory_MemAvailable_bytes 12000000000
node_uname_info{nodename="pve",release="6.17.2-1-pve"} 1
node_hwmon_chip_names{chip="platform_coretemp_0",chip_name="coretemp"} 1
node_hwmon_chip_names{chip="nvme_nvme0",chip_name="nvme"} 1
node_hwmon_chip_names{chip="thermal_thermal_zone0",chip_name="acpitz"} 1
node_hwmon_chip_names{chip="pci0000:00_0000:00_14_2",chip_name="pch_tigerlake"} 1
node_hwmon_sensor_label{chip="platform_coretemp_0",label="Package id 0",sensor="temp1"} 1
node_hwmon_sensor_label{chip="platform_coretemp_0",label="Core 0",sensor="temp2"} 1
node_hwmon_temp_celsius{chip="platform_coretemp_0",sensor="temp1"} 52
node_hwmon_temp_celsius{chip="platform_coretemp_0",sensor="temp2"} 55
node_hwmon_temp_celsius{chip="nvme_nvme0",sensor="temp1"} 38.85
node_hwmon_temp_celsius{chip="nvme_nvme0",sensor="temp2"} 41.85
node_hwmon_temp_celsius{chip="thermal_thermal_zone0",sensor="temp1"} 27.8
node_hwmon_temp_celsius{chip="thermal_thermal_zone0",sensor="temp2"} 0
node_hwmon_temp_celsius{chip="pci0000:00_0000:00_14_2",sensor="temp1"} 46
node_power_supply_info{power_supply="AC",type="Mains"} 1
node_power_supply_online{power_supply="AC"} 1
node_power_supply_info{power_supply="BAT0",status="Not charging",type="Battery"} 1
node_power_supply_capacity{power_supply="BAT0"} 80
node_power_supply_energy_full{power_supply="BAT0"} 59.6
node_power_supply_energy_full_design{power_supply="BAT0"} 83.9
node_power_supply_power_watt{power_supply="BAT0"} 0
"""


def test_settings_are_off_without_a_host():
    assert proxmox.settings({})["enabled"] is False
    assert proxmox.settings({"proxmox": {"host": ""}})["enabled"] is False
    on = proxmox.settings({"proxmox": {"host": "pve.example", "port": 9100}})
    assert on["enabled"] is True
    assert on["url"] == "http://pve.example:9100/metrics"


def test_temps_name_each_chip_with_the_cpu_package_first():
    temps = proxmox.temps(proxmox.parse_metrics(METRICS))

    assert [(t.name, t.celsius) for t in temps] == [
        ("CPU", 52.0), ("Board", 27.8), ("Chipset", 46.0), ("SSD", 41.9),
    ]


def test_temps_fall_back_to_the_chip_label_without_chip_names():
    text = 'node_hwmon_temp_celsius{chip="amdgpu",sensor="temp1"} 60\n'

    assert [(t.name, t.celsius) for t in proxmox.temps(proxmox.parse_metrics(text))] == [
        ("amdgpu", 60.0)
    ]


def test_battery_reads_charge_mains_status_and_health():
    bat = proxmox.battery(proxmox.parse_metrics(METRICS))

    assert bat is not None
    assert bat.charge_pct == 80.0
    assert bat.ac_online is True
    assert bat.status == "Not charging"
    assert bat.health_pct == 71.0
    assert bat.power_watts == 0.0


def test_battery_on_battery_with_charge_counters_and_no_info():
    # Older kernels or exporters: no info metric, charge in ampere-hours.
    text = (
        'node_power_supply_online{power_supply="ADP1"} 0\n'
        'node_power_supply_capacity{power_supply="BAT1"} 35\n'
        'node_power_supply_charge_full_ampere{power_supply="BAT1"} 4.5\n'
        'node_power_supply_charge_full_design_ampere{power_supply="BAT1"} 5\n'
    )

    bat = proxmox.battery(proxmox.parse_metrics(text))

    assert bat is not None
    assert (bat.charge_pct, bat.ac_online, bat.status, bat.health_pct) == (35.0, False, None, 90.0)


def test_no_battery_on_a_desktop():
    text = 'node_power_supply_info{power_supply="AC",type="Mains"} 1\n'

    assert proxmox.battery(proxmox.parse_metrics(text)) is None


def _serve(monkeypatch, text: str) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "http://pve.example:9100/metrics"
        return httpx.Response(200, text=text)

    monkeypatch.setattr(proxmox.httpx, "AsyncClient",
                        lambda **kw: REAL_CLIENT(transport=httpx.MockTransport(handler), **kw))


CFG = {"proxmox": {"host": "pve.example", "port": 9100}}


def test_collect_builds_the_payload_and_a_cpu_rate_from_the_second_reading(store, monkeypatch):
    proxmox.ensure_tables(store)
    _serve(monkeypatch, METRICS)

    first = asyncio.run(proxmox.collect(CFG, store))
    assert first.host == "pve"
    assert first.cpu_pct == 0.0
    assert first.ram_pct == 25.0
    assert first.mem_total_bytes == 16_000_000_000
    assert first.cpu_temp_c == 52.0
    assert first.battery is not None and first.battery.charge_pct == 80.0

    busier = METRICS.replace('mode="idle"} 900', 'mode="idle"} 950').replace(
        'mode="user"} 100', 'mode="user"} 150')
    _serve(monkeypatch, busier)
    second = asyncio.run(proxmox.collect(CFG, store))
    assert second.cpu_pct == 50.0
    assert len(proxmox.history(store)) >= 1


def test_collect_raises_when_the_exporter_is_down(store, monkeypatch):
    proxmox.ensure_tables(store)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(502)

    monkeypatch.setattr(proxmox.httpx, "AsyncClient",
                        lambda **kw: REAL_CLIENT(transport=httpx.MockTransport(handler), **kw))

    with pytest.raises(httpx.HTTPStatusError):
        asyncio.run(proxmox.collect(CFG, store))


def test_history_averages_ten_minutes_and_forgets_after_a_day(store):
    proxmox.ensure_tables(store)
    now = datetime(2026, 11, 29, 12, 0, tzinfo=UTC)
    proxmox.put_sample(store, now - timedelta(hours=25), 99, 99, 99, 99)
    proxmox.put_sample(store, now - timedelta(minutes=9), 10, 20, 40, 80)
    proxmox.put_sample(store, now - timedelta(minutes=8), 30, 40, None, 81)
    proxmox.put_sample(store, now, 5, 50, 45, None)

    points = proxmox.history(store, now)

    assert [(p.cpu, p.ram, p.temp, p.battery) for p in points] == [
        (20.0, 30.0, 40.0, 80.5), (5.0, 50.0, 45.0, None),
    ]


def test_api_serves_503_until_read_then_the_payload(store):
    from app import main

    proxmox.ensure_tables(store)
    # No `with`: the lifespan would start the scheduler and hit real sources.
    main.app.state.store = store
    main.app.state.config = {}
    client = TestClient(main.app)

    assert client.get("/api/proxmox").status_code == 503
    assert client.get("/api/proxmox/history").json() == []
    store.put_cache(proxmox.CACHE_KEY, {"host": "pve", "stale": False})
    assert client.get("/api/proxmox").json()["host"] == "pve"
