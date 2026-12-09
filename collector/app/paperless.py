"""Paperless-ngx for the inbox (plan.md M39): its labels, and uploading one document.

The hub keeps the Paperless token (the dashboard widget's key, `PAPERLESS_API_KEY`); Claude
never sees it. An upload is a task in Paperless: the hub sends the file, then asks the task
until Paperless says which document it became. Titles, names and files are personal data:
never logged.

Checked against Paperless-ngx v3.5.1 (2026-12): `post_document` answers the task's id as a
JSON string, `/api/tasks/?task_id=` a list with its `status` (pending, started, success,
failure, revoked) and `result_data` (see `_outcome`).
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Literal

import httpx

from .store import Store

TIMEOUT_SECONDS = 30
POLL_SECONDS = 2.0
# Longer than this, the task is answered as still running. Claude Code's MCP client gives up
# on a tool after about 60 s (2026-12), so the answer has to come well before that.
WAIT_SECONDS = 40.0
KINDS = ("correspondents", "document_types", "tags")
Kind = Literal["correspondents", "document_types", "tags"]
# A label the hub creates matches nothing on its own: Paperless's matching stays the owner's.
MATCH_NONE = 0


class PaperlessError(Exception):
    """Something Paperless refused or did not answer; the message is safe to show."""


@dataclass(frozen=True)
class Connection:
    base: str  # how the hub reaches Paperless
    key: str
    port: int  # Paperless's port on the NAS, for the owner's links

    @property
    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Token {self.key}", "Accept": "application/json"}


def connection(cfg: dict[str, Any], store: Store) -> Connection | None:
    """Paperless's address and key, as the service tile's widget has them; None when the hub
    has no Paperless."""
    widgets = cfg.get("widgets") or {}
    key = str((widgets.get("keys") or {}).get("paperless") or "").strip()
    service = next((s for s in store.list_services() if s.widget == "paperless" and s.port), None)
    if not key or service is None or service.port is None:
        return None
    base = f"http://{widgets.get('host', 'localhost')}:{service.port}"
    return Connection(base, key, service.port)


def document_link(store: Store, conn: Connection, document_id: int) -> str | None:
    """Where the owner opens a document: Paperless's Tailscale HTTPS address when it is served
    there, else its port on the NAS's Tailscale address (what works from every device)."""
    tailscale = (store.get_cache("hosts") or {}).get("tailscale") or {}
    path = f"/documents/{int(document_id)}/details"
    https = (tailscale.get("https_ports") or {}).get(str(conn.port))
    if tailscale.get("dns_name") and https:
        port = "" if int(https) == 443 else f":{int(https)}"
        return f"https://{tailscale['dns_name']}{port}{path}"
    if tailscale.get("ip"):
        return f"http://{tailscale['ip']}:{conn.port}{path}"
    return None


def client(transport: httpx.AsyncBaseTransport | None = None) -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=TIMEOUT_SECONDS, transport=transport)


async def get(http: httpx.AsyncClient, conn: Connection, path: str,
              params: dict[str, Any] | None = None) -> Any:
    answer = await http.get(f"{conn.base}{path}", headers=conn.headers, params=params)
    if answer.status_code in (401, 403):
        raise PaperlessError("Paperless refused the hub's key (PAPERLESS_API_KEY).")
    answer.raise_for_status()
    return answer.json()


async def patch(http: httpx.AsyncClient, conn: Connection, path: str,
                body: dict[str, Any]) -> Any:
    answer = await http.patch(f"{conn.base}{path}", headers=conn.headers, json=body)
    if answer.status_code in (401, 403):
        raise PaperlessError("Paperless refused the hub's key (PAPERLESS_API_KEY): it may not "
                             "change documents.")
    if answer.status_code >= 400:
        raise PaperlessError(f"Paperless refused the change ({answer.status_code}).")
    return answer.json()


async def names(http: httpx.AsyncClient, conn: Connection, kind: Kind) -> dict[str, int]:
    """Every label of one kind, name to id, following Paperless's pages."""
    found: dict[str, int] = {}
    page = 1
    while True:
        answer = await get(http, conn, f"/api/{kind}/",
                            {"page": page, "page_size": 500, "fields": "id,name"})
        found.update({str(r["name"]): int(r["id"]) for r in answer.get("results") or []})
        if not answer.get("next"):
            return found
        page += 1


async def labels(http: httpx.AsyncClient, conn: Connection) -> dict[str, list[str]]:
    """The names Claude can file with, per kind, sorted."""
    return {kind: sorted(await names(http, conn, kind), key=str.casefold) for kind in KINDS}


@dataclass
class Resolved:
    correspondent: int | None = None
    document_type: int | None = None
    tags: list[int] = field(default_factory=list)
    created: list[str] = field(default_factory=list)  # "tag Certificates", for the answer


