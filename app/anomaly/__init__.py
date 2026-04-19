"""Anomaly rule plugin registry.

Each rule lives in its own module exposing:
    NAME: str
    SEVERITY: str  # 'info' | 'warn' | 'alert'
    async def run(conn) -> list[Finding]

A Finding is persisted via `emit()` which handles cooldown/dedupe.
"""
from __future__ import annotations

import importlib
import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Awaitable, Callable

from sqlalchemy import text

log = logging.getLogger(__name__)


@dataclass(slots=True)
class Finding:
    rule: str
    severity: str
    subject: str           # MAC, IP, or other identifier
    title: str
    details: dict = field(default_factory=dict)
    cooldown_minutes: int = 60


@dataclass(slots=True)
class RuleModule:
    name: str
    severity: str
    run: Callable[[object], Awaitable[list[Finding]]]


_REGISTRY: dict[str, RuleModule] = {}


def load_rules(names: list[str]) -> dict[str, RuleModule]:
    _REGISTRY.clear()
    for name in names:
        try:
            mod = importlib.import_module(f"app.anomaly.{name}")
        except ModuleNotFoundError:
            log.error("anomaly rule module not found: %s (skipping)", name)
            continue
        run = getattr(mod, "run", None)
        if not callable(run):
            log.error("rule %s missing run()", name)
            continue
        _REGISTRY[name] = RuleModule(
            name=getattr(mod, "NAME", name),
            severity=getattr(mod, "SEVERITY", "info"),
            run=run,
        )
        log.info("loaded anomaly rule %s", name)
    return dict(_REGISTRY)


def registry() -> dict[str, RuleModule]:
    return dict(_REGISTRY)


async def emit(conn, finding: Finding) -> bool:
    """Persist a finding unless an identical one fired within cooldown_minutes.
    Returns True if a new row was written."""
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=finding.cooldown_minutes)
    result = await conn.execute(
        text("""
            SELECT 1 FROM anomalies
             WHERE rule = :rule AND subject = :subject AND time > :cutoff
             LIMIT 1
        """),
        {"rule": finding.rule, "subject": finding.subject, "cutoff": cutoff},
    )
    if result.first():
        return False

    await conn.execute(
        text("""
            INSERT INTO anomalies (time, rule, severity, subject, title, details)
            VALUES (:time, :rule, :severity, :subject, :title, CAST(:details AS JSONB))
        """),
        {
            "time": datetime.now(timezone.utc),
            "rule": finding.rule,
            "severity": finding.severity,
            "subject": finding.subject,
            "title": finding.title,
            "details": json.dumps(finding.details),
        },
    )
    return True
