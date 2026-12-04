from __future__ import annotations

import asyncio
from typing import Any

import httpx
import pytest
from mcp.client import Client

from app import mcp_server, paperless
from app import paperless_documents as sweep
from app.models import Service

CFG = {"timezone": "Europe/Amsterdam", "widgets": {"host": "nas", "keys": {"paperless": "secret"}}}
TAILNET = {"tailscale": {"dns_name": "nas.example.ts.net", "https_ports": {"8010": 18010}}}


class FakePaperless:
    """Paperless with five documents, read only: any other method fails the test."""

    def __init__(self):
        self.labels = {"correspondents": {"TU/e": 1}, "document_types": {"Certificate": 4},
                       "tags": {"Personal": 7, "Car": 8}}
        self.docs: dict[int, dict[str, Any]] = {
            i: {"id": i, "title": f"Doc {i}", "created": "2026-01-0" + str(i),
                "added": "2026-02-01T10:00:00Z", "original_file_name": f"{i}.pdf",
                "correspondent": None, "document_type": None, "tags": [], "content": f"Text {i}"}
            for i in range(1, 6)}
        self.docs[2].update(correspondent=1, document_type=4, tags=[7, 99],
                            content="BHV " * 1000)

    def __call__(self, request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.headers["authorization"] == "Token secret"
        parts = request.url.path.strip("/").split("/")
        if parts[1] == "documents" and len(parts) == 2:
            params = request.url.params
            assert params["ordering"] == "id" and "content" in params["fields"]
            number, size = int(params["page"]), int(params["page_size"])
            rows = [self.docs[i] for i in sorted(self.docs)][(number - 1) * size:number * size]
            if not rows:
                return httpx.Response(404, json={"detail": "Invalid page."})
            return httpx.Response(200, json={"count": len(self.docs), "results": rows})
        if parts[1] == "documents":
            ident = int(parts[2])
            if ident not in self.docs:
                return httpx.Response(404)
            return httpx.Response(200, json=self.docs[ident])
        rows = [{"id": i, "name": n} for n, i in self.labels[parts[1]].items()]
        return httpx.Response(200, json={"next": None, "results": rows})


@pytest.fixture
def hub(store):
    store.add_service(Service(id="paperless", name="Paperless", group="Documents", port=8010,
                              widget="paperless"))
    store.put_cache("hosts", TAILNET)
    return store


def run(work):
    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(FakePaperless())) as http:
            return await work(http, paperless.Connection("http://nas:8010", "secret", 8010))
    return asyncio.run(go())


def test_a_page_names_the_labels_and_cuts_the_text(hub):
    found = run(lambda http, conn: sweep.page(http, conn, hub, 1, 2, 100))

    assert (found["count"], found["page"], found["pages"]) == (5, 1, 3)
    first, second = found["documents"]
    assert first["id"] == 1 and first["correspondent"] is None and first["tags"] == []
    assert (second["correspondent"], second["document_type"]) == ("TU/e", "Certificate")
    assert second["tags"] == ["Personal", "99"]  # a tag Paperless no longer lists keeps its id
    assert second["link"] == "https://nas.example.ts.net:18010/documents/2/details"
    assert len(second["text"]) == 100 and second["text_cut"] is True


def test_the_last_page_and_past_it(hub):
    last = run(lambda http, conn: sweep.page(http, conn, hub, 3, 2))
    assert [d["id"] for d in last["documents"]] == [5]
    with pytest.raises(paperless.PaperlessError, match="no page 4"):
        run(lambda http, conn: sweep.page(http, conn, hub, 4, 2))


def test_sizes_stay_within_bounds(hub):
    found = run(lambda http, conn: sweep.page(http, conn, hub, 0, 1000, 10**6))
    assert found["page"] == 1 and found["pages"] == 1 and len(found["documents"]) == 5


def test_one_document_comes_with_its_whole_text(hub):
    doc = run(lambda http, conn: sweep.document(http, conn, hub, 2))
    assert doc["text"] == "BHV " * 1000 and doc["text_cut"] is False
    with pytest.raises(paperless.PaperlessError, match="no document #9"):
        run(lambda http, conn: sweep.document(http, conn, hub, 9))


def test_claude_reads_paperless_over_mcp_without_the_write_token(hub, monkeypatch):
    real = paperless.client
    monkeypatch.setattr(paperless, "client",
                        lambda transport=None: real(httpx.MockTransport(FakePaperless())))
    server = mcp_server.build(lambda: hub, lambda: CFG)

    async def ask():
        async with Client(server) as client:
            return (await client.call_tool("paperless_documents", {"page_size": 3}),
                    await client.call_tool("paperless_document", {"document_id": 2}),
                    await client.call_tool("paperless_document", {"document_id": 9}))

    listed, one, missing = asyncio.run(ask())
    assert [d["id"] for d in listed.structured_content["documents"]] == [1, 2, 3]
    assert one.structured_content["title"] == "Doc 2"
    assert missing.is_error and "no document #9" in missing.content[0].text
