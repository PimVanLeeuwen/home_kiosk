from __future__ import annotations

from datetime import UTC, date, datetime

import pytest
from fastapi.testclient import TestClient

from app import invoices, main
from app.invoices import Draft, InvoiceError, Line, Parties, Period

CFG = {"timezone": "Europe/Amsterdam"}
APRIL = date(2027, 4, 1)
NOW = datetime(2027, 4, 1, 9, 0, tzinfo=UTC)
IBAN = "NL91ABNA0417164300"  # the standard example IBAN, not anyone's account
READY = Parties(sender_name="Sender", sender_address="Street 1\n1234 AB Town", iban=IBAN,
                client_name="Client", client_address="Box 1\n5600 MB Town", fee_cents=15000)


def draft(issued: date = APRIL, quarter: int = 1, fee: int = 15000) -> Draft:
    return Draft(issued=issued, period=Period(year=issued.year, quarter=quarter),
                 costs=[Line(description="Hosting server, januari t/m maart", cents=2178),
                        Line(description="Domeinnaam, jaarregistratie", cents=1149)],
                 fee=Line(description="Beheer", cents=fee))


@pytest.fixture
def inv_store(store):
    invoices.ensure_tables(store)
    return store


def numbers(store) -> list[str]:
    return [i.number for i in invoices.all_invoices(store)]


def test_numbers_count_up_per_year_without_gaps(inv_store):
    invoices.add(inv_store, draft(date(2026, 12, 30), 4))
    invoices.add(inv_store, draft())
    invoices.add(inv_store, draft(date(2027, 7, 1), 2))
    assert numbers(inv_store) == ["2027-02", "2027-01", "2026-01"]
    with pytest.raises(InvoiceError):  # not the newest
        invoices.delete(inv_store, invoices.all_invoices(inv_store)[1].id)
    newest = invoices.all_invoices(inv_store)[0]
    assert invoices.delete(inv_store, newest.id)
    assert invoices.add(inv_store, draft(date(2027, 7, 1), 2)).number == "2027-02"
    assert not invoices.delete(inv_store, 999)


def test_totals_split_costs_and_fee(inv_store):
    made = invoices.add(inv_store, draft())
    assert (made.costs_cents, made.fee.cents, made.total_cents) == (3327, 15000, 18327)
    shown = invoices.shown(made)
    assert (shown["costs_cents"], shown["total_cents"]) == (3327, 18327)


def test_a_draft_changes_but_keeps_its_year(inv_store):
    made = invoices.add(inv_store, draft())
    assert invoices.change(inv_store, made.id, draft(date(2027, 4, 3), fee=20000))
    assert invoices.get(inv_store, made.id).fee.cents == 20000
    with pytest.raises(InvoiceError):
        invoices.change(inv_store, made.id, draft(date(2028, 1, 2)))
    assert not invoices.change(inv_store, 999, draft())


def test_sent_locks_the_invoice_and_keeps_the_details_it_went_out_with(inv_store):
    made = invoices.add(inv_store, draft())
    with pytest.raises(InvoiceError):  # Settings, Invoices not filled in
        invoices.mark_sent(inv_store, made.id, APRIL)
    invoices.put_parties(inv_store, READY)
    with pytest.raises(InvoiceError):  # only a sent invoice gets paid
        invoices.mark_paid(inv_store, made.id, APRIL)
    assert invoices.mark_sent(inv_store, made.id, APRIL)
    invoices.put_parties(inv_store, READY.model_copy(update={"sender_address": "New 2"}))
    sent = invoices.get(inv_store, made.id)
    assert (sent.status, sent.sent_on, sent.parties.sender_address) == (
        "sent", APRIL, "Street 1\n1234 AB Town")
    for act in (lambda: invoices.change(inv_store, made.id, draft()),
                lambda: invoices.delete(inv_store, made.id),
                lambda: invoices.mark_sent(inv_store, made.id, APRIL)):
        with pytest.raises(InvoiceError):
            act()
    assert invoices.mark_paid(inv_store, made.id, date(2027, 4, 20))
    assert invoices.get(inv_store, made.id).paid_on == date(2027, 4, 20)
    with pytest.raises(InvoiceError):
        invoices.mark_paid(inv_store, made.id, APRIL)


