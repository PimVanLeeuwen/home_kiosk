from __future__ import annotations

import base64
import json
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app import inbox, main

PDF = b"%PDF-1.7\n1 0 obj\n<<>>\nendobj\n%%EOF\n"
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 60
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 60
HEIC = b"\x00\x00\x00\x18ftypheic" + b"\x00" * 60
NOW = datetime(2026, 12, 3, 9, 0, tzinfo=UTC)


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


@pytest.fixture
def inbox_store(store):
    inbox.ensure_tables(store)
    return store


@pytest.fixture
def client(inbox_store):
    main.app.state.store = inbox_store
    main.app.state.config = {"timezone": "Europe/Amsterdam"}
    return TestClient(main.app, headers={"origin": "http://testserver"})


def test_a_type_is_read_from_the_first_bytes():
    assert inbox.sniff(PDF) == inbox.PDF
    assert inbox.sniff(JPEG) == inbox.JPEG
    assert inbox.sniff(PNG) == inbox.PNG
    assert inbox.sniff(b"RIFF\x00\x00\x00\x00WEBPVP8 ") == inbox.WEBP
    assert inbox.sniff(HEIC) == inbox.HEIC
    assert inbox.sniff(b"<html><script>") is None
    assert inbox.sniff(b"PK\x03\x04 a zip") is None


def test_an_item_keeps_its_files_on_disk_and_lists_newest_first(inbox_store):
    first = inbox.add(inbox_store, "BHV, valid 2 years",
                      [inbox.Upload("bhv.pdf", inbox.PDF, PDF)], NOW)
    second = inbox.add(inbox_store, None, [inbox.Upload("p1.jpg", inbox.JPEG, JPEG),
                                           inbox.Upload("p2.png", inbox.PNG, PNG)],
                       NOW + timedelta(minutes=1))
    seen = inbox.overview(inbox_store, NOW)
    assert (seen["as_of"], seen["stale"], seen["waiting"]) == (NOW.isoformat(), False, 2)
    assert [i["id"] for i in seen["items"]] == [second, first]
    assert seen["items"][1]["note"] == "BHV, valid 2 years"
    assert seen["items"][0]["files"] == [
        {"n": 1, "name": "p1.jpg", "type": inbox.JPEG, "size": len(JPEG)},
        {"n": 2, "name": "p2.png", "type": inbox.PNG, "size": len(PNG)}]
    path, kind, name = inbox.file(inbox_store, second, 2)
    assert (path.read_bytes(), kind, name) == (PNG, inbox.PNG, "p2.png")
    assert path == inbox.folder(inbox_store) / str(second) / "2.png"


def test_removing_an_item_removes_its_files_and_its_id_is_not_reused(inbox_store):
    item = inbox.add(inbox_store, None, [inbox.Upload("bhv.pdf", inbox.PDF, PDF)])
    path, _, _ = inbox.file(inbox_store, item, 1)
    assert inbox.remove(inbox_store, item)
    assert not path.exists() and not path.parent.exists()
    assert inbox.file(inbox_store, item, 1) is None
    assert not inbox.remove(inbox_store, item)
    assert inbox.add(inbox_store, "next", []) != item


def test_a_failed_write_leaves_no_row_and_no_folder(inbox_store, monkeypatch):
    def broken(self, data):
        raise OSError("disk full")

    monkeypatch.setattr(type(inbox.folder(inbox_store)), "write_bytes", broken)
    with pytest.raises(OSError):
        inbox.add(inbox_store, None, [inbox.Upload("bhv.pdf", inbox.PDF, PDF)])
    assert inbox.count(inbox_store) == 0
    assert not any(inbox.folder(inbox_store).iterdir())


