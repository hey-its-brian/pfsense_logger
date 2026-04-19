"""pfsense_logger entrypoint.

Runs, in a single process:
  - FastAPI web UI / JSON endpoints
  - syslog listener(s) as asyncio tasks
  - anomaly engine loop
"""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI

from app.anomaly.engine import run_forever as anomaly_loop
from app.config import settings
from app.db import apply_schema
from app.parsers import load_parsers
from app.syslog_server import start as start_syslog
from app.web.routes import router as web_router


def _configure_logging() -> None:
    logging.basicConfig(
        level=settings.log_level.upper(),
        format="%(asctime)s %(levelname)s %(name)s — %(message)s",
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    log = logging.getLogger("startup")
    await apply_schema()
    load_parsers(settings.enabled_parsers)
    syslog_handles = await start_syslog()
    anomaly_task = asyncio.create_task(anomaly_loop())
    log.info("pfsense_logger ready — web on %s:%d", settings.web_bind, settings.web_port)
    try:
        yield
    finally:
        anomaly_task.cancel()
        for h in syslog_handles:
            if hasattr(h, "close"):
                h.close()
            if hasattr(h, "wait_closed"):
                try:
                    await h.wait_closed()
                except Exception:
                    pass


def build_app() -> FastAPI:
    _configure_logging()
    app = FastAPI(title="pfsense_logger", version="0.1.0", lifespan=lifespan)
    app.include_router(web_router)
    return app


app = build_app()


def main() -> None:
    uvicorn.run(
        "app.main:app",
        host=settings.web_bind,
        port=settings.web_port,
        log_level=settings.log_level.lower(),
        reload=False,
        factory=False,
    )


if __name__ == "__main__":
    main()
