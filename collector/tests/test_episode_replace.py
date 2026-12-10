from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient

from app import episode_replace, main
from app.models import Service
from app.sources import media_library

NOW = datetime(2026, 12, 10, 20, 0, tzinfo=UTC)
CFG = {"widgets": {"host": "nas", "keys": {"sonarr": "s-key"}}}
SERIES = {"id": 12, "title": "Harbour Lights"}


def episode(episode_id: int = 301, file_id: int = 9001, has_file: bool = True) -> dict:
    return {"id": episode_id, "seriesId": 12, "seasonNumber": 2, "episodeNumber": 5,
            "title": "The Breakwater", "hasFile": has_file,
            "episodeFileId": file_id if has_file else 0, "monitored": True, "series": SERIES}


def imported(file_id: int, download: str | None, when: str, title: str) -> dict:
    return {"id": 50, "episodeId": 301, "seriesId": 12, "eventType": "downloadFolderImported",
            "date": when, "downloadId": download, "sourceTitle": title,
            "data": {"fileId": str(file_id)}}


WRONG = "Harbour.Lights.S02E05.1080p.WEB.h264-WRONG"
GRABBED = {"id": 49, "episodeId": 301, "eventType": "grabbed", "date": "2026-12-09T20:00:00Z",
           "downloadId": "abc", "sourceTitle": WRONG, "data": {}}


class Sonarr:
    """A fake Sonarr on nas:8989 that records the writes it gets."""

    def __init__(self, history: list[dict] | None = None, ep: dict | None = None):
        self.episode = ep or episode()
        self.history = history if history is not None else [
            imported(9001, "abc", "2026-12-09T20:05:00Z", WRONG), GRABBED]
        self.queue: list[dict] = []
        self.writes: list[tuple[str, str, object]] = []
        self.fail: set[str] = set()
        self.keys: set[str | None] = set()

    def transport(self) -> httpx.MockTransport:
        def handler(request: httpx.Request) -> httpx.Response:
            path, method = request.url.path.removeprefix("/api/v3"), request.method
            self.keys.add(request.headers.get("X-Api-Key"))
            if path in self.fail:
                return httpx.Response(500)
            if method != "GET":
                body = json.loads(request.content) if request.content else None
                self.writes.append((method, path, body))
                return httpx.Response(200, json={})
            if path == f"/episode/{self.episode['id']}":
                return httpx.Response(200, json=self.episode)
            if path.startswith("/episode/"):
                return httpx.Response(404)
            if path == "/episode":  # a season, for the picker and find_episode
                return httpx.Response(200, json=[self.episode,
                                                 {**episode(302), "episodeNumber": 6}])
            if path == "/history":
                records = self.history
                if request.url.params.get("eventType") == "3":
                    records = [r for r in records if r["eventType"] == "downloadFolderImported"]
                return httpx.Response(200, json={"records": records})
            if path == "/queue/details":
                return httpx.Response(200, json=self.queue)
            if path.startswith("/episodefile/"):
                return httpx.Response(200, json={"sceneName": "From.The.File.Itself",
                                                 "relativePath": "S02E05.mkv"})
            raise AssertionError(f"unexpected {method} {path}")

        return httpx.MockTransport(handler)


@pytest.fixture
def tv_store(store):
    store.seed_services([Service(id="sonarr", name="Sonarr", group="Downloads", port=8989,
                                 container="sonarr", widget="sonarr")])
    episode_replace.ensure_tables(store)
    return store


def replace(store, sonarr: Sonarr, now: datetime = NOW) -> episode_replace.Replacement:
    return asyncio.run(episode_replace.replace(CFG, store, 301, now=now,
                                               transport=sonarr.transport()))


def follow(store, sonarr: Sonarr, now: datetime) -> list[episode_replace.Replacement]:
    asyncio.run(episode_replace.follow(CFG, store, now=now, transport=sonarr.transport()))
    return episode_replace.replacements(store, now)


def test_preview_names_the_episode_its_release_and_the_grab(tv_store):
    found = asyncio.run(episode_replace.preview(CFG, tv_store, 301,
                                                transport=Sonarr().transport()))
    assert (found.series, found.season, found.episode, found.title) == (
        "Harbour Lights", 2, 5, "The Breakwater")
    assert (found.release, found.file_id, found.grab_id, found.replacing) == (WRONG, 9001, 49,
                                                                              False)