def test_the_page_submits_shows_and_drops(client):
    body = {"note": "  BHV certificate  ",
            "files": [{"name": "bhv.pdf", "data": b64(PDF)},
                      {"name": "scan.heic", "data": b64(HEIC)}]}
    answer = client.post("/api/inbox", json=body).json()
    item = answer["items"][0]
    assert (answer["waiting"], answer["added"], item["note"]) == (1, item["id"], "BHV certificate")
    assert [f["type"] for f in item["files"]] == [inbox.PDF, inbox.HEIC]

    shown = client.get(f"/api/inbox/{item['id']}/files/1")
    assert shown.status_code == 200 and shown.content == PDF
    assert shown.headers["content-type"] == inbox.PDF
    assert shown.headers["x-content-type-options"] == "nosniff"
    assert shown.headers["content-disposition"].startswith("inline")
    assert client.get(f"/api/inbox/{item['id']}/files/3").status_code == 404

    assert client.delete(f"/api/inbox/{item['id']}").json()["waiting"] == 0
    assert client.delete(f"/api/inbox/{item['id']}").status_code == 404


ONE = {"name": "IMG_0001", "data": b64(PDF)}
TWO = {"name": "IMG_0002", "data": b64(JPEG)}


@pytest.mark.parametrize(("files", "names"), [
    (ONE, ["IMG_0001"]),                                          # a list of one, as the item
    (json.dumps(ONE), ["IMG_0001"]),                              # Set Dictionary Value: text
    (f"{json.dumps(ONE)}\n{json.dumps(TWO)}", ["IMG_0001", "IMG_0002"]),  # one per line
    (json.dumps([ONE, TWO]), ["IMG_0001", "IMG_0002"]),
])
def test_files_are_read_as_a_shortcut_sends_them(client, files, names):
    answer = client.post("/api/inbox", json={"note": "Receipt", "files": files})
    assert answer.status_code == 200
    assert [f["name"] for f in answer.json()["items"][0]["files"]] == names


def test_a_note_alone_is_an_item(client):
    answer = client.post("/api/inbox", json={"note": "Frame number of the bike: WTU123"}).json()
    assert answer["items"][0]["files"] == []


@pytest.mark.parametrize(("body", "says"), [
    ({}, "Add a file or a note."),
    ({"note": "   "}, "Add a file or a note."),
    ({"files": [{"name": "page.html", "data": b64(b"<html>")}]}, "is not a PDF or a photo"),
    ({"files": [{"name": "bhv.pdf", "data": "not base64!"}]}, "did not arrive whole"),
    ({"files": [{"name": "empty.pdf", "data": ""}]}, "is empty"),
    ({"files": [{"name": f"{n}.pdf", "data": b64(PDF)} for n in range(11)]}, "files"),
    ({"note": "x" * 2001}, "note"),
    ({"files": "IMG_0001.pdf"}, "files: Input should be a valid array"),
])
def test_the_page_is_told_what_is_wrong(client, body, says):
    answer = client.post("/api/inbox", json=body)
    assert answer.status_code == 422
    assert says in answer.json()["detail"]
    assert client.get("/api/inbox").json()["waiting"] == 0


def test_too_much_is_refused_before_it_is_read(client, monkeypatch):
    monkeypatch.setattr(inbox, "MAX_BODY", 100)
    answer = client.post("/api/inbox", json={"note": "x" * 200})
    assert answer.status_code == 413


def test_the_files_of_one_item_have_a_limit_together(client, monkeypatch):
    monkeypatch.setattr(inbox, "MAX_BYTES", len(PDF) + 10)
    files = [{"name": "a.pdf", "data": b64(PDF)}, {"name": "b.pdf", "data": b64(PDF)}]
    answer = client.post("/api/inbox", json={"files": files})
    assert answer.status_code == 422 and "MB in one item" in answer.json()["detail"]
    assert not any(inbox.folder(main.app.state.store).glob("*/*"))


def test_writes_are_same_origin_json(inbox_store):
    main.app.state.store = inbox_store
    other = TestClient(main.app, headers={"origin": "http://evil.example"})
    assert other.post("/api/inbox", json={"note": "x"}).status_code == 403
    item = inbox.add(inbox_store, "x", [])
    assert other.delete(f"/api/inbox/{item}").status_code == 403
    form = TestClient(main.app)
    assert form.post("/api/inbox", data={"note": "x"}).status_code == 415
