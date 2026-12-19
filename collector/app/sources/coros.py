"""Runs from COROS (plan.md M28, COROS beside the Apple Watch), through COROS's MCP.

Signing in, as with Spotify: the hub finds COROS's sign-in server (OAuth discovery on the MCP
address) and registers itself, with the hub's own address to come back to (the one Connect was
pressed on). Connect sends the browser to COROS's login with a PKCE challenge; COROS sends it
back to /api/coros/callback with a code, which the hub trades for tokens. COROS's code-on-
another-page sign-in (device flow) refuses the public client every self-registration becomes
(2026-12-14). Access tokens last 30 days and are renewed with the refresh token (180 days, a
new one on each renewal), so a sign-in lasts while the hub keeps polling.

Polling (`poll`, every 15 minutes): the activity list of the last few days, one day at a time
(free). A day whose list changed has its FIT files downloaded (50 files a day allowed, the only
cost) and every run in them kept through `runs.keep`, so the Health copy of the same run turns
into an alias. COROS answers the list as text; the hub only compares it, never reads it.

Read-only: the hub calls no tool that writes. Tokens, codes, routes and the answers never reach
the logs; an error is kept as a short reason without addresses.
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import re
import secrets
from datetime import UTC, date, datetime, timedelta
from typing import Any
from urllib.parse import urlencode

import fitdecode
import httpx

from .. import config
from ..store import Store
from . import coros_fit, coros_fitness, coros_plan, coros_sleep, runs

log = logging.getLogger(__name__)

# The MCP address; COROS redirects it to the account's region, the discovery names that one.
MCP_URL = "https://mcp.coros.com/mcp"
DISCOVERY = "https://mcp.coros.com/.well-known/oauth-protected-resource/mcp"
SCOPE = "openid mcp.tools offline_access"
CLIENT_NAME = "Home hub"
CALLBACK = "/api/coros/callback"
LOGIN_FOR = timedelta(minutes=15)  # how long a started sign-in waits for COROS's answer
TIMEOUT_SECONDS = 30
POLL_MINUTES = 15
DAYS = 3  # today and the two days before: a run that syncs late is still found
RENEW_BEFORE = timedelta(days=2)
IN_PROGRESS = "still in progress"
REASON_CHARS = 160  # of COROS's reason when a tool fails, for Settings and the log
# Raised when the hub reads COROS's answers or files differently: the days already looked at
# are looked at once more, so a run the old reader dropped is still kept.
READER = 2
# The daily figures' tools. They replaced queryFitnessAssessmentOverview and
# queryRestingHeartRate, which COROS's MCP no longer offered on 2026-12-18.
DAILY = {"fitness": ("queryEvoLab", {"section": "overview"}),
         "resting": ("queryDailyHealthData", {"metrics": "heartRate", "days": 7})}
PROTOCOL = "2025-06-18"

# What stays when disconnecting: the hub's registration at COROS, and where COROS is.
REGISTRATION = ("client_id", "client_secret", "auth_method", "redirect", "issuer", "endpoints",
                "mcp_url")

TABLE = """
CREATE TABLE IF NOT EXISTS coros_state (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    state TEXT NOT NULL
)
"""


class CorosError(Exception):
    """A failed step, with a short reason that is safe to show and log."""


# --- state ------------------------------------------------------------------------------


def ensure_tables(store: Store) -> None:
    with store.connect() as conn:
        conn.execute(TABLE)


def load(store: Store) -> dict[str, Any]:
    ensure_tables(store)
    with store.connect() as conn:
        row = conn.execute("SELECT state FROM coros_state WHERE id = 1").fetchone()
    return json.loads(row["state"]) if row else {}


def save(store: Store, state: dict[str, Any]) -> None:
    ensure_tables(store)
    with store.connect() as conn:
        conn.execute("INSERT OR REPLACE INTO coros_state (id, state) VALUES (1, ?)",
                     (json.dumps(state),))


def _iso(at: datetime) -> str:
    return at.astimezone(UTC).isoformat()


def status(store: Store) -> dict[str, Any]:
    """What Settings shows: off or connected, and how the looking goes. Never a token."""
    state = load(store)
    return {
        "state": "connected" if state.get("refresh_token") else "off",
        "connected_at": state.get("connected_at"),
        "last_poll": state.get("last_poll"),
        "last_run": state.get("last_run"),
        "runs_kept": state.get("runs_kept", 0),
        "error": state.get("error"),
        # What the hub last read of COROS's daily figures (step 3a), to check the reader.
        "figures": coros_fitness.latest(store, datetime.now(UTC).date())
        if state.get("daily_at") else None,
    }


def disconnect(store: Store) -> None:
    """Forgets the sign-in; the registration stays, so connecting again needs no new one.
    Runs already kept stay."""
    state = load(store)
    save(store, {k: state[k] for k in REGISTRATION if k in state})


# --- signing in -------------------------------------------------------------------------


def _reason(response: httpx.Response) -> str:
    """COROS's error code, e.g. "invalid_grant"."""
    try:
        body = response.json()
    except ValueError:
        body = {}
    return str(body.get("error") or f"HTTP {response.status_code}")[:80]


