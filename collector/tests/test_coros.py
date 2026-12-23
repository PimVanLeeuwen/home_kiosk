"""COROS's sign-in and polling (plan.md M28), against a fake COROS: its discovery, registration,
login with PKCE, tokens and MCP, as read in COROS's own documentation on 2026-12-14. The FIT files
are made up by `fit_writer`."""

from __future__ import annotations

import base64
import functools
import hashlib
import json
from datetime import timedelta
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from fastapi.testclient import TestClient

from app import main
from app.sources import coros, coros_fitness, runs

from .test_coros_fit import fit_file
from .test_runs import START, workout

NOW = START + timedelta(hours=2)
AUTH = "https://mcpeu.coros.com"
DAY = "20261026"
EVER = "2000-01-01T00:00:00+00:00"
HUB = "https://hub.example.ts.net"

pytestmark = pytest.mark.anyio


class FakeCoros:
    """Answers like COROS. `login` is what the owner's browser does at COROS's login page;
    `days` holds each day's activity list text and its FIT files."""

    def __init__(self) -> None:
        self.registrations = 0
        self.redirects: list[str] = []
        self.challenge = ""
        self.refreshes = 0
        self.refresh_ok = True
        self.downloads = 0
        self.code_answer: str | None = None  # an error code for the code exchange
        self.days: dict[str, tuple[str, list[bytes]]] = {}
        self.as_links = False
        self.as_events = False
        self.in_progress = False
        self.mcp_error = False
        self.refuse_empty = False  # as COROS may: no files to download is an error
        self.refuse_registration = False
        # How COROS registers the hub: as it asks (None), or with a secret sent one of two
        # ways, whatever it asked.
        self.force_method: str | None = None
        self.auth_method = "none"
        self.seen_tokens: list[str] = []
        # The daily figures' answers (step 3a), as text; None makes the tool fail.
        self.fitness: str | None = ""
        self.resting: str | None = ""
        self.daily_calls = 0
        self.daily_args: dict[str, dict] = {}
        # Sleep's answers by tool, as text; None makes the tool fail.
        self.sleep: dict[str, str | None] = {"querySleepOverview": "", "querySleepStages": "",
                                             "querySleepHrv": ""}
        self.sleep_calls = 0
        self.recovery = "Recovery Status\n\nRecovery: 94%\nLevel: Fresh"  # read with sleep
        # The training schedule and its plans' details, as text; None makes the tool fail.
        self.schedule: str | None = "No training schedule found."
        self.plan_details: str | None = ""
        self.plan_args: list[tuple[str, dict]] = []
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
                "authorization_endpoint": f"{AUTH}/oauth2/authorize"})
        if url == f"{AUTH}/connect/register":
            body = json.loads(request.content)
            assert "authorization_code" in body["grant_types"]
            self.redirects = body["redirect_uris"]  # required by COROS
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
        if url == f"{AUTH}/oauth2/token":
            if not self.authenticated(request):
                return httpx.Response(401)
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
        if self.auth_method == "client_secret_basic":
            wanted = base64.b64encode(f"hub-{self.registrations}:client-secret".encode()).decode()
            return basic == f"Basic {wanted}"
        if self.auth_method == "client_secret_post":
            return form.get("client_secret") == "client-secret" and "client_id" in form
        return form.get("client_id", "").startswith("hub-") and not basic

    def login(self, url: str) -> dict[str, str]:
        """The owner signs in at COROS's page: COROS checks the address and answers with the
        query it sends the browser back with."""
        asked = {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}
        assert url.startswith(f"{AUTH}/oauth2/authorize?")
        assert asked["redirect_uri"] in self.redirects and asked["response_type"] == "code"
        assert asked["code_challenge_method"] == "S256" and asked["scope"] == coros.SCOPE
        self.challenge = asked["code_challenge"]
        return {"code": "login-code", "state": asked["state"]}

    def token(self, form: dict[str, str]) -> httpx.Response:
        if form["grant_type"] == "authorization_code":
            if self.code_answer:
                return httpx.Response(400, json={"error": self.code_answer})
            proof = base64.urlsafe_b64encode(
                hashlib.sha256(form["code_verifier"].encode()).digest()).decode().rstrip("=")
            assert form["code"] == "login-code" and proof == self.challenge
            assert form["redirect_uri"] in self.redirects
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
        if args.get("section") == "recovery":
            return {"content": [{"type": "text", "text": json.dumps(self.recovery)}]}
        if name in ("queryEvoLab", "queryDailyHealthData"):
            self.daily_calls += 1
            self.daily_args[name] = args
            text = self.fitness if name == "queryEvoLab" else self.resting
            if text is None:
                return {"isError": True, "content": [{"type": "text", "text": "no data"}]}
            return {"content": [{"type": "text", "text": text}]}
        if name in self.sleep:
            self.sleep_calls += 1
            text = self.sleep[name]
            if text is None:
                return {"isError": True, "content": [{"type": "text", "text": "no data"}]}
            return {"content": [{"type": "text", "text": text}]}
        if name in ("queryTrainingSchedule", "queryTrainingPlanDetails"):
            self.plan_args.append((name, args))
            text = self.schedule if name == "queryTrainingSchedule" else self.plan_details
            if text is None:
                return {"isError": True, "content": [{"type": "text", "text": "no plan"}]}
            return {"content": [{"type": "text", "text": text}]}
        listed, files = self.days.get(args["startDate"], ("No records", []))
        if name == "querySportRecords":
            return {"content": [{"type": "text", "text": listed}]}
        assert name == "downloadActivityFitFiles"
        self.downloads += 1
        if self.refuse_empty and not files:
            return {"isError": True, "content": [{"type": "text", "text":
                    "No activity found between 20261024 and 20261024"}]}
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
    back = fake.login(await coros.connect(store, HUB, fake.transport, NOW))
    await coros.finish(store, back["code"], back["state"], fake.transport, NOW)
    assert coros.status(store)["state"] == "connected"


