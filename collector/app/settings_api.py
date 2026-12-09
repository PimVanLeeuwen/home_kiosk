"""Settings endpoints: editing the service catalog in the app.

All writes go through `same_origin_json`; see security.py. Validation lives in
the input models, so a bad request is a 422 with a readable reason.
"""

from __future__ import annotations

import re
from typing import Annotated, Any
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, field_validator, model_validator

from . import desk_boards, desk_keys, invoices, todos
from .models import Service
from .security import same_origin_json
from .sources import agenda, ns, widgets
from .store import Store

router = APIRouter(prefix="/api/settings")
write = [Depends(same_origin_json)]

# The widget types that have an adapter.
WIDGETS = sorted(widgets.REGISTRY)

_CONTAINER = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_.-]*$")
_ID = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")

Text = Annotated[str, Field(min_length=1, max_length=60)]


class ServiceInput(BaseModel):
    name: Text
    group: Annotated[str, Field(min_length=1, max_length=40)]
    description: Annotated[str, Field(max_length=80)] = ""
    # Either a NAS service (port, path, optional container and widget) or an
    # external link (url only).
    port: Annotated[int | None, Field(ge=1, le=65535)] = None
    path: Annotated[str, Field(max_length=200)] = "/"
    url: Annotated[str | None, Field(max_length=500)] = None
    container: Annotated[str | None, Field(max_length=128)] = None
    widget: str | None = None
    # Name of a bundled icon; the web app falls back to letters if it has none.
    icon: Annotated[str | None, Field(max_length=40)] = None

    @field_validator("name", "group", "description")
    @classmethod
    def _trim(cls, value: str) -> str:
        value = " ".join(value.split())
        return value

    @field_validator("name", "group")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value:
            raise ValueError("must not be blank")
        return value

    @field_validator("path")
    @classmethod
    def _path(cls, value: str) -> str:
        value = value.strip() or "/"
        if not value.startswith("/"):
            value = "/" + value
        if any(c.isspace() for c in value) or "\\" in value:
            raise ValueError("must be a URL path without spaces, like /_utils")
        return value

    @field_validator("url")
    @classmethod
    def _url(cls, value: str | None) -> str | None:
        value = (value or "").strip()
        if not value:
            return None
        parts = urlsplit(value)
        # http(s) only: a javascript: or data: URL would run in the hub's page.
        if parts.scheme not in ("http", "https") or not parts.netloc:
            raise ValueError("must be a full http:// or https:// address")
        return value

    @model_validator(mode="after")
    def _service_or_link(self) -> ServiceInput:
        if (self.port is None) == (self.url is None):
            raise ValueError("give either a port (NAS service) or a url (link), not both")
        if self.url is not None:
            if self.container or self.widget:
                raise ValueError("a link has no container or widget")
            self.path = "/"
        return self

    @field_validator("container")
    @classmethod
    def _container(cls, value: str | None) -> str | None:
        value = (value or "").strip()
        if not value:
            return None
        if not _CONTAINER.match(value):
            raise ValueError("must be a Docker container name")
        return value

    @field_validator("icon")
    @classmethod
    def _icon(cls, value: str | None) -> str | None:
        if not value:
            return None
        if not _ID.match(value):
            raise ValueError("must be an icon name like jellyfin or uptime-kuma")
        return value

    @field_validator("widget")
    @classmethod
    def _widget(cls, value: str | None) -> str | None:
        if not value:
            return None
        if value not in WIDGETS:
            raise ValueError(f"must be one of: {', '.join(WIDGETS)}")
        return value


class NewService(ServiceInput):
    # Optional: derived from the name when left out.
    id: Annotated[str | None, Field(max_length=40)] = None


class Order(BaseModel):
    ids: list[str]


class GroupRename(BaseModel):
    old: Text
    new: Annotated[str, Field(min_length=1, max_length=40)]


def _store(request: Request) -> Store:
    return request.app.state.store


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40].strip("-") or "service"