ADDRESS = re.compile(r"https?://\S+")


def _client(state: dict[str, Any], form: dict[str, str]) -> dict[str, Any]:
    """The hub's credentials for a request to COROS's token endpoint, as COROS's registration
    said to send them: a public client sends only its id; one given a secret sends it in the
    form or as basic authentication."""
    secret, method = state.get("client_secret"), state.get("auth_method") or "none"
    if secret and method == "client_secret_basic":
        return {"data": form, "auth": httpx.BasicAuth(state["client_id"], secret)}
    if secret and method == "client_secret_post":
        return {"data": form | {"client_id": state["client_id"], "client_secret": secret}}
    return {"data": form | {"client_id": state["client_id"]}}


def _explained(response: httpx.Response) -> str:
    """The error code with COROS's own explanation, when it gives one, without addresses: what
    Settings shows when a step is refused."""
    try:
        said = str(response.json().get("error_description") or "")
    except (ValueError, AttributeError):
        said = ""
    said = ADDRESS.sub("", said).strip()[:200]
    return f"{_reason(response)} ({said})" if said else _reason(response)


async def _discover(http: httpx.AsyncClient) -> dict[str, Any]:
    resource = (await http.get(DISCOVERY)).raise_for_status().json()
    issuer = resource["authorization_servers"][0].rstrip("/")
    meta = (await http.get(f"{issuer}/.well-known/oauth-authorization-server")
            ).raise_for_status().json()
    return {"issuer": issuer, "mcp_url": resource.get("resource") or MCP_URL,
            "endpoints": {k: meta[k] for k in ("registration_endpoint", "token_endpoint",
                                               "authorization_endpoint")}}


def return_address(origin: str) -> str:
    """Where COROS sends the browser back: the hub's page the owner pressed Connect on."""
    return f"{origin.rstrip('/')}{CALLBACK}"


