"""FastAPI app exposing the four dashboard endpoints.

No auth — LAN only, per docs/kiosk-build-spec.md §11. Endpoints never raise on a source failure:
they serve the last-good cached payload, flagged stale. The only non-200 case is
a cold start with nothing cached yet, which the frontend renders with its
"collector unreachable" fallback.
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from typing import Any

from apscheduler.triggers.interval import IntervalTrigger
from fastapi import Depends, FastAPI
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, HttpUrl

from . import (
    ai,
    ai_api,
    ask_api,
    briefing,
    config,
    coros_api,
    desk_api,
    desk_boards,
    desk_headlines,
    documents_api,
    episode_replace,
    exposure_api,
    games,
    games_api,
    inbox,
    inbox_api,
    invoices,
    invoices_api,
    lights_api,
    logbuffer,
    mcp_server,
    media_api,
    music_api,
    reminders,
    reminders_api,
    restore_request,
    runs_api,
    scheduler,
    settings_api,
    sleep_api,
    todos,
    todos_api,
    weather_api,
    widget_api,
)
from .alerts import api as alerts_api
from .alerts import bot as alert_bot
from .alerts import core as alerts_core
from .alerts import rules as alert_rules
from .models import ContainerUpdate
from .news import api as news_api
from .news import headlines
from .news import store as news_store
from .portfolio import api as portfolio_api
from .portfolio import degiro_import
from .recipes import api as recipes_api
from .recipes import store as recipes_store
from .security import KnownHosts, hub_names, same_origin_json
from .sources import (
    adguard,
    agenda,
    air,
    apple,
    apple_tv,
    birthdays,
    container_stats,
    countdown,
    exposure,
    feeds,
    github_mirror,
    hue,
    incoming,
    laundry,
    media_overview,
    media_status,
    music,
    my_sites,
    ns,
    outside_services,
    photo,
    proxmox,
    readeck,
    runs,
    spotify,
    tailscale,
    ups,
)
from .sources import nas as nas_source
from .sources import services as service_catalog
from .store import Store

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger(__name__)
# A copy of the log in memory for the MCP hub_logs tool (plan.md M34).
logbuffer.install()
# httpx logs every request URL at INFO, and SABnzbd only takes its API key as a
# query parameter: keep URLs out of the container log (Dozzle shows it to the LAN).
logging.getLogger("httpx").setLevel(logging.WARNING)

CACHE_KEYS = {
    "portfolio": "portfolio",
    "spotlight": "spotlight",
    "news": "news",
    "nas": "nas",
}


@asynccontextmanager
async def lifespan(app: FastAPI):
    config_path = config.resolve()
    app.state.config = config.load(config_path)
    log.info("config from %s", config_path.name)
    app.state.store = Store(app.state.config.get("database", "./data/collector.db"))
    log.info(service_catalog.prepare(app.state.store, app.state.config))
    alerts_core.ensure_tables(app.state.store)
    alert_rules.ensure_tables(app.state.store)
    news_store.ensure_tables(app.state.store)
    degiro_import.ensure_tables(app.state.store)
    ups.ensure_tables(app.state.store)
    proxmox.ensure_tables(app.state.store)
    my_sites.ensure_tables(app.state.store)
    agenda.ensure_tables(app.state.store)
    reminders.ensure_tables(app.state.store)
    todos.ensure_tables(app.state.store)
    invoices.ensure_tables(app.state.store)
    episode_replace.ensure_tables(app.state.store)
    inbox.ensure_tables(app.state.store)
    games.ensure_tables(app.state.store)
    desk_boards.ensure_tables(app.state.store)
    desk_headlines.ensure_tables(app.state.store)
    apple.ensure_tables(app.state.store)
    laundry.ensure_tables(app.state.store)
    air.ensure_tables(app.state.store)
    ai.ensure_tables(app.state.store)
    spotify.ensure_tables(app.state.store)
    recipes_store.ensure_tables(app.state.store)
    # Renamed runs that came in twice before the hub knew about them (2026-11-16).
    if dropped := runs.drop_copies(app.state.store):
        log.info("runs: dropped %d second workouts of renamed runs", dropped)
    # Energy that came in as kJ was kept as kcal before 2026-11-16.
    if converted := runs.fix_kilojoules(app.state.store):
        log.info("runs: converted the energy of %d runs from kJ to kcal", converted)
    # A favourite can wake the living room Apple TV and open Spotify on it.
    music.wake = apple_tv.wake_spotify
    if news_store.seed(app.state.store, app.state.config):
        log.info("feed list seeded from config.yaml")

    # Unset ${VAR} references expand to "", which would otherwise only surface
    # as a failed save long after startup.
    if not (app.state.config.get("readeck") or {}).get("api_token"):
        log.warning("READECK_TOKEN is not set — tap-to-save will fail until it is")

    app.state.scheduler = scheduler.build(app.state.config, app.state.store)
    app.state.scheduler.start()
    # Populate the cache immediately rather than leaving the screen blank for a
    # full interval after a restart.
    # Only the refreshes: a timed job like the portfolio report keeps its schedule.
    for job in app.state.scheduler.get_jobs():
        if isinstance(job.trigger, IntervalTrigger):
            job.modify(next_run_time=datetime.now(UTC))

    # Telegram commands: long polling in the background (off without a token).
    bot_task = asyncio.create_task(alert_bot.run(app.state.store, app.state.config))
    # The Hue Bridge's event stream keeps the lights live between full reads.
    tasks = [bot_task]
    if hue.settings(app.state.config)["enabled"]:
        tasks.append(asyncio.create_task(hue.listen(app.state.config, app.state.store)))

    try:
        # The MCP endpoint answers only while its session managers run.
        async with house.session_manager.run(), house_writes.session_manager.run():
            yield
    finally:
        for task in tasks:
            task.cancel()
        app.state.scheduler.shutdown(wait=False)


app = FastAPI(title="Desk Dashboard Collector", version="0.1.0", lifespan=lifespan)

# No CORS: the hub, the kiosk and the Vite dev server all reach the API on the
# same origin. Allowing any origin would let other websites call the write
# endpoints; see security.py.
# And only to the hub's own names (DNS rebinding, see security.py). Read while
# requests come in: config and store exist once the lifespan has started.
app.add_middleware(KnownHosts, names=lambda: hub_names(
    getattr(app.state, "config", {}), getattr(app.state, "store", None)))
app.include_router(settings_api.router)
app.include_router(exposure_api.router)
app.include_router(lights_api.router)
app.include_router(documents_api.router)
app.include_router(ai_api.router)
app.include_router(ask_api.router)
app.include_router(music_api.router)
app.include_router(weather_api.router)
app.include_router(runs_api.router)
app.include_router(coros_api.router)
app.include_router(desk_api.router)
app.include_router(alerts_api.router)
app.include_router(news_api.router)
app.include_router(portfolio_api.router)
app.include_router(recipes_api.router)
app.include_router(reminders_api.router)
app.include_router(todos_api.router)
app.include_router(invoices_api.router)
app.include_router(media_api.router)
app.include_router(inbox_api.router)
app.include_router(games_api.router)
app.include_router(widget_api.router)
app.include_router(sleep_api.router)

# Claude asks the house here (plan.md M33): the read-only tools, and with the write token
# (MCP_WRITE_TOKEN) also the ones that change something.
def _scheduler() -> Any:
    return getattr(app.state, "scheduler", None)


house = mcp_server.build(lambda: app.state.store, lambda: app.state.config)
house_writes = mcp_server.build(lambda: app.state.store, lambda: app.state.config, writes=True,
                                sched=_scheduler)
# The Ask page (plan.md M35) calls the same tools in-process.
app.state.mcp_read, app.state.mcp_write = house, house_writes
app.add_route(mcp_server.PATH,
              mcp_server.http_endpoint(house, house_writes,
                                       lambda: mcp_server.write_token(app.state.config)),
              methods=["GET", "POST", "DELETE"], include_in_schema=False)


def _serve(key: str) -> Any:
    payload = app.state.store.get_cache(key)
    if payload is None:
        return JSONResponse(
            status_code=503,
            content={"detail": f"no {key} data collected yet"},
        )
    return payload


@app.get("/health")
@app.get("/api/health")
def health() -> dict[str, str]:
    """Liveness probe.

    Also exposed under /api so the dashboard can reach it through Caddy's
    `/api/*` proxy rule. The frontend needs a signal that distinguishes "the
    collector is down" from "something answered" — a 404 from a static server or
    a 502 from the proxy are both HTTP responses, so status codes alone cannot
    tell the two apart.
    """
    return {"status": "ok"}


@app.get("/api/portfolio")
def portfolio() -> Any:
    return _serve(CACHE_KEYS["portfolio"])


@app.get("/api/spotlight")
def spotlight() -> Any:
    return _serve(CACHE_KEYS["spotlight"])


@app.get("/api/news")
def news() -> Any:
    return _serve(CACHE_KEYS["news"])


@app.get("/api/news/headlines")
def news_headlines() -> Any:
    """The newest story of each group, the lead first (the Headlines screen)."""
    return _serve(headlines.CACHE_KEY)


@app.get("/api/news/full")
def news_full() -> Any:
    """Everything the feeds returned, newest first — for reading on a phone.

    The kiosk view shows a handful of interleaved headlines per group, which is
    right on a screen you glance at and far too thin to read. Written by the
    same job from the same fetch, so this costs no extra requests.
    """
    return _serve(feeds.FULL_CACHE_KEY)


@app.get("/api/nas")
def nas() -> Any:
    return _serve(CACHE_KEYS["nas"])


@app.get("/api/hosts")
def hosts() -> Any:
    return _serve("hosts")


@app.get("/api/air")
def air_status() -> Any:
    """The living room's air from the Matter sensor (sources/air.py)."""
    return _serve(air.CACHE_KEY)


