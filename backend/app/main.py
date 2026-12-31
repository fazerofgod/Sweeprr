import asyncio
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from . import encoder, replace, setup, sync
from .routes import router


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Off by default: only the NAS container (with /dev/dri and ffmpeg) sets SWEEPRR_ENCODE=1.
    # Driver probe (a few seconds at startup) runs in a thread, not on the event loop.
    stop = await asyncio.to_thread(encoder.start) if os.getenv("SWEEPRR_ENCODE") == "1" else None
    following = replace.start()
    syncing = sync.start()
    yield
    sync.shutdown(syncing)
    following.set()
    if stop:
        encoder.shutdown(stop)


app = FastAPI(title="Sweeprr", lifespan=lifespan)


def _version() -> str:
    # Single source of truth: VERSION at the repo root (/app/VERSION in the image).
    for d in Path(__file__).resolve().parents:
        if (d / "VERSION").is_file():
            return (d / "VERSION").read_text().strip()
    return "dev"


VERSION = _version()


@app.get("/api/health")
def health():
    return {"status": "ok", "version": VERSION}


app.include_router(router)
app.include_router(setup.router)

static_dir = os.getenv("SWEEPRR_STATIC", "/app/static")
if os.path.isdir(static_dir):
    # Mounted last: "/" would otherwise shadow the API routes.
    app.mount("/", StaticFiles(directory=static_dir, html=True), name="static")
