from __future__ import annotations

import asyncio
import io
import json
from datetime import UTC, date, datetime
from typing import Any

import httpx
import pytest
from mcp.client import Client
from PIL import Image
from pypdf import PdfReader, PdfWriter

from app import inbox, inbox_filing, mcp_server, paperless
from app.alerts import core
from app.inbox_filing import Filing, FilingError
from app.models import Service

CFG = {"timezone": "Europe/Amsterdam", "hub": {"url": "https://hub.example.ts.net/"},
       "widgets": {"host": "nas", "keys": {"paperless": "secret"}}}
TAILNET = {"tailscale": {"dns_name": "nas.example.ts.net", "ip": "100.64.0.1",
                         "https_ports": {"8010": 18010}}}


def pdf(pages: int = 1) -> bytes:
    w = PdfWriter()
    for _ in range(pages):
        w.add_blank_page(200, 300)
    out = io.BytesIO()
    w.write(out)
    return out.getvalue()


def jpeg() -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (60, 40), "violet").save(out, format="JPEG")
    return out.getvalue()


NOW_OLD = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
NOW_NEW = datetime(2026, 12, 3, 9, 0, tzinfo=UTC)
HEIC = b"\x00\x00\x00\x18ftypheic" + b"\x00" * 60


def v3(status: str, **result_data: Any) -> dict[str, Any]:
    """A task row as Paperless v3.5 answers it."""
    related = [v for k, v in result_data.items() if k in ("document_id", "duplicate_of")]
    return {"status": status, "result_data": result_data or None,
            "related_document_ids": related}


