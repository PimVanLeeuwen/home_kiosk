"""Mail for the inbox (plan.md M39, step 5): what Paperless took from the "Hub inbox" label.

A mail the owner labels "Hub inbox" in Proton is taken in by two Paperless mail rules
(nas-docker `paperless/hub-inbox-rules.py`): its attachments, or the mail itself when it has
none, each become a document tagged "Hub inbox". Those documents are already in Paperless, so
filing one only names and labels it: Claude reads its text here, and the hub sets the title,
date, correspondent, type and tags, and takes the "Hub inbox" tag off.
"""

from __future__ import annotations

from typing import Any

import httpx

from . import paperless
from .inbox_filing import Filing, FilingError
from .store import Store

TAG = "Hub inbox"
MAX_DOCUMENTS = 50  # waiting at once; more are listed on a later run
TEXT_CHARS = 6000  # of each document's text, enough to tell what it is


async def _tag(http: httpx.AsyncClient, conn: paperless.Connection) -> int | None:
    found = await paperless.names(http, conn, "tags")
    return next((i for n, i in found.items() if n.casefold() == TAG.casefold()), None)


async def waiting(http: httpx.AsyncClient, conn: paperless.Connection) -> list[dict[str, Any]]:
    """The documents still tagged "Hub inbox", oldest first, each with the start of its text."""
    tag = await _tag(http, conn)
    if tag is None:
        return []
    answer = await paperless.get(http, conn, "/api/documents/", {
        "tags__id__all": tag, "ordering": "added", "page_size": MAX_DOCUMENTS,
        "fields": "id,title,created,added,original_file_name,content"})
    out = []
    for row in answer.get("results") or []:
        text = str(row.get("content") or "")
        out.append({"id": int(row["id"]), "title": row.get("title") or "",
                    "created": row.get("created"), "added": row.get("added"),
                    "file": row.get("original_file_name") or "",
                    "text": text[:TEXT_CHARS], "text_cut": len(text) > TEXT_CHARS})
    return out


async def file_document(http: httpx.AsyncClient, conn: paperless.Connection, store: Store,
                        document_id: int, filing: Filing) -> dict[str, Any]:
    """Names and labels a waiting document and takes its "Hub inbox" tag off."""
    tag = await _tag(http, conn)
    try:
        doc = await paperless.get(http, conn, f"/api/documents/{int(document_id)}/",
                                  {"fields": "id,tags"})
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            raise FilingError(f"Paperless has no document #{document_id}.") from None
        raise
    tags = [int(t) for t in doc.get("tags") or []]
    if tag is None or tag not in tags:
        raise FilingError(f"Document #{document_id} is not waiting: it has no {TAG!r} tag. See "
                          "the mailed_documents tool.")
    labels = await paperless.resolve(http, conn, filing.correspondent, filing.document_type,
                                     list(filing.tags))
    body: dict[str, Any] = {
        "title": filing.title,
        "tags": list(dict.fromkeys([t for t in tags if t != tag] + labels.tags)),
    }
    if filing.created:
        body["created"] = filing.created.isoformat()
    if labels.correspondent:
        body["correspondent"] = labels.correspondent
    if labels.document_type:
        body["document_type"] = labels.document_type
    await paperless.patch(http, conn, f"/api/documents/{int(document_id)}/", body)
    return {"status": "filed", "document_id": int(document_id),
            "link": paperless.document_link(store, conn, int(document_id)),
            "created_labels": labels.created}
