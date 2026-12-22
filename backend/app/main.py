from __future__ import annotations

import asyncio
import os
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import FRONTEND_DIST_DIR
from app.database import db_session, init_db
from app.memory import share_memory
from app.pages_first import page_loading
from app.services.lifecycle import clear_new_finds
from app.schemas import ScanTriggerRequest
from app.routers import companies, dashboard, excel, jobs, resume, scans, settings, watchlist
from app.services.scheduler import close_interrupted_scans, scan_manager
from app.services.program_scan import monitor


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    share_memory()
    init_db()
    with db_session() as conn:
        clear_new_finds(conn)
    close_interrupted_scans()
    scan_manager.start_scan(ScanTriggerRequest(), trigger="startup")
    tasks = [asyncio.create_task(scan_manager.scheduler_loop()), asyncio.create_task(monitor())]
    try:
        yield
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


app = FastAPI(
    title="Job Tracker API",
    version="0.1.0",
    lifespan=lifespan,
)

# The front ends allowed to call the API: the built app served by this server, and the Vite dev server.
LOCAL_ORIGINS = {
    f"http://{host}:{port}" for host in ("localhost", "127.0.0.1") for port in (8000, 5173, 3000)
}
# EXTRA_ALLOWED_HOSTS adds names this server may be reached by, separated by commas, for example
# a Raspberry Pi's Tailscale names. pi/install.sh sets it.
EXTRA_HOSTS = [h.strip() for h in os.environ.get("EXTRA_ALLOWED_HOSTS", "").split(",") if h.strip()]
LOCAL_ORIGINS |= {f"http://{host}:8000" for host in EXTRA_HOSTS}
UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


@app.middleware("http")
async def pause_scans(request: Request, call_next):
    with page_loading():
        return await call_next(request)


@app.middleware("http")
async def reject_cross_site_writes(request: Request, call_next):
    """Blocks other websites from changing data through this local server.

    CORS stops other sites reading responses, but browsers still send simple cross-site requests such as
    form posts, which could import a workbook, delete jobs or start a scan. Browsers always send an Origin
    header with those, so any write from an origin that is not this app is refused.
    """
    origin = request.headers.get("origin")
    if request.method in UNSAFE_METHODS and origin is not None and origin not in LOCAL_ORIGINS:
        return JSONResponse({"detail": "Cross-site requests are not allowed."}, status_code=403)
    return await call_next(request)


app.add_middleware(
    CORSMiddleware,
    allow_origins=sorted(LOCAL_ORIGINS),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Only answer requests addressed to this machine. This defeats DNS rebinding, where a website points its
# own domain name at 127.0.0.1 so that the browser lets its scripts read this server's responses.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", *EXTRA_HOSTS])

app.include_router(dashboard.router)
app.include_router(jobs.router)
app.include_router(resume.router)
app.include_router(watchlist.router)
app.include_router(companies.router)
app.include_router(scans.router)
app.include_router(settings.router)
app.include_router(excel.router)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


# Serve the built front end when it exists (single-server local mode).
if FRONTEND_DIST_DIR.exists() and (FRONTEND_DIST_DIR / "assets").exists():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIST_DIR / "assets")), name="assets")


@app.get("/{full_path:path}", include_in_schema=False)
def serve_spa(full_path: str) -> FileResponse:
    dist_root = FRONTEND_DIST_DIR.resolve()
    index = dist_root / "index.html"
    if full_path.startswith("api/") or not index.is_file():
        raise HTTPException(status_code=404, detail="Not found")
    # Resolve the path and refuse anything outside dist, such as an encoded "../".
    candidate = (dist_root / full_path).resolve()
    if full_path and candidate.is_relative_to(dist_root) and candidate.is_file():
        return FileResponse(str(candidate))
    return FileResponse(str(index))
