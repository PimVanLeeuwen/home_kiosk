"""Replace a wrong episode (plan.md M41): one tap instead of three steps in Sonarr.

`replace` deletes the episode's file, marks the grab behind it as failed (Sonarr then
blocklists that release, so the same one never comes back) and starts a search for the
episode. The file goes first, or a search would stop at "already have it". Without a grab
in Sonarr's history (a manual import, or history cleaned up) there is nothing to blocklist:
the file is still deleted and the search started, and the replacement says so.

Each replacement is kept in `episode_replacement` and `follow` checks the open ones every
minute: downloading while Sonarr's queue has the episode, imported once a new import of it
comes after the replacement started, nothing found when nothing was grabbed for 30 minutes
(Sonarr keeps looking through its RSS, and the hub keeps checking for a day). A release
held back by Sonarr's delay profile is in its queue too, so it shows as downloading at 0%.
A deliberate write to Sonarr, behind the same-origin check like every write. Release names
are never logged.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

import httpx
from pydantic import BaseModel

from .sources import media_library
from .sources.widgets import describe
from .store import Store

log = logging.getLogger(__name__)

TABLES = """
CREATE TABLE IF NOT EXISTS episode_replacement (
    id            INTEGER PRIMARY KEY,
    episode_id    INTEGER NOT NULL,
    series_id     INTEGER NOT NULL,
    series        TEXT NOT NULL,
    season        INTEGER NOT NULL,
    episode       INTEGER NOT NULL,
    title         TEXT NOT NULL,
    release       TEXT NOT NULL,           -- the wrong one
    blocklisted   INTEGER NOT NULL,        -- 0 when no grab was found to mark failed
    state         TEXT NOT NULL,           -- searching, downloading, imported, nothing_found
    progress_pct  REAL,
    new_release   TEXT,
    started_at    TEXT NOT NULL,
    waiting_since TEXT NOT NULL,           -- since when nothing was downloading
    updated_at    TEXT NOT NULL
);
"""

State = Literal["searching", "downloading", "imported", "nothing_found"]
OPEN = ("searching", "downloading")
NOTHING_FOUND_AFTER = timedelta(minutes=30)
SHOWN_FOR = timedelta(days=1)  # finished ones on the Media page
KEPT_FOR = timedelta(days=30)
TIMEOUT_SECONDS = 15


class ReplaceError(Exception):
    """The replacement cannot start; the API answers with `status` and the reason."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


class Candidate(BaseModel):
    """What the confirm sheet (and Ask's card) names before anything happens."""
    episode_id: int
    series_id: int
    series: str
    season: int
    episode: int
    title: str
    release: str
    file_id: int
    grab_id: int | None  # the grab to mark failed; None: nothing to blocklist
    replacing: bool  # a replacement of it is still open


class Replacement(BaseModel):
    id: int
    episode_id: int
    series_id: int
    series: str
    season: int
    episode: int
    title: str
    release: str
    blocklisted: bool
    state: State
    progress_pct: float | None
    new_release: str | None
    started_at: datetime
    updated_at: datetime
    poster: str | None = None


# The latest previews by episode, so Ask's card can name what a proposed replacement deletes
# without asking Sonarr again (ask.describe is not async). In memory, a few dozen at most.
_seen: dict[int, Candidate] = {}
SEEN_KEPT = 50


def seen(episode_id: int) -> Candidate | None:
    """The last preview of this episode in this process, if any."""
    return _seen.get(episode_id)


def _remember(found: Candidate) -> Candidate:
    _seen.pop(found.episode_id, None)
    if len(_seen) >= SEEN_KEPT:
        _seen.pop(next(iter(_seen)))
    _seen[found.episode_id] = found
    return found


def ensure_tables(store: Store) -> None:
    with store.connect() as conn:
        conn.executescript(TABLES)


def _app(cfg: dict[str, Any], store: Store) -> dict[str, str]:
    app = media_library.sonarr(cfg, store)
    if app is None:
        raise ReplaceError(503, "Sonarr is not set up in the hub.")
    return app


def _row(row: Any) -> Replacement:
    return Replacement(**{**dict(row), "blocklisted": bool(row["blocklisted"]),
                          "poster": f"sonarr/{row['series_id']}"})


