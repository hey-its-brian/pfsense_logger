"""pfSense filterlog CSV parser.

Format reference: https://docs.netgate.com/pfsense/en/latest/monitoring/logs/raw-filter-format.html
Common fields across IPv4/IPv6:
    0  rule_number
    1  sub_rule
    2  anchor
    3  tracker
    4  real interface
    5  reason
    6  action (pass|block|reject)
    7  direction (in|out)
    8  IP version (4|6)
Then version-specific fields; we extract src_ip/dst_ip/src_port/dst_port/protocol
when present and stash everything else in `extra`.
"""
from __future__ import annotations

import json
import logging
from typing import Any

from sqlalchemy import text

from app.parsers import SyslogEvent

log = logging.getLogger(__name__)

TAGS = ["filterlog"]


def _int(x: str) -> int | None:
    try:
        return int(x)
    except (TypeError, ValueError):
        return None


def _parse_fields(msg: str) -> dict[str, Any] | None:
    parts = [p.strip() for p in msg.split(",")]
    if len(parts) < 9:
        return None

    rec: dict[str, Any] = {
        "rule_number": _int(parts[0]),
        "sub_rule": _int(parts[1]),
        "anchor": parts[2] or None,
        "tracker": _int(parts[3]),
        "iface": parts[4] or None,
        "reason": parts[5] or None,
        "action": parts[6] or None,
        "direction": parts[7] or None,
        "ip_version": _int(parts[8]),
    }

    rest = parts[9:]
    extras: dict[str, Any] = {}

    if rec["ip_version"] == 4 and len(rest) >= 11:
        # tos, ecn, ttl, id, offset, flags, proto_id, proto_name, length, src, dst
        extras.update(dict(zip(
            ["tos", "ecn", "ttl", "ip_id", "ip_offset", "ip_flags",
             "proto_id", "proto_name", "length", "src_ip", "dst_ip"], rest[:11])))
        rec["protocol"] = extras.get("proto_name")
        rec["src_ip"] = extras.get("src_ip") or None
        rec["dst_ip"] = extras.get("dst_ip") or None
        rec["length"] = _int(extras.get("length") or "")
        tail = rest[11:]
    elif rec["ip_version"] == 6 and len(rest) >= 8:
        extras.update(dict(zip(
            ["class", "flow_label", "hop_limit", "proto_name", "proto_id",
             "length", "src_ip", "dst_ip"], rest[:8])))
        rec["protocol"] = extras.get("proto_name")
        rec["src_ip"] = extras.get("src_ip") or None
        rec["dst_ip"] = extras.get("dst_ip") or None
        rec["length"] = _int(extras.get("length") or "")
        tail = rest[8:]
    else:
        tail = rest

    # TCP: src_port, dst_port, data_length, flags, seq, ack, window, urg, options
    # UDP: src_port, dst_port, data_length
    proto = (rec.get("protocol") or "").lower()
    if proto in ("tcp", "udp") and len(tail) >= 2:
        rec["src_port"] = _int(tail[0])
        rec["dst_port"] = _int(tail[1])
        if proto == "tcp" and len(tail) >= 4:
            rec["tcp_flags"] = tail[3] or None
        extras["l4_fields"] = tail
    elif tail:
        extras["tail"] = tail

    rec["extra"] = extras
    return rec


async def parse(event: SyslogEvent, conn) -> None:
    rec = _parse_fields(event.message)
    if rec is None:
        log.debug("filterlog: could not parse: %s", event.message[:200])
        return

    await conn.execute(
        text("""
            INSERT INTO firewall_events
                (time, source_host, rule_number, sub_rule, anchor, tracker,
                 iface, reason, action, direction, ip_version, protocol,
                 src_ip, dst_ip, src_port, dst_port, length, tcp_flags, extra)
            VALUES
                (:time, :source_host, :rule_number, :sub_rule, :anchor, :tracker,
                 :iface, :reason, :action, :direction, :ip_version, :protocol,
                 CAST(:src_ip AS INET), CAST(:dst_ip AS INET),
                 :src_port, :dst_port, :length, :tcp_flags,
                 CAST(:extra AS JSONB))
        """),
        {
            "time": event.received_at,
            "source_host": event.source_host,
            "rule_number": rec.get("rule_number"),
            "sub_rule": rec.get("sub_rule"),
            "anchor": rec.get("anchor"),
            "tracker": rec.get("tracker"),
            "iface": rec.get("iface"),
            "reason": rec.get("reason"),
            "action": rec.get("action"),
            "direction": rec.get("direction"),
            "ip_version": rec.get("ip_version"),
            "protocol": rec.get("protocol"),
            "src_ip": rec.get("src_ip"),
            "dst_ip": rec.get("dst_ip"),
            "src_port": rec.get("src_port"),
            "dst_port": rec.get("dst_port"),
            "length": rec.get("length"),
            "tcp_flags": rec.get("tcp_flags"),
            "extra": json.dumps(rec.get("extra") or {}),
        },
    )