def test_new_invoice_copies_the_last_one_for_the_next_quarter(inv_store):
    invoices.put_parties(inv_store, READY)
    first = invoices.proposal(inv_store, APRIL)
    assert (first.period, first.costs, first.fee.cents) == (
        Period(year=2027, quarter=1), [], 15000)
    invoices.add(inv_store, draft(date(2027, 1, 2), 4).model_copy(
        update={"period": Period(year=2026, quarter=4)}))
    after = invoices.proposal(inv_store, APRIL)
    assert after.period == Period(year=2027, quarter=1)
    assert [c.cents for c in after.costs] == [2178, 1149]
    assert Period(year=2027, quarter=4).next() == Period(year=2028, quarter=1)
    assert Period.before(date(2027, 1, 5)) == Period(year=2026, quarter=4)


def test_settings_check_the_iban_email_and_addresses():
    assert invoices.iban_ok(IBAN)
    assert Parties(iban="nl91 abna 0417 1643 00").iban == IBAN
    assert Parties(client_address=" Box 1 \n\n 5600  MB Town ").client_address == \
        "Box 1\n5600 MB Town"
    assert not Parties().ready and READY.ready
    for bad in ({"iban": "NL91ABNA0417164301"}, {"iban": "12345"},
                {"sender_email": "not an address"}, {"client_address": "a\nb\nc\nd\ne"},
                {"term_days": 0}, {"fee_cents": -1}):
        with pytest.raises(ValueError):
            Parties(**bad)


def test_a_line_needs_a_description_and_at_most_ten_costs():
    with pytest.raises(ValueError):
        Line(description=" ", cents=1)
    with pytest.raises(ValueError):
        Line(description="a", cents=invoices.MAX_CENTS + 1)
    with pytest.raises(ValueError):
        Draft.model_validate(draft().model_dump() | {
            "costs": [{"description": "a", "cents": 1}] * (invoices.MAX_COSTS + 1)})


@pytest.fixture
def client(inv_store):
    main.app.state.store = inv_store
    main.app.state.config = CFG
    return TestClient(main.app, headers={"origin": "http://testserver"})


def test_the_page_drafts_sends_and_marks_paid(client):
    body = draft().model_dump(mode="json")
    made = client.post("/api/invoices", json=body).json()["made"]
    assert (made["number"], made["status"], made["total_cents"]) == ("2027-01", "draft", 18327)
    assert client.put(f"/api/invoices/{made['id']}", json=body).status_code == 200
    assert client.put("/api/invoices/999", json=body).status_code == 404
    assert client.post(f"/api/invoices/{made['id']}/sent", json={}).status_code == 409
    assert client.get("/api/invoices").json()["ready"] is False
    settings = READY.model_dump()
    assert client.put("/api/settings/invoices", json=settings).json()["ready"] is True
    sent = client.post(f"/api/invoices/{made['id']}/sent", json={"on": "2027-04-02"}).json()
    assert sent["invoices"][0]["sent_on"] == "2027-04-02"
    locked = client.put(f"/api/invoices/{made['id']}", json=body)
    assert locked.status_code == 409 and "can no longer change" in locked.json()["detail"]
    paid = client.post(f"/api/invoices/{made['id']}/paid", json={}).json()
    assert paid["invoices"][0]["status"] == "paid"
    proposed = client.get("/api/invoices/next").json()
    assert proposed["period"] == {"year": 2027, "quarter": 2}


def test_the_page_checks_what_it_is_sent(client):
    body = draft().model_dump(mode="json")
    assert client.post("/api/invoices", json=body | {"issued": "soon"}).status_code == 422
    assert client.post("/api/invoices", json=body | {"period": {"year": 2027,
                                                                "quarter": 5}}).status_code == 422
    assert client.put("/api/settings/invoices", json={"iban": "NL00"}).status_code == 422
    other = TestClient(main.app, headers={"origin": "http://evil.example"})
    assert other.post("/api/invoices", json=body).status_code == 403
    assert other.put("/api/settings/invoices", json={}).status_code == 403
    assert client.get("/api/settings/invoices").json()["fee_description"] == \
        invoices.DEFAULT_FEE