async def test_signing_in_through_coros_login(store, fake):
    url = await coros.connect(store, HUB, fake.transport, NOW)
    assert fake.redirects == [f"{HUB}/api/coros/callback"]
    assert coros.status(store)["state"] == "off"
    back = fake.login(url)
    await coros.finish(store, back["code"], back["state"], fake.transport, NOW)
    status = coros.status(store)
    assert status["state"] == "connected" and status["error"] is None
    assert "access-1" not in json.dumps(status) and "refresh-1" not in json.dumps(status)
    assert "login" not in coros.load(store)


async def test_connecting_again_keeps_the_registration(store, fake):
    await signed_in(store, fake)
    coros.disconnect(store)
    assert coros.status(store)["state"] == "off"
    await coros.connect(store, HUB, fake.transport, NOW)
    assert fake.registrations == 1
    # From another address the hub registers anew, with that address to come back to.
    await coros.connect(store, "https://other.example.ts.net", fake.transport, NOW)
    assert fake.registrations == 2
    assert fake.redirects == ["https://other.example.ts.net/api/coros/callback"]


@pytest.mark.parametrize("method", ["client_secret_basic", "client_secret_post"])
async def test_a_registration_with_a_secret_signs_in_with_it(store, fake, cfg, method):
    fake.force_method = method
    await signed_in(store, fake)
    assert "client-secret" not in json.dumps(coros.status(store))
    # Renewing the token sends the secret the same way.
    await coros.poll(cfg, store, fake.transport, NOW + timedelta(days=29))
    assert fake.refreshes == 1 and coros.status(store)["error"] is None


async def test_a_refused_registration_says_why(store, fake):
    fake.refuse_registration = True
    with pytest.raises(coros.CorosError) as refused:
        await coros.connect(store, HUB, fake.transport, NOW)
    assert str(refused.value) == ("registration refused: invalid_request (OpenID Client "
                                  "Registration Error: redirect_uris is required)")
    assert coros.status(store)["state"] == "off"


async def test_a_wrong_or_late_answer_is_refused(store, fake):
    back = fake.login(await coros.connect(store, HUB, fake.transport, NOW))
    with pytest.raises(coros.CorosError):
        await coros.finish(store, back["code"], "someone-else", fake.transport, NOW)
    back = fake.login(await coros.connect(store, HUB, fake.transport, NOW))
    with pytest.raises(coros.CorosError):
        await coros.finish(store, back["code"], back["state"], fake.transport,
                           NOW + timedelta(minutes=16))
    status = coros.status(store)
    assert status["state"] == "off" and "connect again" in status["error"]


async def test_a_refused_code_is_kept_as_the_reason(store, fake):
    back = fake.login(await coros.connect(store, HUB, fake.transport, NOW))
    fake.code_answer = "invalid_grant"
    with pytest.raises(coros.CorosError):
        await coros.finish(store, back["code"], back["state"], fake.transport, NOW)
    assert coros.status(store)["error"] == "sign-in failed: invalid_grant"
    coros.cancelled(store, "access_denied")
    assert coros.status(store)["error"] == "sign-in stopped: access_denied"


async def test_polling_keeps_a_new_run_and_its_health_copy_becomes_one(store, fake, cfg):
    runs.receive(store, {"data": {"workouts": [workout("health1")]}})
    await signed_in(store, fake)
    fake.days[DAY] = ("1. Run - 2026-10-26 5.21 km", [fit_file()])

    assert await coros.poll(cfg, store, fake.transport, NOW) == {"kept": 1, "files": 1}
    listed = runs.since(store, EVER)
    assert [(r["source"], r["device"]) for r in listed] == [("coros", "COROS PACE 4 Pro")]
    assert fake.seen_tokens[-1] == "Bearer access-1"
    status = coros.status(store)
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


