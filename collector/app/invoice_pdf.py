"""An invoice as a PDF (plan.md M40, step 2): Typst lays out `invoice.typ` in Inter and
JetBrains Mono from `fonts/` (the bundled Instrument Sans until they are there), given
everything already written out in Dutch (dates, quarters, euro amounts), so the template
only places text. The data goes in as JSON through `sys.inputs`, never pasted into
the markup, so nothing in a name or a line can change the layout.

A draft uses Settings, Invoices as they are now; a sent invoice the copy it was sent with.
"""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import typst

from .invoices import Invoice, Parties, Period

HERE = Path(__file__).parent
TEMPLATE = HERE / "invoice.typ"
FONTS = [HERE / "fonts", HERE]  # fonts/ first; Instrument Sans beside this file

MONTHS = ["januari", "februari", "maart", "april", "mei", "juni", "juli", "augustus",
          "september", "oktober", "november", "december"]


def euro(cents: int) -> str:
    """Dutch notation: "€ 1.234,56"."""
    whole, rest = divmod(cents, 100)
    return f"€ {whole:,}".replace(",", ".") + f",{rest:02d}"


def dutch_date(day: date) -> str:
    return f"{day.day} {MONTHS[day.month - 1]} {day.year}"


def quarter(period: Period) -> str:
    """"Q1 2027 (januari t/m maart)"."""
    first = (period.quarter - 1) * 3
    return f"Q{period.quarter} {period.year} ({MONTHS[first]} t/m {MONTHS[first + 2]})"


def iban(value: str) -> str:
    """In groups of four, as banks print it."""
    return " ".join(value[i:i + 4] for i in range(0, len(value), 4))


def initials(name: str) -> str:
    """The monogram: each word's first letter as written, "Pim van Leeuwen" to "PvL"."""
    return "".join(word[0] for word in name.split())[:4]


def view(invoice: Invoice, current: Parties) -> dict[str, Any]:
    """What the template gets: the invoice's own details once sent, else the current ones."""
    details = invoice.parties or current
    return {
        "title": f"Factuur {invoice.number}",
        "number": invoice.number,
        "initials": initials(details.sender_name),
        "issued": dutch_date(invoice.issued),
        "due": dutch_date(invoice.issued + timedelta(days=details.term_days)),
        "period": quarter(invoice.period),
        "sender": {"name": details.sender_name,
                   "address": details.sender_address.splitlines(),
                   "email": details.sender_email},
        "client": {"name": details.client_name,
                   "address": details.client_address.splitlines(),
                   "reference": details.client_reference},
        "costs": [{"description": c.description, "amount": euro(c.cents)}
                  for c in invoice.costs],
        "costs_total": euro(invoice.costs_cents),
        "fee": {"description": invoice.fee.description, "amount": euro(invoice.fee.cents)},
        "total": euro(invoice.total_cents),
        "term_days": str(details.term_days),
        "iban": iban(details.iban),
    }


def render(data: dict[str, Any]) -> bytes:
    """The PDF. Only the bundled fonts: the image has no others, and the Mac should not
    differ from the NAS."""
    paths = [str(path) for path in FONTS if path.is_dir()]
    return typst.compile(TEMPLATE.read_bytes(), font_paths=paths,
                         ignore_system_fonts=True, sys_inputs={"invoice": json.dumps(data)})


def file_name(invoice: Invoice) -> str:
    return f"Factuur {invoice.number}.pdf"
