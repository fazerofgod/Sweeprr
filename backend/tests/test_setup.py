import httpx
from fastapi.testclient import TestClient

from app import setup
from app.adapters import plex
from app.main import app

client = TestClient(app)
GOOD = "good-token"


def _plex(url, token, **_):
    def handler(req):
        if req.headers["X-Plex-Token"] != GOOD:
            return httpx.Response(401)
        return httpx.Response(200, json={"MediaContainer": {"Directory": [{}, {}]}})

    return httpx.Client(base_url=url, headers={"X-Plex-Token": token}, transport=httpx.MockTransport(handler))


def _plex_tv(granted):
    def handler(req):
        if req.method == "POST":
            return httpx.Response(201, json={"id": 7, "code": "abcd"})
        return httpx.Response(200, json={"authToken": GOOD if granted else None})

    return lambda: httpx.Client(base_url=setup.PLEX_TV, transport=httpx.MockTransport(handler))


def test_setup_token_flow(tmp_path, monkeypatch):
    monkeypatch.setenv("SWEEPRR_DB", str(tmp_path / "test.db"))
    monkeypatch.delenv("PLEX_TOKEN", raising=False)
    monkeypatch.delenv("PLEX_URL", raising=False)
    monkeypatch.setattr(plex, "client", _plex)
    s = client.get("/api/setup").json()
    assert s == {"configured": False, "url": plex.DEFAULT_URL, "cards": 0}

    assert client.post("/api/setup", json={"url": "http://nas:32400"}).status_code == 400  # no token yet
    assert client.post("/api/setup", json={"url": "http://nas:32400", "token": "bad"}).status_code == 400
    assert client.post("/api/setup", json={"url": "ftp://x", "token": GOOD}).status_code == 422
    assert client.post("/api/setup", json={"url": "http://nas:32400/", "token": GOOD}).json() == {"libraries": 2}

    s = client.get("/api/setup").json()
    assert s["configured"] and s["url"] == "http://nas:32400" and GOOD not in str(s)  # token never returned
    # Address change alone keeps the linked token.
    assert client.post("/api/setup", json={"url": "http://other:32400"}).status_code == 200
    assert plex.credentials() == ("http://other:32400", GOOD)


def test_setup_pin_flow(tmp_path, monkeypatch):
    monkeypatch.setenv("SWEEPRR_DB", str(tmp_path / "test.db"))
    monkeypatch.delenv("PLEX_TOKEN", raising=False)
    monkeypatch.setattr(plex, "client", _plex)
    monkeypatch.setattr(setup, "_plex_tv", _plex_tv(granted=False))
    pin = client.post("/api/setup/pin").json()
    assert pin["id"] == 7 and "code=abcd" in pin["auth_url"]
    assert client.post("/api/setup/pin/7", json={"url": "http://nas:32400"}).json() == {"done": False}

    monkeypatch.setattr(setup, "_plex_tv", _plex_tv(granted=True))
    assert client.post("/api/setup/pin/7", json={"url": "http://nas:32400"}).json() == {"done": True, "libraries": 2}
    assert plex.credentials() == ("http://nas:32400", GOOD)
