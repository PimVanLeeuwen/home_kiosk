"""Runs from COROS (plan.md M28, COROS beside the Apple Watch), through COROS's MCP.

Signing in: the hub finds COROS's sign-in server (OAuth discovery on the MCP address), registers
itself once (with a client secret, kept in SQLite) and asks for a device code; Settings shows
the code and COROS's page, where the owner signs in. Meanwhile the hub asks for the token
every few seconds (`check_sign_in`). Access tokens last 30 days and are renewed with the
refresh token (180 days, a new one on each renewal), so a sign-in lasts while the hub keeps
polling.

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
from datetime import UTC, datetime, timedelta
from typing import Any

import fitdecode
import httpx

from .. import config
from ..store import Store
from . import coros_fit, runs

log = logging.getLogger(__name__)

# The MCP address; COROS redirects it to the account's region, the discovery names that one.
MCP_URL = "https://mcp.coros.com/mcp"
DISCOVERY = "https://mcp.coros.com/.well-known/oauth-protected-resource/mcp"
SCOPE = "openid mcp.tools offline_access"
CLIENT_NAME = "Home hub"
DEVICE_GRANT = "urn:ietf:params:oauth:grant-type:device_code"
# COROS's registration requires a return address even for the device flow, which never uses
# one (2026-12-14: "redirect_uris cannot be null"). The loopback address leads nowhere.
REDIRECT = "http://127.0.0.1/coros"
# Registered as a public client (no secret), COROS refuses the device code with 401
# (2026-12-14): the hub asks for a secret, sent as basic authentication.
AUTH_METHOD = "client_secret_basic"
TIMEOUT_SECONDS = 30
POLL_MINUTES = 15
DAYS = 3  # today and the two days before: a run that syncs late is still found
RENEW_BEFORE = timedelta(days=2)
IN_PROGRESS = "still in progress"
PROTOCOL = "2025-06-18"

# What stays when disconnecting: the hub's registration at COROS, and where COROS is.
REGISTRATION = ("client_id", "client_secret", "auth_method", "issuer", "endpoints", "mcp_url")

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


def status(store: Store, now: datetime | None = None) -> dict[str, Any]:
    """What Settings shows: off, waiting for the sign-in (with the code), or connected. Never
    a token."""
    state, now = load(store), now or datetime.now(UTC)
    waiting = bool(state.get("device_code")) and now < datetime.fromisoformat(state["code_until"])
    if state.get("refresh_token"):
        mode = "connected"
    elif waiting:
        mode = "waiting"
    else:
        mode = "off"
    return {
        "state": mode,
        "user_code": state.get("user_code") if waiting else None,
        "verify_url": state.get("verify_url") if waiting else None,
        "code_until": state.get("code_until") if waiting else None,
        "connected_at": state.get("connected_at"),
        "last_poll": state.get("last_poll"),
        "last_run": state.get("last_run"),
        "runs_kept": state.get("runs_kept", 0),
        "error": state.get("error"),
    }


def disconnect(store: Store) -> None:
    """Forgets the sign-in; the registration stays, so connecting again needs no new one.
    Runs already kept stay."""
    state = load(store)
    save(store, {k: state[k] for k in REGISTRATION if k in state})


# --- signing in -------------------------------------------------------------------------


def _reason(response: httpx.Response) -> str:
    """COROS's error code, e.g. "authorization_pending"."""
    try:
        body = response.json()
    except ValueError:
        body = {}
    return str(body.get("error") or f"HTTP {response.status_code}")[:80]


ADDRESS = re.compile(r"https?://\S+")


def _client(state: dict[str, Any], form: dict[str, str]) -> dict[str, Any]:
    """The hub's credentials for a request to COROS's token or device endpoint, as COROS's
    registration said to send them: a public client sends only its id; one given a secret
    sends it in the form or as basic authentication."""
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
                                               "device_authorization_endpoint")}}


