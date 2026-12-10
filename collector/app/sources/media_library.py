"""The episodes already in the library, for replacing a wrong one (plan.md M41).

Read from Sonarr with the key the Media page already uses: the latest imports (its history,
newest first, one row per episode and only while that import's file is still the episode's
file) and the series, both cached every few minutes for the Media page's Recently added card
and its picker; a series' episodes with a file are read when the picker asks for them.
`call` is the one way to Sonarr here and in `episode_replace`: the key goes in a header and
an error is logged by its class only, as a request carries the key.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import httpx
from pydantic import BaseModel

from ..models import Envelope
from ..store import Store
from . import media_status

CACHE_KEY = "media_library"
RECENT_SHOWN = 15
RECENT_READ = 60  # imports read to find RECENT_SHOWN episodes (a season pack is many)
TIMEOUT_SECONDS = 10


class RecentEpisode(BaseModel):
    episode_id: int
    series_id: int
    series: str
    season: int
    episode: int
    title: str
    release: str  # what was downloaded, as Sonarr names the import
    imported_at: datetime | None
    poster: str | None = None  # "sonarr/12": /api/media/posters/sonarr/12


class LibrarySeries(BaseModel):
    id: int
    title: str
    year: int | None = None
    seasons: list[int]  # seasons with at least one file, specials (0) last
    poster: str | None = None


class LibraryEpisode(BaseModel):
    id: int
    season: int
    episode: int
    title: str
    air_date: datetime | None


class MediaLibrary(Envelope):
    recent: list[RecentEpisode]
    series: list[LibrarySeries]  # by title
    posters: dict[str, str] = {}  # poster key -> Sonarr's small poster path


def sonarr(cfg: dict[str, Any], store: Store) -> dict[str, str] | None:
    """Sonarr's address and key, or None while the hub has none."""
    return media_status.settings(cfg, store)["apps"].get("sonarr")


async def call(client: httpx.AsyncClient, app: dict[str, str], method: str, path: str,
               body: Any = None, **params: Any) -> Any:
    resp = await client.request(method, f"{app['url']}/api/v3{path}", params=params or None,
                                json=body, headers={"X-Api-Key": app["key"]})
    resp.raise_for_status()
    return resp.json() if resp.content else None


def when(value: str | None) -> datetime | None:
    return media_status._when(value)  # one parser for Sonarr's dates


def parse_recent(records: list[dict[str, Any]], posters: dict[str, str]) -> list[RecentEpisode]:
    """Sonarr's import history, newest first, as one row per episode. An import whose file
    has since been replaced or deleted is left out: it is no longer what is on disk."""
    found: list[RecentEpisode] = []
    seen: set[int] = set()
    for record in records:
        episode = record.get("episode") or {}
        series = record.get("series") or {}
        episode_id = record.get("episodeId")
        file_id = str((record.get("data") or {}).get("fileId") or "")
        if episode_id is None or episode_id in seen:
            continue
        seen.add(episode_id)
        if not episode.get("hasFile") or str(episode.get("episodeFileId") or "") != file_id:
            continue
        poster = f"sonarr/{record['seriesId']}"
        posters[poster] = media_status.small_poster(record["seriesId"]) or ""
        found.append(RecentEpisode(
            episode_id=int(episode_id), series_id=int(record["seriesId"]),
            series=series.get("title") or "", season=int(episode.get("seasonNumber") or 0),
            episode=int(episode.get("episodeNumber") or 0), title=episode.get("title") or "",
            release=record.get("sourceTitle") or "", imported_at=when(record.get("date")),
            poster=poster,
        ))
        if len(found) == RECENT_SHOWN:
            break
    return found


def parse_series(items: list[dict[str, Any]], posters: dict[str, str]) -> list[LibrarySeries]:
    found = []
    for item in items:
        seasons = sorted((s["seasonNumber"] for s in item.get("seasons") or []
                          if (s.get("statistics") or {}).get("episodeFileCount")),
                         key=lambda n: (n == 0, n))
        if not seasons:
            continue
        poster = f"sonarr/{item['id']}"
        posters[poster] = media_status.small_poster(item["id"]) or ""
        found.append(LibrarySeries(id=item["id"], title=item.get("title") or "",
                                   year=item.get("year") or None, seasons=seasons,
                                   poster=poster))
    return sorted(found, key=lambda s: (item_sort(s.title), s.year or 0))


def item_sort(title: str) -> str:
    lowered = title.lower()
    return lowered[4:] if lowered.startswith("the ") else lowered


async def collect(cfg: dict[str, Any], store: Store, now: datetime | None = None,
                  transport: httpx.AsyncBaseTransport | None = None) -> MediaLibrary:
    app = sonarr(cfg, store)
    if app is None:
        raise RuntimeError("Sonarr is not set up")
    posters: dict[str, str] = {}
    async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS, transport=transport) as client:
        history = await call(client, app, "GET", "/history", page=1, pageSize=RECENT_READ,
                             eventType=3, includeSeries="true", includeEpisode="true",
                             sortKey="date", sortDirection="descending")
        series = await call(client, app, "GET", "/series")
    return MediaLibrary(as_of=now or datetime.now(UTC), stale=False,
                        recent=parse_recent((history or {}).get("records") or [], posters),
                        series=parse_series(series or [], posters), posters=posters)


async def episodes(cfg: dict[str, Any], store: Store, series_id: int, season: int,
                   transport: httpx.AsyncBaseTransport | None = None) -> list[LibraryEpisode]:
    """One season's episodes that have a file, in order. Raises LookupError without Sonarr."""
    app = sonarr(cfg, store)
    if app is None:
        raise LookupError("Sonarr is not set up")
    async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS, transport=transport) as client:
        items = await call(client, app, "GET", "/episode", seriesId=series_id,
                           seasonNumber=season)
    return sorted((LibraryEpisode(id=e["id"], season=e["seasonNumber"],
                                  episode=e["episodeNumber"], title=e.get("title") or "",
                                  air_date=when(e.get("airDateUtc")))
                   for e in items or [] if e.get("hasFile")),
                  key=lambda e: e.episode)
