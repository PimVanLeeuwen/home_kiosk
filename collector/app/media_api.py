"""The Media page's library side (plan.md M41): the episodes in the library and replacing a
wrong one. Reads come from the cache the scheduler fills (`media_library`) or straight from
Sonarr for the picker; Replace is a write, behind the same-origin check.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import JSONResponse

from . import episode_replace
from .security import same_origin_json
from .sources import media_library
from .sources.widgets import describe

log = logging.getLogger(__name__)

router = APIRouter(prefix="/api/media")
write = [Depends(same_origin_json)]


@router.get("/library")
def library(request: Request) -> Any:
    """Recently added episodes and the series with files, from the last refresh."""
    payload = request.app.state.store.get_cache(media_library.CACHE_KEY)
    if payload is None:
        return JSONResponse(status_code=503,
                            content={"detail": "no media_library data collected yet"})
    return payload


@router.get("/library/series/{series_id}/seasons/{season}")
async def season(series_id: int, season: int, request: Request) -> Any:
    """The picker's episodes with a file, straight from Sonarr."""
    try:
        found = await media_library.episodes(request.app.state.config, request.app.state.store,
                                             series_id, season)
    except LookupError as exc:
        raise HTTPException(503, "Sonarr is not set up in the hub.") from exc
    except httpx.HTTPError as exc:
        raise HTTPException(502, f"Sonarr did not answer: {describe(exc)}.") from exc
    return {"as_of": datetime.now(UTC), "stale": False, "episodes": found}


@router.get("/episodes/{episode_id}")
async def candidate(episode_id: int, request: Request) -> episode_replace.Candidate:
    """What Replace would do: the episode, its release and whether it can be blocklisted."""
    try:
        return await episode_replace.preview(request.app.state.config,
                                             request.app.state.store, episode_id)
    except episode_replace.ReplaceError as exc:
        raise HTTPException(exc.status, str(exc)) from exc


async def _refresh_library(cfg: dict[str, Any], store: Any) -> None:
    try:
        store.put_cache(media_library.CACHE_KEY,
                        (await media_library.collect(cfg, store)).model_dump(mode="json"))
    except Exception as exc:  # the scheduler's next round tries again
        log.warning("media library refresh after a replace failed: %s", type(exc).__name__)


@router.post("/episodes/{episode_id}/replace", dependencies=write)
async def replace(episode_id: int, request: Request,
                  tasks: BackgroundTasks) -> episode_replace.Replacement:
    """Deletes the file, blocklists its release and searches again."""
    cfg, store = request.app.state.config, request.app.state.store
    try:
        made = await episode_replace.replace(cfg, store, episode_id)
    except episode_replace.ReplaceError as exc:
        raise HTTPException(exc.status, str(exc)) from exc
    tasks.add_task(_refresh_library, cfg, store)  # so Recently added drops the old file
    return made


@router.get("/replacements")
def replacements(request: Request) -> dict[str, Any]:
    """Open replacements and those finished in the last day, newest first."""
    return {"as_of": datetime.now(UTC), "stale": False,
            "replacements": episode_replace.replacements(request.app.state.store)}