def _catalog(store: Store) -> dict[str, Any]:
    return {"services": store.list_services(), "widgets": WIDGETS}


@router.get("/services")
def list_catalog(request: Request) -> dict[str, Any]:
    """The editable catalog, without status, plus the widget choices."""
    return _catalog(_store(request))


@router.post("/services", status_code=201, dependencies=write)
def add_service(body: NewService, request: Request) -> dict[str, Any]:
    store = _store(request)
    taken = {s.id for s in store.list_services()}
    if body.id:
        if not _ID.match(body.id):
            raise HTTPException(422, "id: use lowercase letters, digits and dashes")
        if body.id in taken:
            raise HTTPException(409, f"A service with id {body.id} already exists.")
        new_id = body.id
    else:
        base = slug(body.name)
        new_id, n = base, 2
        while new_id in taken:
            new_id, n = f"{base}-{n}", n + 1
    store.add_service(Service(id=new_id, **body.model_dump(exclude={"id"})))
    return _catalog(store)


@router.put("/services/{service_id}", dependencies=write)
def update_service(service_id: str, body: ServiceInput, request: Request) -> dict[str, Any]:
    store = _store(request)
    if not store.update_service(Service(id=service_id, **body.model_dump())):
        raise HTTPException(404, "No such service.")
    return _catalog(store)


@router.delete("/services/{service_id}", dependencies=write)
def delete_service(service_id: str, request: Request) -> dict[str, Any]:
    store = _store(request)
    if not store.delete_service(service_id):
        raise HTTPException(404, "No such service.")
    return _catalog(store)


@router.put("/services-order", dependencies=write)
def reorder(body: Order, request: Request) -> dict[str, Any]:
    """Apply a complete new order. Groups follow their first service, so this
    also reorders groups."""
    store = _store(request)
    current = {s.id for s in store.list_services()}
    if len(body.ids) != len(set(body.ids)) or set(body.ids) != current:
        raise HTTPException(409, "The order must list every service exactly once.")
    store.reorder_services(body.ids)
    return _catalog(store)


@router.put("/groups", dependencies=write)
def rename_group(body: GroupRename, request: Request) -> dict[str, Any]:
    store = _store(request)
    new = " ".join(body.new.split())
    if not new:
        raise HTTPException(422, "new: must not be blank")
    if not store.rename_group(body.old, new):
        raise HTTPException(404, "No such group.")
    return _catalog(store)


# --- Calendars (Home's Today card and the Now panel) ------------------------------


class CalendarShown(BaseModel):
    shown: bool


@router.get("/calendars")
def calendars(request: Request) -> list[agenda.CalendarInfo]:
    """Every iCloud calendar and subscription with its switch; empty until the
    first read after a start. Never the subscription addresses."""
    return agenda.calendar_list(_store(request))


@router.put("/calendars/{calendar_id}", dependencies=write)
def show_calendar(calendar_id: str, body: CalendarShown,
                  request: Request) -> list[agenda.CalendarInfo]:
    store = _store(request)
    if calendar_id not in {c.id for c in agenda.calendar_list(store)}:
        raise HTTPException(404, "No such calendar.")
    agenda.set_shown(store, calendar_id, body.shown)
    return agenda.calendar_list(store)


class TrainDays(BaseModel):
    """The days the owner takes the train, Monday = 0 to Sunday = 6."""
    days: Annotated[list[Annotated[int, Field(ge=0, le=6, strict=True)]], Field(max_length=7)]


@router.get("/train")
def train_days(request: Request) -> TrainDays:
    """Which days the train is watched (Home card, Now panel, briefing, alerts); a day off is
    like a weekend. Every weekday until set."""
    return TrainDays(days=ns.train_days(_store(request)))


@router.put("/train", dependencies=write)
def put_train_days(body: TrainDays, request: Request) -> TrainDays:
    return TrainDays(days=ns.put_train_days(_store(request), body.days))


