"""COROS's sign-in and polling (plan.md M28), against a fake COROS: its discovery, registration,
device codes, tokens and MCP, as read in COROS's own documentation on 2026-12-14. The FIT files
are made up by `fit_writer`."""

from __future__ import annotations

import base64
import functools
import json
from datetime import timedelta

import httpx
import pytest
from fastapi.testclient import TestClient

from app import main
from app.sources import coros, runs

from .test_coros_fit import fit_file
from .test_runs import START, workout

NOW = START + timedelta(hours=2)
AUTH = "https://mcpeu.coros.com"
DAY = "20261026"
EVER = "2000-01-01T00:00:00+00:00"

pytestmark = pytest.mark.anyio


class FakeCoros:
    """Answers like COROS. `signed_in` flips when the owner has entered the code; `days` holds
    each day's activity list text and its FIT files."""

    def __init__(self) -> None:
        self.signed_in = False
        self.registrations = 0
        self.refreshes = 0
        self.refresh_ok = True
        self.downloads = 0
        self.token_answers: list[str] = []
        self.days: dict[str, tuple[str, list[bytes]]] = {}
        self.as_links = False
        self.as_events = False
        self.in_progress = False
        self.mcp_error = False
        self.refuse_registration = False
        # How COROS registers the hub: as it asks (None), or public ("none") or with a secret
        # sent one of two ways, whatever it asked.
        self.force_method: str | None = None
        self.auth_method = "none"
        self.let_in = True
        self.seen_tokens: list[str] = []
        self.transport = httpx.MockTransport(self.handle)

    def handle(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url == coros.DISCOVERY:
            return httpx.Response(200, json={"resource": f"{AUTH}/mcp",
                                             "authorization_servers": [AUTH]})
        if url == f"{AUTH}/.well-known/oauth-authorization-server":
            return httpx.Response(200, json={
                "issuer": AUTH, "registration_endpoint": f"{AUTH}/connect/register",
                "token_endpoint": f"{AUTH}/oauth2/token",
                "device_authorization_endpoint": f"{AUTH}/oauth2/device_authorization"})
        if url == f"{AUTH}/connect/register":
            body = json.loads(request.content)
            assert coros.DEVICE_GRANT in body["grant_types"]
            assert body["redirect_uris"] == [coros.REDIRECT]  # required by COROS
            if self.refuse_registration:
                return httpx.Response(400, json={
                    "error": "invalid_request", "error_description": "OpenID Client Registration "
                    "Error: redirect_uris is required", "error_uri": "https://openid.net/specs"})
            self.registrations += 1
            self.auth_method = self.force_method or body["token_endpoint_auth_method"]
            given = {"client_id": f"hub-{self.registrations}",
                     "token_endpoint_auth_method": self.auth_method}
            if self.auth_method != "none":
                given["client_secret"] = "client-secret"
            return httpx.Response(201, json=given)
        if url in (f"{AUTH}/oauth2/device_authorization", f"{AUTH}/oauth2/token"):
            if not self.authenticated(request):
                return httpx.Response(401)
        if url == f"{AUTH}/oauth2/device_authorization":
            return httpx.Response(200, json={
                "device_code": "device-secret", "user_code": "WDJB-MJHT",
                "verification_uri": f"{AUTH}/activate",
                "verification_uri_complete": f"{AUTH}/activate?user_code=WDJB-MJHT",
                "expires_in": 600, "interval": 5})
        if url == f"{AUTH}/oauth2/token":
            return self.token(dict(httpx.QueryParams(request.content.decode())))
        if url == f"{AUTH}/mcp":
            return self.mcp(request)
        if url.startswith("https://files.coros.com/"):
            return httpx.Response(200, content=self.days[url.rsplit("/", 1)[-1][:8]][1][0])
        return httpx.Response(404)

    def authenticated(self, request: httpx.Request) -> bool:
        """The client's credentials as its registration said: id only, or the secret."""
        form = dict(httpx.QueryParams(request.content.decode()))
        basic = request.headers.get("authorization", "")
        if not self.let_in:
            return False
        if self.auth_method == "client_secret_basic":
            wanted = base64.b64encode(f"hub-{self.registrations}:client-secret".encode()).decode()
            return basic == f"Basic {wanted}"
        if self.auth_method == "client_secret_post":
            return form.get("client_secret") == "client-secret" and "client_id" in form
        return form.get("client_id", "").startswith("hub-") and not basic

    def token(self, form: dict[str, str]) -> httpx.Response:
        if form["grant_type"] == coros.DEVICE_GRANT:
            if self.token_answers:
                return httpx.Response(400, json={"error": self.token_answers.pop(0)})
            if not self.signed_in:
                return httpx.Response(400, json={"error": "authorization_pending"})
            return httpx.Response(200, json={"access_token": "access-1", "expires_in": 2592000,
                                             "refresh_token": "refresh-1"})
        assert form["grant_type"] == "refresh_token"
        self.refreshes += 1
        if not self.refresh_ok:
            return httpx.Response(400, json={"error": "invalid_grant"})
        return httpx.Response(200, json={"access_token": f"access-{self.refreshes + 1}",
                                         "expires_in": 2592000,
                                         "refresh_token": f"refresh-{self.refreshes + 1}"})

    def mcp(self, request: httpx.Request) -> httpx.Response:
        self.seen_tokens.append(request.headers["authorization"])
        message = json.loads(request.content)
        if "id" not in message:
            return httpx.Response(202)
        if message["method"] == "initialize":
            result = {"protocolVersion": coros.PROTOCOL, "capabilities": {"tools": {}},
                      "serverInfo": {"name": "coros", "version": "1"}}
        elif self.mcp_error:
            result = {"isError": True, "content": [{"type": "text", "text": "quota"}]}
        else:
            result = self.tool(message["params"]["name"], message["params"]["arguments"])
        answer = {"jsonrpc": "2.0", "id": message["id"], "result": result}
        if self.as_events:
            return httpx.Response(200, headers={"content-type": "text/event-stream"},
                                  text=f"event: message\ndata: {json.dumps(answer)}\n\n")
        return httpx.Response(200, json=answer)

    def tool(self, name: str, args: dict) -> dict:
        listed, files = self.days.get(args["startDate"], ("No records", []))
        if name == "querySportRecords":
            return {"content": [{"type": "text", "text": listed}]}
        assert name == "downloadActivityFitFiles"
        self.downloads += 1
        if self.in_progress:
            return {"content": [{"type": "text", "text": "This activity is still in progress; "
                                 "the FIT file is available after it ends."}]}
        if self.as_links:
            text = "\n".join(f"run.fit: https://files.coros.com/{args['startDate']}{i}.fit"
                             for i in range(len(files)))
            return {"content": [{"type": "text", "text": text}]}
        return {"content": [{"type": "resource", "resource": {
            "uri": f"coros://fit/{i}", "mimeType": "application/octet-stream",
            "blob": base64.b64encode(data).decode()}} for i, data in enumerate(files)]}


@pytest.fixture
def fake():
    return FakeCoros()


async def signed_in(store, fake):
    await coros.connect(store, fake.transport, NOW)
    fake.signed_in = True
    assert await coros.check_sign_in(store, fake.transport, NOW) == "connected"


async def test_signing_in_with_a_code(store, fake):
    shown = await coros.connect(store, fake.transport, NOW)
    assert shown["state"] == "waiting" and shown["user_code"] == "WDJB-MJHT"
    assert shown["verify_url"].endswith("user_code=WDJB-MJHT")
    assert await coros.check_sign_in(store, fake.transport, NOW) == "waiting"
    # The interval is respected: no second ask within it.
    fake.signed_in = True
    assert await coros.check_sign_in(store, fake.transport, NOW + timedelta(seconds=2)) == (
        "waiting")
    assert await coros.check_sign_in(store, fake.transport, NOW + timedelta(seconds=6)) == (
        "connected")
    status = coros.status(store, NOW)
    assert status["state"] == "connected" and status["user_code"] is None
    assert "access-1" not in json.dumps(status) and "refresh-1" not in json.dumps(status)


async def test_connecting_again_keeps_the_registration(store, fake):
    await signed_in(store, fake)
    coros.disconnect(store)
    assert coros.status(store, NOW)["state"] == "off"
    await coros.connect(store, fake.transport, NOW)
    assert fake.registrations == 1


@pytest.mark.parametrize("method", ["client_secret_basic", "client_secret_post"])
async def test_a_registration_with_a_secret_signs_in_with_it(store, fake, cfg, method):
    fake.force_method = method
    await signed_in(store, fake)
    assert "client-secret" not in json.dumps(coros.status(store, NOW))
    # Renewing the token sends the secret the same way.
    await coros.poll(cfg, store, fake.transport, NOW + timedelta(days=29))
    assert fake.refreshes == 1 and coros.status(store, NOW)["error"] is None


async def test_the_hub_asks_for_a_secret_and_a_public_one_still_works(store, fake):
    await coros.connect(store, fake.transport, NOW)
    assert coros.load(store)["auth_method"] == coros.AUTH_METHOD == "client_secret_basic"
    coros.save(store, {})
    fake.force_method = "none"  # should COROS hand out a public registration after all
    assert (await coros.connect(store, fake.transport, NOW))["state"] == "waiting"


async def test_a_registration_not_let_in_says_how_it_was_registered(store, fake):
    fake.force_method, fake.let_in = "client_secret_basic", False
    with pytest.raises(coros.CorosError) as refused:
        await coros.connect(store, fake.transport, NOW)
    assert str(refused.value) == ("no sign-in code: HTTP 401, registered as client_secret_basic, "
                                  "with a secret")
    assert "client-secret" not in str(refused.value)
    # The next try registers anew.
    fake.let_in = True
    await coros.connect(store, fake.transport, NOW)
    assert fake.registrations == 2


async def test_a_refused_registration_says_why(store, fake):
    fake.refuse_registration = True
    with pytest.raises(coros.CorosError) as refused:
        await coros.connect(store, fake.transport, NOW)
    assert str(refused.value) == ("registration refused: invalid_request (OpenID Client "
                                  "Registration Error: redirect_uris is required)")
    assert coros.status(store, NOW)["state"] == "off"


async def test_a_code_that_runs_out_ends_the_wait(store, fake):
    await coros.connect(store, fake.transport, NOW)
    assert await coros.check_sign_in(store, fake.transport, NOW + timedelta(minutes=11)) == "off"
    assert coros.status(store, NOW)["error"] == "the sign-in code ran out"


async def test_slow_down_and_refusal(store, fake):
    await coros.connect(store, fake.transport, NOW)
    fake.token_answers = ["slow_down", "access_denied"]
    assert await coros.check_sign_in(store, fake.transport, NOW) == "waiting"
    assert coros.load(store)["interval"] == 10
    assert await coros.check_sign_in(store, fake.transport, NOW + timedelta(seconds=10)) == "off"
    assert coros.status(store, NOW)["error"] == "sign-in failed: access_denied"


async def test_polling_keeps_a_new_run_and_its_health_copy_becomes_one(store, fake, cfg):
    runs.receive(store, {"data": {"workouts": [workout("health1")]}})
    await signed_in(store, fake)
    fake.days[DAY] = ("1. Run - 2026-10-26 5.21 km", [fit_file()])

    assert await coros.poll(cfg, store, fake.transport, NOW) == {"kept": 1, "files": 1}
    listed = runs.since(store, EVER)
    assert [(r["source"], r["device"]) for r in listed] == [("coros", "COROS PACE 4 Pro")]
    assert fake.seen_tokens[-1] == "Bearer access-1"
    status = coros.status(store, NOW)
    assert status["runs_kept"] == 1 and status["last_run"] and status["error"] is None

    # The first look downloads each of the three days once (two of them empty).
    assert fake.downloads == coros.DAYS
    # Nothing new: the lists are read, no file is downloaded.
    assert await coros.poll(cfg, store, fake.transport, NOW + timedelta(minutes=15)) == {
        "kept": 0, "files": 0}
    assert fake.downloads == coros.DAYS
    # A second activity that day: the day's files again, the first run kept once.
    fake.days[DAY] = ("1. Run ...\n2. Walk ...", [fit_file(), fit_file(sport=11)])
    assert await coros.poll(cfg, store, fake.transport, NOW + timedelta(minutes=30)) == {
        "kept": 0, "files": 2}
    assert len(runs.since(store, EVER)) == 1


async def test_files_as_links_and_answers_as_events(store, fake, cfg):
    await signed_in(store, fake)
    fake.as_links = fake.as_events = True
    fake.days[DAY] = ("1. Run", [fit_file()])
    assert await coros.poll(cfg, store, fake.transport, NOW) == {"kept": 1, "files": 1}


async def test_a_run_still_going_is_looked_at_again(store, fake, cfg):
    await signed_in(store, fake)
    fake.days[DAY] = ("1. Run (in progress)", [fit_file()])
    fake.in_progress = True
    assert await coros.poll(cfg, store, fake.transport, NOW) == {"kept": 0, "files": 0}
    fake.in_progress = False
    assert await coros.poll(cfg, store, fake.transport, NOW + timedelta(minutes=15)) == {
        "kept": 1, "files": 1}


async def test_the_token_is_renewed_before_it_runs_out(store, fake, cfg):
    await signed_in(store, fake)
    later = NOW + timedelta(days=29)
    await coros.poll(cfg, store, fake.transport, later)
    assert fake.refreshes == 1 and fake.seen_tokens[-1] == "Bearer access-2"
    assert coros.load(store)["refresh_token"] == "refresh-2"


async def test_a_withdrawn_sign_in_asks_to_sign_in_again(store, fake, cfg):
    await signed_in(store, fake)
    fake.refresh_ok = False
    await coros.poll(cfg, store, fake.transport, NOW + timedelta(days=29))
    status = coros.status(store, NOW)
    assert status["state"] == "off" and "sign in again" in status["error"]


async def test_a_failing_tool_is_kept_as_the_reason(store, fake, cfg):
    await signed_in(store, fake)
    fake.mcp_error = True
    assert await coros.poll(cfg, store, fake.transport, NOW) == {"kept": 0, "files": 0}
    assert coros.status(store, NOW)["error"] == "querySportRecords failed"


async def test_not_signed_in_asks_nothing(store, fake, cfg):
    assert await coros.poll(cfg, store, fake.transport, NOW) == {"kept": 0, "files": 0}
    assert await coros.check_sign_in(store, fake.transport, NOW) == "off"
    assert fake.seen_tokens == [] and fake.registrations == 0


def test_the_settings_api(store, fake, cfg, monkeypatch):
    monkeypatch.setattr(coros, "connect",
                        functools.partial(coros.connect, transport=fake.transport))
    main.app.state.store, main.app.state.config = store, cfg
    client = TestClient(main.app)
    assert client.get("/api/coros").json()["state"] == "off"
    assert client.post("/api/coros/connect", content="x").status_code == 415
    shown = client.post("/api/coros/connect", json={}).json()
    assert shown["state"] == "waiting" and shown["user_code"] == "WDJB-MJHT"
    assert client.post("/api/coros/disconnect", json={}).json()["state"] == "off"


@pytest.fixture
def cfg():
    return {"timezone": "Europe/Amsterdam"}
