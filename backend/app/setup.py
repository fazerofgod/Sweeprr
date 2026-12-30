"""First-run onboarding: connect Plex from the app (plex.tv PIN login or a pasted token).

The token is stored server-side in the config table and never sent back to the browser.
"""

import uuid

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from . import db
from .adapters import plex

router = APIRouter(prefix="/api/setup")
PLEX_TV = "https://plex.tv/api/v2"


class Connect(BaseModel):
    url: str = Field(min_length=1, max_length=300, pattern=r"^https?://")
    token: str | None = Field(default=None, max_length=200)


def _client_id() -> str:
    # One stable id per install: plex.tv lists it under "Appareils autorisés".
    saved = db.get_config("client") or {}
    if not saved.get("id"):
        saved = {"id": str(uuid.uuid4())}
        db.set_config("client", saved)
    return saved["id"]


def _plex_tv() -> httpx.Client:
    return httpx.Client(
        base_url=PLEX_TV,
        headers={"Accept": "application/json", "X-Plex-Product": "Sweeprr", "X-Plex-Client-Identifier": _client_id()},
        timeout=15,
    )


def _check(url: str, token: str) -> int:
    """Number of Plex libraries; HTTPException with a French message the UI shows as is."""
    try:
        with plex.client(url.rstrip("/"), token) as c:
            r = c.get("/library/sections")
    except httpx.HTTPError:
        raise HTTPException(502, f"Plex injoignable à {url} : vérifie l'adresse.")
    if r.status_code in (401, 403):
        raise HTTPException(400, "Plex refuse ce compte ou ce token.")
    if r.status_code != 200:
        raise HTTPException(502, f"Plex a répondu {r.status_code} à {url}.")
    return len(r.json()["MediaContainer"].get("Directory", []))


def _save(url: str, token: str) -> dict:
    libraries = _check(url, token)
    db.set_config("plex", {"url": url.rstrip("/"), "token": token})
    return {"libraries": libraries}


@router.get("")
def status() -> dict:
    url, token = plex.credentials()
    return {"configured": bool(token), "url": url, "cards": sum(db.count_by_library().values())}


@router.post("")
def connect(body: Connect) -> dict:
    # No token = only change the address, keep the account already linked.
    token = body.token or plex.credentials()[1]
    if not token:
        raise HTTPException(400, "Token manquant.")
    return _save(body.url, token)


@router.post("/pin")
def new_pin() -> dict:
    try:
        with _plex_tv() as c:
            r = c.post("/pins", params={"strong": "true"})
            r.raise_for_status()
    except httpx.HTTPError:
        raise HTTPException(502, "plex.tv injoignable depuis le NAS.")
    pin = r.json()
    auth = (
        f"https://app.plex.tv/auth#?clientID={_client_id()}&code={pin['code']}"
        "&context%5Bdevice%5D%5Bproduct%5D=Sweeprr"
    )
    return {"id": pin["id"], "auth_url": auth}


@router.post("/pin/{pin_id}")
def check_pin(pin_id: int, body: Connect) -> dict:
    """Polled by the app while the user signs in on plex.tv; saves the token once granted."""
    try:
        with _plex_tv() as c:
            r = c.get(f"/pins/{pin_id}")
            r.raise_for_status()
    except httpx.HTTPError:
        raise HTTPException(502, "plex.tv injoignable depuis le NAS.")
    token = r.json().get("authToken")
    if not token:
        return {"done": False}
    return {"done": True, **_save(body.url, token)}
