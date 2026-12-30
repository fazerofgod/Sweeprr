import json
from pathlib import Path

import httpx

from app.adapters import plex
from app.models import Card

FX = json.loads((Path(__file__).parent / "fixtures" / "plex.json").read_text())
LISTS = {"1": FX["movies"], "2": FX["shows"], "3": FX["seasons"], "4": FX["episodes"]}


def handler(req: httpx.Request) -> httpx.Response:
    path, q = req.url.path, req.url.params
    if path == "/library/sections":
        return httpx.Response(200, json=FX["sections"])
    if path.endswith("/all"):
        items = LISTS[q["type"]]
        start, size = int(q["X-Plex-Container-Start"]), int(q["X-Plex-Container-Size"])
        return httpx.Response(200, json={"MediaContainer": {"totalSize": len(items), "Metadata": items[start : start + size]}})
    if path.startswith("/library/metadata/"):
        return httpx.Response(200, json={"MediaContainer": {"Metadata": [FX["details"][path.rsplit("/", 1)[1]]]}})
    return httpx.Response(404)


def scan():
    with plex.client("http://plex", "t", transport=httpx.MockTransport(handler)) as c:
        return list(plex.scan(c))


def test_scan_movies_and_seasons_only():
    cards = scan()
    assert {c.kind for c in cards} == {"movie", "season"}
    assert len([c for c in cards if c.kind == "movie"]) == len(FX["movies"])
    assert len([c for c in cards if c.kind == "season"]) == len(FX["seasons"])


def test_movie_fields():
    m = FX["movies"][0]
    card = next(c for c in scan() if c.id == f"plex:{m['ratingKey']}")
    assert card.library == "films" and card.title == m["title"]
    assert card.size_bytes == sum(p["size"] for x in m["Media"] for p in x["Part"]) > 0
    assert card.path == m["Media"][0]["Part"][0]["file"]
    assert card.meta["imdb_id"].startswith("tt")
    assert isinstance(card.meta["vostfr"], bool)


def test_season_aggregates_episodes():
    s = next(c for c in scan() if c.kind == "season")
    eps = FX["episodes"]
    assert s.library == "series"
    assert s.meta["episode_count"] == len(eps)
    assert s.size_bytes == sum(p["size"] for e in eps for x in e["Media"] for p in x["Part"])
    assert s.title.startswith(FX["shows"][0]["title"])


def test_pagination(monkeypatch):
    monkeypatch.setattr(plex, "PAGE", 1)
    assert len(scan()) == len(FX["movies"]) + len(FX["seasons"])


def test_vostfr_rule(monkeypatch):
    def details(langs_audio, langs_sub):
        streams = [{"streamType": 2, "languageCode": a} for a in langs_audio] + [
            {"streamType": 3, "languageCode": s} for s in langs_sub
        ]
        return httpx.MockTransport(
            lambda r: httpx.Response(200, json={"MediaContainer": {"Metadata": [{"Media": [{"Part": [{"Stream": streams}]}]}]}})
        )

    def vostfr(a, s):
        with plex.client("http://plex", "t", transport=details(a, s)) as c:
            return plex._streams(c, "1")["vostfr"]

    assert vostfr(["eng"], ["fra"])
    assert not vostfr(["eng", "fra"], ["fra"])
    assert not vostfr(["eng"], ["eng"])
    assert not vostfr([], ["fra"])


def test_trailer_url_redirect_only():
    extra = {"MediaContainer": {"Metadata": [{"Media": [{"height": 1080, "Part": [{"key": "/p/1080"}]}, {"height": 720, "Part": [{"key": "/p/720"}]}]}]}}

    def handler(loc, status=302):
        def h(req: httpx.Request) -> httpx.Response:
            if req.url.path == "/extra":
                return httpx.Response(200, json=extra)
            assert req.url.path == "/p/720"  # 720p preferred
            return httpx.Response(status, headers={"location": loc})

        return httpx.MockTransport(h)

    def url(loc, status=302):
        with plex.client("http://plex", "secret", transport=handler(loc, status)) as c:
            return plex.trailer_url(c, "/extra")

    assert url("https://cdn/video.mp4?h=1") == "https://cdn/video.mp4?h=1"
    assert url("https://cdn/v.mp4?X-Plex-Token=secret") is None  # never leak the token
    assert url("http://cdn/v.mp4") is None
    assert url("", 200) is None


