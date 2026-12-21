from __future__ import annotations

from datetime import date
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader

from app import invoice_pdf, invoices, main
from app.invoices import Invoice, Line, Parties, Period

IBAN = "NL91ABNA0417164300"  # the standard example IBAN, not anyone's account
DETAILS = Parties(sender_name="Sender", sender_address="Street 1\n1234 AB Town",
                  sender_email="sender@example.com", iban=IBAN, client_name="Client",
                  client_address="Box 1\n5600 MB Town", client_reference="t.a.v. treasurer")


def invoice(costs: list[Line] | None = None, **kw) -> Invoice:
    return Invoice(**{"id": 1, "number": "2027-01", "status": "draft",
                      "issued": date(2027, 4, 1), "period": Period(year=2027, quarter=1),
                      "costs": [Line(description="Hosting", cents=2178),
                                Line(description="Domein", cents=123456)]
                      if costs is None else costs,
                      "fee": Line(description="Beheer", cents=15000)} | kw)


def text(pdf: bytes) -> str:
    return " ".join(page.extract_text() for page in PdfReader(BytesIO(pdf)).pages)


def test_dutch_amounts_dates_quarters_and_iban():
    assert invoice_pdf.euro(0) == "€ 0,00"
    assert invoice_pdf.euro(2178) == "€ 21,78"
    assert invoice_pdf.euro(123456789) == "€ 1.234.567,89"
    assert invoice_pdf.dutch_date(date(2027, 4, 1)) == "1 april 2027"
    assert invoice_pdf.quarter(Period(year=2027, quarter=4)) == \
        "Q4 2027 (oktober t/m december)"
    assert invoice_pdf.iban(IBAN) == "NL91 ABNA 0417 1643 00"


def test_the_monogram_keeps_each_words_first_letter_as_written():
    assert invoice_pdf.initials("Pim van Leeuwen") == "PvL"
    assert invoice_pdf.initials("  Ann   de  Vries ") == "AdV"
    assert invoice_pdf.initials("") == ""
    assert invoice_pdf.initials("a b c d e f") == "abcd"


def test_the_view_has_the_totals_and_the_due_date():
    seen = invoice_pdf.view(invoice(), DETAILS)
    assert (seen["costs_total"], seen["total"]) == ("€ 1.256,34", "€ 1.406,34")
    assert (seen["issued"], seen["due"]) == ("1 april 2027", "1 mei 2027")
    assert seen["sender"]["address"] == ["Street 1", "1234 AB Town"]
    assert (seen["title"], seen["initials"]) == ("Factuur 2027-01", "S")


def test_a_sent_invoice_shows_the_details_it_went_out_with():
    sent = invoice(status="sent", parties=DETAILS)
    later = DETAILS.model_copy(update={"client_name": "Someone else", "term_days": 14})
    seen = invoice_pdf.view(sent, later)
    assert (seen["client"]["name"], seen["term_days"]) == ("Client", "30")


def test_the_pdf_holds_the_lines_and_how_to_pay():
    found = text(invoice_pdf.render(invoice_pdf.view(invoice(), DETAILS)))
    for part in ("Factuur", "2027-01", "Doorbelaste kosten", "Hosting", "€ 21,78",
                 "Vergoeding", "Beheer", "€ 1.406,34", "Geen btw", "NL91 ABNA 0417 1643 00",
                 "t.a.v. treasurer", "Q1 2027"):
        assert part in found, part
    assert "kostprijs" not in found


def test_the_pdf_is_set_in_inter_and_jetbrains_mono():
    pdf = invoice_pdf.render(invoice_pdf.view(invoice(), DETAILS))
    fonts = {str(f.get_object()["/BaseFont"]).split("+")[-1]
             for page in PdfReader(BytesIO(pdf)).pages
             for f in page["/Resources"]["/Font"].values()}
    assert fonts == {"Inter18pt-Regular", "Inter18pt-Bold", "JetBrainsMono-Regular",
                     "JetBrainsMono-Bold"}


def test_without_a_name_there_is_no_monogram():
    nameless = DETAILS.model_copy(update={"sender_name": ""})
    assert invoice_pdf.render(invoice_pdf.view(invoice(), nameless)).startswith(b"%PDF")


def test_without_costs_there_is_no_costs_section():
    found = text(invoice_pdf.render(invoice_pdf.view(invoice(costs=[]), DETAILS)))
    assert "Doorbelaste kosten" not in found
    assert "€ 150,00" in found


def test_text_from_the_data_is_never_run_as_markup():
    sneaky = [Line(description='#panic("x") ] *bold* $x$', cents=1)]
    found = text(invoice_pdf.render(invoice_pdf.view(invoice(costs=sneaky), DETAILS)))
    assert '#panic("x")' in found


@pytest.fixture
def client(store):
    invoices.ensure_tables(store)
    main.app.state.store = store
    main.app.state.config = {"timezone": "Europe/Amsterdam"}
    return TestClient(main.app, headers={"origin": "http://testserver"})


def test_the_pdf_endpoint(client):
    body = invoice().model_dump(mode="json", include={"issued", "period", "costs", "fee"})
    made = client.post("/api/invoices", json=body).json()["made"]
    url = f"/api/invoices/{made['id']}/pdf"
    assert client.get("/api/invoices/999/pdf").status_code == 404
    assert client.get(url).status_code == 409  # Settings, Invoices not filled in
    client.put("/api/settings/invoices", json=DETAILS.model_dump())
    shown = client.get(url)
    assert shown.status_code == 200 and shown.content.startswith(b"%PDF")
    assert shown.headers["content-type"] == "application/pdf"
    assert shown.headers["content-disposition"] == 'inline; filename="Factuur 2027-01.pdf"'
    saved = client.get(url, params={"download": "true"})
    assert saved.headers["content-disposition"].startswith("attachment;")
