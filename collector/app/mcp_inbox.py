"""The inbox over MCP (plan.md M39, step 3): what waits, Paperless's labels, and filing.

Claude Code on the Mac files each item: it reads the files (downloading them from the `url`
each one has), files them into Paperless here, and writes the note into the Obsidian vault
itself. Reading is on both servers; filing and dropping only on the one behind the write
token (mcp_server.py), like every write.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import UTC, date, datetime
from typing import Any

import httpx
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import ToolAnnotations

from . import inbox, inbox_filing, inbox_mail, paperless, quick_reference
from . import paperless_documents as sweep
from .alerts import core as alerts_core
from .store import Store

# A message to the owner's phone: changes nothing in the house.
SENDS = ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=False)
READ_ONLY = ToolAnnotations(read_only_hint=True, open_world_hint=False)
# Filing ends with the item gone from the hub (its files are then in Paperless).
REMOVES = ToolAnnotations(read_only_hint=False, destructive_hint=True, open_world_hint=False)
# Names and labels a document Paperless already has; asking twice changes nothing more.
LABELS = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=True,
                         open_world_hint=False)


def _hub_url(cfg: dict[str, Any]) -> str:
    return str((cfg.get("hub") or {}).get("url") or "").rstrip("/")


def listing(store: Store, cfg: dict[str, Any]) -> dict[str, Any]:
    """The waiting items, oldest first (the order to file them in), each file with its url."""
    base = _hub_url(cfg)
    found = inbox.overview(store)
    items = [{"id": i["id"], "note": i["note"], "created": i["created"],
              "files": [{"name": f["name"], "type": f["type"], "size": f["size"],
                         "url": f"{base}{inbox.file_url(i['id'], f['n'])}"} for f in i["files"]]}
             for i in reversed(found["items"])]
    return {"waiting": found["waiting"], "items": items}


def filing(title: str, created: str | None, correspondent: str | None,
           document_type: str | None, tags: list[str] | None) -> inbox_filing.Filing:
    """What Claude chose, checked: a title, a date as YYYY-MM-DD, names trimmed."""
    clean = tuple(t.strip() for t in tags or [] if t.strip())
    return inbox_filing.Filing(_title(title), _day(created), _name(correspondent),
                               _name(document_type), clean)


def _title(title: str) -> str:
    name = title.strip()
    if not name or len(name) > 128:
        raise ToolError("Give a title of 1 to 128 characters.")
    return name


def _day(created: str | None) -> date | None:
    try:
        return date.fromisoformat(created) if created else None
    except ValueError:
        raise ToolError(f"Give `created` as YYYY-MM-DD, not {created!r}.") from None


def _name(name: str | None) -> str | None:
    return (name or "").strip() or None


def register(server: MCPServer, store: Callable[[], Store],
             config: Callable[[], dict[str, Any]], writes: bool,
             transport: Callable[[], httpx.AsyncBaseTransport | None] = lambda: None) -> None:
    """Adds the inbox tools to `server`; the writes only when `writes`. `transport` is for
    tests (Paperless)."""

    @server.tool(annotations=READ_ONLY)
    def inbox_items() -> dict[str, Any]:
        """What waits in the hub's inbox to be filed, oldest first: each item's id, its note
        (what the owner said it is) and its files with a url to download each (a PDF or a
        photo). An item without files is a note for the Obsidian vault only."""
        return listing(store(), config())

    async def _with_paperless(work: Callable[[httpx.AsyncClient, paperless.Connection],
                                             Awaitable[Any]]) -> Any:
        conn = paperless.connection(config(), store())
        if conn is None:
            raise ToolError("The hub has no Paperless (its widget key or catalog entry is "
                            "missing).")
        try:
            async with paperless.client(transport()) as http:
                return await work(http, conn)
        except (paperless.PaperlessError, inbox_filing.FilingError,
                sweep.RelabelError) as exc:
            raise ToolError(str(exc)) from None
        except httpx.HTTPError as exc:
            raise ToolError(f"Paperless did not answer ({type(exc).__name__}).") from None

    @server.tool(annotations=READ_ONLY)
    async def paperless_labels() -> dict[str, Any]:
        """The names Paperless already has: correspondents, document types and tags. Prefer
        one of these when filing; a new name is created."""
        return await _with_paperless(paperless.labels)

    @server.tool(annotations=READ_ONLY)
    async def mailed_documents() -> dict[str, Any]:
        """Documents Paperless took from the owner's "Hub inbox" mail label and that still
        wait to be filed, oldest first: each one's id, the title Paperless gave it (the mail's
        subject or the attachment's name), its file name and the start of its text. File each
        with file_mailed_document; they are in Paperless already, so nothing is uploaded."""
        found = await _with_paperless(inbox_mail.waiting)
        return {"waiting": len(found), "documents": found}

    @server.tool(annotations=READ_ONLY)
    async def paperless_documents(page: int = 1, page_size: int = sweep.PAGE_SIZE,
                                  text_chars: int = sweep.TEXT_CHARS
                                  ) -> dict[str, Any]:
        """Every document in Paperless, one page at a time, oldest id first: id, title, date,
        file name, correspondent, document type and tags by name, its link for an Obsidian
        note, and the start of its text (`text_chars`, up to 6000; `text_cut` says there is
        more). `count` and `pages` say how far there is to go; `page_size` up to 100. For the
        one-off sweep that builds the vault; it changes nothing."""
        return await _with_paperless(lambda http, conn: sweep.page(
            http, conn, store(), page, page_size, text_chars))

    @server.tool(annotations=READ_ONLY)
    async def paperless_document(document_id: int) -> dict[str, Any]:
        """One Paperless document as in paperless_documents, with its whole text."""
        return await _with_paperless(lambda http, conn: sweep.document(
            http, conn, store(), document_id))

    @server.tool(annotations=READ_ONLY)
    async def quick_reference_documents() -> dict[str, Any]:
        """The Paperless documents the owner tagged "Quick reference", which get a copy beside
        their note in the Obsidian vault: each one's id, title, date, `modified` (to see
        whether the vault's copy is out of date), document type, its link (the note's
        `paperless` property) and the `url` to download its file (the archived PDF). Tagged
        identity papers are under `left_out` and have no url: they stay in Paperless only."""
        return await _with_paperless(lambda http, conn: quick_reference.listing(
            http, conn, store(), _hub_url(config())))

    if not writes:
        return

    @server.tool(annotations=REMOVES)
    async def file_inbox_item(item_id: int, title: str, created: str | None = None,
                              correspondent: str | None = None, document_type: str | None = None,
                              tags: list[str] | None = None) -> dict[str, Any]:
        """File an inbox item's files into Paperless as one document (several files are
        joined into one PDF), then remove the item from the hub. `title` is the document's
        title; `created` the date on the document (YYYY-MM-DD), not today; `correspondent`
        who it is from, `document_type` what it is, `tags` a few more (names from
        paperless_labels, or new ones, which are created). Answers `filed` with the
        document's id and the link for the Obsidian note, or `processing` while Paperless
        is still reading it (call again; it never uploads twice)."""
        chosen = filing(title, created, correspondent, document_type, tags)
        try:
            return await inbox_filing.file_item(store(), config(), item_id, chosen, transport())
        except inbox_filing.FilingError as exc:
            raise ToolError(str(exc)) from None

    @server.tool(annotations=LABELS)
    async def file_mailed_document(document_id: int, title: str, created: str | None = None,
                                   correspondent: str | None = None,
                                   document_type: str | None = None,
                                   tags: list[str] | None = None) -> dict[str, Any]:
        """File a document Paperless took from the owner's "Hub inbox" mail label (see
        mailed_documents): set its title, `created` (the date on the document, YYYY-MM-DD),
        `correspondent`, `document_type` and `tags` as for file_inbox_item, and take its
        "Hub inbox" tag off. Answers `filed` with the link for the Obsidian note."""
        chosen = filing(title, created, correspondent, document_type, tags)
        return await _with_paperless(lambda http, conn: inbox_mail.file_document(
            http, conn, store(), document_id, chosen))

    @server.tool(annotations=LABELS)
    async def relabel_document(document_id: int, title: str | None = None,
                               created: str | None = None, correspondent: str | None = None,
                               document_type: str | None = None,
                               tags: list[str] | None = None) -> dict[str, Any]:
        """Tidy any Paperless document during the sweep: set its title, `created`
        (YYYY-MM-DD), `correspondent`, `document_type` and/or `tags`; what is not given stays
        as it is. `tags` replaces all its tags ([] removes them). Names as for
        file_inbox_item (new ones are created). Never deletes; a document still tagged "Hub
        inbox" goes through file_mailed_document."""
        name = None if title is None else _title(title)
        on = _day(created)
        clean = None if tags is None else [t.strip() for t in tags if t.strip()]
        return await _with_paperless(lambda http, conn: sweep.relabel(
            http, conn, store(), document_id, name, on, _name(correspondent),
            _name(document_type), clean))

    @server.tool(annotations=REMOVES)
    def done_inbox_item(item_id: int) -> dict[str, Any]:
        """Remove an inbox item and its files from the hub without Paperless: for a note-only
        item once its note is in the vault, or a document Paperless already has. Not for an
        item still to be filed."""
        s = store()
        item = inbox.get(s, item_id)
        if item is None:
            raise ToolError(f"No inbox item with id {item_id}; see the inbox_items tool.")
        if item["paperless_task"]:
            raise ToolError("Paperless is still reading this item; call file_inbox_item to "
                            "finish it instead.")
        inbox.remove(s, item_id)
        return {"ok": True, "removed": item_id, "waiting": inbox.count(s)}

    @server.tool(annotations=SENDS)
    async def send_inbox_report(title: str, body: str = "",
                                needs_you: bool = False) -> dict[str, Any]:
        """Send the owner one message about a filing run (ntfy, topic hub-inbox): a short
        title ("2 filed, 1 needs you") and a few lines, one per item. `needs_you` when an item
        waits for the owner (shown as a warning). Once per run, not per item; never the
        contents of a document, account numbers or amounts."""
        head = " ".join(title.split())[:120]
        if not head:
            raise ToolError("Give the message a title.")
        sent = await alerts_core.notify(
            store(), config(), source="inbox", category="inbox",
            severity="warning" if needs_you else "info", title=head,
            body=body.strip()[:1500], now=datetime.now(UTC))
        return {"ok": sent.status == "sent", "status": sent.status, "channel": sent.channel}
