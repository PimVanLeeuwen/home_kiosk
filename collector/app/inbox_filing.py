"""Filing an inbox item into Paperless (plan.md M39, step 3), for Claude over MCP.

An item becomes one Paperless document: a single file goes as it is (Paperless reads a photo
best from the original), several are joined into one PDF first, photos as pages (Pillow) and
PDFs as they are (pypdf). Paperless's own Merge would not say which document it made.

The hub remembers the upload's task on the item until Paperless has finished, so asking again
(after a timeout) waits for that task instead of sending the document twice. Once Paperless
names the document, the item and its files are gone from the hub.
"""

from __future__ import annotations

import io
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import date
from typing import Any

import httpx
from PIL import Image, ImageOps, UnidentifiedImageError
from pypdf import PdfReader, PdfWriter
from pypdf.errors import PdfReadError

from . import inbox, paperless
from .store import Store

log = logging.getLogger(__name__)

PHOTO_DPI = 200  # how large a photo's page is: a 12 MP photo makes about an A3 page


class FilingError(Exception):
    """Why an item was not filed; the message is for Claude."""


@dataclass(frozen=True)
class Filing:
    title: str
    created: date | None = None
    correspondent: str | None = None
    document_type: str | None = None
    tags: tuple[str, ...] = ()


def _photo_pdf(data: bytes, name: str) -> bytes:
    try:
        with Image.open(io.BytesIO(data)) as img:
            page = ImageOps.exif_transpose(img).convert("RGB")
    except (UnidentifiedImageError, OSError):
        raise FilingError(f"{name} cannot be joined with the other files (Pillow cannot read "
                          "it; a HEIC photo can only be filed on its own).") from None
    out = io.BytesIO()
    page.save(out, format="PDF", resolution=PHOTO_DPI)
    return out.getvalue()


def joined(parts: list[tuple[str, str, bytes]]) -> bytes:
    """One PDF of (name, type, bytes) parts, in their order."""
    writer = PdfWriter()
    for name, kind, data in parts:
        pdf = data if kind == inbox.PDF else _photo_pdf(data, name)
        try:
            writer.append(PdfReader(io.BytesIO(pdf)))
        except (PdfReadError, ValueError) as exc:
            raise FilingError(f"{name} is not a PDF that can be joined ({type(exc).__name__}); "
                              "file it on its own.") from None
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def _safe_name(title: str) -> str:
    keep = "".join(c if c.isalnum() or c in " -_." else " " for c in title)
    return " ".join(keep.split())[:80] or "document"


def document(store: Store, item: dict[str, Any], title: str) -> tuple[bytes, str, str]:
    """What Paperless gets for an item: its bytes, a file name and the type."""
    parts = []
    for f in item["files"]:
        found = inbox.file(store, item["id"], f["n"])
        if found is None:
            raise FilingError(f"{f['name']} is missing on the hub's disk.")
        path, kind, name = found
        parts.append((name, kind, path.read_bytes()))
    if len(parts) == 1:
        name, kind, data = parts[0]
        return data, f"{_safe_name(title)}.{inbox.EXTENSIONS[kind]}", kind
    return joined(parts), f"{_safe_name(title)}.pdf", inbox.PDF


async def file_item(store: Store, cfg: dict[str, Any], item_id: int, filing: Filing,
                    transport: httpx.AsyncBaseTransport | None = None,
                    sleep: Callable[[float], Awaitable[Any]] | None = None) -> dict[str, Any]:
    """Files an item; answers the document (`filed`) or a task still running (`processing`)."""
    item = inbox.get(store, item_id)
    if item is None:
        raise FilingError(f"No inbox item with id {item_id}; see the inbox tool.")
    if not item["files"]:
        raise FilingError("This item is a note only: nothing goes to Paperless. Write the note "
                          "into the vault, then call done_inbox_item.")
    conn = paperless.connection(cfg, store)
    if conn is None:
        raise FilingError("The hub has no Paperless (its widget key or catalog entry is missing).")
    wait = {"sleep": sleep} if sleep else {}

    async with paperless.client(transport) as http:
        try:
            created: list[str] = []
            task_id = item["paperless_task"]
            if task_id is None:  # a first try, or the last one failed
                data, filename, kind = document(store, item, filing.title)
                labels = await paperless.resolve(http, conn, filing.correspondent,
                                                 filing.document_type, list(filing.tags))
                created = labels.created
                task_id = await paperless.upload(http, conn, data, filename, kind,
                                                 filing.title, filing.created, labels)
                inbox.set_task(store, item_id, task_id)
            state = await paperless.wait(http, conn, task_id, **wait)
        except paperless.PaperlessError as exc:
            raise FilingError(str(exc)) from None
        except httpx.HTTPError as exc:
            raise FilingError(f"Paperless did not answer ({type(exc).__name__}).") from None

    if not state.done:
        return {"status": "processing", "item": item_id, "created_labels": created,
                "next": "Paperless is still reading it; call file_inbox_item again in a minute "
                        "(it will not upload twice)."}
    if state.document is None:
        inbox.set_task(store, item_id, None)  # so the next try uploads again
        raise FilingError(f"Paperless did not take it: {state.problem}")
    inbox.remove(store, item_id)
    log.info("inbox: filed item %d as Paperless document %d", item_id, state.document)
    return {"status": "filed", "item": item_id, "document_id": state.document,
            "link": paperless.document_link(store, conn, state.document),
            "created_labels": created}
