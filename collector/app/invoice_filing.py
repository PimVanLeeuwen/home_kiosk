"""Filing a sent invoice in Paperless (plan.md M40, step 4).

Mark sent always succeeds; the PDF then goes to Paperless in the background, as the invoice
went out (its own copy of Settings, Invoices): title "Factuur 2027-01", dated the invoice
date, document type Invoice, the client as correspondent (created once, matching nothing)
and the tag Work. The upload's task is kept on the invoice, so a later try waits for it
instead of sending the PDF twice; a duplicate counts as filed (Paperless had it already).
What did not work is tried again every 15 minutes, and from the page's Try again.

Names, the PDF and the problem's words stay out of the log; only ids are logged.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Any

import httpx

from . import invoice_pdf, invoices, paperless
from .store import Store

log = logging.getLogger(__name__)

DOCUMENT_TYPE = "Invoice"
TAGS = ("Work",)
RETRY_MINUTES = 15
# How long one try waits for Paperless to read the PDF; a task still running is asked again
# on the next try.
WAIT_SECONDS = 30.0
NO_PAPERLESS = "The hub has no Paperless (its widget key or catalog entry is missing)."
# One filing at a time: Mark sent's own try and the 15-minute round must not both upload.
_one_at_a_time = asyncio.Lock()


async def file_one(store: Store, cfg: dict[str, Any], invoice_id: int,
                   transport: httpx.AsyncBaseTransport | None = None,
                   sleep: Callable[[float], Awaitable[Any]] | None = None,
                   seconds: float = WAIT_SECONDS) -> str | None:
    """Files one sent invoice, or follows its upload; answers where it stands ("filing",
    "filed" or "failed"), None for no such invoice or a draft."""
    async with _one_at_a_time:
        return await _file(store, cfg, invoice_id, transport, sleep, seconds)


async def _file(store: Store, cfg: dict[str, Any], invoice_id: int,
                transport: httpx.AsyncBaseTransport | None,
                sleep: Callable[[float], Awaitable[Any]] | None, seconds: float) -> str | None:
    invoice = invoices.get(store, invoice_id)
    if invoice is None or invoice.status == "draft":
        return None
    if invoice.paperless_document is not None:
        return "filed"
    conn = paperless.connection(cfg, store)
    if conn is None:
        invoices.set_filing(store, invoice_id, problem=NO_PAPERLESS)
        return "failed"
    wait: dict[str, Any] = {"seconds": seconds} | ({"sleep": sleep} if sleep else {})

    task_id = invoice.paperless_task
    async with paperless.client(transport) as http:
        try:
            if task_id is None:  # a first try, or the last one failed
                details = invoice.parties or invoices.parties(store)
                pdf = invoice_pdf.render(invoice_pdf.view(invoice, details))
                labels = await paperless.resolve(http, conn, details.client_name or None,
                                                 DOCUMENT_TYPE, list(TAGS))
                task_id = await paperless.upload(
                    http, conn, pdf, invoice_pdf.file_name(invoice), "application/pdf",
                    f"Factuur {invoice.number}", invoice.issued, labels)
                invoices.set_filing(store, invoice_id, task=task_id)
            state = await paperless.wait(http, conn, task_id, **wait)
        except paperless.PaperlessError as exc:
            invoices.set_filing(store, invoice_id, task=task_id, problem=str(exc))
            return "failed"
        except httpx.HTTPError as exc:
            problem = f"Paperless did not answer ({type(exc).__name__})."
            invoices.set_filing(store, invoice_id, task=task_id, problem=problem)
            return "failed"

    if not state.done:
        return "filing"
    document = state.document if state.document is not None else state.duplicate
    if document is None:
        invoices.set_filing(store, invoice_id, problem=state.problem)  # uploads again next time
        return "failed"
    invoices.set_filing(store, invoice_id, document=document)
    log.info("invoices: invoice %d is Paperless document %d", invoice_id, document)
    return "filed"


async def file_waiting(cfg: dict[str, Any], store: Store,
                       transport: httpx.AsyncBaseTransport | None = None) -> None:
    """Every 15 minutes (app/scheduler.py): each sent invoice not in Paperless yet, one by
    one. Without a Paperless there is nothing to try."""
    if paperless.connection(cfg, store) is None:
        return
    for invoice in invoices.to_file(store):
        await file_one(store, cfg, invoice.id, transport)
