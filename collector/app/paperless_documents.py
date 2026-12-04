"""Every Paperless document, read once to build the vault (plan.md M39, step 6: the sweep).

Claude Code on the Mac pages through Paperless here and writes a vault note per thing. Each
document comes with its labels by name, its link and the start of its text; `document` gives
one document's whole text. `relabel` tidies a document on the way (title, date, correspondent,
type, tags); it never deletes. Titles and text are personal data: served to Claude, never
logged.
"""

from __future__ import annotations

from datetime import date
from typing import Any

import httpx

from . import paperless
from .inbox_mail import TAG as INBOX_TAG
from .store import Store

PAGE_SIZE = 25
MAX_PAGE_SIZE = 100
TEXT_CHARS = 1500  # of each document in a page: enough to tell what it is
MAX_TEXT_CHARS = 6000
WHOLE_TEXT_CHARS = 100_000  # of one document asked for on its own
FIELDS = "id,title,created,added,original_file_name,correspondent,document_type,tags,content"


async def _names(http: httpx.AsyncClient, conn: paperless.Connection) -> dict[str, dict[int, str]]:
    """Per kind, id to name (Paperless answers labels by id)."""
    out = {}
    for kind in paperless.KINDS:
        out[kind] = {i: n for n, i in (await paperless.names(http, conn, kind)).items()}
    return out


def _row(store: Store, conn: paperless.Connection, row: dict[str, Any],
         names: dict[str, dict[int, str]], chars: int) -> dict[str, Any]:
    text = str(row.get("content") or "")
    ident = int(row["id"])
    return {
        "id": ident, "title": row.get("title") or "", "created": row.get("created"),
        "added": row.get("added"), "file": row.get("original_file_name") or "",
        "correspondent": names["correspondents"].get(row.get("correspondent")),
        "document_type": names["document_types"].get(row.get("document_type")),
        "tags": [names["tags"].get(t, str(t)) for t in row.get("tags") or []],
        "link": paperless.document_link(store, conn, ident),
        "text": text[:chars], "text_cut": len(text) > chars,
    }


async def page(http: httpx.AsyncClient, conn: paperless.Connection, store: Store,
               number: int = 1, size: int = PAGE_SIZE,
               chars: int = TEXT_CHARS) -> dict[str, Any]:
    """One page of every document, oldest id first (a stable order while the sweep runs)."""
    number = max(1, number)
    size = min(max(1, size), MAX_PAGE_SIZE)
    chars = min(max(0, chars), MAX_TEXT_CHARS)
    try:
        answer = await paperless.get(http, conn, "/api/documents/", {
            "ordering": "id", "page": number, "page_size": size, "fields": FIELDS})
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:  # past the last page
            raise paperless.PaperlessError(f"Paperless has no page {number}.") from None
        raise
    names = await _names(http, conn)
    count = int(answer.get("count") or 0)
    return {"count": count, "page": number, "pages": -(-count // size),
            "documents": [_row(store, conn, r, names, chars) for r in answer.get("results") or []]}


async def document(http: httpx.AsyncClient, conn: paperless.Connection, store: Store,
                   document_id: int) -> dict[str, Any]:
    """One document with its whole text (up to WHOLE_TEXT_CHARS)."""
    try:
        row = await paperless.get(http, conn, f"/api/documents/{int(document_id)}/",
                                  {"fields": FIELDS})
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            raise paperless.PaperlessError(f"Paperless has no document #{document_id}.") from None
        raise
    return _row(store, conn, row, await _names(http, conn), WHOLE_TEXT_CHARS)


class RelabelError(Exception):
    """Why a document was not changed; the message is for Claude."""


async def relabel(http: httpx.AsyncClient, conn: paperless.Connection, store: Store,
                  document_id: int, title: str | None = None, created: date | None = None,
                  correspondent: str | None = None, document_type: str | None = None,
                  tags: list[str] | None = None) -> dict[str, Any]:
    """Sets what is given and leaves the rest. `tags` replaces the document's tags (an empty
    list removes them all). A document still tagged "Hub inbox" is filed with
    file_mailed_document instead, so the inbox keeps its own way out."""
    if title is None and created is None and not correspondent and not document_type \
            and tags is None:
        raise RelabelError("Give at least one of title, created, correspondent, document_type "
                           "or tags.")
    try:
        doc = await paperless.get(http, conn, f"/api/documents/{int(document_id)}/",
                                  {"fields": "id,tags"})
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            raise RelabelError(f"Paperless has no document #{document_id}.") from None
        raise
    names = await paperless.names(http, conn, "tags")
    inbox = {i for n, i in names.items() if n.casefold() == INBOX_TAG.casefold()}
    if inbox & {int(t) for t in doc.get("tags") or []}:
        raise RelabelError(f"Document #{document_id} waits in the mail inbox: file it with "
                           "file_mailed_document.")
    if tags is not None and any(t.casefold() == INBOX_TAG.casefold() for t in tags):
        raise RelabelError(f"The {INBOX_TAG!r} tag is only set by Paperless's mail rules.")
    labels = await paperless.resolve(http, conn, correspondent, document_type, tags or [])
    body: dict[str, Any] = {}
    if title is not None:
        body["title"] = title
    if created is not None:
        body["created"] = created.isoformat()
    if labels.correspondent:
        body["correspondent"] = labels.correspondent
    if labels.document_type:
        body["document_type"] = labels.document_type
    if tags is not None:
        body["tags"] = labels.tags
    await paperless.patch(http, conn, f"/api/documents/{int(document_id)}/", body)
    return {"status": "changed", "document_id": int(document_id), "changed": sorted(body),
            "link": paperless.document_link(store, conn, int(document_id)),
            "created_labels": labels.created}
