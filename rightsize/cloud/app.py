"""The RightSize Cloud application: tenant-aware Proxy (``/v1``), Console API (``/api``) and Console files (``/``)."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Callable
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
import pandas as pd
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response

from rightsize import config as C
from rightsize import proxy as P
from rightsize.cloud import api
from rightsize.cloud.db import Database
from rightsize.cloud.seed import DemoTicker, seed_demo
from rightsize.cloud.tenancy import CloudConfig, CloudTenancy

log = logging.getLogger("rightsize.cloud")

CONSOLE_DIST = C.ROOT / "console" / "dist"
PLACEHOLDER = """<!doctype html><html><head><meta charset="utf-8"><title>RightSize Cloud</title></head>
<body style="font-family: sans-serif; background: #F5F3EC; color: #15201A; padding: 3rem">
<h1>RightSize Cloud</h1><p>The Console has not been built yet (<code>console/dist</code> is missing).
The Proxy is live at <code>/v1</code> and the Console API at <code>/api</code>.</p></body></html>"""


def create_cloud_app(
    config: CloudConfig | None = None,
    candidates_fn: Callable[[str], pd.DataFrame] | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
    seed: bool = True,
    console_dist: Path = CONSOLE_DIST,
    demo_ticker: bool | None = None,
) -> FastAPI:
    """Build the RightSize Cloud app; purges old Decisions and seeds the demo Organization when it is missing.

    ``demo_ticker`` overrides ``config.demo_ticker`` (tests turn the simulated live traffic off)."""
    config = config or CloudConfig.from_env()
    db = Database(config.database)
    tenancy = CloudTenancy(db, config, candidates_fn)
    purged = db.purge()
    if purged:
        log.info("Purged %d decisions older than the retention period", purged)
    if seed:
        seed_demo(db, tenancy)

    app = P.create_app(
        P.ProxySettings(timeout_s=config.timeout_s),
        candidates_fn=tenancy.candidates,
        transport=transport,
        tenancy=tenancy,
    )
    app.title = "RightSize Cloud"
    app.state.db, app.state.tenancy, app.state.cloud_config = db, tenancy, config
    app.include_router(api.router)
    if config.demo_ticker if demo_ticker is None else demo_ticker:
        _run_alongside(app, DemoTicker(db, tenancy).run)

    @app.exception_handler(api.ApiError)
    async def handle_api_error(_: Request, exc: api.ApiError) -> JSONResponse:
        return api.error_response(exc)

    @app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
    async def api_not_found(path: str) -> Response:
        return api.error_response(api.ApiError(404, "Not found.", "not_found"))

    @app.get("/{path:path}", include_in_schema=False)
    async def console(path: str) -> Response:
        """Console static files, with the single-page-app fallback to index.html."""
        if path == "v1" or path.startswith("v1/"):
            return P._error_response(P.ProxyError(404, "Not found."))
        root = console_dist.resolve()
        index = root / "index.html"
        if not index.exists():
            return HTMLResponse(PLACEHOLDER)
        target = (root / path).resolve()
        if path and target.is_file() and target.is_relative_to(root):
            return FileResponse(target)
        return FileResponse(index)

    return app


def _run_alongside(app: FastAPI, job: Callable) -> None:
    """Run ``job()`` as a background task for the app's lifetime (inside the Proxy's own lifespan)."""
    inner = app.router.lifespan_context

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        async with inner(app) as state:
            task = asyncio.create_task(job())
            try:
                yield state
            finally:
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await task

    app.router.lifespan_context = lifespan
