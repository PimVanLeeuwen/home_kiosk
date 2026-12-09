"""Invoices (plan.md M40): one invoice a quarter to one client, the costs passed on at cost
price plus a fee, for the Invoices page in Money.

An invoice gets its number (`2027-01`, sequential per year) when its draft is saved, and its
date stays in that year, so the numbers have no gaps; only the newest draft can be deleted.
A draft can be changed; once sent it is locked apart from Mark paid, and it keeps a copy of
the sender's and the client's details as they were, so a later change in Settings, Invoices
leaves it as it went out. `proposal` is what New invoice starts from: the last invoice's
lines for the next quarter, dated today.

Names, addresses, the IBAN and every line are personal data: served to the hub, never logged.
"""

from __future__ import annotations

import json
import re
import weakref
from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, StringConstraints, field_validator

from .alerts import core
from .store import Store

TABLES = """
CREATE TABLE IF NOT EXISTS invoice (
    id         INTEGER PRIMARY KEY,
    year       INTEGER NOT NULL,
    seq        INTEGER NOT NULL,
    issued     TEXT NOT NULL,             -- YYYY-MM-DD
    period     TEXT NOT NULL,             -- {"year": 2027, "quarter": 1}
    costs      TEXT NOT NULL,             -- [{"description": ..., "cents": ...}]
    fee        TEXT NOT NULL,             -- {"description": ..., "cents": ...}
    status     TEXT NOT NULL DEFAULT 'draft',
    sent_on    TEXT,
    paid_on    TEXT,
    parties    TEXT,                      -- Settings, Invoices as it was when sent
    paperless_task     TEXT,              -- the upload Paperless is working on (invoice_filing)
    paperless_document INTEGER,           -- the document it became
    paperless_problem  TEXT,              -- why the last try did not file it
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (year, seq)
);
"""

SETTINGS = "invoice_settings"
PAPERLESS_COLUMNS = (("paperless_task", "TEXT"), ("paperless_document", "INTEGER"),
                     ("paperless_problem", "TEXT"))
MAX_COSTS = 10
MAX_CENTS = 10_000_000  # 100,000 euro: far above any line, below any typo worth keeping
DEFAULT_FEE = "Beheer, onderhoud en kleine inhoudelijke wijzigingen"
NOT_READY = "Fill in your name, IBAN and the client's name in Settings, Invoices first."

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Blankable = Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)]
Cents = Annotated[int, Field(ge=0, le=MAX_CENTS)]
Status = Literal["draft", "sent", "paid"]

_IBAN = re.compile(r"^[A-Z]{2}\d{2}[A-Z0-9]{11,30}$")
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class InvoiceError(ValueError):
    """A change the invoice's state does not allow; the API answers 409."""


# --- Settings, Invoices ---------------------------------------------------------------


def _address(value: str) -> str:
    lines = [" ".join(line.split()) for line in value.splitlines()]
    lines = [line for line in lines if line]
    if len(lines) > 4 or any(len(line) > 80 for line in lines):
        raise ValueError("at most 4 lines of 80 characters")
    return "\n".join(lines)


def iban_ok(iban: str) -> bool:
    """The IBAN's shape and its check digits (ISO 13616, mod 97)."""
    if not _IBAN.match(iban):
        return False
    digits = "".join(str(int(c, 36)) for c in iban[4:] + iban[:4])
    return int(digits) % 97 == 1


class Parties(BaseModel):
    """Settings, Invoices: who sends, who pays, and what a new invoice starts with. Blank
    until filled in; an invoice can be sent once `ready`."""

    sender_name: Blankable = ""
    sender_address: str = ""
    sender_email: Blankable = ""
    iban: str = ""
    client_name: Blankable = ""
    client_address: str = ""
    client_reference: Blankable = ""  # a PO number or "t.a.v." line, when they want one
    fee_description: Text = DEFAULT_FEE
    fee_cents: Cents = 0
    term_days: Annotated[int, Field(ge=1, le=90)] = 30

    @field_validator("sender_address", "client_address")
    @classmethod
    def _lines(cls, value: str) -> str:
        return _address(value)

    @field_validator("sender_email")
    @classmethod
    def _email(cls, value: str) -> str:
        if value and not _EMAIL.match(value):
            raise ValueError("must be an email address")
        return value

    @field_validator("iban")
    @classmethod
    def _iban(cls, value: str) -> str:
        value = "".join(value.split()).upper()
        if value and not iban_ok(value):
            raise ValueError("must be a valid IBAN")
        return value

    @property
    def ready(self) -> bool:
        return bool(self.sender_name and self.iban and self.client_name)


def parties(store: Store) -> Parties:
    return Parties.model_validate(core.get_setting(store, SETTINGS, {}))


def put_parties(store: Store, value: Parties) -> Parties:
    core.put_setting(store, SETTINGS, value.model_dump())
    return value