class TodoSettings(BaseModel):
    """When the daily message with the open todos goes out, local time."""
    at: todos.Clock


@router.get("/todos")
def todo_settings(request: Request) -> TodoSettings:
    """The daily ntfy message's time (plan.md M37), 08:00 until set."""
    return TodoSettings(at=todos.message_at(_store(request)))


@router.put("/todos", dependencies=write)
def put_todo_settings(body: TodoSettings, request: Request) -> TodoSettings:
    return TodoSettings(at=todos.put_message_at(_store(request), body.at))


@router.get("/invoices")
def invoice_settings(request: Request) -> dict[str, Any]:
    """Who sends and who pays (plan.md M40), and whether that is enough to send one."""
    details = invoices.parties(_store(request))
    return details.model_dump() | {"ready": details.ready}


@router.put("/invoices", dependencies=write)
def put_invoice_settings(body: invoices.Parties, request: Request) -> dict[str, Any]:
    details = invoices.put_parties(_store(request), body)
    return details.model_dump() | {"ready": details.ready}


class BoardPanel(BaseModel):
    panel: desk_boards.Panel | None


def _known_board(store: Store, mac: str) -> str:
    mac = mac.lower()
    if mac not in {b.mac for b in desk_boards.boards(store)}:
        raise HTTPException(404, "No such board: it appears here after it has asked the hub once.")
    return mac


@router.get("/desk-boards")
def desk_board_list(request: Request) -> list[desk_boards.Board]:
    """Every board that has asked the hub, with its panel."""
    return desk_boards.boards(_store(request))


@router.put("/desk-boards/{mac}", dependencies=write)
def assign_desk_board(mac: str, body: BoardPanel, request: Request) -> list[desk_boards.Board]:
    store = _store(request)
    desk_boards.assign(store, _known_board(store, mac), body.panel)
    return desk_boards.boards(store)


class UpsideDown(BaseModel):
    upside_down: bool


@router.put("/desk-boards/{mac}/upside-down", dependencies=write)
def turn_desk_board(mac: str, body: UpsideDown, request: Request) -> list[desk_boards.Board]:
    """Turns the board's picture 180° (or back) with its next visit: it restarts to do so."""
    store = _store(request)
    desk_boards.set_upside_down(store, _known_board(store, mac), body.upside_down)
    return desk_boards.boards(store)


@router.post("/desk-boards/{mac}/update", dependencies=write)
def update_desk_board(mac: str, request: Request) -> list[desk_boards.Board]:
    """Asks the board to install the hub's firmware with its next visit (within 30 s)."""
    store = _store(request)
    desk_boards.request_update(store, _known_board(store, mac))
    return desk_boards.boards(store)


@router.post("/desk-boards/{mac}/key", dependencies=write)
def new_desk_key(mac: str, request: Request) -> list[desk_boards.Board]:
    """A fresh device key for a board with a panel, handed over at its next visit."""
    store = _store(request)
    mac = _known_board(store, mac)
    if not next(b for b in desk_boards.boards(store) if b.mac == mac).panel:
        raise HTTPException(409, "Give the board a panel first: only those have a key.")
    desk_keys.issue(store, mac)
    return desk_boards.boards(store)


@router.delete("/desk-boards/{mac}/key", dependencies=write)
def revoke_desk_key(mac: str, request: Request) -> list[desk_boards.Board]:
    """The board can no longer change anything until it gets a new key."""
    store = _store(request)
    desk_keys.revoke(store, _known_board(store, mac))
    return desk_boards.boards(store)


@router.delete("/desk-boards/{mac}", dependencies=write)
def forget_desk_board(mac: str, request: Request) -> list[desk_boards.Board]:
    """Takes a board off the list; it comes back, unassigned, when it asks again."""
    store = _store(request)
    desk_boards.forget(store, _known_board(store, mac))
    return desk_boards.boards(store)