@app.get("/api/briefing")
def morning_briefing() -> Any:
    """Today's morning digest (app/briefing.py); the panel and Home show it until `until`."""
    return _serve(briefing.CACHE_KEY)


@app.get("/api/dns")
def dns_status() -> Any:
    """AdGuard Home's last 24 hours: counts and the most-blocked domain (sources/adguard.py)."""
    return _serve(adguard.CACHE_KEY)


@app.get("/api/laundry")
def laundry_status() -> Any:
    """The washer and dryer: running, done, paused or with an error."""
    return _serve(laundry.CACHE_KEY)


@app.get("/api/apple")
def apple_devices() -> Any:
    """The Apple TVs and HomePods per room: online, Thread and what plays."""
    return _serve(apple.CACHE_KEY)


@app.get("/api/apple/artwork/{room}")
def apple_artwork(room: str) -> Response:
    """The stored artwork of what plays in a room; nothing is fetched here."""
    data = apple.artwork(app.state.store, room)
    if not data:
        return JSONResponse(status_code=404, content={"detail": "No artwork."})
    return Response(data, media_type="image/webp", headers={
        "Cache-Control": "private, max-age=300", "X-Content-Type-Options": "nosniff"})


@app.get("/api/calendar")
def calendar_today() -> Any:
    """Today's events from the calendars switched on in Settings."""
    return _serve(agenda.CACHE_KEY)