async def connect(store: Store, transport: httpx.AsyncBaseTransport | None = None,
                  now: datetime | None = None) -> dict[str, Any]:
    """Starts the sign-in: discovery, the hub's registration (once), and a device code.
    Returns the status with the code to enter on COROS's page."""
    now = now or datetime.now(UTC)
    state = load(store)
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS, transport=transport) as http:
            found = await _discover(http)
            if state.get("issuer") != found["issuer"] or not state.get("client_id"):
                answer = await http.post(found["endpoints"]["registration_endpoint"], json={
                    "client_name": CLIENT_NAME, "grant_types": [DEVICE_GRANT, "refresh_token"],
                    "token_endpoint_auth_method": AUTH_METHOD, "scope": SCOPE,
                    "redirect_uris": [REDIRECT]})
                if answer.status_code not in (200, 201):
                    raise CorosError(f"registration refused: {_explained(answer)}")
                given = answer.json()
                state = {"client_id": given["client_id"],
                         "client_secret": given.get("client_secret"),
                         "auth_method": given.get("token_endpoint_auth_method") or "none"}
            state |= found
            answer = await http.post(found["endpoints"]["device_authorization_endpoint"],
                                     **_client(state, {"scope": SCOPE}))
            if answer.status_code == 401:
                # Registered, yet not let in: say how it was registered (never the secret), and
                # register anew next time.
                save(store, {})
                how = state["auth_method"] + (", with a secret" if state["client_secret"] else "")
                raise CorosError(f"no sign-in code: {_explained(answer)}, registered as {how}")
            if answer.status_code != 200:
                raise CorosError(f"no sign-in code: {_explained(answer)}")
            code = answer.json()
    except httpx.HTTPError as exc:
        raise CorosError(f"COROS did not answer ({type(exc).__name__})") from None
    state |= {
        "device_code": code["device_code"], "user_code": code["user_code"],
        "verify_url": code.get("verification_uri_complete") or code["verification_uri"],
        "code_until": _iso(now + timedelta(seconds=int(code.get("expires_in") or 600))),
        "interval": int(code.get("interval") or 5), "next_check": _iso(now), "error": None,
    }
    save(store, state)
    return status(store, now)


def _tokens(state: dict[str, Any], answer: dict[str, Any], now: datetime) -> dict[str, Any]:
    return state | {
        "access_token": answer["access_token"],
        "access_until": _iso(now + timedelta(seconds=int(answer.get("expires_in") or 3600))),
        "refresh_token": answer.get("refresh_token") or state.get("refresh_token"),
    }


async def check_sign_in(store: Store, transport: httpx.AsyncBaseTransport | None = None,
                        now: datetime | None = None) -> str:
    """Asks once whether the owner has signed in, when a code is waiting and its interval has
    passed. Returns the state afterwards."""
    now = now or datetime.now(UTC)
    state = load(store)
    if not state.get("device_code"):
        return status(store, now)["state"]
    if now >= datetime.fromisoformat(state["code_until"]):
        save(store, _drop_code(state) | {"error": "the sign-in code ran out"})
        return status(store, now)["state"]
    if now < datetime.fromisoformat(state["next_check"]):
        return "waiting"
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS, transport=transport) as http:
            answer = await http.post(state["endpoints"]["token_endpoint"], **_client(state, {
                "grant_type": DEVICE_GRANT, "device_code": state["device_code"]}))
    except httpx.HTTPError:
        save(store, state | {"next_check": _iso(now + timedelta(seconds=state["interval"]))})
        return "waiting"
    if answer.status_code == 200:
        state = _tokens(_drop_code(state), answer.json(), now)
        save(store, state | {"connected_at": _iso(now), "error": None})
        log.info("coros: signed in")
        return "connected"
    reason = _reason(answer)
    if reason in ("authorization_pending", "slow_down"):
        interval = state["interval"] + (5 if reason == "slow_down" else 0)
        save(store, state | {"interval": interval,
                             "next_check": _iso(now + timedelta(seconds=interval))})
        return "waiting"
    save(store, _drop_code(state) | {"error": f"sign-in failed: {_explained(answer)}"})
    return status(store, now)["state"]


def _drop_code(state: dict[str, Any]) -> dict[str, Any]:
    gone = ("device_code", "user_code", "verify_url", "code_until", "interval", "next_check")
    return {k: v for k, v in state.items() if k not in gone}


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
            raise CorosError(f"{tool} failed")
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
    seen = dict(state.get("seen") or {})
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
                got = await mcp.call("downloadActivityFitFiles",
                                     {"startDate": day, "endDate": day, "limit": 10})
                files = await fit_files(http, got)
                kept = _keep_all(store, files, now)
                counts["files"] += len(files)
                counts["kept"] += kept
                if IN_PROGRESS not in text_of(got).lower():
                    seen[day] = digest  # an activity still running: look again next time
    except (CorosError, httpx.HTTPError) as exc:
        reason = str(exc) if isinstance(exc, CorosError) else f"no answer ({type(exc).__name__})"
        save(store, load(store) | {"error": reason, "last_poll": _iso(now)})
        log.warning("coros: %s", reason)
        return counts
    keep_days = {(today - timedelta(days=b)).strftime("%Y%m%d") for b in range(DAYS)}
    state = load(store) | {"seen": {d: h for d, h in seen.items() if d in keep_days},
                           "last_poll": _iso(now), "error": None,
                           "runs_kept": load(store).get("runs_kept", 0) + counts["kept"]}
    if counts["kept"]:
        state["last_run"] = _iso(now)
        log.info("coros: kept %d runs from %d files", counts["kept"], counts["files"])
    save(store, state)
    return counts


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