# --- an invoice -----------------------------------------------------------------------


class Line(BaseModel):
    description: Text
    cents: Cents


class Period(BaseModel):
    year: Annotated[int, Field(ge=2000, le=2100)]
    quarter: Annotated[int, Field(ge=1, le=4)]

    def next(self) -> Period:
        if self.quarter == 4:
            return Period(year=self.year + 1, quarter=1)
        return Period(year=self.year, quarter=self.quarter + 1)

    @classmethod
    def before(cls, day: date) -> Period:
        """The quarter before the one `day` is in: what an invoice made on it is for."""
        quarter = (day.month - 1) // 3 + 1
        if quarter == 1:
            return cls(year=day.year - 1, quarter=4)
        return cls(year=day.year, quarter=quarter - 1)


class Draft(BaseModel):
    """An invoice as the page sends it."""

    issued: date
    period: Period
    costs: Annotated[list[Line], Field(max_length=MAX_COSTS)] = []
    fee: Line


class Invoice(Draft):
    id: int
    number: str
    status: Status
    sent_on: date | None = None
    paid_on: date | None = None
    parties: Parties | None = None  # set once sent
    # Filing the sent PDF in Paperless (invoice_filing): the task while it runs, then the
    # document, or why the last try failed.
    paperless_task: str | None = Field(default=None, exclude=True)
    paperless_document: int | None = None
    paperless_problem: str | None = None

    @property
    def paperless(self) -> Literal["filing", "filed", "failed"] | None:
        """Where a sent invoice is in Paperless; None for a draft."""
        if self.status == "draft":
            return None
        if self.paperless_document is not None:
            return "filed"
        return "failed" if self.paperless_problem else "filing"

    @property
    def costs_cents(self) -> int:
        return sum(line.cents for line in self.costs)

    @property
    def total_cents(self) -> int:
        return self.costs_cents + self.fee.cents


def number(year: int, seq: int) -> str:
    return f"{year}-{seq:02d}"


_ready: weakref.WeakSet[Store] = weakref.WeakSet()


def ensure_tables(store: Store) -> None:
    if store in _ready:
        return
    with store.connect() as conn:
        conn.executescript(TABLES)
        columns = {r["name"] for r in conn.execute("PRAGMA table_info(invoice)")}
        for column, kind in PAPERLESS_COLUMNS:  # invoices from before filing (2026-12-09)
            if column not in columns:
                conn.execute(f"ALTER TABLE invoice ADD COLUMN {column} {kind}")
    _ready.add(store)


def _stamp(now: datetime | None) -> str:
    return (now or datetime.now(UTC)).isoformat(timespec="seconds")


def _day(value: str | None) -> date | None:
    return date.fromisoformat(value) if value else None


def _row(row: Any) -> Invoice:
    return Invoice(
        id=row["id"], number=number(row["year"], row["seq"]),
        issued=date.fromisoformat(row["issued"]),
        period=Period.model_validate_json(row["period"]),
        costs=[Line.model_validate(c) for c in json.loads(row["costs"])],
        fee=Line.model_validate_json(row["fee"]), status=row["status"],
        sent_on=_day(row["sent_on"]), paid_on=_day(row["paid_on"]),
        parties=Parties.model_validate_json(row["parties"]) if row["parties"] else None,
        paperless_task=row["paperless_task"], paperless_document=row["paperless_document"],
        paperless_problem=row["paperless_problem"])


def _columns(draft: Draft) -> tuple[str, str, str, str]:
    return (draft.issued.isoformat(), draft.period.model_dump_json(),
            json.dumps([line.model_dump() for line in draft.costs]), draft.fee.model_dump_json())


def all_invoices(store: Store) -> list[Invoice]:
    """Newest first."""
    with store.connect() as conn:
        rows = conn.execute("SELECT * FROM invoice ORDER BY year DESC, seq DESC").fetchall()
    return [_row(r) for r in rows]


def get(store: Store, invoice_id: int) -> Invoice | None:
    with store.connect() as conn:
        row = conn.execute("SELECT * FROM invoice WHERE id = ?", (invoice_id,)).fetchone()
    return _row(row) if row else None