def _open_for(store: Store, episode_id: int) -> bool:
    with store.connect() as conn:
        return conn.execute(
            f"SELECT 1 FROM episode_replacement WHERE episode_id = ? AND state IN {OPEN}",
            (episode_id,)).fetchone() is not None


async def _candidate(client: httpx.AsyncClient, app: dict[str, str], store: Store,
                     episode_id: int) -> Candidate:
    try:
        episode = await media_library.call(client, app, "GET", f"/episode/{episode_id}",
                                           includeSeries="true")
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            raise ReplaceError(404, "Sonarr has no such episode.") from exc
        raise
    file_id = int(episode.get("episodeFileId") or 0)
    if not episode.get("hasFile") or not file_id:
        raise ReplaceError(409, "This episode has no file to replace.")
    history = await media_library.call(client, app, "GET", "/history", page=1, pageSize=50,
                                       episodeId=episode_id, sortKey="date",
                                       sortDirection="descending")
    records = (history or {}).get("records") or []
    # The import that brought this file, then the grab with the same download.
    imported = next((r for r in records if r.get("eventType") == "downloadFolderImported"
                     and str((r.get("data") or {}).get("fileId")) == str(file_id)), None)
    grab = None
    if imported and imported.get("downloadId"):
        grab = next((r for r in records if r.get("eventType") == "grabbed"
                     and r.get("downloadId") == imported["downloadId"]), None)
    release = (imported or {}).get("sourceTitle") or ""
    if not release:
        found = await media_library.call(client, app, "GET", f"/episodefile/{file_id}")
        release = (found or {}).get("sceneName") or (found or {}).get("relativePath") or ""
    series = episode.get("series") or {}
    return Candidate(
        episode_id=episode_id, series_id=int(episode["seriesId"]),
        series=series.get("title") or "", season=int(episode.get("seasonNumber") or 0),
        episode=int(episode.get("episodeNumber") or 0), title=episode.get("title") or "",
        release=release, file_id=file_id, grab_id=grab["id"] if grab else None,
        replacing=_open_for(store, episode_id))


async def preview(cfg: dict[str, Any], store: Store, episode_id: int,
                  transport: httpx.AsyncBaseTransport | None = None) -> Candidate:
    """What Replace would do to this episode. Raises ReplaceError."""
    app = _app(cfg, store)
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS, transport=transport) as client:
            return _remember(await _candidate(client, app, store, episode_id))
    except httpx.HTTPError as exc:
        raise ReplaceError(502, f"Sonarr did not answer: {describe(exc)}.") from exc


async def replace(cfg: dict[str, Any], store: Store, episode_id: int,
                  now: datetime | None = None,
                  transport: httpx.AsyncBaseTransport | None = None) -> Replacement:
    """Deletes the file, blocklists its grab, searches again. Raises ReplaceError."""
    app = _app(cfg, store)
    now = now or datetime.now(UTC)
    async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS, transport=transport) as client:
        try:
            found = await _candidate(client, app, store, episode_id)
        except httpx.HTTPError as exc:
            raise ReplaceError(502, f"Sonarr did not answer: {describe(exc)}.") from exc
        if found.replacing:
            raise ReplaceError(409, "This episode is already being replaced.")
        try:
            await media_library.call(client, app, "DELETE", f"/episodefile/{found.file_id}")
        except httpx.HTTPError as exc:
            raise ReplaceError(502, f"Sonarr did not delete the file: {describe(exc)}.") from exc
        # The file is gone from here on: what follows is kept, whatever Sonarr answers.
        blocklisted = False
        if found.grab_id is not None:
            try:
                await media_library.call(client, app, "POST", f"/history/failed/{found.grab_id}")
                blocklisted = True
            except httpx.HTTPError as exc:
                log.warning("replace: marking the grab failed did not work: %s",
                            type(exc).__name__)
        try:
            await media_library.call(client, app, "POST", "/command",
                                     {"name": "EpisodeSearch", "episodeIds": [episode_id]})
        except httpx.HTTPError as exc:
            # Sonarr's own redownload (after a failed grab) and its RSS still look for it.
            log.warning("replace: starting the search did not work: %s", type(exc).__name__)
    stamp = now.isoformat()
    with store.connect() as conn:
        cur = conn.execute(
            "INSERT INTO episode_replacement (episode_id, series_id, series, season, episode, "
            "title, release, blocklisted, state, started_at, waiting_since, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'searching', ?, ?, ?)",
            (episode_id, found.series_id, found.series, found.season, found.episode,
             found.title, found.release, int(blocklisted), stamp, stamp, stamp))
        row = conn.execute("SELECT * FROM episode_replacement WHERE id = ?",
                           (cur.lastrowid,)).fetchone()
    log.info("replace: episode %s replaced (blocklisted: %s)", episode_id, blocklisted)
    return _row(row)