async def connect(store: Store, origin: str, transport: httpx.AsyncBaseTransport | None = None,
                  now: datetime | None = None) -> str:
    """Starts the sign-in: discovery, the hub's registration (again only when COROS or the
    return address changed), and a PKCE pair. Returns COROS's sign-in address to send the
    browser to."""
    now = now or datetime.now(UTC)
    redirect = return_address(origin)
    state = load(store)
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS, transport=transport) as http:
            found = await _discover(http)
            if (state.get("issuer") != found["issuer"] or state.get("redirect") != redirect
                    or not state.get("client_id")):
                answer = await http.post(found["endpoints"]["registration_endpoint"], json={
                    "client_name": CLIENT_NAME, "grant_types": ["authorization_code",
                                                                "refresh_token"],
                    "response_types": ["code"], "token_endpoint_auth_method": "none",
                    "scope": SCOPE, "redirect_uris": [redirect]})
                if answer.status_code not in (200, 201):
                    raise CorosError(f"registration refused: {_explained(answer)}")
                given = answer.json()
                state = {k: v for k, v in state.items() if k not in REGISTRATION} | {
                    "client_id": given["client_id"], "client_secret": given.get("client_secret"),
                    "auth_method": given.get("token_endpoint_auth_method") or "none",
                    "redirect": redirect}
    except httpx.HTTPError as exc:
        raise CorosError(f"COROS did not answer ({type(exc).__name__})") from None
    verifier = secrets.token_urlsafe(64)[:96]
    challenge = base64.urlsafe_b64encode(
        hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    login = secrets.token_urlsafe(24)
    state |= found | {"login": {"state": login, "verifier": verifier,
                                "until": _iso(now + LOGIN_FOR)}, "error": None}
    save(store, state)
    return f"{found['endpoints']['authorization_endpoint']}?" + urlencode({
        "response_type": "code", "client_id": state["client_id"], "redirect_uri": redirect,
        "scope": SCOPE, "state": login, "code_challenge": challenge,
        "code_challenge_method": "S256", "resource": found["mcp_url"]})


def _tokens(state: dict[str, Any], answer: dict[str, Any], now: datetime) -> dict[str, Any]:
    return state | {
        "access_token": answer["access_token"],
        "access_until": _iso(now + timedelta(seconds=int(answer.get("expires_in") or 3600))),
        "refresh_token": answer.get("refresh_token") or state.get("refresh_token"),
    }


async def finish(store: Store, code: str, login: str,
                 transport: httpx.AsyncBaseTransport | None = None,
                 now: datetime | None = None) -> None:
    """COROS sent the browser back with a code: trade it for tokens. A failure is kept as
    the reason Settings shows, and raised."""
    now = now or datetime.now(UTC)
    state = load(store)
    waiting = state.pop("login", None)
    if (not waiting or not secrets.compare_digest(waiting["state"], login)
            or now >= datetime.fromisoformat(waiting["until"])):
        save(store, state | {"error": "this sign-in ran out; connect again"})
        raise CorosError("this sign-in ran out; connect again")
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS, transport=transport) as http:
            answer = await http.post(state["endpoints"]["token_endpoint"], **_client(state, {
                "grant_type": "authorization_code", "code": code,
                "redirect_uri": state["redirect"], "code_verifier": waiting["verifier"],
                "resource": state.get("mcp_url") or MCP_URL}))
    except httpx.HTTPError as exc:
        reason = f"COROS did not answer ({type(exc).__name__})"
    else:
        if answer.status_code == 200 and answer.json().get("refresh_token"):
            save(store, _tokens(state, answer.json(), now)
                 | {"connected_at": _iso(now), "error": None})
            log.info("coros: signed in")
            return
        reason = ("COROS gave no refresh token" if answer.status_code == 200
                  else f"sign-in failed: {_explained(answer)}")
    save(store, state | {"error": reason})
    raise CorosError(reason)


def cancelled(store: Store, error: str) -> None:
    """COROS sent the browser back without a code (the owner said no, or COROS refused)."""
    state = load(store)
    state.pop("login", None)
    save(store, state | {"error": f"sign-in stopped: {error[:80] or 'no code'}"})


async def _access(http: httpx.AsyncClient, store: Store, now: datetime) -> str:
    """A valid access token, renewed with the refresh token when it runs out soon."""
    state = load(store)
    if not state.get("refresh_token"):
        raise CorosError("not signed in")
    if (state.get("access_token")
            and now + RENEW_BEFORE < datetime.fromisoformat(state["access_until"])):
        return state["access_token"]
    answer = await http.post(state["endpoints"]["token_endpoint"], **_client(state, {
        "grant_type": "refresh_token", "refresh_token": state["refresh_token"]}))
    if answer.status_code == 200:
        state = _tokens(state, answer.json(), now)
        save(store, state)
        return state["access_token"]
    reason = _reason(answer)
    if reason == "invalid_grant":  # the sign-in was withdrawn or ran out: sign in again
        disconnect(store)
        raise CorosError("COROS asks to sign in again")
    raise CorosError(f"token renewal failed: {reason}")


# --- the MCP ----------------------------------------------------------------------------


