"""The MCP tools for replacing a wrong episode (plan.md M41).

Reads on every server: the episodes Sonarr imported lately, finding one episode by series
and code (which also says what Replace would delete), and the replacements. The write,
`replace_episode`, only on the server behind the write token (mcp_server.py), marked
destructive: it deletes the episode's file for good. On the Ask page it is a proposal the
owner confirms (ask.py).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import ToolAnnotations

from . import episode_replace
from .sources import media_library
from .store import Store

READ_ONLY = ToolAnnotations(read_only_hint=True, open_world_hint=False)
# Deletes a file for good (Sonarr's recycle bin is off), then blocklists and searches.
REMOVES = ToolAnnotations(read_only_hint=False, destructive_hint=True, open_world_hint=False)
SERIES_SHOWN = 8


def _pick(item: dict[str, Any], *keys: str) -> dict[str, Any]:
    return {k: item.get(k) for k in keys}


def match_series(library: dict[str, Any], name: str) -> dict[str, Any]:
    """The one series in the library whose title fits `name`: the same title (any case,
    "The" left out), else the only title containing it. Raises ToolError otherwise."""
    def plain(text: str) -> str:
        return media_library.item_sort(" ".join(text.split()))

    wanted = plain(name)
    series = library.get("series") or []
    exact = [s for s in series if plain(s.get("title") or "") == wanted]
    if len(exact) == 1:
        return exact[0]
    found = exact or [s for s in series if wanted and wanted in plain(s.get("title") or "")]
    if len(found) == 1:
        return found[0]
    if not found:
        raise ToolError(f"No series with files matches {name!r}; see recent_episodes, or ask "
                        "the owner for the title as Sonarr has it.")
    titles = ", ".join(s.get("title") or "" for s in found[:SERIES_SHOWN])
    raise ToolError(f"{name!r} fits more than one series: {titles}. Ask which one.")


def candidate(found: episode_replace.Candidate) -> dict[str, Any]:
    return {**found.model_dump(exclude={"file_id", "grab_id"}),
            "can_blocklist": found.grab_id is not None}


def register(server: MCPServer, store: Callable[[], Store],
             config: Callable[[], dict[str, Any]], writes: bool) -> None:
    """Adds the reads to `server`, and with `writes` also `replace_episode`."""
    tool = server.tool(annotations=READ_ONLY)

    def library() -> dict[str, Any]:
        payload = store().get_cache(media_library.CACHE_KEY)
        if payload is None:
            raise ToolError("The hub has no library from Sonarr yet (Sonarr not set up, or "
                            "just started).")
        return payload

    @tool
    def recent_episodes() -> dict[str, Any]:
        """The episodes Sonarr imported lately (newest first, at most 15), each with its
        `episode_id` (what replace_episode takes) and the release that was downloaded. Only
        episodes whose file is still that import."""
        payload = library()
        return {"as_of": payload.get("as_of"), "stale": payload.get("stale", False),
                "episodes": [_pick(e, "episode_id", "series", "season", "episode", "title",
                                   "release", "imported_at")
                             for e in payload.get("recent") or []]}

    @tool
    async def find_episode(series: str, season: int, episode: int) -> dict[str, Any]:
        """One episode in the library by its series (as the owner says it) and code, e.g.
        "Lupin", 2, 3 for S2E3. Answers its `episode_id`, title, the release on disk, whether
        Sonarr can blocklist that release (`can_blocklist`) and whether it is already being
        replaced. Nothing changes."""
        found = match_series(library(), series)
        try:
            episodes = await media_library.episodes(config(), store(), found["id"], season)
        except LookupError:
            raise ToolError("Sonarr is not set up in the hub.") from None
        except Exception:
            raise ToolError("Sonarr did not answer; try again.") from None
        match = next((e for e in episodes if e.episode == episode), None)
        if match is None:
            raise ToolError(f"{found.get('title')} has no file for S{season}E{episode}.")
        try:
            return candidate(await episode_replace.preview(config(), store(), match.id))
        except episode_replace.ReplaceError as exc:
            raise ToolError(str(exc)) from None

    @tool
    def episode_replacements() -> dict[str, Any]:
        """Episodes being replaced and those finished in the last day: searching,
        downloading (with progress), imported, or nothing_found (Sonarr keeps looking), the
        wrong release and the new one, and whether the wrong one was blocklisted."""
        return {"replacements": [
            _pick(r.model_dump(mode="json"), "episode_id", "series", "season", "episode",
                  "title", "release", "blocklisted", "state", "progress_pct", "new_release",
                  "started_at")
            for r in episode_replace.replacements(store())]}

    if not writes:
        return

    @server.tool(annotations=REMOVES)
    async def replace_episode(episode_id: int) -> dict[str, Any]:
        """Replace a wrong episode: deletes its file for good, blocklists the release so it
        never comes back (when Sonarr's history has its grab) and has Sonarr search for
        another. Only when the owner says this episode is the wrong one. Get `episode_id`
        from find_episode or recent_episodes first; follow it with episode_replacements."""
        try:
            made = await episode_replace.replace(config(), store(), episode_id)
        except episode_replace.ReplaceError as exc:
            raise ToolError(str(exc)) from None
        return {"ok": True, **_pick(made.model_dump(mode="json"), "episode_id", "series",
                                    "season", "episode", "title", "release", "blocklisted",
                                    "state")}