class FakePaperless:
    """Paperless's API as far as the inbox uses it."""

    def __init__(self, tasks: list[dict[str, Any]] | None = None, refuse: int | None = None):
        self.labels: dict[str, dict[str, int]] = {
            "correspondents": {"Gemeente Eindhoven": 1}, "document_types": {"Certificate": 4},
            "tags": {"Personal": 7}}
        self.uploads: list[dict[str, Any]] = []
        self.tasks = tasks if tasks is not None else [v3("success", document_id=42)]
        self.asked = 0
        self.refuse = refuse

    def __call__(self, request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"] == "Token secret"
        assert request.url.host == "nas" and request.url.port == 8010
        if self.refuse:
            return httpx.Response(self.refuse)
        path = request.url.path
        kind = path.strip("/").split("/")[1]
        if path == "/api/documents/post_document/":
            body = request.content
            self.uploads.append({"body": body, "type": request.headers["content-type"]})
            return httpx.Response(200, json="task-1")
        if path == "/api/tasks/":
            assert request.url.params["task_id"] == "task-1"
            row = self.tasks[min(self.asked, len(self.tasks) - 1)]
            self.asked += 1
            return httpx.Response(200, json=[row])
        if request.method == "GET":
            rows = [{"id": i, "name": n} for n, i in self.labels[kind].items()]
            return httpx.Response(200, json={"next": None, "results": rows})
        made = json.loads(request.content)
        assert made["matching_algorithm"] == 0
        ident = 100 + sum(len(v) for v in self.labels.values())
        self.labels[kind][made["name"]] = ident
        return httpx.Response(201, json={"id": ident, "name": made["name"]})

    def form(self, n: int = 0) -> dict[str, list[str]]:
        """The text fields of an upload, and the file's bytes under `document`."""
        up = self.uploads[n]
        boundary = up["type"].split("boundary=")[1].encode()
        fields: dict[str, list[str]] = {}
        for part in up["body"].split(b"--" + boundary)[1:-1]:
            head, _, value = part.partition(b"\r\n\r\n")
            name = head.split(b'name="')[1].split(b'"')[0].decode()
            value = value.removesuffix(b"\r\n")
            fields.setdefault(name, []).append(value if name == "document" else value.decode())
            if name == "document":
                fields["filename"] = [head.split(b'filename="')[1].split(b'"')[0].decode()]
        return fields


@pytest.fixture
def hub(store):
    inbox.ensure_tables(store)
    store.add_service(Service(id="paperless", name="Paperless", group="Documents", port=8010,
                              widget="paperless"))
    store.put_cache("hosts", TAILNET)
    return store


async def no_wait(_: float) -> None:
    return None


def file(store, item: int, fake: FakePaperless, filing: Filing | None = None):
    return asyncio.run(inbox_filing.file_item(
        store, CFG, item, filing or Filing("BHV certificate"), httpx.MockTransport(fake), no_wait))


def test_one_file_goes_as_it_is_with_its_labels_and_the_item_is_gone(hub):
    data = pdf()
    item = inbox.add(hub, "BHV, valid two years", [inbox.Upload("scan.pdf", inbox.PDF, data)])
    fake = FakePaperless()
    filing = Filing("BHV certificate", date(2026, 11, 20), "NIBHV training", "certificate",
                    ("personal", "BHV", "BHV"))

    answer = file(hub, item, fake, filing)

    assert answer == {"status": "filed", "item": item, "document_id": 42,
                      "link": "https://nas.example.ts.net:18010/documents/42/details",
                      "created_labels": ["correspondent NIBHV training", "tag BHV"]}
    form = fake.form()
    assert form["document"] == [data] and form["filename"] == ["BHV certificate.pdf"]
    assert form["title"] == ["BHV certificate"] and form["created"] == ["2026-11-20"]
    assert form["document_type"] == ["4"]  # "certificate" found without case
    assert form["tags"] == ["7", str(fake.labels["tags"]["BHV"])]
    assert inbox.get(hub, item) is None and not (inbox.folder(hub) / str(item)).exists()


def test_several_files_are_joined_into_one_pdf_in_their_order(hub):
    item = inbox.add(hub, None, [inbox.Upload("p1.pdf", inbox.PDF, pdf(2)),
                                 inbox.Upload("p3.jpg", inbox.JPEG, jpeg())])
    fake = FakePaperless()

    file(hub, item, fake, Filing("Letter: rent / 2027?"))

    form = fake.form()
    assert form["filename"] == ["Letter rent 2027.pdf"]
    joined = PdfReader(io.BytesIO(form["document"][0]))
    assert len(joined.pages) == 3


def test_a_heic_photo_cannot_be_joined(hub):
    item = inbox.add(hub, None, [inbox.Upload("a.pdf", inbox.PDF, pdf()),
                                 inbox.Upload("b.heic", inbox.HEIC, HEIC)])
    with pytest.raises(FilingError, match="HEIC photo can only be filed on its own"):
        file(hub, item, FakePaperless())
    assert inbox.get(hub, item) is not None


def test_a_slow_task_is_answered_as_processing_and_never_uploaded_twice(hub, monkeypatch):
    monkeypatch.setattr(paperless, "WAIT_SECONDS", 4.0)
    item = inbox.add(hub, None, [inbox.Upload("a.pdf", inbox.PDF, pdf())])
    fake = FakePaperless(tasks=[v3("started")] * 3 + [v3("success", document_id=43)])

    first = file(hub, item, fake)
    assert first["status"] == "processing" and fake.asked == 3
    assert inbox.get(hub, item)["paperless_task"] == "task-1"

    second = file(hub, item, fake)
    assert (second["status"], second["document_id"]) == ("filed", 43)
    assert len(fake.uploads) == 1


def test_a_refused_document_keeps_the_item_for_another_try(hub):
    item = inbox.add(hub, None, [inbox.Upload("a.pdf", inbox.PDF, pdf())])
    fake = FakePaperless(tasks=[v3("failure", error_message="The file could not be read.")])

    with pytest.raises(FilingError, match="The file could not be read"):
        file(hub, item, fake)
    assert inbox.get(hub, item)["paperless_task"] is None


def test_a_duplicate_names_the_document_paperless_already_has(hub):
    item = inbox.add(hub, None, [inbox.Upload("a.pdf", inbox.PDF, pdf())])
    # v3.5 counts a duplicate as a success, with the original in related_document_ids too.
    fake = FakePaperless(tasks=[v3("success", duplicate_of=12)])

    with pytest.raises(FilingError, match=r"already has it \(duplicate of #12\)"):
        file(hub, item, fake)
    assert inbox.get(hub, item) is not None


@pytest.mark.parametrize("row, filed", [
    ({"status": "SUCCESS", "related_document": "43"}, 43),
    ({"status": "FAILURE", "result": "Not consuming a.pdf: It is a duplicate of BHV (#12)."},
     None),
])
def test_an_older_paperless_is_still_understood(hub, row, filed):
    item = inbox.add(hub, None, [inbox.Upload("a.pdf", inbox.PDF, pdf())])
    fake = FakePaperless(tasks=[row])

    if filed:
        assert file(hub, item, fake)["document_id"] == filed
    else:
        with pytest.raises(FilingError, match=r"duplicate of BHV \(#12\)"):
            file(hub, item, fake)


def test_a_key_paperless_refuses_is_named(hub):
    item = inbox.add(hub, None, [inbox.Upload("a.pdf", inbox.PDF, pdf())])
    with pytest.raises(FilingError, match="PAPERLESS_API_KEY"):
        file(hub, item, FakePaperless(refuse=403))
    assert inbox.get(hub, item)["paperless_task"] is None


def test_a_note_only_item_and_a_hub_without_paperless_say_what_to_do(hub, store):
    note = inbox.add(hub, "Frame number WTU123", [])
    with pytest.raises(FilingError, match="done_inbox_item"):
        file(hub, note, FakePaperless())
    with pytest.raises(FilingError, match="No inbox item"):
        file(hub, 999, FakePaperless())
    item = inbox.add(hub, None, [inbox.Upload("a.pdf", inbox.PDF, pdf())])
    with pytest.raises(FilingError, match="has no Paperless"):
        asyncio.run(inbox_filing.file_item(hub, {}, item, Filing("x")))


def test_the_document_link_uses_what_the_tailnet_offers(hub):
    conn = paperless.connection(CFG, hub)
    assert paperless.document_link(hub, conn, 5) == "https://nas.example.ts.net:18010/documents/5/details"
    hub.put_cache("hosts", {"tailscale": {"dns_name": "nas.example.ts.net", "ip": "100.64.0.1"}})
    assert paperless.document_link(hub, conn, 5) == "http://100.64.0.1:8010/documents/5/details"
    hub.put_cache("hosts", {})
    assert paperless.document_link(hub, conn, 5) is None


# --- over MCP ---------------------------------------------------------------------------


def mcp(store, monkeypatch, fake: FakePaperless | None, calls: list[tuple[str, dict]], token=True):
    if fake is not None:
        real = paperless.client
        mock = httpx.MockTransport(fake)
        monkeypatch.setattr(paperless, "client", lambda transport=None: real(mock))
    monkeypatch.setattr(paperless, "POLL_SECONDS", 0.0)
    server = mcp_server.build(lambda: store, lambda: CFG, writes=token)

    async def ask():
        async with Client(server) as client:
            return [await client.call_tool(name, args) for name, args in calls]

    return asyncio.run(ask())


def test_claude_lists_the_inbox_oldest_first_with_urls_to_download(hub, monkeypatch):
    old = inbox.add(hub, "BHV", [inbox.Upload("bhv.pdf", inbox.PDF, pdf())], NOW_OLD)
    new = inbox.add(hub, "Frame number", [], NOW_NEW)
    [listed] = mcp(hub, monkeypatch, None, [("inbox_items", {})], token=False)
    items = listed.structured_content["items"]
    assert [i["id"] for i in items] == [old, new]
    assert items[0]["files"] == [{"name": "bhv.pdf", "type": inbox.PDF, "size": len(pdf()),
                                  "url": f"https://hub.example.ts.net/api/inbox/{old}/files/1"}]


def test_claude_reads_the_labels_files_an_item_and_drops_a_note(hub, monkeypatch):
    item = inbox.add(hub, "BHV", [inbox.Upload("bhv.pdf", inbox.PDF, pdf())])
    note = inbox.add(hub, "Frame number", [])
    fake = FakePaperless()
    labels, filed, bad_date, dropped, again = mcp(hub, monkeypatch, fake, [
        ("paperless_labels", {}),
        ("file_inbox_item", {"item_id": item, "title": "BHV certificate", "created": "2026-11-20",
                             "document_type": "Certificate", "tags": ["Personal"]}),
        ("file_inbox_item", {"item_id": note, "title": "x", "created": "20-11-2026"}),
        ("done_inbox_item", {"item_id": note}),
        ("done_inbox_item", {"item_id": note}),
    ])
    assert labels.structured_content == {"correspondents": ["Gemeente Eindhoven"],
                                         "document_types": ["Certificate"], "tags": ["Personal"]}
    assert filed.structured_content["document_id"] == 42
    assert bad_date.is_error and "YYYY-MM-DD" in bad_date.content[0].text
    assert dropped.structured_content == {"ok": True, "removed": note, "waiting": 0}
    assert again.is_error and "No inbox item" in again.content[0].text


def test_a_run_ends_with_one_message_a_warning_when_something_needs_the_owner(hub, monkeypatch):
    sent = []

    async def notify(s, cfg, **kw):
        sent.append(kw)
        return core.AlertMessage(id=1, ts=datetime.now(UTC), source=kw["source"],
                                 category=kw["category"], severity=kw["severity"],
                                 title=kw["title"], body=kw["body"], chat="nas", status="sent",
                                 error=None, sent_at=datetime.now(UTC), channel="ntfy")

    monkeypatch.setattr(core, "notify", notify)
    calm, needs, empty = mcp(hub, monkeypatch, None, [
        ("send_inbox_report", {"title": " 2 filed ", "body": "BHV certificate\nInsurance"}),
        ("send_inbox_report", {"title": "1 filed, 1 needs you", "needs_you": True}),
        ("send_inbox_report", {"title": "  "}),
    ])
    assert calm.structured_content == {"ok": True, "status": "sent", "channel": "ntfy"}
    assert [(m["category"], m["severity"], m["title"]) for m in sent] == [
        ("inbox", "info", "2 filed"), ("inbox", "warning", "1 filed, 1 needs you")]
    assert sent[0]["body"] == "BHV certificate\nInsurance" and "bypass_quiet" not in sent[0]
    assert empty.is_error and needs.structured_content["ok"]
