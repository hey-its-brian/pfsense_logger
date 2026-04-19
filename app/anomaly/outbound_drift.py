"""Per-device outbound destination drift.

Flags a (src_ip, dst_ip, dst_port) tuple for a LAN device in the last hour that
has never been seen for that device across the historical baseline.
"""
from __future__ import annotations

from sqlalchemy import text

from app.anomaly import Finding
from app.config import settings

NAME = "outbound_drift"
SEVERITY = "info"


async def run(conn) -> list[Finding]:
    lan_cidrs = settings.lan_subnets
    if not lan_cidrs:
        return []

    # Build an ANY (ARRAY[...]::inet[]) fragment so we can parameterize the list.
    # Using text() + parametrized array to be safe.
    rows = await conn.execute(
        text("""
            WITH recent AS (
                SELECT src_ip, dst_ip, dst_port, protocol, SUM(event_count) AS ct
                  FROM firewall_hourly
                 WHERE bucket >= NOW() - INTERVAL '1 hour'
                   AND EXISTS (
                       SELECT 1 FROM unnest(CAST(:lans AS TEXT[])) cidr
                        WHERE src_ip <<= cidr::inet
                   )
                 GROUP BY 1,2,3,4
            ),
            historical AS (
                SELECT DISTINCT src_ip, dst_ip, dst_port
                  FROM firewall_hourly
                 WHERE bucket <  NOW() - INTERVAL '1 hour'
                   AND bucket >= NOW() - INTERVAL '30 days'
            )
            SELECT r.src_ip, r.dst_ip, r.dst_port, r.protocol, r.ct
              FROM recent r
         LEFT JOIN historical h
                ON h.src_ip = r.src_ip AND h.dst_ip = r.dst_ip AND h.dst_port = r.dst_port
             WHERE h.src_ip IS NULL
               AND r.dst_port IS NOT NULL
        """),
        {"lans": lan_cidrs},
    )

    findings: list[Finding] = []
    for src_ip, dst_ip, dst_port, protocol, ct in rows.all():
        findings.append(Finding(
            rule=NAME,
            severity=SEVERITY,
            subject=str(src_ip),
            title=f"{src_ip} → {dst_ip}:{dst_port}/{protocol} (new destination)",
            details={
                "src_ip": str(src_ip),
                "dst_ip": str(dst_ip),
                "dst_port": dst_port,
                "protocol": protocol,
                "event_count": int(ct),
            },
            cooldown_minutes=60,
        ))
    return findings
