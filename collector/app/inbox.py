"""The inbox (plan.md M39): anything worth keeping, dropped in the hub (a photo, a PDF, a line
of text) and filed later by Claude Code on the Mac: the files to Paperless, a note into the
Obsidian vault. The hub only keeps an item until it is filed.

An item has an optional note and up to ten files, 25 MB together. A file's type is read from
its first bytes, never from its name or the type the browser claims, and it is stored on disk
as `<data>/inbox/<item>/<n>.<ext>`; the name it came with is only shown. Notes and file names
are personal data: served to the hub and Claude, never logged.
"""

from __future__ import annotations

import base64
import binascii
import json
import shutil
import weakref
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any

from pydantic import BaseModel, Field, StringConstraints, field_validator, model_validator

from .store import Store

TABLES = """
CREATE TABLE IF NOT EXISTS inbox_item (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,  -- never reused: Claude files by id
    note       TEXT,
    created_at TEXT NOT NULL,
    paperless_task TEXT          -- the upload Paperless is still working on (inbox_filing)
);
CREATE TABLE IF NOT EXISTS inbox_file (
    item_id INTEGER NOT NULL REFERENCES inbox_item (id) ON DELETE CASCADE,
    n       INTEGER NOT NULL,      -- 1, 2, ... in the order they were sent
    name    TEXT NOT NULL,         -- as it came, for showing only
    type    TEXT NOT NULL,         -- read from the file's first bytes
    size    INTEGER NOT NULL,
    PRIMARY KEY (item_id, n)
);
"""

MAX_FILES = 10
MAX_BYTES = 25 * 1024 * 1024  # the files of one item together
MAX_WAITING = 200
# What a JSON body of the largest item can measure: base64 is 4/3 of the bytes, plus the note
# and the names.
MAX_BODY = MAX_BYTES * 4 // 3 + 64 * 1024

# Type and extension by the file's first bytes.
PDF, JPEG, PNG = "application/pdf", "image/jpeg", "image/png"
WEBP, HEIC = "image/webp", "image/heic"
EXTENSIONS = {PDF: "pdf", JPEG: "jpg", PNG: "png", WEBP: "webp", HEIC: "heic"}
HEIF_BRANDS = {b"heic", b"heix", b"hevc", b"hevx", b"mif1", b"msf1"}

Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


def sniff(data: bytes) -> str | None:
    """The file's type from its first bytes, or None for one the inbox does not take."""
    if data.startswith(b"%PDF-"):
        return PDF
    if data.startswith(b"\xff\xd8\xff"):
        return JPEG
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return PNG
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return WEBP
    if data[4:8] == b"ftyp" and data[8:12] in HEIF_BRANDS:
        return HEIC
    return None


def _json_values(text: str) -> Any:
    """The JSON values in a text, one after another, as a list; the text itself when it holds
    anything else (validation then says what is wrong)."""
    decoder = json.JSONDecoder()
    found: list[Any] = []
    rest = text.strip()
    try:
        while rest:
            value, end = decoder.raw_decode(rest)
            found.extend(value if isinstance(value, list) else [value])
            rest = rest[end:].lstrip()
    except ValueError:
        return text
    return found


class SentFile(BaseModel):
    """A file as the hub's page sends it: its name and its bytes in base64."""

    name: Name
    data: str = Field(repr=False)


class Submit(BaseModel):
    note: Note | None = None
    files: list[SentFile] = Field(default_factory=list, max_length=MAX_FILES)

    @field_validator("note")
    @classmethod
    def _blank_is_none(cls, note: str | None) -> str | None:
        return note or None

    @field_validator("files", mode="before")
    @classmethod
    def _as_a_shortcut_sends_them(cls, files: Any) -> Any:
        # An Apple Shortcut (the share sheet, plan.md M39) sends a list of one as that one
        # item, and Set Dictionary Value turns its dictionaries into text: their JSON, one per
        # line.
        if isinstance(files, str):
            files = _json_values(files)
        return [files] if isinstance(files, dict) else files

    @model_validator(mode="after")
    def _something(self) -> Submit:
        if not self.note and not self.files:
            raise ValueError("Add a file or a note.")
        return self


@dataclass(frozen=True)
class Upload:
    name: str
    type: str
    data: bytes


class Refused(ValueError):
    """A submit the inbox does not take; the message is for the page."""


def read_files(sent: list[SentFile]) -> list[Upload]:
    """Decodes and checks the files of a submit; raises Refused with what is wrong."""
    uploads: list[Upload] = []
    total = 0
    for f in sent:
        try:
            data = base64.b64decode(f.data, validate=True)
        except (binascii.Error, ValueError):
            raise Refused(f"{f.name} did not arrive whole.") from None
        if not data:
            raise Refused(f"{f.name} is empty.")
        kind = sniff(data)
        if kind is None:
            raise Refused(f"{f.name} is not a PDF or a photo (JPEG, PNG, WebP, HEIC).")
        total += len(data)
        if total > MAX_BYTES:
            raise Refused(f"At most {MAX_BYTES // (1024 * 1024)} MB in one item.")
        uploads.append(Upload(f.name, kind, data))
    return uploads


