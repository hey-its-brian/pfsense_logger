"""ISC dhcpd log parser (pfSense's DHCP server).

Handles the common event shapes:
    DHCPDISCOVER from <mac> [via <iface>]
    DHCPOFFER    on <ip> to <mac> [via <iface>]
    DHCPREQUEST  for <ip> from <mac> [(hostname)] [via <iface>]
    DHCPACK      on <ip> to <mac> [(hostname)] [via <iface>]
    DHCPNAK      on <ip> to <mac> [via <iface>]
    DHCPRELEASE  of <ip> from <mac> [(hostname)] [via <iface>]
    DHCPEXPIRE   on <ip> to <mac>
"""
from __future__ import annotations

import json
import logging
import re

from sqlalchemy import text

from app.parsers import SyslogEvent

log = logging.getLogger(__name__)

TAGS = ["dhcpd"]

MAC_RE = r"(?P<mac>[0-9a-f]{2}(?::[0-9a-f]{2}){5})"
IP_RE = r"(?P<ip>\d{1,3}(?:\.\d{1,3}){3})"
IFACE_RE = r"via\s+(?P<iface>\S+)"

# Ordered set of regexes tried top-to-bottom.
PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("DISCOVER",
     re.compile(rf"DHCPDISCOVER\s+from\s+{MAC_RE}(?:.*?{IFACE_RE})?", re.I)),
    ("OFFER",
     re.compile(rf"DHCPOFFER\s+on\s+{IP_RE}\s+to\s+{MAC_RE}(?:.*?{IFACE_RE})?", re.I)),
    ("REQUEST",
     re.compile(rf"DHCPREQUEST\s+for\s+{IP_RE}(?:\s+\((?P<hostname>[^)]+)\))?\s+from\s+{MAC_RE}(?:.*?{IFACE_RE})?", re.I)),
    ("ACK",
     re.compile(rf"DHCPACK\s+on\s+{IP_RE}\s+to\s+{MAC_RE}(?:\s+\((?P<hostname>[^)]+)\))?(?:.*?{IFACE_RE})?", re.I)),
    ("NAK",
     re.compile(rf"DHCPNAK\s+on\s+{IP_RE}\s+to\s+{MAC_RE}(?:.*?{IFACE_RE})?", re.I)),
    ("RELEASE",
     re.compile(rf"DHCPRELEASE\s+of\s+{IP_RE}\s+from\s+{MAC_RE}(?:\s+\((?P<hostname>[^)]+)\))?(?:.*?{IFACE_RE})?", re.I)),
    ("EXPIRE",
     re.compile(rf"DHCPEXPIRE\s+on\s+{IP_RE}(?:\s+to\s+{MAC_RE})?", re.I)),
]


def _parse(msg: str) -> dict | None:
    for event_type, pat in PATTERNS:
        m = pat.search(msg)
        if not m:
            continue
        g = m.groupdict()
        return {
            "event_type": event_type,
            "mac": (g.get("mac") or "").lower() or None,
            "ip": g.get("ip"),
            "hostname": g.get("hostname"),
            "iface": g.get("iface"),
        }
    return None


async def parse(event: SyslogEvent, conn) -> None:
    rec = _parse(event.message)
    if rec is None:
        return

    await conn.execute(
        text("""
            INSERT INTO dhcp_events
                (time, source_host, event_type, mac, ip, hostname, iface, extra)
            VALUES
                (:time, :source_host, :event_type, :mac,
                 CAST(:ip AS INET), :hostname, :iface, CAST(:extra AS JSONB))
        """),
        {
            "time": event.received_at,
            "source_host": event.source_host,
            "event_type": rec["event_type"],
            "mac": rec["mac"],
            "ip": rec["ip"],
            "hostname": rec["hostname"],
            "iface": rec["iface"],
            "extra": json.dumps({}),
        },
    )

    # Maintain device registry / IP history on ACK + REQUEST events — those
    # are the strongest signals that a MAC is actively bound to an IP.
    if rec["event_type"] in ("ACK", "REQUEST") and rec["mac"]:
        await _upsert_device(conn, rec, event)


async def _upsert_device(conn, rec: dict, event: SyslogEvent) -> None:
    await conn.execute(
        text("""
            INSERT INTO devices (mac, current_ip, current_hostname, first_seen, last_seen)
            VALUES (:mac, CAST(:ip AS INET), :hostname, :now, :now)
            ON CONFLICT (mac) DO UPDATE SET
                current_ip = COALESCE(EXCLUDED.current_ip, devices.current_ip),
                current_hostname = COALESCE(EXCLUDED.current_hostname, devices.current_hostname),
                last_seen = EXCLUDED.last_seen
        """),
        {"mac": rec["mac"], "ip": rec["ip"], "hostname": rec["hostname"], "now": event.received_at},
    )
    if rec["ip"]:
        await conn.execute(
            text("""
                INSERT INTO device_ip_history (mac, ip, hostname, first_seen, last_seen)
                VALUES (:mac, CAST(:ip AS INET), :hostname, :now, :now)
                ON CONFLICT (mac, ip) DO UPDATE SET
                    hostname = COALESCE(EXCLUDED.hostname, device_ip_history.hostname),
                    last_seen = EXCLUDED.last_seen
            """),
            {"mac": rec["mac"], "ip": rec["ip"], "hostname": rec["hostname"], "now": event.received_at},
        )
