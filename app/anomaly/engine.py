"""Anomaly scheduler — runs every ANOMALY_EVAL_INTERVAL_SECONDS."""
from __future__ import annotations

import asyncio
import logging

from app.anomaly import emit, load_rules, registry
from app.config import settings
from app.db import SessionLocal

log = logging.getLogger(__name__)


async def _evaluate_once() -> None:
    for rule in registry().values():
        try:
            async with SessionLocal() as session:
                async with session.begin():
                    findings = await rule.run(session)
                    for f in findings:
                        wrote = await emit(session, f)
                        if wrote:
                            log.info("anomaly %s → %s: %s", f.rule, f.subject, f.title)
        except Exception:
            log.exception("rule %s failed", rule.name)


async def run_forever() -> None:
    load_rules(settings.enabled_anomaly_rules)
    interval = settings.anomaly_eval_interval_seconds
    log.info("anomaly engine: interval=%ds rules=%s", interval, list(registry()))
    while True:
        await _evaluate_once()
        await asyncio.sleep(interval)