async def resolve(http: httpx.AsyncClient, conn: Connection, correspondent: str | None,
                  document_type: str | None, tags: list[str]) -> Resolved:
    """Ids for the names Claude chose; a name Paperless does not have yet is created (matching
    nothing). Names compare without case, so "bhv" finds "BHV"."""
    out = Resolved()

    async def one(kind: Kind, name: str, existing: dict[str, int]) -> int:
        for known, ident in existing.items():
            if known.casefold() == name.casefold():
                return ident
        made = await http.post(f"{conn.base}/api/{kind}/", headers=conn.headers,
                               json={"name": name, "matching_algorithm": MATCH_NONE})
        if made.status_code >= 400:
            raise PaperlessError(f"Paperless did not create the {kind[:-1].replace('_', ' ')} "
                                 f"{name!r} ({made.status_code}).")
        ident = int(made.json()["id"])
        existing[name] = ident
        out.created.append(f"{kind[:-1].replace('_', ' ')} {name}")
        return ident

    if correspondent:
        out.correspondent = await one("correspondents", correspondent,
                                      await names(http, conn, "correspondents"))
    if document_type:
        out.document_type = await one("document_types", document_type,
                                      await names(http, conn, "document_types"))
    if tags:
        existing = await names(http, conn, "tags")
        for tag in dict.fromkeys(tags):  # once each, in order
            out.tags.append(await one("tags", tag, existing))
    return out


async def upload(http: httpx.AsyncClient, conn: Connection, data: bytes, filename: str,
                 content_type: str, title: str, created: date | None, labels: Resolved) -> str:
    """Sends one document; answers Paperless's task id."""
    form: dict[str, str | list[str]] = {"title": title}
    if created:
        form["created"] = created.isoformat()
    if labels.correspondent:
        form["correspondent"] = str(labels.correspondent)
    if labels.document_type:
        form["document_type"] = str(labels.document_type)
    if labels.tags:
        form["tags"] = [str(t) for t in labels.tags]
    answer = await http.post(f"{conn.base}/api/documents/post_document/", headers=conn.headers,
                             data=form, files={"document": (filename, data, content_type)})
    if answer.status_code in (401, 403):
        raise PaperlessError("Paperless refused the hub's key (PAPERLESS_API_KEY): it may "
                             "not add documents.")
    if answer.status_code >= 400:
        raise PaperlessError(f"Paperless refused the document ({answer.status_code}).")
    task = answer.json()
    if not isinstance(task, str) or not task:
        raise PaperlessError("Paperless did not answer with a task.")
    return task


@dataclass(frozen=True)
class TaskState:
    done: bool
    document: int | None = None
    problem: str | None = None  # Paperless's own words, when it failed
    duplicate: int | None = None  # the document Paperless already had, for a duplicate


def _number(value: Any) -> int | None:
    try:
        return int(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _outcome(row: dict[str, Any]) -> tuple[int | None, int | None, str | None]:
    """The document a finished task made, the one it duplicates, and Paperless's words.

    Paperless v3.5 answers `result_data` ({"document_id"}, {"duplicate_of"} or
    {"error_message"}) and `related_document_ids`, which holds a duplicate's original too;
    older versions `related_document` and `result`. Both are read."""
    data = row.get("result_data")
    data = data if isinstance(data, dict) else {}
    document = _number(data.get("document_id"))
    if document is None:
        document = _number(row.get("related_document"))
    duplicate = _number(data.get("duplicate_of"))
    words = data.get("error_message") or data.get("reason") or row.get("result")
    return document, duplicate, str(words) if words else None


async def task(http: httpx.AsyncClient, conn: Connection, task_id: str) -> TaskState:
    found = await get(http, conn, "/api/tasks/", {"task_id": task_id})
    rows = found if isinstance(found, list) else found.get("results") or []
    if not rows:
        return TaskState(done=False)
    row = rows[0]
    status = str(row.get("status") or "").upper()
    if status not in ("SUCCESS", "FAILURE", "REVOKED"):
        return TaskState(done=False)
    document, duplicate, words = _outcome(row)
    if status == "SUCCESS" and document is not None:
        return TaskState(done=True, document=document)
    if duplicate is not None:
        return TaskState(done=True, duplicate=duplicate,
                         problem=f"Paperless already has it (duplicate of #{duplicate}).")
    fallback = "No document came of it." if status == "SUCCESS" else "Paperless could not take it."
    return TaskState(done=True, problem=words or fallback)


async def wait(http: httpx.AsyncClient, conn: Connection, task_id: str,
               sleep: Callable[[float], Awaitable[Any]] = asyncio.sleep,
               seconds: float | None = None) -> TaskState:
    """Asks the task until it is done, or `seconds` (WAIT_SECONDS) have passed (then not
    done)."""
    seconds = WAIT_SECONDS if seconds is None else seconds
    waited = 0.0
    while True:
        state = await task(http, conn, task_id)
        if state.done or waited >= seconds:
            return state
        await sleep(POLL_SECONDS)
        waited += POLL_SECONDS