def add(store: Store, draft: Draft, now: datetime | None = None) -> Invoice:
    """Saves a new draft with the next number in its date's year."""
    at = _stamp(now)
    year = draft.issued.year
    with store.connect() as conn:
        seq = conn.execute("SELECT COALESCE(MAX(seq), 0) + 1 FROM invoice WHERE year = ?",
                           (year,)).fetchone()[0]
        cur = conn.execute(
            "INSERT INTO invoice (year, seq, issued, period, costs, fee, created_at, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (year, seq, *_columns(draft), at, at))
        invoice_id = cur.lastrowid
    return Invoice(id=invoice_id, number=number(year, seq), status="draft",
                   **draft.model_dump())


def _draft(store: Store, invoice_id: int) -> Invoice | None:
    found = get(store, invoice_id)
    if found is not None and found.status != "draft":
        raise InvoiceError(f"Invoice {found.number} has been sent and can no longer change.")
    return found


def change(store: Store, invoice_id: int, draft: Draft, now: datetime | None = None) -> bool:
    found = _draft(store, invoice_id)
    if found is None:
        return False
    if draft.issued.year != found.issued.year:
        raise InvoiceError(f"Invoice {found.number} must stay dated in {found.issued.year}.")
    with store.connect() as conn:
        conn.execute("UPDATE invoice SET issued = ?, period = ?, costs = ?, fee = ?,"
                     " updated_at = ? WHERE id = ?", (*_columns(draft), _stamp(now), invoice_id))
    return True


def delete(store: Store, invoice_id: int) -> bool:
    """Only the newest invoice, and only while it is a draft: no gaps in the numbers."""
    found = _draft(store, invoice_id)
    if found is None:
        return False
    if all_invoices(store)[0].id != invoice_id:
        raise InvoiceError(f"Only the newest invoice can be deleted, not {found.number}.")
    with store.connect() as conn:
        conn.execute("DELETE FROM invoice WHERE id = ?", (invoice_id,))
    return True


def mark_sent(store: Store, invoice_id: int, day: date, now: datetime | None = None) -> bool:
    """Locks a draft, keeping the sender's and client's details as they are now."""
    found = _draft(store, invoice_id)
    if found is None:
        return False
    details = parties(store)
    if not details.ready:
        raise InvoiceError(NOT_READY)
    with store.connect() as conn:
        conn.execute("UPDATE invoice SET status = 'sent', sent_on = ?, parties = ?,"
                     " updated_at = ? WHERE id = ?",
                     (day.isoformat(), details.model_dump_json(), _stamp(now), invoice_id))
    return True


def mark_paid(store: Store, invoice_id: int, day: date, now: datetime | None = None) -> bool:
    found = get(store, invoice_id)
    if found is None:
        return False
    if found.status != "sent":
        raise InvoiceError(f"Invoice {found.number} is {found.status}: only a sent invoice "
                           "can be marked paid.")
    with store.connect() as conn:
        conn.execute("UPDATE invoice SET status = 'paid', paid_on = ?, updated_at = ?"
                     " WHERE id = ?", (day.isoformat(), _stamp(now), invoice_id))
    return True


# --- filing in Paperless -------------------------------------------------------------


def to_file(store: Store) -> list[Invoice]:
    """Sent (or paid) invoices not in Paperless yet, oldest first."""
    with store.connect() as conn:
        rows = conn.execute("SELECT * FROM invoice WHERE status != 'draft' AND "
                            "paperless_document IS NULL ORDER BY year, seq").fetchall()
    return [_row(r) for r in rows]


def set_filing(store: Store, invoice_id: int, task: str | None = None,
               document: int | None = None, problem: str | None = None) -> None:
    """Where filing stands: a task running, the document it became, or why it failed."""
    with store.connect() as conn:
        conn.execute("UPDATE invoice SET paperless_task = ?, paperless_document = ?,"
                     " paperless_problem = ? WHERE id = ?", (task, document, problem, invoice_id))


# --- what the page shows --------------------------------------------------------------


def proposal(store: Store, day: date) -> Draft:
    """New invoice: the last one's lines for the quarter after it, dated `day`; the first
    one gets the fee from Settings for the quarter before `day`."""
    listed = all_invoices(store)
    if listed:
        last = listed[0]
        return Draft(issued=day, period=last.period.next(), costs=last.costs, fee=last.fee)
    details = parties(store)
    return Draft(issued=day, period=Period.before(day),
                 fee=Line(description=details.fee_description, cents=details.fee_cents))


def shown(invoice: Invoice, link: Callable[[int], str | None] | None = None) -> dict[str, Any]:
    """An invoice for the page, with its totals, where it is in Paperless, and a link to its
    document there when the hub knows Paperless's address."""
    document = invoice.paperless_document
    return invoice.model_dump(mode="json") | {
        "costs_cents": invoice.costs_cents, "total_cents": invoice.total_cents,
        "paperless": invoice.paperless,
        "paperless_link": link(document) if link and document is not None else None}


def overview(store: Store, now: datetime,
             link: Callable[[int], str | None] | None = None) -> dict[str, Any]:
    """The Invoices page: every invoice, newest first, with its totals, and whether
    Settings, Invoices is filled in enough to send one."""
    return {"as_of": now.isoformat(), "stale": False, "ready": parties(store).ready,
            "invoices": [shown(i, link) for i in all_invoices(store)]}