@app.get("/api/birthdays")
def birthdays_ahead() -> Any:
    """The contacts' birthdays from today to a week on, nearest first (plan.md M32)."""
    upcoming = birthdays.serve(app.state.config, app.state.store)
    if upcoming is None:
        return JSONResponse(status_code=503, content={"detail": "no birthdays data collected yet"})
    return upcoming


@app.get("/api/countdown")
def countdowns() -> Any:
    """The next events marked "⏳" or "#countdown" in their title, nearest first (plan.md M27)."""
    return _serve(countdown.CACHE_KEY)


@app.get("/api/photo")
def photo_of_the_day() -> Any:
    """Today's "on this day" picture from Immich: when it was taken and who is in it."""
    payload = app.state.store.get_cache(photo.CACHE_KEY)
    if payload is None:  # Immich off, or never read since it was set up: no photo, not an error
        enabled = photo.settings(app.state.config)["enabled"]
        return photo.Photo(as_of=datetime.now(UTC), stale=enabled,
                           asset=None, taken=None, years=None)
    return payload


@app.get("/api/photo/picture")
def photo_picture() -> Response:
    """The photo of the day itself, the preview the hub keeps in memory; nothing is fetched here."""
    data = photo.KEPT.picture
    if not data:
        return JSONResponse(status_code=404, content={"detail": "No photo today."})
    kind = "image/webp" if data[:4] == b"RIFF" and data[8:12] == b"WEBP" else "image/jpeg"
    return Response(data, media_type=kind, headers={
        "Cache-Control": "private, max-age=3600", "X-Content-Type-Options": "nosniff"})


@app.get("/api/sites")
def sites() -> Any:
    """The owner's websites: up now and 30 days of uptime, from Uptime Kuma."""
    return _serve(my_sites.CACHE_KEY)


@app.get("/api/media")
def media() -> Any:
    """Downloads, missing episodes and what airs next, from Sonarr and Radarr."""
    return _serve(media_status.CACHE_KEY)


@app.get("/api/media/overview")
def media_overview_status() -> Any:
    """Who watched how much, the library and requests, from Tracearr and Jellyseerr."""
    return _serve(media_overview.CACHE_KEY)


@app.get("/api/media/posters/{source}/{item_id}")
async def media_poster(source: str, item_id: int) -> Response:
    """A poster of an item in the current Media answer, through the hub."""
    try:
        data, kind = await media_status.poster(app.state.config, app.state.store, source, item_id)
    except LookupError:
        return JSONResponse(status_code=404, content={"detail": "No such poster."})
    except Exception as exc:
        log.warning("media poster failed: %s", type(exc).__name__)
        return JSONResponse(status_code=502, content={"detail": "The poster could not be loaded."})
    return Response(data, media_type=kind, headers={"Cache-Control": "private, max-age=86400"})


