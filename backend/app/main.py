from __future__ import annotations
import asyncio
import contextlib
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import config, lifecycle
from .db import SessionLocal, engine
from .models import Base
from .routers import agent, auth, catalog, hosts, monitor, requests


async def _sweeper():
    while True:
        try:
            with SessionLocal() as db:
                lifecycle.sweep(db)
        except Exception as e:  # never let the loop die
            print("sweeper error:", e)
        await asyncio.sleep(3)


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)
    config.signing_key()  # create on first boot
    task = asyncio.create_task(_sweeper())
    yield
    task.cancel()


app = FastAPI(title="MIFTAH - Verified Just-In-Time Access Control", version="1.0.0", lifespan=lifespan,
              contact={"name": "Hussein Ammar"})
for r in (auth.router, catalog.router, hosts.router, requests.router, monitor.router, agent.router):
    app.include_router(r)


@app.get("/api/health")
def health():
    return {"status": "ok"}


DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        f = (DIST / path).resolve()
        return FileResponse(f if f.is_file() and DIST in f.parents else DIST / "index.html")