def _answer(response: httpx.Response, wanted: int) -> dict[str, Any]:
    """The JSON-RPC answer with id `wanted`, sent as JSON or as server-sent events."""
    if response.status_code == 401:
        raise CorosError("COROS refused the token")
    if response.status_code >= 400:
        raise CorosError(f"MCP answered HTTP {response.status_code}")
    if "text/event-stream" in response.headers.get("content-type", ""):
        messages = [json.loads(line[5:]) for line in response.text.splitlines()
                    if line.startswith("data:") and line[5:].strip()]
    else:
        body = response.json()
        messages = body if isinstance(body, list) else [body]
    for message in messages:
        if isinstance(message, dict) and message.get("id") == wanted:
            if "error" in message:
                raise CorosError(f"MCP error {message['error'].get('code')}")
            return message["result"]
    raise CorosError("MCP gave no answer")


class Mcp:
    """COROS's MCP over streamable HTTP, as plain JSON-RPC: initialize once, then tool calls."""

    def __init__(self, http: httpx.AsyncClient, url: str, token: str) -> None:
        self.http, self.url, self.next_id = http, url, 1
        self.headers = {"Authorization": f"Bearer {token}",
                        "Accept": "application/json, text/event-stream"}

    async def _send(self, method: str, params: dict[str, Any] | None = None,
                    note: bool = False) -> dict[str, Any] | None:
        message: dict[str, Any] = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            message["params"] = params
        if not note:
            message["id"] = self.next_id
            self.next_id += 1
        response = await self.http.post(self.url, json=message, headers=self.headers)
        if session := response.headers.get("mcp-session-id"):
            self.headers["Mcp-Session-Id"] = session
        return None if note else _answer(response, message["id"])

    async def start(self) -> None:
        await self._send("initialize", {"protocolVersion": PROTOCOL, "capabilities": {},
                                        "clientInfo": {"name": CLIENT_NAME, "version": "1"}})
        self.headers["MCP-Protocol-Version"] = PROTOCOL
        await self._send("notifications/initialized", note=True)

    async def call(self, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
        result = await self._send("tools/call", {"name": tool, "arguments": arguments})
        if result.get("isError"):
            # COROS's own reason, short and with its digits masked (it may name a figure).
            reason = " ".join(coros_fitness.masked(text_of(result)).split())[:REASON_CHARS]
            raise CorosError(f"{tool} failed" + (f": {reason}" if reason else ""))
        return result


def text_of(result: dict[str, Any]) -> str:
    return "\n".join(c.get("text", "") for c in result.get("content") or []
                     if c.get("type") == "text")


URL = re.compile(r"https://\S+?\.fit\b[^\s)\"'<>]*", re.IGNORECASE)


async def fit_files(http: httpx.AsyncClient, result: dict[str, Any]) -> list[bytes]:
    """The FIT files in a `downloadActivityFitFiles` answer: embedded as base64, linked as a
    resource, or as download addresses in its text."""
    files, links = [], []
    for item in result.get("content") or []:
        kind = item.get("type")
        if kind == "resource" and (blob := (item.get("resource") or {}).get("blob")):
            files.append(base64.b64decode(blob))
        elif kind == "resource_link" and str(item.get("uri", "")).startswith("https://"):
            links.append(item["uri"])
        elif kind == "text":
            links += URL.findall(item.get("text", ""))
    for link in dict.fromkeys(links):
        answer = await http.get(link, follow_redirects=True)
        if answer.status_code == 200:
            files.append(answer.content)
    return files


# --- polling ----------------------------------------------------------------------------


async def poll(cfg: dict[str, Any], store: Store,
               transport: httpx.AsyncBaseTransport | None = None,
               now: datetime | None = None) -> dict[str, int]:
    """Looks for new runs on COROS and keeps them. Counts: new runs kept, files read."""
    now = now or datetime.now(UTC)
    state = load(store)
    if not state.get("refresh_token"):
        return {"kept": 0, "files": 0}
    counts = {"kept": 0, "files": 0}
    today = now.astimezone(config.zone(cfg)).date()
    seen = dict(state.get("seen") or {}) if state.get("reader") == READER else {}
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS, transport=transport) as http:
            mcp = Mcp(http, state.get("mcp_url") or MCP_URL, await _access(http, store, now))
            await mcp.start()
            for back in range(DAYS):
                day = (today - timedelta(days=back)).strftime("%Y%m%d")
                listed = text_of(await mcp.call("querySportRecords",
                                                {"startDate": day, "endDate": day}))
                digest = hashlib.sha256(listed.encode()).hexdigest()
                if seen.get(day) == digest:
                    continue
                try:
                    got = await mcp.call("downloadActivityFitFiles",
                                         {"startDate": day, "endDate": day, "limit": 10})
                except CorosError as exc:
                    # A day COROS gives no files for (no run in it, say) is not the poll's
                    # error: the other days and the daily figures still count. It is looked
                    # at again once its list changes, so a refusal never uses up the 50.
                    log.warning("coros: no FIT files for %s: %s", day, exc)
                    seen[day] = digest
                    continue
                files = await fit_files(http, got)
                kept = _keep_all(store, files, now)
                counts["files"] += len(files)
                counts["kept"] += kept
                if IN_PROGRESS not in text_of(got).lower():
                    seen[day] = digest  # an activity still running: look again next time
            daily = await _daily(mcp, store, state, today, now)
            sleep = await coros_sleep.read(_texts(mcp), store, state, today, now)
            planned = await coros_plan.read(_texts(mcp), store, state, today, now)
    except (CorosError, httpx.HTTPError) as exc:
        reason = str(exc) if isinstance(exc, CorosError) else f"no answer ({type(exc).__name__})"
        save(store, load(store) | {"error": reason, "last_poll": _iso(now)})
        log.warning("coros: %s", reason)
        return counts
    keep_days = {(today - timedelta(days=b)).strftime("%Y%m%d") for b in range(DAYS)}
    state = load(store) | {"seen": {d: h for d, h in seen.items() if d in keep_days},
                           "reader": READER,
                           "last_poll": _iso(now), "error": None, **daily, **sleep, **planned,
                           "runs_kept": load(store).get("runs_kept", 0) + counts["kept"]}
    if counts["kept"]:
        state["last_run"] = _iso(now)
        log.info("coros: kept %d runs from %d files", counts["kept"], counts["files"])
    save(store, state)
    return counts