def test_replace_deletes_then_blocklists_then_searches(tv_store):
    sonarr = Sonarr()
    made = replace(tv_store, sonarr)

    assert sonarr.writes == [
        ("DELETE", "/episodefile/9001", None),
        ("POST", "/history/failed/49", None),
        ("POST", "/command", {"name": "EpisodeSearch", "episodeIds": [301]}),
    ]
    assert sonarr.keys == {"s-key"}
    assert (made.state, made.blocklisted, made.release) == ("searching", True, WRONG)
    assert made.poster == "sonarr/12"
    assert [r.id for r in episode_replace.replacements(tv_store, NOW)] == [made.id]


def test_without_a_grab_it_still_deletes_and_searches_but_says_so(tv_store):
    # A manual import: no download id, so nothing to blocklist. The name comes from the file.
    sonarr = Sonarr(history=[])
    made = replace(tv_store, sonarr)

    assert [w[1] for w in sonarr.writes] == ["/episodefile/9001", "/command"]
    assert (made.blocklisted, made.release) == (False, "From.The.File.Itself")


def test_the_grab_belongs_to_the_import_of_the_current_file(tv_store):
    # An older grab and import (another file) must not be the one marked failed.
    sonarr = Sonarr(history=[
        imported(9001, "new", "2026-12-09T20:05:00Z", WRONG),
        {**GRABBED, "id": 48, "downloadId": "new"},
        imported(8000, "old", "2026-06-01T10:00:00Z", "Old.Release"),
        {**GRABBED, "id": 20, "downloadId": "old"},
    ])
    replace(tv_store, sonarr)
    assert ("POST", "/history/failed/48", None) in sonarr.writes


def test_refuses_without_a_file_twice_or_an_unknown_episode(tv_store):
    with pytest.raises(episode_replace.ReplaceError) as no_file:
        replace(tv_store, Sonarr(ep=episode(has_file=False)))
    assert no_file.value.status == 409

    replace(tv_store, Sonarr())
    with pytest.raises(episode_replace.ReplaceError) as twice:
        replace(tv_store, Sonarr())
    assert twice.value.status == 409 and "already" in str(twice.value)

    with pytest.raises(episode_replace.ReplaceError) as unknown:
        asyncio.run(episode_replace.replace(CFG, tv_store, 999, now=NOW,
                                            transport=Sonarr().transport()))
    assert unknown.value.status == 404


def test_a_failed_delete_changes_nothing(tv_store):
    sonarr = Sonarr()
    sonarr.fail.add("/episodefile/9001")
    with pytest.raises(episode_replace.ReplaceError) as failed:
        replace(tv_store, sonarr)
    assert failed.value.status == 502 and "HTTP 500" in str(failed.value)
    assert sonarr.writes == [] and episode_replace.replacements(tv_store, NOW) == []


def test_follow_downloading_then_imported(tv_store):
    sonarr = Sonarr()
    replace(tv_store, sonarr)

    sonarr.queue = [{"title": "Harbour.Lights.S02E05.1080p.WEB.h264-RIGHT", "size": 1000,
                     "sizeleft": 250}]
    [now] = follow(tv_store, sonarr, NOW + timedelta(minutes=1))
    assert (now.state, now.progress_pct, now.new_release) == (
        "downloading", 75.0, "Harbour.Lights.S02E05.1080p.WEB.h264-RIGHT")

    sonarr.queue = []
    sonarr.history.insert(0, imported(9100, "right", "2026-12-10T20:05:00Z",
                                      "Harbour.Lights.S02E05.1080p.WEB.h264-RIGHT"))
    [done] = follow(tv_store, sonarr, NOW + timedelta(minutes=6))
    assert (done.state, done.progress_pct) == ("imported", 100.0)


def test_nothing_found_after_30_minutes_and_a_failed_download_searches_again(tv_store):
    sonarr = Sonarr()
    replace(tv_store, sonarr)
    [still] = follow(tv_store, sonarr, NOW + timedelta(minutes=29))
    assert still.state == "searching"
    [none] = follow(tv_store, sonarr, NOW + timedelta(minutes=30))
    assert none.state == "nothing_found"

    # Sonarr's RSS finds one later; the download then fails and leaves the queue.
    sonarr.queue = [{"title": "Late.One", "size": 10, "sizeleft": 10}]
    [late] = follow(tv_store, sonarr, NOW + timedelta(hours=2))
    assert (late.state, late.progress_pct) == ("downloading", 0.0)
    sonarr.queue = []
    [again] = follow(tv_store, sonarr, NOW + timedelta(hours=3))
    assert again.state == "searching"
    [waits] = follow(tv_store, sonarr, NOW + timedelta(hours=3, minutes=29))
    assert waits.state == "searching"


