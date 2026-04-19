"""Async syslog listener (UDP + TCP) implementing a permissive RFC3164 parse.

pfSense sends classic BSD-style syslog; we parse what we need and hand a
normalized SyslogEvent off to the parser registry.
"""
from __future__ import annotations

import asyncio
import ipaddress
import logging
import re
from datetime import datetime, timezone

from app.config import settings
from app.db import SessionLocal
from app.parsers import SyslogEvent, resolve

log = logging.getLogger(__name__)

# PRI: <123>  optional RFC3164 timestamp (we accept the timestamp we observed
# at receive time instead; the log's own timestamp often lacks a year anyway).
# HOSTNAME, TAG[PID]: MSG
_SYSLOG_RE = re.compile(
    r"""^
        (?:<\d+>)?                                          # PRI
        (?:\w{3}\s+\d{1,2}\s+\d{2}:\d{2}:\d{2}\s+)?         # BSD date
        (?:(?P<hostname>[A-Za-z0-9_.-]+)\s+)?               # hostname
        (?P<program>[A-Za-z0-9_/.\-]+)                      # program/tag
        (?:\[(?P<pid>\d+)\])?                               # [pid]
        :\s?
        (?P<message>.*)$
    """,
    re.VERBOSE,
)


def _is_source_allowed(src_ip: str) -> bool:
    if not settings.allowed_source_networks:
        return True
    try:
        addr = ipaddress.ip_address(src_ip)
    except ValueError:
        return False
    return any(addr in net for net in settings.allowed_source_networks)


def _parse_line(line: str, source_host: str) -> SyslogEvent | None:
    line = line.strip()
    if not line:
        return None
    m = _SYSLOG_RE.match(line)
    received = datetime.now(timezone.utc)
    if not m:
        return SyslogEvent(
            received_at=received, source_host=source_host, hostname=None,
            program=None, pid=None, message=line, raw=line,
        )
    return SyslogEvent(
        received_at=received,
        source_host=source_host,
        hostname=m.group("hostname"),
        program=m.group("program"),
        pid=int(m.group("pid")) if m.group("pid") else None,
        message=m.group("message"),
        raw=line,
    )


async def _dispatch(event: SyslogEvent) -> None:
    mod = resolve(event.program)
    if mod is None:
        log.debug("no parser for program=%s", event.program)
        return
    try:
        async with SessionLocal() as session:
            async with session.begin():
                await mod.handler(event, session)
    except Exception:
        log.exception("parser %s failed on: %s", mod.name, event.raw[:200])


class _UDPProtocol(asyncio.DatagramProtocol):
    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        src_ip = addr[0]
        if not _is_source_allowed(src_ip):
            return
        try:
            line = data.decode("utf-8", errors="replace")
        except Exception:
            return
        event = _parse_line(line, src_ip)
        if event:
            asyncio.create_task(_dispatch(event))


async def _handle_tcp(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    peer = writer.get_extra_info("peername")
    src_ip = peer[0] if peer else "unknown"
    if not _is_source_allowed(src_ip):
        writer.close()
        return
    try:
        while not reader.at_eof():
            line = await reader.readline()
            if not line:
                break
            event = _parse_line(line.decode("utf-8", errors="replace"), src_ip)
            if event:
                asyncio.create_task(_dispatch(event))
    finally:
        writer.close()
        try:
            await writer.wait_closed()
        except Exception:
            pass


async def start() -> list[asyncio.AbstractServer | asyncio.DatagramTransport]:
    """Start UDP and/or TCP listeners per settings; return their handles."""
    loop = asyncio.get_running_loop()
    handles: list = []

    if settings.protocol_enabled("udp"):
        transport, _ = await loop.create_datagram_endpoint(
            _UDPProtocol,
            local_addr=(settings.syslog_bind, settings.syslog_udp_port),
            reuse_port=False,
        )
        log.info("syslog UDP listening on %s:%d", settings.syslog_bind, settings.syslog_udp_port)
        handles.append(transport)

    if settings.protocol_enabled("tcp"):
        server = await asyncio.start_server(
            _handle_tcp, settings.syslog_bind, settings.syslog_tcp_port
        )
        log.info("syslog TCP listening on %s:%d", settings.syslog_bind, settings.syslog_tcp_port)
        handles.append(server)

    return handles
