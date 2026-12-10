from __future__ import annotations

import asyncio
from typing import Any

import httpx
import pytest
from mcp.client import Client

from app import ask, episode_replace, mcp_media, mcp_server
from app.models import Service
from app.sources import media_library

from .test_episode_replace import CFG, WRONG, Sonarr

LIBRARY = {"as_of": "2026-12-10T20:00:00Z", "stale": False,
           "recent": [{"episode_id": 301, "series_id": 12, "series": "Harbour Lights",
                       "season": 2, "episode": 5, "title": "The Breakwater", "release": WRONG,
                       "imported_at": "2026-12-09T20:05:00Z", "poster": "sonarr/12"}],
           "series": [{"id": 12, "title": "Harbour Lights", "year": 2024, "seasons": [1, 2]},
                      {"id": 30, "title": "The Long Coast", "year": None, "seasons": [1]},
                      {"id": 31, "title": "The Long Coast Line", "year": None, "seasons": [1]}]}


@pytest.fixture
def media(store, monkeypatch):
    """The hub with Sonarr's library cached and a fake Sonarr behind every call."""
    store.seed_services([Service(id="sonarr", name="Sonarr", group="Downloads", port=8989,
                                 container="sonarr", widget="sonarr")])
    episode_replace.ensure_tables(store)
    store.put_cache(media_library.CACHE_KEY, LIBRARY)
    sonarr = Sonarr()
    real = httpx.AsyncClient

    def fake(*args, **kwargs):
        kwargs["transport"] = sonarr.transport()
        return real(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", fake)
    monkeypatch.setattr(episode_replace, "_seen", {})
    return store, sonarr


def call(store, name: str, args: dict[str, Any], writes: bool = False):
    server = mcp_server.build(lambda: store, lambda: CFG, writes=writes)

    async def go():
        async with Client(server) as client:
            return await client.call_tool(name, args)

    return asyncio.run(go())


def test_recent_episodes_with_their_ids_and_releases(media):
    store, _ = media
    out = call(store, "recent_episodes", {}).structured_content
    assert out["episodes"] == [{"episode_id": 301, "series": "Harbour Lights", "season": 2,
                                "episode": 5, "title": "The Breakwater", "release": WRONG,
                                "imported_at": "2026-12-09T20:05:00Z"}]


def test_find_episode_by_the_owners_words_changes_nothing(media):
    store, sonarr = media
    out = call(store, "find_episode", {"series": "harbour  lights", "season": 2,
                                       "episode": 5}).structured_content
    assert (out["episode_id"], out["release"], out["can_blocklist"], out["replacing"]) == (
        301, WRONG, True, False)
    assert "grab_id" not in out and "file_id" not in out
    assert sonarr.writes == []


def test_find_episode_says_when_it_cannot_tell(media):
    store, _ = media
    unknown = call(store, "find_episode", {"series": "Northbound", "season": 1, "episode": 1})
    assert unknown.is_error and "No series with files matches" in unknown.content[0].text
    # "Long Coast" is in two titles, but one of them is exactly it ("The" left out).
    assert mcp_media.match_series(LIBRARY, "long coast")["id"] == 30
    both = call(store, "find_episode", {"series": "Coast", "season": 1, "episode": 1})
    assert both.is_error and "more than one series" in both.content[0].text
    no_file = call(store, "find_episode", {"series": "Harbour Lights", "season": 2,
                                           "episode": 9})
    assert no_file.is_error and "no file for S2E9" in no_file.content[0].text


def test_replace_episode_only_with_the_token_and_marked_destructive(media):
    store, sonarr = media
    plain = call(store, "replace_episode", {"episode_id": 301})
    assert plain.is_error and sonarr.writes == []

    out = call(store, "replace_episode", {"episode_id": 301}, writes=True).structured_content
    assert (out["ok"], out["state"], out["blocklisted"]) == (True, "searching", True)
    assert [w[1] for w in sonarr.writes] == ["/episodefile/9001", "/history/failed/49",
                                             "/command"]
    listed = call(store, "episode_replacements", {}).structured_content["replacements"]
    assert [(r["episode_id"], r["state"]) for r in listed] == [(301, "searching")]

    again = call(store, "replace_episode", {"episode_id": 301}, writes=True)
    assert again.is_error and "already being replaced" in again.content[0].text


def test_ask_proposes_it_with_a_card_naming_what_goes(media):
    store, sonarr = media
    assert "replace_episode" in ask.PROPOSED
    # From Recently added, before any preview.
    assert ask.describe("replace_episode", {"episode_id": 301}, store) == (
        "Replace Harbour Lights S2E5",
        f"Deletes {WRONG} for good; Sonarr blocklists it and looks for another")
    # After find_episode, from its preview, which knows there is no grab to blocklist.
    sonarr.history = []
    asyncio.run(episode_replace.preview(CFG, store, 301))
    title, detail = ask.describe("replace_episode", {"episode_id": 301}, store)
    assert title == "Replace Harbour Lights S2E5"
    assert detail == ("Deletes From.The.File.Itself for good; it cannot be blocklisted, so it "
                      "may come back")
    assert ask.describe("replace_episode", {"episode_id": 999}, store) == (
        "Replace episode 999", "Deletes its file for good and searches again")