async def _daily(mcp: Mcp, store: Store, state: dict[str, Any], today: date,
                 now: datetime) -> dict[str, str]:
    """COROS's daily figures (step 3a), every few hours: resting heart rate and fitness. A
    tool that fails (an account with no watch data yet, say) is logged, not an error of the
    poll. Returns the state to save."""
    if state.get("daily_at") and now < datetime.fromisoformat(state["daily_at"]) + timedelta(
            hours=coros_fitness.EVERY_HOURS):
        return {}
    texts = {}
    for what, (tool, arguments) in DAILY.items():
        try:
            texts[what] = text_of(await mcp.call(tool, arguments))
        except CorosError as exc:
            log.warning("coros: %s", exc)
            texts[what] = ""
    fit = coros_fitness.fitness(texts["fitness"])
    rest = coros_fitness.resting(texts["resting"], today)
    coros_fitness.read_logged("fitness", texts["fitness"], any(v for v in fit.values()))
    coros_fitness.read_logged("resting heart rate", texts["resting"], bool(rest))
    coros_fitness.keep(store, today, fit, rest)
    return {"daily_at": _iso(now)}


def _texts(mcp: Mcp) -> coros_sleep.Call:
    """A tool's text, or an empty text for a tool that failed (logged, not the poll's error)."""
    async def call(tool: str, arguments: dict[str, Any]) -> str:
        try:
            return text_of(await mcp.call(tool, arguments))
        except CorosError as exc:
            log.warning("coros: %s", exc)
            return ""
    return call


def _keep_all(store: Store, files: list[bytes], now: datetime) -> int:
    kept = 0
    runs.ensure_tables(store)
    with store.connect() as conn:
        for data in files:
            try:
                run = coros_fit.parse(data)
            except fitdecode.FitError:
                log.warning("coros: a FIT file could not be read")
                continue
            if run is None:
                continue
            new = not conn.execute("SELECT 1 FROM run WHERE id = ?", (run["id"],)).fetchone()
            if runs.keep(conn, run, _iso(now)) and new:
                kept += 1
    return kept
