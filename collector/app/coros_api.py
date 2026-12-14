"""COROS in Settings, Running (plan.md M28): connect through COROS's own login, see the state,
look for new runs now, or disconnect. Connecting and disconnecting are writes, so they go
through the same-origin check; the callback is where COROS sends the browser back, with a code
that only counts with the hub's own PKCE verifier and state.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse

from .security import same_origin_json
from .sources import coros

log = logging.getLogger(__name__)

router = APIRouter(prefix="/api/coros")
write = [Depends(same_origin_json)]


BACK = "/settings/running?coros={}"


@router.get("")
def state(request: Request) -> dict[str, Any]:
    return coros.status(request.app.state.store)


@router.post("/connect", dependencies=write)
async def connect(request: Request) -> dict[str, str]:
    """Where to send the browser: COROS's login, which comes back to /callback on the address
    Connect was pressed on (the Origin, which the same-origin check matched to the Host)."""
    origin = request.headers.get("origin")
    if not origin:
        raise HTTPException(400, "Connect from the hub's Settings page.")
    try:
        return {"url": await coros.connect(request.app.state.store, origin)}
    except coros.CorosError as exc:
        raise HTTPException(502, str(exc)) from None


@router.get("/callback")
async def callback(request: Request, code: str = "", state: str = "",
                   error: str = "") -> RedirectResponse:
    store = request.app.state.store
    if error or not code:
        coros.cancelled(store, error)
        return RedirectResponse(BACK.format("cancelled"), status_code=302)
    try:
        await coros.finish(store, code, state)
    except coros.CorosError as exc:
        log.warning("coros: %s", exc)
        return RedirectResponse(BACK.format("failed"), status_code=302)
    return RedirectResponse(BACK.format("connected"), status_code=302)


@router.post("/check", dependencies=write)
async def check(request: Request) -> dict[str, Any]:
    """Looks for new runs now instead of at the next quarter hour."""
    counts = await coros.poll(request.app.state.config, request.app.state.store)
    return counts | {"status": coros.status(request.app.state.store)}


@router.post("/disconnect", dependencies=write)
def disconnect(request: Request) -> dict[str, Any]:
    coros.disconnect(request.app.state.store)
    return coros.status(request.app.state.store)
