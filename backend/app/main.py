from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse

from app import config
from app.database import init_db
from app.routers import companies, postings, searches, settings, summary, sync, tracker
from app.services.sync import sync_manager


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    init_db()
    task = asyncio.create_task(sync_manager.scheduler_loop())
    try:
        yield
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


app = FastAPI(title="Job Tracker API", version="2.0.0", lifespan=lifespan)

# The front ends allowed to call the API: the built app served by this server, and the Vite dev server.
LOCAL_ORIGINS = {f"http://{host}:{port}" for host in ("localhost", "127.0.0.1") for port in (8000, 5173)}
UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


@app.middleware("http")
async def reject_cross_site_writes(request: Request, call_next):
    """Blocks other websites from changing data through this local server.

    CORS stops other sites reading responses, but browsers still send simple cross-site requests such as
    form posts. Browsers always send an Origin header with those, so any write from an origin that is not
    this app is refused.
    """
    origin = request.headers.get("origin")
    same_origin = origin == f"http://{request.headers.get('host', '')}"  # the host is already limited to this machine
    if request.method in UNSAFE_METHODS and origin is not None and origin not in LOCAL_ORIGINS and not same_origin:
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
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

for module in (postings, tracker, searches, companies, sync, settings, summary):
    app.include_router(module.router)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/{full_path:path}", include_in_schema=False)
def serve_spa(full_path: str) -> FileResponse:
    dist_root = config.FRONTEND_DIST_DIR.resolve()
    index = dist_root / "index.html"
    if full_path.startswith("api/") or not index.is_file():
        raise HTTPException(status_code=404, detail="Not found")
    # Resolve the path and refuse anything outside dist, such as an encoded "../".
    candidate = (dist_root / full_path).resolve()
    if full_path and candidate.is_relative_to(dist_root) and candidate.is_file():
        headers = {"Cache-Control": "public, max-age=31536000, immutable"} if full_path.startswith("assets/") else None
        return FileResponse(str(candidate), headers=headers)
    return FileResponse(str(index), headers={"Cache-Control": "no-cache"})