async def test_a_better_reader_looks_at_the_days_again(store, fake, cfg):
    # A hub from before the reader changed marked the PACE 4 Pro's day seen and kept nothing.
    await signed_in(store, fake)
    fake.days[DAY] = ("1. Run", [fit_file(odd_field=True)])
    assert await coros.poll(cfg, store, fake.transport, NOW) == {"kept": 1, "files": 1}
    coros.save(store, {k: v for k, v in coros.load(store).items() if k != "reader"})
    downloads = fake.downloads

    assert await coros.poll(cfg, store, fake.transport, NOW + timedelta(minutes=15)) == {
        "kept": 0, "files": 1}
    assert fake.downloads == downloads + coros.DAYS
    assert len(runs.since(store, EVER)) == 1
    # Once read with the new reader, the days are left alone again.
    await coros.poll(cfg, store, fake.transport, NOW + timedelta(minutes=30))
    assert fake.downloads == downloads + coros.DAYS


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
    status = coros.status(store)
    assert status["state"] == "off" and "sign in again" in status["error"]


async def test_a_failing_tool_is_kept_as_the_reason(store, fake, cfg):
    await signed_in(store, fake)
    fake.mcp_error = True
    assert await coros.poll(cfg, store, fake.transport, NOW) == {"kept": 0, "files": 0}
    assert coros.status(store)["error"] == "querySportRecords failed: quota"


async def test_a_day_coros_gives_no_files_for_is_skipped_not_the_polls_error(
        store, fake, cfg, caplog):
    await signed_in(store, fake)
    fake.refuse_empty = True
    fake.fitness, fake.resting = "VO2max: 52.4", None
    fake.days[DAY] = ("1. Run", [fit_file()])
    assert await coros.poll(cfg, store, fake.transport, NOW) == {"kept": 1, "files": 1}
    status = coros.status(store)
    assert status["error"] is None
    assert [d["vo2max"] for d in coros_fitness.days(store, NOW.date())] == [52.4]
    # COROS's reason is logged with its digits masked.
    assert "No activity found between ######## and ########" in caplog.text
    # The refused days are not asked again until their list changes.
    downloads = fake.downloads
    await coros.poll(cfg, store, fake.transport, NOW + timedelta(minutes=15))
    assert fake.downloads == downloads


async def test_not_signed_in_asks_nothing(store, fake, cfg):
    assert await coros.poll(cfg, store, fake.transport, NOW) == {"kept": 0, "files": 0}
    assert fake.seen_tokens == [] and fake.registrations == 0


def test_the_settings_api(store, fake, cfg, monkeypatch):
    monkeypatch.setattr(coros, "connect", functools.partial(coros.connect,
                                                            transport=fake.transport))
    monkeypatch.setattr(coros, "finish", functools.partial(coros.finish,
                                                           transport=fake.transport))
    main.app.state.store, main.app.state.config = store, cfg
    client = TestClient(main.app, base_url="http://localhost")
    assert client.get("/api/coros").json()["state"] == "off"
    assert client.post("/api/coros/connect", content="x").status_code == 415
    assert client.post("/api/coros/connect", json={}).status_code == 400  # no Origin
    url = client.post("/api/coros/connect", json={},
                      headers={"origin": "http://localhost"}).json()["url"]
    assert fake.redirects == ["http://localhost/api/coros/callback"]
    back = fake.login(url)
    answer = client.get("/api/coros/callback", params=back, follow_redirects=False)
    assert answer.headers["location"] == "/settings/running?coros=connected"
    assert client.get("/api/coros").json()["state"] == "connected"
    answer = client.get("/api/coros/callback", params={"error": "access_denied"},
                        follow_redirects=False)
    assert answer.headers["location"] == "/settings/running?coros=cancelled"
    assert client.post("/api/coros/disconnect", json={}).json()["state"] == "off"


@pytest.fixture
def cfg():
    return {"timezone": "Europe/Amsterdam"}


async def test_the_daily_figures_are_read_every_few_hours(store, fake, cfg):
    await signed_in(store, fake)
    fake.fitness = "VO2max: 52.4 ml/kg/min\nThreshold pace: 4:20 /km\nHalf Marathon: 1:47:30"
    fake.resting = "2026-10-25: 49 bpm\n2026-10-26: 47 bpm"
    await coros.poll(cfg, store, fake.transport, NOW)
    assert fake.daily_calls == 2
    assert fake.daily_args == {"queryEvoLab": {"section": "overview"},
                               "queryDailyHealthData": {"metrics": "heartRate", "days": 7}}
    now = coros_fitness.latest(store, NOW.date())
    assert now["vo2max"] == 52.4 and now["resting_hr"] == 47 and now["threshold_s_per_km"] == 260
    assert now["predictions"] == {"half": 6450}
    await coros.poll(cfg, store, fake.transport, NOW + timedelta(minutes=15))
    assert fake.daily_calls == 2  # not again within three hours
    await coros.poll(cfg, store, fake.transport, NOW + timedelta(hours=3))
    assert fake.daily_calls == 4


async def test_a_failing_daily_tool_is_no_error_and_an_unread_answer_logs_its_shape(
        store, fake, cfg, caplog):
    await signed_in(store, fake)
    fake.fitness, fake.resting = None, "Your resting heart rate: n/a, measured 3 nights"
    await coros.poll(cfg, store, fake.transport, NOW)
    assert coros.status(store)["error"] is None
    assert "Your resting heart rate: n/a, measured # nights" in caplog.text
    assert " 3 nights" not in caplog.text