def test_finished_ones_show_for_a_day(tv_store):
    sonarr = Sonarr()
    replace(tv_store, sonarr)
    follow(tv_store, sonarr, NOW + timedelta(minutes=30))  # nothing found
    assert episode_replace.replacements(tv_store, NOW + timedelta(hours=23))
    assert episode_replace.replacements(tv_store, NOW + timedelta(hours=25)) == []


# --- the library: Recently added and the picker ---------------------------------------


def test_recent_one_row_per_episode_only_while_its_file_is_current():
    def record(episode_id: int, file_id: int, current: int | None, title: str) -> dict:
        return {"episodeId": episode_id, "seriesId": 12, "sourceTitle": title,
                "date": "2026-12-10T12:00:00Z", "data": {"fileId": str(file_id)},
                "series": SERIES,
                "episode": {"seasonNumber": 1, "episodeNumber": episode_id,
                            "title": f"E{episode_id}", "hasFile": current is not None,
                            "episodeFileId": current or 0}}

    posters: dict[str, str] = {}
    found = media_library.parse_recent([
        record(1, 10, 10, "Newest.Import"),
        record(1, 9, 10, "Older.Import.Of.The.Same.Episode"),
        record(2, 20, 21, "Replaced.Since"),
        record(3, 30, None, "Deleted.Since"),
        record(4, 40, 40, "Still.Here"),
    ], posters)

    assert [(e.episode_id, e.release) for e in found] == [(1, "Newest.Import"),
                                                          (4, "Still.Here")]
    assert posters == {"sonarr/12": "/api/v3/mediacover/12/poster-250.jpg"}


def test_series_with_files_by_title_specials_last():
    def season(number: int, files: int) -> dict:
        return {"seasonNumber": number, "statistics": {"episodeFileCount": files}}

    found = media_library.parse_series([
        {"id": 1, "title": "Northbound", "year": 2023, "seasons": [season(0, 1), season(1, 8)]},
        {"id": 2, "title": "The Long Coast", "seasons": [season(1, 3), season(2, 0)]},
        {"id": 3, "title": "Empty", "seasons": [season(1, 0)]},
    ], {})
    assert [(s.title, s.seasons) for s in found] == [("The Long Coast", [1]),
                                                     ("Northbound", [1, 0])]


# --- the API ---------------------------------------------------------------------------


@pytest.fixture
def client(tv_store, monkeypatch):
    sonarr = Sonarr()
    real = httpx.AsyncClient

    def fake(*args, **kwargs):
        kwargs["transport"] = sonarr.transport()
        return real(*args, **kwargs)

    monkeypatch.setattr(episode_replace.httpx, "AsyncClient", fake)
    main.app.state.store = tv_store
    main.app.state.config = CFG
    client = TestClient(main.app, headers={"origin": "http://testserver"})
    client.sonarr = sonarr
    return client


def test_api_preview_replace_and_list(client):
    assert client.get("/api/media/episodes/301").json()["grab_id"] == 49
    made = client.post("/api/media/episodes/301/replace", json={})
    assert made.status_code == 200 and made.json()["state"] == "searching"
    again = client.post("/api/media/episodes/301/replace", json={})
    assert again.status_code == 409
    listed = client.get("/api/media/replacements").json()
    assert [r["episode_id"] for r in listed["replacements"]] == [301]
    assert listed["stale"] is False


def test_api_replace_only_from_the_hub_itself(client):
    other = TestClient(main.app, headers={"origin": "http://evil.example"})
    assert other.post("/api/media/episodes/301/replace", json={}).status_code == 403
    assert client.sonarr.writes == []


def test_api_library_waits_for_its_first_refresh(client):
    assert client.get("/api/media/library").status_code == 503


def test_posters_of_library_series_are_served(tv_store, monkeypatch):
    from app.sources import media_status

    monkeypatch.setattr(media_status, "_posters", {})  # leave the module's own cache alone
    tv_store.put_cache(media_library.CACHE_KEY, {"posters": {
        "sonarr/12": "/api/v3/mediacover/12/poster-250.jpg"}})
    transport = httpx.MockTransport(lambda r: httpx.Response(
        200, content=b"jpeg", headers={"content-type": "image/jpeg"}))
    data, kind = asyncio.run(media_status.poster(CFG, tv_store, "sonarr", 12,
                                                 transport=transport))
    assert (data, kind) == (b"jpeg", "image/jpeg")
    with pytest.raises(LookupError):
        asyncio.run(media_status.poster(CFG, tv_store, "sonarr", 13, transport=transport))
