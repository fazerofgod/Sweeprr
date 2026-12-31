from typing import Literal

from pydantic import BaseModel

Library = Literal["films", "series", "audio", "photos"]


class Card(BaseModel):
    id: str  # "<source>:<native id>", e.g. "plex:12345"
    source: str
    kind: Literal["movie", "show", "season", "episode", "album", "photo"]
    library: Library
    title: str
    year: int | None = None
    size_bytes: int
    path: str | None = None
    thumb_url: str | None = None
    # Type-specific: last_viewed_at, view_count, imdb_rating, codec, resolution,
    # audio/subtitle langs, bitrate, format, exif, duplicate_of
    meta: dict = {}