# --- the store ------------------------------------------------------------------------


_ready: weakref.WeakSet[Store] = weakref.WeakSet()


def ensure_tables(store: Store) -> None:
    if store in _ready:
        return
    with store.connect() as conn:
        conn.executescript(TABLES)
        columns = {r["name"] for r in conn.execute("PRAGMA table_info(inbox_item)")}
        if "paperless_task" not in columns:  # an inbox from before filing (2026-12-03)
            conn.execute("ALTER TABLE inbox_item ADD COLUMN paperless_task TEXT")
    _ready.add(store)


def folder(store: Store) -> Path:
    """Where the inbox keeps its files: beside the database."""
    return store.path.parent / "inbox"


def _item_folder(store: Store, item_id: int) -> Path:
    return folder(store) / str(int(item_id))


def file_url(item_id: int, n: int) -> str:
    """Where the hub serves a file (inbox_api.show_file)."""
    return f"/api/inbox/{int(item_id)}/files/{int(n)}"


def count(store: Store) -> int:
    with store.connect() as conn:
        return conn.execute("SELECT COUNT(*) FROM inbox_item").fetchone()[0]


def add(store: Store, note: str | None, uploads: list[Upload],
        now: datetime | None = None) -> int:
    """Keeps an item: its files on disk first, then its rows, so a row never points at a
    file that is not there. A failure leaves neither."""
    at = (now or datetime.now(UTC)).isoformat(timespec="seconds")
    with store.connect() as conn:
        item_id = conn.execute("INSERT INTO inbox_item (note, created_at) VALUES (?, ?)",
                               (note, at)).lastrowid
        target = _item_folder(store, item_id)
        try:
            target.mkdir(parents=True, exist_ok=False)
            for n, up in enumerate(uploads, start=1):
                (target / f"{n}.{EXTENSIONS[up.type]}").write_bytes(up.data)
                conn.execute(
                    "INSERT INTO inbox_file (item_id, n, name, type, size) VALUES (?, ?, ?, ?, ?)",
                    (item_id, n, up.name, up.type, len(up.data)))
        except BaseException:
            conn.rollback()
            shutil.rmtree(target, ignore_errors=True)
            raise
    return item_id


def items(store: Store) -> list[dict[str, Any]]:
    """Every waiting item, newest first, with its files (no contents)."""
    with store.connect() as conn:
        rows = conn.execute("SELECT * FROM inbox_item ORDER BY created_at DESC, id DESC").fetchall()
        files = conn.execute("SELECT * FROM inbox_file ORDER BY item_id, n").fetchall()
    by_item: dict[int, list[dict[str, Any]]] = {}
    for f in files:
        by_item.setdefault(f["item_id"], []).append(
            {"n": f["n"], "name": f["name"], "type": f["type"], "size": f["size"]})
    return [{"id": r["id"], "note": r["note"], "created": r["created_at"],
             "files": by_item.get(r["id"], [])} for r in rows]


def get(store: Store, item_id: int) -> dict[str, Any] | None:
    """One waiting item with its files, and the Paperless task of an upload still running."""
    with store.connect() as conn:
        row = conn.execute("SELECT * FROM inbox_item WHERE id = ?", (item_id,)).fetchone()
    if row is None:
        return None
    found = next(i for i in items(store) if i["id"] == item_id)
    return found | {"paperless_task": row["paperless_task"]}


def set_task(store: Store, item_id: int, task: str | None) -> None:
    with store.connect() as conn:
        conn.execute("UPDATE inbox_item SET paperless_task = ? WHERE id = ?", (task, item_id))


def overview(store: Store, now: datetime | None = None) -> dict[str, Any]:
    found = items(store)
    return {"as_of": (now or datetime.now(UTC)).isoformat(), "stale": False,
            "waiting": len(found), "items": found}


def file(store: Store, item_id: int, n: int) -> tuple[Path, str, str] | None:
    """A stored file's path, type and name, or None."""
    with store.connect() as conn:
        row = conn.execute("SELECT * FROM inbox_file WHERE item_id = ? AND n = ?",
                           (item_id, n)).fetchone()
    if row is None:
        return None
    path = _item_folder(store, item_id) / f"{row['n']}.{EXTENSIONS[row['type']]}"
    return (path, row["type"], row["name"]) if path.is_file() else None


def remove(store: Store, item_id: int) -> bool:
    """Drops an item and its files (sent by mistake, or filed)."""
    with store.connect() as conn:
        conn.execute("DELETE FROM inbox_file WHERE item_id = ?", (item_id,))
        gone = conn.execute("DELETE FROM inbox_item WHERE id = ?", (item_id,)).rowcount == 1
    if gone:
        shutil.rmtree(_item_folder(store, item_id), ignore_errors=True)
    return gone
