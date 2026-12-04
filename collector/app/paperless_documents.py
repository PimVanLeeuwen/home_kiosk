"""Every Paperless document, read once to build the vault (plan.md M39, step 6: the sweep).

Claude Code on the Mac pages through Paperless here and writes a vault note per thing; it
changes nothing in Paperless. Each document comes with its labels by name, its link and the
start of its text; `document` gives one document's whole text. Titles and text are personal
data: served to Claude, never logged.
"""

from __future__ import annotations

from typing import Any

import httpx

from . import paperless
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
