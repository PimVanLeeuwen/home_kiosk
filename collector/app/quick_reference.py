"""Quick-reference copies (plan.md M39): Paperless documents that also get a copy in the vault.

The owner tags a document "Quick reference" in Paperless (a green card, a registration paper)
and the `file-inbox` skill puts a copy of it beside its note in the Obsidian vault, so it opens
offline on every device. Paperless keeps the original. Claude Code on the Mac lists the tagged
documents here and downloads each through the hub, which holds the Paperless key.

The download serves only documents that carry the tag, so the hub never opens the rest of
Paperless to the LAN. Identity papers (document type "ID") are never served, tagged or not:
their scans hold the BSN and would sync to every device on the vault. Titles and files are
personal data: never logged.
"""

from __future__ import annotations

import mimetypes
from dataclasses import dataclass
from typing import Any

import httpx

from . import paperless
from .store import Store

TAG = "Quick reference"
REFUSED_TYPES = ("ID",)  # document types never copied, whatever their tags
MAX_DOCUMENTS = 100
MAX_BYTES = 50 * 1024 * 1024
FIELDS = "id,title,created,modified,original_file_name,document_type,tags"


def path(document_id: int) -> str:
    """Where the hub serves a tagged document's file."""
    return f"/api/inbox/quick-reference/{int(document_id)}"


class NotServed(Exception):
    """The document is not one the hub hands out (missing, untagged, or an identity paper)."""


@dataclass(frozen=True)
class File:
    data: bytes
    content_type: str
    name: str


async def _tag(http: httpx.AsyncClient, conn: paperless.Connection) -> int | None:
    found = await paperless.names(http, conn, "tags")
    return next((i for n, i in found.items() if n.casefold() == TAG.casefold()), None)


def _refused(kinds: dict[str, int]) -> set[int]:
    """The ids of the refused document types, from Paperless's names (without case)."""
    refused = {t.casefold() for t in REFUSED_TYPES}
    return {i for n, i in kinds.items() if n.casefold() in refused}


async def listing(http: httpx.AsyncClient, conn: paperless.Connection, store: Store,
                  hub_base: str) -> dict[str, Any]:
    """The tagged documents, oldest id first, each with its link and the url of its file.
    Tagged identity papers are listed apart under `left_out`, without a url."""
    tag = await _tag(http, conn)
    if tag is None:
        return {"tag": TAG, "documents": [], "left_out": []}
    types = await paperless.names(http, conn, "document_types")
    refused = _refused(types)
    kinds = {i: n for n, i in types.items()}
    answer = await paperless.get(http, conn, "/api/documents/", {
        "tags__id__all": tag, "ordering": "id", "page_size": MAX_DOCUMENTS, "fields": FIELDS})
    documents, left_out = [], []
    for row in answer.get("results") or []:
        ident = int(row["id"])
        if row.get("document_type") in refused:
            left_out.append({"id": ident, "title": row.get("title") or "",
                             "reason": "an identity paper: it stays in Paperless only"})
            continue
        documents.append({
            "id": ident, "title": row.get("title") or "", "created": row.get("created"),
            "modified": row.get("modified"), "file": row.get("original_file_name") or "",
            "document_type": kinds.get(row.get("document_type")),
            "link": paperless.document_link(store, conn, ident),
            "url": f"{hub_base}{path(ident)}",
        })
    return {"tag": TAG, "documents": documents, "left_out": left_out}


async def download(http: httpx.AsyncClient, conn: paperless.Connection,
                   document_id: int) -> File:
    """A tagged document's file: Paperless's archived PDF, or the original when it made
    none. Raises NotServed for anything else."""
    try:
        doc = await paperless.get(http, conn, f"/api/documents/{int(document_id)}/",
                                  {"fields": "id,tags,document_type"})
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            raise NotServed from None
        raise
    tag = await _tag(http, conn)
    if tag is None or tag not in {int(t) for t in doc.get("tags") or []}:
        raise NotServed
    if doc.get("document_type") in _refused(await paperless.names(http, conn, "document_types")):
        raise NotServed
    answer = await http.get(f"{conn.base}/api/documents/{int(document_id)}/download/",
                            headers={"Authorization": f"Token {conn.key}"})
    if answer.status_code in (401, 403):
        raise paperless.PaperlessError("Paperless refused the hub's key (PAPERLESS_API_KEY).")
    answer.raise_for_status()
    if len(answer.content) > MAX_BYTES:
        raise paperless.PaperlessError(
            f"The file is over {MAX_BYTES // (1024 * 1024)} MB; open it in Paperless.")
    kind = answer.headers.get("content-type", "application/octet-stream").split(";")[0].strip()
    extension = mimetypes.guess_extension(kind) or ""
    return File(answer.content, kind, f"paperless-{int(document_id)}{extension}")
