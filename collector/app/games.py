"""Games (plan.md M42): the household's card, dice and board games with their manuals, so the
paper ones can leave the boxes.

A game's id is a slug of its first name and never changes: its page's address stays the same
when it is renamed. Its manual is one PDF, kept as `<data>/games/<id>/<version>/manual.pdf` with
the page pictures drawn from it beside it (game_pages.py). A new manual gets a new version, so
a page's address can be kept by the browser for good.
"""

from __future__ import annotations

import json
import re
import secrets
import shutil
import unicodedata
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from .store import Store

TABLES = """
CREATE TABLE IF NOT EXISTS game (
    id          TEXT PRIMARY KEY,   -- a slug of the name it was added with
    name        TEXT NOT NULL,
    min_players INTEGER NOT NULL,
    max_players INTEGER NOT NULL,
    minutes     INTEGER,            -- playing time, when known
    colour      TEXT NOT NULL,      -- one of COLOURS
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL,
    version     TEXT,               -- the manual's folder; none without a manual
    size        INTEGER,            -- the PDF's bytes
    pages       TEXT                -- JSON: [[width, height], ...] in points
);
"""

MAX_GAMES = 500
RESERVED = {"new"}  # /home/games/new is the form that adds a game
MAX_PLAYERS = 99

# The names of the accent colours; the page knows what each looks like (web/src/lib/games.ts).
Colour = Literal["orange", "red", "yellow", "green", "blue", "violet", "pink", "white"]


class GameDetails(BaseModel):
    """What the form fills in; the manual comes beside it."""

    model_config = ConfigDict(extra="forbid")

    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
    min_players: int = Field(ge=1, le=MAX_PLAYERS)
    max_players: int = Field(ge=1, le=MAX_PLAYERS)
    minutes: int | None = Field(default=None, ge=1, le=999)
    colour: Colour

    @model_validator(mode="after")
    def _players_in_order(self) -> GameDetails:
        if self.max_players < self.min_players:
            raise ValueError("The most players cannot be fewer than the least.")
        return self


@dataclass(frozen=True)
class Manual:
    """A checked PDF: its bytes and each page's size in points."""

    data: bytes
    pages: list[tuple[float, float]]


def ensure_tables(store: Store) -> None:
    with store.connect() as conn:
        conn.executescript(TABLES)


def _folder(store: Store, game_id: str) -> Path:
    """A game's files, beside the database. Only for an id read from the table."""
    return store.path.parent / "games" / game_id


def slug(name: str) -> str:
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", plain).strip("-") or "game"


def _free_id(conn: Any, name: str) -> str:
    base, n = slug(name), 1
    found = base
    while found in RESERVED or conn.execute("SELECT 1 FROM game WHERE id = ?",
                                            (found,)).fetchone():
        n += 1
        found = f"{base}-{n}"
    return found


def _view(row: Any) -> dict[str, Any]:
    manual = None
    if row["version"]:
        pages = [{"width": w, "height": h} for w, h in json.loads(row["pages"])]
        manual = {"version": row["version"], "size": row["size"], "pages": pages}
    return {"id": row["id"], "name": row["name"], "min_players": row["min_players"],
            "max_players": row["max_players"], "minutes": row["minutes"],
            "colour": row["colour"], "updated_at": row["updated_at"], "manual": manual}


def games(store: Store) -> list[dict[str, Any]]:
    with store.connect() as conn:
        rows = conn.execute("SELECT * FROM game ORDER BY name COLLATE NOCASE, id").fetchall()
    return [_view(r) for r in rows]


def get(store: Store, game_id: str) -> dict[str, Any] | None:
    with store.connect() as conn:
        row = conn.execute("SELECT * FROM game WHERE id = ?", (game_id,)).fetchone()
    return _view(row) if row else None


def count(store: Store) -> int:
    with store.connect() as conn:
        return conn.execute("SELECT COUNT(*) FROM game").fetchone()[0]


def _now(now: datetime | None) -> str:
    return (now or datetime.now(UTC)).isoformat(timespec="seconds")


def _put_manual(store: Store, conn: Any, game_id: str, manual: Manual) -> Path:
    """Writes the PDF into a new version's folder, then points the row at it."""
    version = secrets.token_hex(6)
    target = _folder(store, game_id) / version
    target.mkdir(parents=True)
    try:
        (target / "manual.pdf").write_bytes(manual.data)
        conn.execute("UPDATE game SET version = ?, size = ?, pages = ? WHERE id = ?",
                     (version, len(manual.data), json.dumps(manual.pages), game_id))
    except BaseException:
        shutil.rmtree(target, ignore_errors=True)
        raise
    return target


def add(store: Store, details: GameDetails, manual: Manual | None = None,
        now: datetime | None = None) -> str:
    at = _now(now)
    with store.connect() as conn:
        conn.execute("BEGIN IMMEDIATE")  # so two games added at once never pick the same id
        game_id = _free_id(conn, details.name)
        conn.execute(
            "INSERT INTO game (id, name, min_players, max_players, minutes, colour, created_at, "
            "updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (game_id, details.name, details.min_players, details.max_players, details.minutes,
             details.colour, at, at))
        if manual:
            _put_manual(store, conn, game_id, manual)
    return game_id


def change(store: Store, game_id: str, details: GameDetails, manual: Manual | None = None,
           now: datetime | None = None) -> bool:
    """New details, and a new manual when one is given (else the old one stays)."""
    with store.connect() as conn:
        changed = conn.execute(
            "UPDATE game SET name = ?, min_players = ?, max_players = ?, minutes = ?, colour = ?, "
            "updated_at = ? WHERE id = ?",
            (details.name, details.min_players, details.max_players, details.minutes,
             details.colour, _now(now), game_id)).rowcount == 1
        kept = _put_manual(store, conn, game_id, manual) if changed and manual else None
    if kept:  # only once the row is saved: the older versions' files
        for old in kept.parent.iterdir():
            if old != kept:
                shutil.rmtree(old, ignore_errors=True)
    return changed


def remove(store: Store, game_id: str) -> bool:
    with store.connect() as conn:
        gone = conn.execute("DELETE FROM game WHERE id = ?", (game_id,)).rowcount == 1
    if gone:
        shutil.rmtree(_folder(store, game_id), ignore_errors=True)
    return gone


def manual_folder(store: Store, game: dict[str, Any]) -> Path | None:
    """Where a game's PDF and page pictures are, for a game from `get`."""
    if not game["manual"]:
        return None
    return _folder(store, game["id"]) / game["manual"]["version"]
