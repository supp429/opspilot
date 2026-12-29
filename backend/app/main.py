"""Compose the FastAPI application and serve the built React frontend."""
from contextlib import asynccontextmanager

import psycopg
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api import assistant, dashboard, records, triage, workspace
from app.core.config import DIST
from app.core.exceptions import SnapshotChanged, StoreUnavailable
from app.rag.vectors import close_pool


@asynccontextmanager
async def lifespan(app):
    try:
        yield
    finally:
        await close_pool()


app = FastAPI(title="OpsPilot", version="0.1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
app.include_router(dashboard.router)
app.include_router(records.router)
app.include_router(triage.router)
app.include_router(assistant.router)
app.include_router(workspace.router)


@app.exception_handler(StoreUnavailable)
@app.exception_handler(psycopg.Error)
async def store_unavailable(request, error):
    return JSONResponse(status_code=503, content={
        "detail": "Operational data unavailable. Check PostgreSQL and run the sample import."
    })


@app.exception_handler(SnapshotChanged)
async def changed_snapshot(request, error):
    return JSONResponse(status_code=409, content={"detail": "Data changed during analysis. Reload and try again."})


def spa(path: str):
    if path == "api" or path.startswith("api/"):
        raise HTTPException(status_code=404, detail="Not found")
    root = DIST.resolve()
    try:
        candidate = (root / path).resolve()
        if not candidate.is_relative_to(root):
            raise HTTPException(status_code=404, detail="Not found")
        if not candidate.is_file():
            candidate = (root / "index.html").resolve()
        if not candidate.is_relative_to(root) or not candidate.is_file():
            raise HTTPException(status_code=404, detail="Not found")
    except (OSError, RuntimeError, ValueError):
        raise HTTPException(status_code=404, detail="Not found") from None
    return FileResponse(candidate)


if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")
    app.add_api_route("/{path:path}", spa, methods=["GET"], include_in_schema=False)