@app.get("/api/train")
def train() -> Any:
    """The morning train on train days (Settings, Train); 503 until the first check."""
    return _serve(ns.CACHE_KEY)


@app.get("/api/tailnet")
def tailnet() -> Any:
    return _serve(tailscale.TAILNET_CACHE_KEY)


@app.get("/api/containers")
def containers() -> Any:
    return _serve("containers")


@app.get("/api/nas/history")
def nas_history() -> Any:
    """CPU, memory, temperature and network over the last 24 hours."""
    since = datetime.now(UTC) - timedelta(hours=24)
    return nas_source.history(app.state.store.recent_nas_samples(since))


@app.get("/api/proxmox")
def proxmox_status() -> Any:
    """The Proxmox host, the second server: 503 until it is set up and read once."""
    return _serve(proxmox.CACHE_KEY)


@app.get("/api/proxmox/history")
def proxmox_history() -> Any:
    """The Proxmox host's CPU, memory, temperature and battery over the last 24 hours."""
    return proxmox.history(app.state.store)


@app.get("/api/github-mirror")
def github_mirror_status() -> Any:
    return github_mirror.current(app.state.config, app.state.store)


@app.get("/api/incoming-backups")
def incoming_backups() -> Any:
    """Backups other machines push to this NAS (config.yaml's incoming_backups)."""
    return _serve(incoming.CACHE_KEY)


@app.get("/api/backups")
def backups() -> Any:
    return _serve("backups")


@app.get("/api/exposure")
def exposure_audit() -> Any:
    return _serve(exposure.CACHE_KEY)


@app.get("/api/outside-services")
def outside_services_status() -> Any:
    return _serve(outside_services.CACHE_KEY)


@app.get("/api/ups")
def ups_status() -> Any:
    return _serve(ups.CACHE_KEY)


@app.get("/api/database-dumps")
def database_dumps() -> Any:
    return _serve("dumps")


@app.get("/api/backups/restore-check")
def restore_check_state() -> Any:
    """Whether a restore check is asked for or running on the NAS now."""
    return restore_request.state(app.state.store.path.parent)


@app.post("/api/backups/restore-check", status_code=202, dependencies=[Depends(same_origin_json)])
def restore_check_now() -> Any:
    """Asks the NAS for a restore check; it starts it within 5 minutes (restore_request.py)."""
    checks = (app.state.store.get_cache("dumps") or {}).get("restore_checks") or []
    try:
        return restore_request.request(app.state.store.path.parent, checks, datetime.now(UTC))
    except restore_request.NotNow as exc:
        return JSONResponse(status_code=409, content={"detail": str(exc)})


@app.get("/api/docker")
def docker_overview() -> Any:
    return _serve("docker")


@app.get("/api/docker/sparklines")
def docker_sparklines() -> Any:
    since = datetime.now(UTC) - timedelta(hours=24)
    return container_stats.sparklines(app.state.store.all_container_samples(since))


@app.get("/api/docker/history/{name}")
def docker_history(name: str) -> Any:
    """One container's CPU and memory over the last 24 hours, in 10-minute buckets."""
    since = datetime.now(UTC) - timedelta(hours=24)
    return container_stats.history(app.state.store.container_samples(name, since))


@app.get("/api/docker/updates")
def docker_updates() -> Any:
    """Image updates noticed so far, newest first."""
    return [
        ContainerUpdate(
            at=r["ts"], name=r["name"], image=r["image"],
            old_image_id=r["old_image_id"], new_image_id=r["new_image_id"],
        )
        for r in app.state.store.container_updates()
    ]


@app.get("/api/repos")
def repos() -> Any:
    return _serve("repos")


@app.get("/api/services")
def services() -> Any:
    """The service catalog with a status per service. Always 200: the catalog
    is local, and without a container list every status reads "unknown"."""
    store = app.state.store
    return service_catalog.build(
        store.list_services(), store.get_cache("containers"), store.get_cache("widgets")
    )


class SaveRequest(BaseModel):
    url: HttpUrl
    title: str | None = None


@app.post("/api/save", dependencies=[Depends(same_origin_json)])
async def save(req: SaveRequest) -> Any:
    """Queue an article in Readeck.

    Errors are returned as 502 with a short human message: the screen shows it
    verbatim, so it has to read as a sentence rather than a stack trace.
    """
    try:
        bookmark_id = await readeck.save(app.state.config, str(req.url), req.title)
    except readeck.SaveError as exc:
        return JSONResponse(status_code=502, content={"detail": str(exc)})
    return {"saved": True, "bookmark_id": bookmark_id}
