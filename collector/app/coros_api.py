"""COROS in Settings, Running (plan.md M28): connect with a sign-in code, see the state,
look for new runs now, or disconnect. Connecting and disconnecting are writes, so they go
through the same-origin check. No token or code to COROS's page ever leaves the hub except the
code the owner types in there.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request

from .security import same_origin_json
from .sources import coros

router = APIRouter(prefix="/api/coros")
write = [Depends(same_origin_json)]


@router.get("")
async def state(request: Request) -> dict[str, Any]:
    """The state; while a code waits, also asks COROS once whether the owner signed in."""
    store = request.app.state.store
    await coros.check_sign_in(store)
    return coros.status(store)


@router.post("/connect", dependencies=write)
async def connect(request: Request) -> dict[str, Any]:
    try:
        return await coros.connect(request.app.state.store)
    except coros.CorosError as exc:
        raise HTTPException(502, str(exc)) from None


@router.post("/check", dependencies=write)
async def check(request: Request) -> dict[str, Any]:
    """Looks for new runs now instead of at the next quarter hour."""
    counts = await coros.poll(request.app.state.config, request.app.state.store)
    return counts | {"status": coros.status(request.app.state.store)}


@router.post("/disconnect", dependencies=write)
def disconnect(request: Request) -> dict[str, Any]:
    coros.disconnect(request.app.state.store)
    return coros.status(request.app.state.store)
