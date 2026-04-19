"""Unbound query-log parser.

Tolerates both pfSense's bundled Unbound and a standalone Unbound on e.g. a
Raspberry Pi (v2 target). Handles the most common `info:` query line shapes:

    [12345:0] info: 192.168.1.42 example.com. A IN
    info: 192.168.1.42 example.com. A IN NOERROR
    [12345:0] info: resolving example.com. A IN
"""
from __future__ import annotations

import json
import logging
import re

from sqlalchemy import text

from app.parsers import SyslogEvent

log = logging.getLogger(__name__)

TAGS = ["unbound"]

QUERY_RE = re.compile(
    r"""(?:\[\d+:\d+\]\s+)?
        info:\s+
        (?P<client>\d{1,3}(?:\.\d{1,3}){3}|[0-9a-f:]+)\s+
        (?P<qname>\S+?)\.?\s+
        (?P<qtype>[A-Z]+)\s+
        (?P<qclass>IN|CH|HS)
        (?:\s+(?P<rcode>[A-Z_]+))?
    """,
    re.VERBOSE,
)


def _parse(msg: str) -> dict | None:
    m = QUERY_RE.search(msg)
    if not m:
        return None
    g = m.groupdict()
    return {
        "client_ip": g["client"],
        "qname": g["qname"].rstrip("."),
        "qtype": g["qtype"],
        "qclass": g["qclass"],
        "rcode": g.get("rcode"),
    }


async def parse(event: SyslogEvent, conn) -> None:
    rec = _parse(event.message)
    if rec is None:
        return

    # Let operators distinguish pfSense's Unbound vs an external one by source IP.
    resolver_tag = event.hostname or event.source_host

    await conn.execute(
        text("""
            INSERT INTO dns_events
                (time, source_host, resolver_tag, client_ip, qname, qtype, qclass, rcode, extra)
            VALUES
                (:time, :source_host, :resolver_tag, CAST(:client_ip AS INET),
                 :qname, :qtype, :qclass, :rcode, CAST(:extra AS JSONB))
        """),
        {
            "time": event.received_at,
            "source_host": event.source_host,
            "resolver_tag": resolver_tag,
            "client_ip": rec["client_ip"],
            "qname": rec["qname"],
            "qtype": rec["qtype"],
            "qclass": rec["qclass"],
            "rcode": rec["rcode"],
            "extra": json.dumps({}),
        },
    )