def test_files_and_duplicates():
    cards = scan()
    m = next(c for c in cards if c.kind == "movie")
    assert all(f["path"].startswith("/") and f["size"] > 0 for f in m.meta["files"])
    a = m.model_copy(deep=True)
    b = m.model_copy(update={"id": "plex:other"}, deep=True)
    b.meta["versions"] = [{**m.meta["versions"][0], "path": "/v/x.mkv", "files": ["/v/x.mkv"]}]
    other = next(c for c in cards if c.id != m.id)
    plex.mark_duplicates([a, b, other])
    assert [d["id"] for d in a.meta["copies"]] == [m.id, "plex:other"]
    assert b.meta["copies"] == a.meta["copies"]
    assert other.meta["copies"] == []


def test_copies_ignore_bonuses_split_films_and_shared_files():
    def item(*media):  # (duration in minutes, files…)
        versions = plex._versions({"Media": [{"duration": d * 60_000, "Part": [{"file": f, "size": 1} for f in fs]} for d, *fs in media]})
        return versions

    def card(i, *media):
        return Card(id=f"plex:{i}", source="plex", kind="movie", library="films", title="A", size_bytes=1, meta={"versions": item(*media)})

    def copies(*cards):
        return [v["files"] for v in plex.mark_duplicates(list(cards))[0].meta["copies"]]

    assert copies(card(1, (120, "/a.mkv"), (118, "/b.mkv"))) == [["/a.mkv"], ["/b.mkv"]]
    assert copies(card(1, (120, "/a.mkv"), (3, "/bonus.mkv"), (60, "/making-of.mkv"))) == []
    assert copies(card(1, (120, "/cd1.avi", "/cd2.avi"))) == []  # one film in two parts
    assert copies(card(1, (120, "/a.mkv")), card(2, (120, "/a.mkv"))) == []  # same file in two libraries


def test_refresh_rescans_only_the_card_folder(monkeypatch):
    seen = []
    real = plex.client

    def fake(*a, **kw):
        return real("http://plex", "t", transport=httpx.MockTransport(lambda r: seen.append(r.url) or httpx.Response(200)))

    monkeypatch.setattr(plex, "client", fake)
    card = Card(id="plex:1", source="plex", kind="movie", library="films", title="A", size_bytes=1,
                meta={"section": "3", "files": [{"path": "/volume2/Films/A (2000)/A.mkv", "size": 1}]})
    assert plex.refresh(card)
    assert seen[0].path == "/library/sections/3/refresh" and seen[0].params["path"] == "/volume2/Films/A (2000)"
    assert not plex.refresh(Card(**{**card.model_dump(), "meta": {"files": card.meta["files"]}}))  # old card: no section


def test_sagas_only_from_saga_collections():
    assert plex._saga({"Collection": [{"tag": "TMDb Trending"}, {"tag": "Alien - Saga"}]}) == "Alien"
    assert plex._saga({"Collection": [{"tag": "Marvel Cinematic Universe"}]}) is None
    mk = lambda i, saga, size: Card(id=f"plex:{i}", source="plex", kind="movie", library="films", title=str(i), size_bytes=size, meta={"saga": saga})
    cards = plex.mark_sagas([mk(1, "Alien", 2), mk(2, "Alien", 3), mk(3, None, 9)])
    assert [(c.meta.get("saga_count"), c.meta.get("saga_size")) for c in cards] == [(2, 5), (2, 5), (None, None)]
