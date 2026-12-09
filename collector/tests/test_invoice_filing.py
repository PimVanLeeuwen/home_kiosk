from __future__ import annotations

import asyncio
from datetime import date

import httpx
import pytest
from fastapi.testclient import TestClient

from app import invoice_filing, invoices, main
from app.invoices import Draft, Line, Parties, Period
from app.models import Service

from .test_inbox_filing import CFG, TAILNET, FakePaperless, no_wait, v3

IBAN = "NL91ABNA0417164300"  # the standard example IBAN, not anyone's account
DETAILS = Parties(sender_name="Sender", iban=IBAN, client_name="Client Vereniging")
APRIL = date(2027, 4, 1)


@pytest.fixture
def hub(store):
    invoices.ensure_tables(store)
    store.add_service(Service(id="paperless", name="Paperless", group="Documents", port=8010,
                              widget="paperless"))
    store.put_cache("hosts", TAILNET)
    invoices.put_parties(store, DETAILS)
    return store


def sent(store, issued: date = APRIL) -> int:
    made = invoices.add(store, Draft(issued=issued, period=Period(year=2027, quarter=1),
                                     fee=Line(description="Beheer", cents=15000)))
    invoices.mark_sent(store, made.id, date(2027, 4, 2))
    return made.id


def file(store, invoice_id: int, fake: FakePaperless, cfg=CFG) -> str | None:
    return asyncio.run(invoice_filing.file_one(store, cfg, invoice_id, httpx.MockTransport(fake),
                                               no_wait, seconds=4))


def test_a_sent_invoice_goes_to_paperless_with_its_labels(hub):
    invoice_id = sent(hub)
    fake = FakePaperless()

    assert file(hub, invoice_id, fake) == "filed"
    form = fake.form()
    assert form["title"] == ["Factuur 2027-01"] and form["created"] == ["2027-04-01"]
    assert form["filename"] == ["Factuur 2027-01.pdf"] and form["document"][0].startswith(b"%PDF")
    assert form["correspondent"] == [str(fake.labels["correspondents"]["Client Vereniging"])]
    assert form["document_type"] == [str(fake.labels["document_types"]["Invoice"])]
    assert form["tags"] == [str(fake.labels["tags"]["Work"])]
    found = invoices.get(hub, invoice_id)
    assert (found.paperless, found.paperless_document) == ("filed", 42)
    # Filed is filed: nothing goes again.
    assert file(hub, invoice_id, fake) == "filed" and len(fake.uploads) == 1


def test_a_task_still_running_is_followed_not_sent_again(hub):
    invoice_id = sent(hub)
    fake = FakePaperless(tasks=[v3("started")] * 5 + [v3("success", document_id=43)])

    assert file(hub, invoice_id, fake) == "filing"
    assert invoices.get(hub, invoice_id).paperless == "filing"
    assert file(hub, invoice_id, fake) == "filed"
    assert len(fake.uploads) == 1 and invoices.get(hub, invoice_id).paperless_document == 43


def test_a_duplicate_counts_as_filed(hub):
    invoice_id = sent(hub)
    assert file(hub, invoice_id, FakePaperless(tasks=[v3("failure", duplicate_of=17)])) == "filed"
    assert invoices.get(hub, invoice_id).paperless_document == 17


def test_a_refusal_is_kept_and_the_next_try_uploads_again(hub):
    invoice_id = sent(hub)
    failing = FakePaperless(tasks=[v3("failure", error_message="Not a PDF.")])
    assert file(hub, invoice_id, failing) == "failed"
    found = invoices.get(hub, invoice_id)
    assert (found.paperless, found.paperless_problem) == ("failed", "Not a PDF.")

    working = FakePaperless()
    assert file(hub, invoice_id, working) == "filed"
    assert len(working.uploads) == 1 and invoices.get(hub, invoice_id).paperless_problem is None


def test_paperless_down_or_missing_is_a_reason_not_an_error(hub):
    invoice_id = sent(hub)
    assert file(hub, invoice_id, FakePaperless(refuse=403)) == "failed"
    assert "refused the hub's key" in invoices.get(hub, invoice_id).paperless_problem
    assert file(hub, invoice_id, FakePaperless(), cfg={"timezone": "Europe/Amsterdam"}) == "failed"
    assert invoices.get(hub, invoice_id).paperless_problem == invoice_filing.NO_PAPERLESS


def test_drafts_are_left_alone_and_the_round_files_every_sent_one(hub):
    draft = invoices.add(hub, Draft(issued=APRIL, period=Period(year=2027, quarter=1),
                                    fee=Line(description="Beheer", cents=1)))
    assert file(hub, draft.id, FakePaperless()) is None
    assert invoices.get(hub, draft.id).paperless is None

    first, second = sent(hub, date(2027, 1, 2)), sent(hub, date(2027, 4, 3))
    fake = FakePaperless()
    asyncio.run(invoice_filing.file_waiting(CFG, hub, httpx.MockTransport(fake)))
    assert len(fake.uploads) == 2
    assert [i.id for i in invoices.to_file(hub)] == []
    assert {invoices.get(hub, i).paperless for i in (first, second)} == {"filed"}


def test_invoices_from_before_filing_get_the_new_columns(store):
    with store.connect() as conn:
        conn.executescript("""CREATE TABLE invoice (id INTEGER PRIMARY KEY, year INTEGER NOT NULL,
            seq INTEGER NOT NULL, issued TEXT NOT NULL, period TEXT NOT NULL, costs TEXT NOT NULL,
            fee TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'draft', sent_on TEXT, paid_on TEXT,
            parties TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
            UNIQUE (year, seq));""")
    invoices.ensure_tables(store)
    made = invoices.add(store, Draft(issued=APRIL, period=Period(year=2027, quarter=1),
                                     fee=Line(description="Beheer", cents=1)))
    assert invoices.get(store, made.id).paperless_document is None


def test_the_page_sees_where_it_stands_and_can_try_again(hub, monkeypatch):
    main.app.state.store = hub
    main.app.state.config = CFG
    client = TestClient(main.app, headers={"origin": "http://testserver"})
    tries: list[int] = []

    async def fake_file(store, cfg, invoice_id, transport=None, sleep=None, seconds=30.0):
        tries.append(invoice_id)
        invoices.set_filing(store, invoice_id, document=42)
        return "filed"

    monkeypatch.setattr(invoice_filing, "file_one", fake_file)
    made = invoices.add(hub, Draft(issued=APRIL, period=Period(year=2027, quarter=1),
                                   fee=Line(description="Beheer", cents=1)))
    shown = client.get("/api/invoices").json()["invoices"][0]
    assert (shown["paperless"], shown["paperless_link"]) == (None, None)
    assert "paperless_task" not in shown

    client.post(f"/api/invoices/{made.id}/sent", json={})  # files it in the background
    assert tries == [made.id]
    shown = client.get("/api/invoices").json()["invoices"][0]
    assert shown["paperless"] == "filed"
    assert shown["paperless_link"] == "https://nas.example.ts.net:18010/documents/42/details"

    assert client.post(f"/api/invoices/{made.id}/file", json={}).status_code == 200
    assert tries == [made.id, made.id]
    monkeypatch.setattr(invoice_filing, "file_one", lambda *a, **k: asyncio.sleep(0))
    assert client.post("/api/invoices/999/file", json={}).status_code == 404
