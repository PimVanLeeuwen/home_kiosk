"""`/api/sleep`: the Sleep page's nights (sleep.py). Read-only."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Request

from . import config, sleep

router = APIRouter(prefix="/api/sleep")


@router.get("")
def nights(request: Request) -> dict[str, Any]:
    now = datetime.now(UTC)
    today = now.astimezone(config.zone(request.app.state.config)).date()
    return sleep.view(request.app.state.store, today, now)
