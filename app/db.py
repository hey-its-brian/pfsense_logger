"""Async DB engine + schema bootstrap."""
from __future__ import annotations

import logging
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy import text

from app.config import settings

log = logging.getLogger(__name__)

engine = create_async_engine(settings.database_url, pool_pre_ping=True, future=True)
SessionLocal: async_sessionmaker[AsyncSession] = async_sessionmaker(engine, expire_on_commit=False)


SCHEMA_PATH = Path(__file__).parent / "schema.sql"


async def apply_schema() -> None:
    """Apply schema.sql with env-var substitution. Idempotent."""
    raw = SCHEMA_PATH.read_text()
    rendered = raw.replace("{{RAW_RETENTION_DAYS}}", str(settings.raw_retention_days))

    # TimescaleDB requires each statement to run in its own transaction when
    # mixing DDL with policy calls. Split on semicolons at statement boundaries.
    statements = [s.strip() for s in rendered.split(";\n") if s.strip()]

    async with engine.begin() as conn:
        for stmt in statements:
            # Skip pure comment lines
            if all(line.strip().startswith("--") or not line.strip() for line in stmt.splitlines()):
                continue
            try:
                await conn.execute(text(stmt))
            except Exception as e:
                # Timescale policy-add functions raise on duplicates even with
                # if_not_exists; treat "already exists" as benign.
                msg = str(e).lower()
                if "already exists" in msg or "duplicate" in msg:
                    log.debug("schema stmt skipped (already present): %s", stmt[:80])
                    continue
                log.error("schema stmt failed: %s\n  error: %s", stmt[:120], e)
                raise
    log.info("schema applied")


async def session() -> AsyncSession:
    return SessionLocal()
