"""Endpoints for Games (plan.md M42): the list, a game, its manual as a PDF and as pictures.
Writes go through the same-origin check and are JSON, so the PDF comes as base64, as in the inbox.
"""

from __future__ import annotations

import asyncio
import base64
import binascii
import logging
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from pydantic import Field, ValidationError

from . import game_pages, games, inbox
from .inbox_api import first_problem, small_enough
from .security import same_origin_json

log = logging.getLogger(__name__)

router = APIRouter(prefix="/api/games")
write = [Depends(same_origin_json)]
upload = [*write, Depends(small_enough)]

_drawing = asyncio.Semaphore(2)  # pages drawn at once: a long manual must not hold the NAS


class Sent(games.GameDetails):
    manual: str | None = Field(default=None, repr=False)  # the PDF in base64


def _manual(sent: Sent) -> games.Manual | None:
    if sent.manual is None:
        return None
    try:
        data = base64.b64decode(sent.manual, validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(422, "The manual did not arrive whole.") from None
    if len(data) > inbox.MAX_BYTES:
        raise HTTPException(413, f"At most {inbox.MAX_BYTES // (1024 * 1024)} MB for a manual.")
    try:
        return game_pages.read(data)
    except game_pages.Unreadable as exc:
        raise HTTPException(422, str(exc)) from None


async def _sent(request: Request) -> tuple[games.GameDetails, games.Manual | None]:
    """The form's answer, its size checked before and after it is read."""
    body = await request.body()
    if len(body) > inbox.MAX_BODY:
        raise HTTPException(413, f"At most {inbox.MAX_BYTES // (1024 * 1024)} MB for a manual.")
    try:
        sent = Sent.model_validate_json(body)
    except ValidationError as exc:
        raise HTTPException(422, first_problem(exc)) from None
    return sent, await run_in_threadpool(_manual, sent)


def _found(request: Request, game_id: str) -> dict[str, Any]:
    game = games.get(request.app.state.store, game_id)
    if game is None:
        raise HTTPException(404, "No such game.")
    return game


@router.get("")
def overview(request: Request) -> dict[str, Any]:
    found = games.games(request.app.state.store)
    return {"as_of": datetime.now(UTC).isoformat(), "stale": False, "count": len(found),
            "games": found}


@router.post("", dependencies=upload)
async def add(request: Request) -> dict[str, Any]:
    store = request.app.state.store
    if games.count(store) >= games.MAX_GAMES:
        raise HTTPException(422, f"At most {games.MAX_GAMES} games.")
    details, manual = await _sent(request)
    return _found(request, await run_in_threadpool(games.add, store, details, manual))


@router.get("/{game_id}")
def game(game_id: str, request: Request) -> dict[str, Any]:
    return {"as_of": datetime.now(UTC).isoformat(), "stale": False,
            "game": _found(request, game_id)}


@router.put("/{game_id}", dependencies=upload)
async def change(game_id: str, request: Request) -> dict[str, Any]:
    """New details; the manual stays unless a new one comes along."""
    _found(request, game_id)
    details, manual = await _sent(request)
    await run_in_threadpool(games.change, request.app.state.store, game_id, details, manual)
    return _found(request, game_id)


@router.delete("/{game_id}", dependencies=write)
def delete(game_id: str, request: Request) -> dict[str, Any]:
    if not games.remove(request.app.state.store, game_id):
        raise HTTPException(404, "No such game.")
    return {"deleted": game_id}


def _headers(found: dict[str, Any], v: str | None) -> dict[str, str]:
    """Kept for good at an address that names the version; asked again at any other."""
    kept = v == found["manual"]["version"]
    return {"X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, max-age=31536000, immutable" if kept else "no-cache"}


@router.get("/{game_id}/manual.pdf")
def manual_pdf(game_id: str, request: Request, v: str | None = None) -> FileResponse:
    found = _found(request, game_id)
    folder = games.manual_folder(request.app.state.store, found)
    if folder is None or not (folder / "manual.pdf").is_file():
        raise HTTPException(404, "This game has no manual.")
    return FileResponse(folder / "manual.pdf", media_type=inbox.PDF,
                        filename=f"{found['name']}.pdf", content_disposition_type="inline",
                        headers=_headers(found, v))


@router.get("/{game_id}/pages/{n}/{size}")
async def page(game_id: str, n: int, size: game_pages.Size, request: Request,
               v: str | None = None) -> FileResponse:
    found = _found(request, game_id)
    folder = games.manual_folder(request.app.state.store, found)
    if folder is None or not 1 <= n <= len(found["manual"]["pages"]):
        raise HTTPException(404, "No such page.")
    shown = found["manual"]["pages"][n - 1]
    try:
        async with _drawing:
            path = await run_in_threadpool(game_pages.picture, folder,
                                           (shown["width"], shown["height"]), n, size)
    except Exception as exc:  # one page Typst cannot draw: the PDF itself still opens
        log.warning("games: page %d of %s was not drawn: %s", n, game_id, type(exc).__name__)
        raise HTTPException(404, "This page cannot be shown; open the PDF instead.") from None
    return FileResponse(path, media_type="image/webp", headers=_headers(found, v))
