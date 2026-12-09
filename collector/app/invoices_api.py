"""The Invoices page's side of the hub (plan.md M40): list, propose, add, change, delete,
mark sent and mark paid. Every change goes through the same-origin check; a change the
invoice's state does not allow is a 409 with the reason.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from . import config, invoices
from .security import same_origin_json

router = APIRouter(prefix="/api/invoices")
write = [Depends(same_origin_json)]


class On(BaseModel):
    """The day an invoice went out or was paid; today when left out."""
    on: date | None = None


def _today(request: Request) -> date:
    return datetime.now(UTC).astimezone(config.zone(request.app.state.config)).date()


def _overview(request: Request) -> dict[str, Any]:
    return invoices.overview(request.app.state.store, datetime.now(UTC))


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
def mark_sent(invoice_id: int, body: On, request: Request) -> dict[str, Any]:
    day = body.on or _today(request)
    return _apply(request, lambda: invoices.mark_sent(request.app.state.store, invoice_id, day))


@router.post("/{invoice_id}/paid", dependencies=write)
def mark_paid(invoice_id: int, body: On, request: Request) -> dict[str, Any]:
    day = body.on or _today(request)
    return _apply(request, lambda: invoices.mark_paid(request.app.state.store, invoice_id, day))
