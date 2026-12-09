"""The Invoices page's side of the hub (plan.md M40): list, propose, add, change, delete,
mark sent and mark paid, and the PDF. Every change goes through the same-origin check; a
change the invoice's state does not allow is a 409 with the reason.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from pydantic import BaseModel

from . import config, invoice_filing, invoice_pdf, invoices, paperless
from .security import same_origin_json

router = APIRouter(prefix="/api/invoices")
write = [Depends(same_origin_json)]


class On(BaseModel):
    """The day an invoice went out or was paid; today when left out."""
    on: date | None = None


def _today(request: Request) -> date:
    return datetime.now(UTC).astimezone(config.zone(request.app.state.config)).date()


def _overview(request: Request) -> dict[str, Any]:
    store = request.app.state.store
    conn = paperless.connection(request.app.state.config, store)
    link = (lambda document: paperless.document_link(store, conn, document)) if conn else None
    return invoices.overview(store, datetime.now(UTC), link)


def _apply(request: Request, act: Callable[[], bool]) -> dict[str, Any]:
    try:
        found = act()
    except invoices.InvoiceError as error:
        raise HTTPException(409, str(error)) from error
    if not found:
        raise HTTPException(404, "No such invoice.")
    return _overview(request)


@router.get("")
def overview(request: Request) -> dict[str, Any]:
    return _overview(request)


@router.get("/next")
def proposal(request: Request) -> invoices.Draft:
    """What New invoice starts from; saved (and numbered) only once posted back."""
    return invoices.proposal(request.app.state.store, _today(request))


@router.get("/{invoice_id}/pdf")
def pdf(invoice_id: int, request: Request, download: bool = False) -> Response:
    """The invoice as a PDF: shown in the browser, or saved with `?download=true`. Needs
    Settings, Invoices filled in, for a draft; a sent one has its own copy."""
    store = request.app.state.store
    found = invoices.get(store, invoice_id)
    if found is None:
        raise HTTPException(404, "No such invoice.")
    current = invoices.parties(store)
    if found.parties is None and not current.ready:
        raise HTTPException(409, invoices.NOT_READY)
    body = invoice_pdf.render(invoice_pdf.view(found, current))
    name = invoice_pdf.file_name(found)
    how = "attachment" if download else "inline"
    return Response(body, media_type="application/pdf",
                    headers={"Content-Disposition": f'{how}; filename="{name}"',
                             "Cache-Control": "no-store"})


@router.post("", dependencies=write)
def add(draft: invoices.Draft, request: Request) -> dict[str, Any]:
    made = invoices.add(request.app.state.store, draft)
    return _overview(request) | {"made": invoices.shown(made)}


@router.put("/{invoice_id}", dependencies=write)
def change(invoice_id: int, draft: invoices.Draft, request: Request) -> dict[str, Any]:
    return _apply(request, lambda: invoices.change(request.app.state.store, invoice_id, draft))


@router.delete("/{invoice_id}", dependencies=write)
def delete(invoice_id: int, request: Request) -> dict[str, Any]:
    return _apply(request, lambda: invoices.delete(request.app.state.store, invoice_id))


@router.post("/{invoice_id}/sent", dependencies=write)
def mark_sent(invoice_id: int, body: On, request: Request,
              background: BackgroundTasks) -> dict[str, Any]:
    """Locks the invoice; its PDF then goes to Paperless in the background (step 4)."""
    store, cfg = request.app.state.store, request.app.state.config
    day = body.on or _today(request)
    answer = _apply(request, lambda: invoices.mark_sent(store, invoice_id, day))
    background.add_task(invoice_filing.file_one, store, cfg, invoice_id)
    return answer


@router.post("/{invoice_id}/file", dependencies=write)
async def file(invoice_id: int, request: Request) -> dict[str, Any]:
    """Try again: files a sent invoice in Paperless now, waiting a little for it."""
    store, cfg = request.app.state.store, request.app.state.config
    if await invoice_filing.file_one(store, cfg, invoice_id, seconds=20) is None:
        raise HTTPException(404, "No sent invoice with that number.")
    return _overview(request)


@router.post("/{invoice_id}/paid", dependencies=write)
def mark_paid(invoice_id: int, body: On, request: Request) -> dict[str, Any]:
    day = body.on or _today(request)
    return _apply(request, lambda: invoices.mark_paid(request.app.state.store, invoice_id, day))
