"""The Inbox page's side of the hub (plan.md M39): list, submit, show a file and drop an item.
Writes go through the same-origin check and are JSON, so a file comes as base64. Also serves
the files of Paperless documents tagged "Quick reference" (quick_reference.py), and only those.
"""

from __future__ import annotations

import logging
from typing import Any

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, Response
from pydantic import ValidationError

from . import inbox, paperless, quick_reference
from .security import same_origin_json

log = logging.getLogger(__name__)

router = APIRouter(prefix="/api/inbox")


def small_enough(request: Request) -> None:
    """Refuses a body larger than the biggest item before it is read (FastAPI reads a
    declared body before the dependencies run, so `submit` reads its own)."""
    length = request.headers.get("content-length")
    if length is None:
        raise HTTPException(411, "Send the length of the body.")
    try:
        size = int(length)
    except ValueError:
        raise HTTPException(400, "A broken Content-Length.") from None
    if size > inbox.MAX_BODY:
        raise HTTPException(413, f"At most {inbox.MAX_BYTES // (1024 * 1024)} MB in one item.")


@router.get("")
def overview(request: Request) -> dict[str, Any]:
    return inbox.overview(request.app.state.store)


@router.post("", dependencies=[Depends(same_origin_json), Depends(small_enough)])
async def submit(request: Request) -> dict[str, Any]:
    store = request.app.state.store
    if inbox.count(store) >= inbox.MAX_WAITING:
        raise HTTPException(422, f"At most {inbox.MAX_WAITING} items wait; file some first.")
    body = await request.body()
    if len(body) > inbox.MAX_BODY:  # a body longer than its Content-Length said
        raise HTTPException(413, f"At most {inbox.MAX_BYTES // (1024 * 1024)} MB in one item.")
    try:
        sent = inbox.Submit.model_validate_json(body)
        uploads = inbox.read_files(sent.files)
    except ValidationError as e:
        raise HTTPException(422, _first_problem(e)) from None
    except inbox.Refused as e:
        raise HTTPException(422, str(e)) from None
    item_id = await run_in_threadpool(inbox.add, store, sent.note, uploads)
    return inbox.overview(store) | {"added": item_id}


def _first_problem(e: ValidationError) -> str:
    """The first thing wrong, in words for the page (without the bytes it was sent)."""
    first = e.errors(include_input=False)[0]
    where = ".".join(str(p) for p in first["loc"])
    message = first["msg"].removeprefix("Value error, ")
    return message if not where else f"{where}: {message}"


@router.get("/{item_id}/files/{n}")
def show_file(item_id: int, n: int, request: Request) -> FileResponse:
    found = inbox.file(request.app.state.store, item_id, n)
    if found is None:
        raise HTTPException(404, "No such file.")
    path, kind, name = found
    # Shown in the page (a picture, a PDF in its own tab); the type is the one the hub read.
    return FileResponse(path, media_type=kind, filename=name, content_disposition_type="inline",
                        headers={"X-Content-Type-Options": "nosniff",
                                 "Cache-Control": "private, max-age=3600"})


@router.get("/quick-reference/{document_id}")
async def quick_reference_file(document_id: int, request: Request) -> Response:
    conn = paperless.connection(request.app.state.config, request.app.state.store)
    if conn is None:
        raise HTTPException(503, "The hub has no Paperless.")
    try:
        async with paperless.client() as http:
            found = await quick_reference.download(http, conn, document_id)
    except quick_reference.NotServed:
        raise HTTPException(404, "No such quick-reference document.") from None
    except (paperless.PaperlessError, httpx.HTTPError) as exc:
        # The class only: the request carries the key.
        log.warning("quick-reference download failed: %s", type(exc).__name__)
        raise HTTPException(502, "Paperless did not hand over the file.") from None
    return Response(found.data, media_type=found.content_type, headers={
        "Content-Disposition": f'attachment; filename="{found.name}"',
        "X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"})


@router.delete("/{item_id}", dependencies=[Depends(same_origin_json)])
def drop(item_id: int, request: Request) -> dict[str, Any]:
    store = request.app.state.store
    if not inbox.remove(store, item_id):
        raise HTTPException(404, "No such item.")
    return inbox.overview(store)
