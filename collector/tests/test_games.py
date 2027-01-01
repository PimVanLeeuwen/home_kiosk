"""Games (plan.md M42): the store, the manual's check and pictures, and the endpoints. Every
manual here is made up and laid out on the spot."""

from __future__ import annotations

import base64
import io

import pytest
import typst
from fastapi.testclient import TestClient
from PIL import Image
from pypdf import PdfReader, PdfWriter

from app import game_pages, games, inbox, main

RISK = {"name": "Risk Express", "min_players": 2, "max_players": 6, "minutes": 20,
        "colour": "orange"}


def pdf(pages: int = 2, width: int = 300, height: int = 200) -> bytes:
    text = "\n#pagebreak()\n".join(f"= Page {n}" for n in range(1, pages + 1))
    return typst.compile(f"#set page(width: {width}pt, height: {height}pt)\n{text}".encode())


def rewritten(data: bytes, change) -> bytes:
    writer, out = PdfWriter(), io.BytesIO()
    writer.append(PdfReader(io.BytesIO(data)))
    change(writer)
    writer.write(out)
    return out.getvalue()


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


@pytest.fixture
def client(store):
    games.ensure_tables(store)
    main.app.state.store = store
    main.app.state.config = {}
    return TestClient(main.app, headers={"origin": "http://testserver"})


def test_a_game_with_its_manual_is_added_and_listed_by_name(client):
    added = client.post("/api/games", json=RISK | {"manual": b64(pdf())})
    assert added.status_code == 200
    game = added.json()
    assert (game["id"], game["name"], game["colour"]) == ("risk-express", "Risk Express", "orange")
    assert (game["min_players"], game["max_players"], game["minutes"]) == (2, 6, 20)
    assert game["manual"]["pages"] == [{"width": 300, "height": 200}] * 2
    client.post("/api/games", json=RISK | {"name": "dice game", "minutes": None})

    seen = client.get("/api/games").json()
    assert (seen["count"], seen["stale"]) == (2, False)
    assert [(g["name"], g["manual"] is None) for g in seen["games"]] == [
        ("dice game", True), ("Risk Express", False)]
    assert client.get("/api/games/risk-express").json()["game"] == game
    assert client.get("/api/games/nope").status_code == 404


def test_an_id_is_a_slug_that_is_never_shared_and_survives_a_new_name(client):
    def add(name):
        return client.post("/api/games", json=RISK | {"name": name}).json()["id"]

    assert [add("Café Éclair!"), add("Cafe eclair"), add("../.."), add("New!")] == [
        "cafe-eclair", "cafe-eclair-2", "game", "new-2"]
    renamed = client.put("/api/games/cafe-eclair", json=RISK | {"name": "Other"}).json()
    assert (renamed["id"], renamed["name"]) == ("cafe-eclair", "Other")


@pytest.mark.parametrize("wrong", [
    {"name": " "}, {"name": "x" * 61}, {"min_players": 0}, {"min_players": 7}, {"minutes": 0},
    {"colour": "#fff"}, {"id": "mine"}])
def test_wrong_details_are_refused(client, wrong):
    assert client.post("/api/games", json=RISK | wrong).status_code == 422
    assert client.get("/api/games").json()["count"] == 0


def test_fewer_most_than_least_players_says_so(client):
    answer = client.post("/api/games", json=RISK | {"min_players": 7})
    assert answer.json()["detail"] == "The most players cannot be fewer than the least."


def test_pages_come_as_pictures_in_two_sizes(client, store):
    game = client.post("/api/games", json=RISK | {"manual": b64(pdf())}).json()
    v = game["manual"]["version"]
    for size, width in (("page", 1200), ("zoom", 3200)):
        answer = client.get(f"/api/games/risk-express/pages/2/{size}?v={v}")
        assert answer.headers["content-type"] == "image/webp"
        assert "immutable" in answer.headers["cache-control"]
        with Image.open(io.BytesIO(answer.content)) as picture:
            assert picture.size == (width, round(width * 200 / 300))
            assert picture.convert("L").getextrema()[0] < 60  # the heading is on it
            assert picture.convert("L").getpixel((2, 2)) > 250  # on white, not black
    assert client.get("/api/games/risk-express/pages/2/page?v=old").headers[
        "cache-control"] == "no-cache"
    for n in (0, 3):
        assert client.get(f"/api/games/risk-express/pages/{n}/page").status_code == 404
    assert client.get("/api/games/risk-express/pages/1/huge").status_code == 422
    assert not list(store.path.parent.rglob("*.part"))


def test_a_page_is_drawn_once(client, monkeypatch):
    client.post("/api/games", json=RISK | {"manual": b64(pdf())})
    first = client.get("/api/games/risk-express/pages/1/page").content
    monkeypatch.setattr(game_pages, "_draw", lambda *a: pytest.fail("drawn again"))
    assert client.get("/api/games/risk-express/pages/1/page").content == first


