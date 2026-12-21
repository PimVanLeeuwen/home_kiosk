from __future__ import annotations

import asyncio
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from mcp.client import Client

from app import main, mcp_server, paperless
from app import quick_reference as quick
from app.models import Service

CFG = {"timezone": "Europe/Amsterdam", "hub": {"url": "http://hub:8000/"},
       "widgets": {"host": "nas", "keys": {"paperless": "secret"}}}
TAILNET = {"tailscale": {"dns_name": "nas.example.ts.net", "https_ports": {"8010": 18010}}}
PDF = b"%PDF-1.7\n%%EOF\n"


class FakePaperless:
    """Paperless, read only: document 1 is a tagged green card, 2 an untagged policy, 3 a
    tagged passport (type ID), 4 a tagged photo with no archive."""

    def __init__(self, tagged: bool = True):
        self.labels = {"correspondents": {}, "document_types": {"Policy": 4, "id": 5},
                       "tags": {"Car": 8} | ({"quick reference": 12} if tagged else {})}
        self.docs: dict[int, dict[str, Any]] = {
            1: {"id": 1, "title": "Groene kaart Volvo", "created": "2026-01-01",
                "modified": "2026-12-20T10:00:00Z", "original_file_name": "kaart.pdf",
                "document_type": 4, "tags": [8, 12]},
            2: {"id": 2, "title": "Polis", "document_type": 4, "tags": [8]},
            3: {"id": 3, "title": "Paspoort", "document_type": 5, "tags": [12]},
            4: {"id": 4, "title": "Kenteken", "document_type": None, "tags": [12]},
        }
        self.downloads: list[int] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.headers["authorization"] == "Token secret"
        parts = request.url.path.strip("/").split("/")
        if parts[1] == "documents" and len(parts) == 2:
            assert request.url.params["tags__id__all"] == "12"
            rows = [d for d in self.docs.values() if 12 in d["tags"]]
            return httpx.Response(200, json={"count": len(rows), "results": rows})
        if parts[1] == "documents" and len(parts) == 4 and parts[3] == "download":
            ident = int(parts[2])
            self.downloads.append(ident)
            if ident == 4:
                return httpx.Response(200, content=b"\xff\xd8\xff", headers={
                    "content-type": "image/jpeg"})
            return httpx.Response(200, content=PDF, headers={
                "content-type": "application/pdf; charset=binary"})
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


def fake_client(monkeypatch, fake):
    real = paperless.client
    monkeypatch.setattr(paperless, "client", lambda transport=None: real(httpx.MockTransport(fake)))


def run(fake, work):
    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(fake)) as http:
            return await work(http, paperless.Connection("http://nas:8010", "secret", 8010))
    return asyncio.run(go())


def test_the_listing_has_the_tagged_documents_and_leaves_identity_papers_out(hub):
    found = run(FakePaperless(), lambda http, conn: quick.listing(
        http, conn, hub, "http://hub:8000"))

    assert found["tag"] == "Quick reference"
    assert [d["id"] for d in found["documents"]] == [1, 4]
    card = found["documents"][0]
    assert card == {"id": 1, "title": "Groene kaart Volvo", "created": "2026-01-01",
                    "modified": "2026-12-20T10:00:00Z", "file": "kaart.pdf",
                    "document_type": "Policy",
                    "link": "https://nas.example.ts.net:18010/documents/1/details",
                    "url": "http://hub:8000/api/inbox/quick-reference/1"}
    assert found["left_out"] == [{"id": 3, "title": "Paspoort",
                                  "reason": "an identity paper: it stays in Paperless only"}]


def test_without_the_tag_in_paperless_nothing_is_listed(hub):
    found = run(FakePaperless(tagged=False), lambda http, conn: quick.listing(
        http, conn, hub, "http://hub:8000"))
    assert found == {"tag": "Quick reference", "documents": [], "left_out": []}


def test_a_tagged_document_downloads_with_its_type():
    fake = FakePaperless()
    pdf = run(fake, lambda http, conn: quick.download(http, conn, 1))
    photo = run(fake, lambda http, conn: quick.download(http, conn, 4))

    assert (pdf.data, pdf.content_type, pdf.name) == (PDF, "application/pdf", "paperless-1.pdf")
    assert (photo.content_type, photo.name) == ("image/jpeg", "paperless-4.jpg")


@pytest.mark.parametrize("ident", [2, 3, 9])  # untagged, an identity paper, missing
def test_anything_else_is_not_served_and_never_downloaded(ident):
    fake = FakePaperless()
    with pytest.raises(quick.NotServed):
        run(fake, lambda http, conn: quick.download(http, conn, ident))
    assert fake.downloads == []


def test_a_file_over_the_limit_is_refused(monkeypatch):
    monkeypatch.setattr(quick, "MAX_BYTES", 4)
    with pytest.raises(paperless.PaperlessError, match="over"):
        run(FakePaperless(), lambda http, conn: quick.download(http, conn, 1))


@pytest.fixture
def client(hub, monkeypatch):
    fake = FakePaperless()
    fake_client(monkeypatch, fake)
    main.app.state.store = hub
    main.app.state.config = CFG
    return TestClient(main.app), fake


def test_the_hub_serves_a_tagged_file_as_an_attachment(client):
    http, _ = client
    answer = http.get("/api/inbox/quick-reference/1")

    assert answer.status_code == 200 and answer.content == PDF
    assert answer.headers["content-type"] == "application/pdf"
    assert answer.headers["content-disposition"] == 'attachment; filename="paperless-1.pdf"'
    assert answer.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("ident", [2, 3, 9])
def test_the_hub_answers_404_for_anything_untagged(client, ident):
    http, fake = client
    assert http.get(f"/api/inbox/quick-reference/{ident}").status_code == 404
    assert fake.downloads == []


def test_the_hub_answers_502_when_paperless_fails(hub, monkeypatch):
    fake_client(monkeypatch, lambda request: httpx.Response(500))
    main.app.state.store = hub
    main.app.state.config = CFG
    assert TestClient(main.app).get("/api/inbox/quick-reference/1").status_code == 502


def test_the_hub_answers_503_without_paperless(store):
    main.app.state.store = store
    main.app.state.config = CFG
    assert TestClient(main.app).get("/api/inbox/quick-reference/1").status_code == 503


def test_claude_lists_them_over_mcp_without_the_write_token(hub, monkeypatch):
    fake_client(monkeypatch, FakePaperless())
    server = mcp_server.build(lambda: hub, lambda: CFG)

    async def ask():
        async with Client(server) as client:
            return await client.call_tool("quick_reference_documents", {})

    found = asyncio.run(ask()).structured_content
    assert [d["url"] for d in found["documents"]] == [
        "http://hub:8000/api/inbox/quick-reference/1",
        "http://hub:8000/api/inbox/quick-reference/4"]