def replacements(store: Store, now: datetime | None = None) -> list[Replacement]:
    """The open ones and those finished in the last day, newest first."""
    since = ((now or datetime.now(UTC)) - SHOWN_FOR).isoformat()
    with store.connect() as conn:
        rows = conn.execute(
            f"SELECT * FROM episode_replacement WHERE state IN {OPEN} OR updated_at >= ? "
            "ORDER BY started_at DESC, id DESC", (since,)).fetchall()
    return [_row(r) for r in rows]


def _set(store: Store, row_id: int, now: datetime, **values: Any) -> None:
    values["updated_at"] = now.isoformat()
    columns = ", ".join(f"{name} = ?" for name in values)
    with store.connect() as conn:
        conn.execute(f"UPDATE episode_replacement SET {columns} WHERE id = ?",
                     (*values.values(), row_id))


async def _follow_one(client: httpx.AsyncClient, app: dict[str, str], store: Store,
                      row: Any, now: datetime) -> None:
    queue = await media_library.call(client, app, "GET", "/queue/details",
                                     episodeIds=row["episode_id"])
    if queue:
        item = queue[0]
        size = float(item.get("size") or 0)
        left = float(item.get("sizeleft") or 0)
        progress = round((size - left) / size * 100, 1) if size > 0 else 0.0
        _set(store, row["id"], now, state="downloading", progress_pct=progress,
             new_release=item.get("title") or None)
        return
    imports = await media_library.call(client, app, "GET", "/history", page=1, pageSize=1,
                                       episodeId=row["episode_id"], eventType=3,
                                       sortKey="date", sortDirection="descending")
    latest = ((imports or {}).get("records") or [None])[0]
    when = media_library.when(latest.get("date")) if latest else None
    if when and when > datetime.fromisoformat(row["started_at"]):
        _set(store, row["id"], now, state="imported", progress_pct=100.0,
             new_release=latest.get("sourceTitle") or None)
        return
    if row["state"] == "downloading":
        # The download left the queue without an import (it failed): Sonarr looks again.
        _set(store, row["id"], now, state="searching", progress_pct=None,
             waiting_since=now.isoformat())
    elif (row["state"] == "searching"
          and now - datetime.fromisoformat(row["waiting_since"]) >= NOTHING_FOUND_AFTER):
        _set(store, row["id"], now, state="nothing_found", progress_pct=None)


async def follow(cfg: dict[str, Any], store: Store, now: datetime | None = None,
                 transport: httpx.AsyncBaseTransport | None = None) -> None:
    """Moves each open replacement on from what Sonarr says; the scheduler, every minute."""
    now = now or datetime.now(UTC)
    with store.connect() as conn:
        conn.execute("DELETE FROM episode_replacement WHERE updated_at < ?",
                     ((now - KEPT_FOR).isoformat(),))
        # Nothing found is still looked at for a day: Sonarr's RSS may find one later.
        rows = conn.execute(
            f"SELECT * FROM episode_replacement WHERE state IN {OPEN} "
            "OR (state = 'nothing_found' AND updated_at >= ?)",
            ((now - SHOWN_FOR).isoformat(),)).fetchall()
    app = media_library.sonarr(cfg, store)
    if not rows or app is None:
        return
    async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS, transport=transport) as client:
        for row in rows:
            try:
                await _follow_one(client, app, store, row, now)
            except httpx.HTTPError as exc:
                log.warning("replace: following episode %s failed: %s", row["episode_id"],
                            type(exc).__name__)
