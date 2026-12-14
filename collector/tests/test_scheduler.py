from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta

from apscheduler.triggers.interval import IntervalTrigger
from pydantic import BaseModel

from app import scheduler


class Payload(BaseModel):
    as_of: str
    stale: bool = False


def test_run_caches_a_successful_result(store):
    async def job():
        return Payload(as_of="2026-09-30T12:00:00Z")

    asyncio.run(scheduler._run(store, "nas", job))

    assert store.get_cache("nas") == {"as_of": "2026-09-30T12:00:00Z", "stale": False}


def test_failed_run_keeps_last_good_payload_flagged_stale(store):
    store.put_cache("nas", {"as_of": "2026-09-30T12:00:00Z", "stale": False})

    async def job():
        raise RuntimeError("node_exporter down")

    asyncio.run(scheduler._run(store, "nas", job))

    # as_of stays at the last good fetch, so the screen can say how old it is.
    assert store.get_cache("nas") == {"as_of": "2026-09-30T12:00:00Z", "stale": True}


def test_failed_run_with_nothing_cached_stays_empty(store):
    async def job():
        raise RuntimeError("down")

    asyncio.run(scheduler._run(store, "nas", job))

    assert store.get_cache("nas") is None


def mirror_cfg(mirror: bool) -> dict:
    return {"timezone": "Europe/Amsterdam", "nas": {"docker_socket": "/nope"},
            "github": {"owners": [{"login": "PimVanLeeuwen", "mirror": mirror}],
                       "mirror": {"at": "02:00"}}}


def test_the_github_mirror_runs_nightly_and_catches_up_after_startup(store):
    sched = scheduler.build(mirror_cfg(True), store)
    job = sched.get_job("github-mirror")

    assert "hour='2'" in str(job.trigger) and "minute='0'" in str(job.trigger)
    # Never run yet: it is overdue, so a run comes right after startup. (A job
    # added before start only has a next_run_time when one was given.)
    assert job.next_run_time is not None

    store.put_cache("github_mirror", {"next_due": "2999-01-01T00:00:00+00:00"})
    later = scheduler.build(mirror_cfg(True), store).get_job("github-mirror")
    assert not hasattr(later, "next_run_time")

    assert scheduler.build(mirror_cfg(False), store).get_job("github-mirror") is None


def test_the_status_pages_are_read_only_when_services_are_listed(store):
    base = {"timezone": "Europe/Amsterdam", "nas": {"docker_socket": "/nope"}}
    listed = {**base, "outside_services": [{"key": "github", "url": "https://gh"}]}

    assert scheduler.build(listed, store).get_job("outside-services") is not None
    assert scheduler.build(base, store).get_job("outside-services") is None


def started_jobs(cfg, store):
    """The jobs as the running scheduler holds them, with its defaults applied."""
    async def start():
        sched = scheduler.build(cfg, store)
        sched.start(paused=True)
        try:
            return sched.get_jobs()
        finally:
            sched.shutdown(wait=False)

    return asyncio.run(start())


def test_every_job_runs_one_at_a_time_and_folds_missed_runs(store):
    jobs = started_jobs(mirror_cfg(True), store)

    assert len(jobs) > 10
    assert all(job.max_instances == 1 and job.coalesce for job in jobs)


def test_interval_refreshes_wait_for_the_startup_run(store):
    # main.py runs every interval job once at startup; until then the refreshes are paused.
    jobs = started_jobs(mirror_cfg(True), store)
    running = {job.id for job in jobs
               if isinstance(job.trigger, IntervalTrigger) and job.next_run_time}

    assert running == {"alert-rules", "reminders", "todos", "alert-digest", "invoice-filing",
                       "episode-replace", "coros", "coros-sign-in"}
    assert next(job for job in jobs if job.id == "nas").args[1] == "nas"


def test_the_scheduler_keeps_the_configured_time_zone(store):
    assert str(scheduler.build(mirror_cfg(False), store).timezone) == "Europe/Amsterdam"
    assert str(scheduler.build({"nas": {"docker_socket": "/nope"}}, store).timezone) == \
        "Europe/Amsterdam"


def test_the_photo_of_the_day_is_read_at_startup_and_each_morning(store, monkeypatch):
    # The picture is kept in memory only, so a restart needs a read straight away.
    monkeypatch.setattr(scheduler.photo, "settings", lambda cfg: {"enabled": True})
    job = next(job for job in started_jobs(mirror_cfg(False), store) if job.id == "photo")

    assert "hour='6'" in str(job.trigger) and "minute='5'" in str(job.trigger)
    assert job.next_run_time is not None
    assert job.next_run_time - datetime.now(UTC) < timedelta(minutes=1)