def test_a_page_that_cannot_be_drawn_is_no_500(client, monkeypatch):
    client.post("/api/games", json=RISK | {"manual": b64(pdf())})

    def fails(*_):
        raise RuntimeError("typst")

    monkeypatch.setattr(game_pages, "_draw", fails)
    assert client.get("/api/games/risk-express/pages/1/page").status_code == 404


def test_the_pdf_comes_back_whole_under_the_games_name(client):
    data = pdf()
    client.post("/api/games", json=RISK | {"manual": b64(data)})
    answer = client.get("/api/games/risk-express/manual.pdf")
    assert answer.content == data
    assert answer.headers["content-type"] == "application/pdf"
    assert answer.headers["x-content-type-options"] == "nosniff"
    assert answer.headers["content-disposition"].startswith("inline")
    assert "Risk%20Express.pdf" in answer.headers["content-disposition"]
    client.post("/api/games", json=RISK | {"name": "Bare"})
    assert client.get("/api/games/bare/manual.pdf").status_code == 404
    assert client.get("/api/games/bare/pages/1/page").status_code == 404


def test_new_details_keep_the_manual_and_a_new_manual_replaces_it(client, store):
    first = client.post("/api/games", json=RISK | {"manual": b64(pdf())}).json()["manual"]
    kept = client.put("/api/games/risk-express", json=RISK | {"minutes": 30}).json()
    assert (kept["minutes"], kept["manual"]) == (30, first)
    new = client.put("/api/games/risk-express", json=RISK | {"manual": b64(pdf(3))}).json()
    assert len(new["manual"]["pages"]) == 3 and new["manual"]["version"] != first["version"]
    folders = [p.name for p in (store.path.parent / "games" / "risk-express").iterdir()]
    assert folders == [new["manual"]["version"]]
    assert client.put("/api/games/nope", json=RISK).status_code == 404


def test_a_refused_manual_leaves_the_game_as_it_was(client):
    client.post("/api/games", json=RISK | {"manual": b64(pdf())})
    before = client.get("/api/games/risk-express").json()["game"]
    wrong = RISK | {"name": "Changed", "manual": b64(b"%PDF-1.7 not really")}
    assert client.put("/api/games/risk-express", json=wrong).status_code == 422
    assert client.get("/api/games/risk-express").json()["game"] == before


def test_deleting_a_game_takes_its_files_along(client, store):
    client.post("/api/games", json=RISK | {"manual": b64(pdf())})
    assert client.delete("/api/games/risk-express").json() == {"deleted": "risk-express"}
    assert not (store.path.parent / "games" / "risk-express").exists()
    assert client.delete("/api/games/risk-express").status_code == 404


@pytest.mark.parametrize(("data", "says"), [
    (b"\xff\xd8\xff\xe0 a photo", "not a PDF"),
    (b"%PDF-1.7 broken", "cannot read"),
    (rewritten(pdf(1), lambda w: w.encrypt("secret", algorithm="RC4-128")), "password"),
    (pdf(1, 3000, 100), "a size the hub cannot show"),
])
def test_a_manual_nobody_can_read_is_refused(data, says):
    with pytest.raises(game_pages.Unreadable, match=says):
        game_pages.read(data)


def test_a_manual_has_a_most_number_of_pages(monkeypatch):
    monkeypatch.setattr(game_pages, "MAX_PAGES", 2)
    assert len(game_pages.read(pdf(2)).pages) == 2
    with pytest.raises(game_pages.Unreadable, match="at most 2 pages"):
        game_pages.read(pdf(3))


def test_turned_pages_and_pdfs_locked_only_for_editing_are_fine():
    turned = rewritten(pdf(1), lambda w: w.pages[0].rotate(90))
    assert game_pages.read(turned).pages == [(200, 300)]
    locked = rewritten(pdf(1), lambda w: w.encrypt("", "owner", algorithm="RC4-128"))
    assert game_pages.read(locked).pages == [(300, 200)]


def test_writes_are_guarded(client, monkeypatch):
    elsewhere = {"origin": "http://evil.example"}
    assert client.post("/api/games", json=RISK, headers=elsewhere).status_code == 403
    assert client.put("/api/games/x", json=RISK, headers=elsewhere).status_code == 403
    assert client.delete("/api/games/x", headers=elsewhere).status_code == 403
    assert client.post("/api/games", data={"name": "x"}).status_code == 415
    assert client.post("/api/games", json=RISK | {"manual": "?"}).status_code == 422
    monkeypatch.setattr(inbox, "MAX_BODY", 50)
    assert client.post("/api/games", json=RISK).status_code == 413
