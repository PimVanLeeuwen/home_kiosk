from __future__ import annotations

import asyncio
import json
from typing import Any

import httpx
import pytest
from mcp.client import Client

from app import inbox_mail, mcp_server, paperless
from app.inbox_filing import Filing, FilingError
from app.models import Service

CFG = {"timezone": "Europe/Amsterdam", "widgets": {"host": "nas", "keys": {"paperless": "secret"}}}
TAILNET = {"tailscale": {"dns_name": "nas.example.ts.net", "https_ports": {"8010": 18010}}}


class FakePaperless:
    """Paperless with three documents: two from the Hub inbox label (tag 9), one filed."""

    def __init__(self, change: int = 200):
        self.labels: dict[str, dict[str, int]] = {
            "correspondents": {"TU/e": 1}, "document_types": {"Certificate": 4},
            "tags": {"Personal": 7, "Hub inbox": 9}}
        self.docs: dict[int, dict[str, Any]] = {
            31: {"id": 31, "title": "Fwd: your policy", "created": "2026-12-01",
                 "added": "2026-12-03T10:00:00Z", "original_file_name": "policy.pdf",
                 "content": "Polis " * 2000, "tags": [9]},
            32: {"id": 32, "title": "Booking confirmed", "created": "2026-12-02",
                 "added": "2026-12-03T11:00:00Z", "original_file_name": "mail.eml",
                 "content": "Your stay", "tags": [9, 7]},
            40: {"id": 40, "title": "Old", "tags": [7]}}
        self.patched: list[tuple[int, dict[str, Any]]] = []
        self.change = change

    def __call__(self, request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"] == "Token secret"
        parts = request.url.path.strip("/").split("/")
        if parts[1] == "documents" and len(parts) == 2:
            tag = int(request.url.params["tags__id__all"])
            assert request.url.params["ordering"] == "added"
            rows = sorted((d for d in self.docs.values() if tag in d["tags"]),
                          key=lambda d: d["added"])
            return httpx.Response(200, json={"next": None, "results": rows})
        if parts[1] == "documents":
            ident = int(parts[2])
            if ident not in self.docs:
                return httpx.Response(404)
            if request.method == "PATCH":
                if self.change != 200:
                    return httpx.Response(self.change)
                body = json.loads(request.content)
                self.patched.append((ident, body))
                self.docs[ident].update(body)
            return httpx.Response(200, json=self.docs[ident])
        kind = parts[1]
        if request.method == "GET":
            rows = [{"id": i, "name": n} for n, i in self.labels[kind].items()]
            return httpx.Response(200, json={"next": None, "results": rows})
        made = json.loads(request.content)
        ident = 100 + sum(len(v) for v in self.labels.values())
        self.labels[kind][made["name"]] = ident
        return httpx.Response(201, json={"id": ident, "name": made["name"]})


@pytest.fixture
def hub(store):
    store.add_service(Service(id="paperless", name="Paperless", group="Documents", port=8010,
                              widget="paperless"))
    store.put_cache("hosts", TAILNET)
    return store


def run(fake: FakePaperless, work):
    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(fake)) as http:
            return await work(http, paperless.Connection("http://nas:8010", "secret", 8010))
    return asyncio.run(go())


def test_the_waiting_mail_is_listed_oldest_first_with_the_start_of_its_text(hub):
    found = run(FakePaperless(), inbox_mail.waiting)

    assert [d["id"] for d in found] == [31, 32]
    assert found[0]["file"] == "policy.pdf" and found[0]["text_cut"] is True
    assert len(found[0]["text"]) == inbox_mail.TEXT_CHARS
    assert found[1]["text"] == "Your stay" and found[1]["text_cut"] is False


def test_nothing_waits_before_paperless_has_the_tag(hub):
    fake = FakePaperless()
    del fake.labels["tags"]["Hub inbox"]
    assert run(fake, inbox_mail.waiting) == []


def test_filing_names_and_labels_it_and_takes_the_tag_off(hub):
    fake = FakePaperless()
    filing = Filing("Car insurance policy", None, "a.s.r.", "certificate", ("Car", "personal"))

    answer = run(fake, lambda http, conn: inbox_mail.file_document(http, conn, hub, 32, filing))

    assert answer == {"status": "filed", "document_id": 32,
                      "link": "https://nas.example.ts.net:18010/documents/32/details",
                      "created_labels": ["correspondent a.s.r.", "tag Car"]}
    [(ident, body)] = fake.patched
    car = fake.labels["tags"]["Car"]
    assert ident == 32 and body == {"title": "Car insurance policy", "tags": [7, car],
                                    "correspondent": fake.labels["correspondents"]["a.s.r."],
                                    "document_type": 4}  # "certificate" found without case


def test_only_a_waiting_document_can_be_filed(hub):
    fake = FakePaperless()
    for ident, words in ((40, "not waiting"), (99, "no document #99")):
        with pytest.raises(FilingError, match=words):
            run(fake, lambda http, conn, i=ident: inbox_mail.file_document(
                http, conn, hub, i, Filing("x")))
    assert fake.patched == []


def test_a_key_that_may_not_change_documents_is_named(hub):
    with pytest.raises(paperless.PaperlessError, match="may not change documents"):
        run(FakePaperless(change=403), lambda http, conn: inbox_mail.file_document(
            http, conn, hub, 31, Filing("x")))


def test_claude_lists_and_files_mail_over_mcp(hub, monkeypatch):
    fake = FakePaperless()
    real = paperless.client
    monkeypatch.setattr(paperless, "client",
                        lambda transport=None: real(httpx.MockTransport(fake)))
    server = mcp_server.build(lambda: hub, lambda: CFG, writes=True)

    async def ask():
        async with Client(server) as client:
            return [await client.call_tool(name, args) for name, args in [
                ("mailed_documents", {}),
                ("file_mailed_document", {"document_id": 31, "title": "Policy",
                                          "created": "2026-12-01", "tags": ["Car"]}),
                ("file_mailed_document", {"document_id": 31, "title": "Policy"}),
                ("mailed_documents", {}),
            ]]

    listed, filed, again, after = asyncio.run(ask())
    assert listed.structured_content["waiting"] == 2
    assert filed.structured_content["document_id"] == 31
    assert fake.patched[0][1]["created"] == "2026-12-01"
    assert again.is_error and "not waiting" in again.content[0].text
    assert [d["id"] for d in after.structured_content["documents"]] == [32]
