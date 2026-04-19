"""Parser plugin registry.

Adding a new source = drop a new module in this package that exposes:
    TAGS: list[str]           # syslog program tags this parser handles
    async def parse(event: SyslogEvent, conn) -> None

Then add the module name to ENABLED_PARSERS in `.env`.
"""
from __future__ import annotations

import importlib
import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Awaitable, Callable, Protocol

log = logging.getLogger(__name__)


@dataclass(slots=True)
class SyslogEvent:
    """Normalized syslog line handed to parsers."""
    received_at: datetime
    source_host: str      # IP the datagram came from
    hostname: str | None  # hostname field inside the syslog line (if present)
    program: str | None   # program / tag field (e.g. "filterlog", "dhcpd", "unbound")
    pid: int | None
    message: str          # the MSG portion after "program[pid]: "
    raw: str              # original line, for debugging


class Parser(Protocol):
    TAGS: list[str]
    async def parse(self, event: SyslogEvent, conn) -> None: ...  # noqa: E704


_REGISTRY: dict[str, "ParserModule"] = {}


@dataclass(slots=True)
class ParserModule:
    name: str
    tags: list[str]
    handler: Callable[[SyslogEvent, object], Awaitable[None]]


def load_parsers(names: list[str]) -> dict[str, ParserModule]:
    """Import each named parser module and register its TAGS + parse func."""
    _REGISTRY.clear()
    for name in names:
        try:
            mod = importlib.import_module(f"app.parsers.{name}")
        except ModuleNotFoundError:
            log.error("parser module not found: %s (skipping)", name)
            continue
        tags = getattr(mod, "TAGS", None)
        handler = getattr(mod, "parse", None)
        if not tags or not callable(handler):
            log.error("parser %s missing TAGS or parse()", name)
            continue
        _REGISTRY[name] = ParserModule(name=name, tags=list(tags), handler=handler)
        log.info("loaded parser %s (tags=%s)", name, tags)
    return dict(_REGISTRY)


def resolve(program: str | None) -> ParserModule | None:
    """Find the parser module that claims this syslog program tag."""
    if not program:
        return None
    p = program.lower()
    for mod in _REGISTRY.values():
        if p in {t.lower() for t in mod.tags}:
            return mod
    return None
