"""`/api/widget/*`: read-only JSON for the Claude app's Home Screen widgets (phone_widgets.py).

GET only and no key: the widget runtime cannot send one, and the hub's reads are open to
the tailnet already ("the network is the boundary", 2026-11-16). Reached over HTTPS at
the hub's ts.net address, which tailscale serve keeps inside the tailnet.

Always a 200 with `updatedAt` and `stale`: before the hub has anything, or should a
payload not fit, the answer is stale and empty instead of an error, so a widget keeps
drawing.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Request

from . import config, phone_widgets, running, sleep
from .news import headlines
from .security import host_name
from .sources import runs

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/widget")

# The hub's pages a widget's tap opens (web/src/lib/paths.ts).
PAGES = {"running": "/now/running", "sleep": "/now/sleep", "news": "/read/news",
         "portfolio": "/money/portfolio"}


def origin(request: Request) -> str:
    """The address the widget used, for absolute links and pictures. The ts.net name is
    always HTTPS (tailscale serve), though Caddy reaches the collector over plain HTTP."""
    host = request.headers.get("x-forwarded-host") or request.headers.get("host") or ""
    scheme = "https" if host_name(host).endswith(".ts.net") else request.url.scheme
    return f"{scheme}://{host}" if host else ""


def _safe(name: str, build: Callable[[], dict[str, Any]],
          fallback: Callable[[], dict[str, Any]]) -> dict[str, Any]:
    try:
        return build()
    except Exception:
        log.exception("widget %s: could not build the answer", name)
        return fallback()


@router.get("/running")
def running_widget(request: Request) -> dict[str, Any]:
    store, cfg = request.app.state.store, request.app.state.config
    zone = config.zone(cfg)
    link = origin(request) + PAGES["running"]

    def build() -> dict[str, Any]:
        now = datetime.now(UTC)
        today = now.astimezone(zone).date()
        overview = running.overview(store, zone, now)
        # A day either side of the local year, as runs are kept in UTC.
        start = datetime(today.year, 1, 1, tzinfo=zone) - timedelta(days=1)
        starts = [r["start"] for r in runs.since(store, start.astimezone(UTC).isoformat())]
        return phone_widgets.running(overview, starts, zone, today, link)

    return _safe("running", build, lambda: phone_widgets.empty(url=link))


@router.get("/headlines")
def headlines_widget(request: Request) -> dict[str, Any]:
    base = origin(request)
    link = base + PAGES["news"]
    cached = request.app.state.store.get_cache(headlines.CACHE_KEY)
    return _safe("headlines", lambda: phone_widgets.headlines(cached, base, link),
                 lambda: phone_widgets.empty(items=[], url=link))


@router.get("/portfolio")
def portfolio_widget(request: Request) -> dict[str, Any]:
    link = origin(request) + PAGES["portfolio"]
    cached = request.app.state.store.get_cache("portfolio")
    return _safe("portfolio", lambda: phone_widgets.portfolio(cached, link),
                 lambda: phone_widgets.empty(change=None, history=[], holdings=[], movers=[],
                                             url=link))


@router.get("/spotlight")
def spotlight_widget(request: Request) -> dict[str, Any]:
    link = origin(request) + PAGES["portfolio"]
    cached = request.app.state.store.get_cache("spotlight")
    return _safe("spotlight", lambda: phone_widgets.spotlight(cached, link),
                 lambda: phone_widgets.empty(symbol=None, history=[], url=link))


@router.get("/sleep")
def sleep_widget(request: Request) -> dict[str, Any]:
    store, zone = request.app.state.store, config.zone(request.app.state.config)
    link = origin(request) + PAGES["sleep"]

    def build() -> dict[str, Any]:
        now = datetime.now(UTC)
        view = sleep.view(store, now.astimezone(zone).date(), now)
        return phone_widgets.sleep(view, zone, link)

    return _safe("sleep", build, lambda: phone_widgets.empty(lastNight=None, nights=[], url=link))
