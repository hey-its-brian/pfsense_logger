"""Port-scan heuristic: blocked connections from one src_ip sweeping many ports."""
from __future__ import annotations

from sqlalchemy import text

from app.anomaly import Finding
from app.config import settings

NAME = "port_scan"
SEVERITY = "alert"


async def run(conn) -> list[Finding]:
    rows = await conn.execute(
        text("""
            SELECT
                src_ip,
                COUNT(*)                         AS attempts,
                COUNT(DISTINCT dst_port)         AS distinct_ports,
                COUNT(DISTINCT dst_ip)           AS distinct_dests
              FROM firewall_events
             WHERE action = 'block'
               AND time >= NOW() - make_interval(secs => :window)
               AND src_ip IS NOT NULL
          GROUP BY src_ip
            HAVING COUNT(DISTINCT dst_port) >= :ports
               AND COUNT(DISTINCT dst_ip)  >= :dests
        """),
        {
            "window": settings.port_scan_window_seconds,
            "ports": settings.port_scan_distinct_ports,
            "dests": settings.port_scan_distinct_dests,
        },
    )

    findings: list[Finding] = []
    for src_ip, attempts, distinct_ports, distinct_dests in rows.all():
        findings.append(Finding(
            rule=NAME,
            severity=SEVERITY,
            subject=str(src_ip),
            title=f"Port scan from {src_ip}: {attempts} attempts / {distinct_ports} ports / {distinct_dests} hosts",
            details={
                "src_ip": str(src_ip),
                "attempts": int(attempts),
                "distinct_ports": int(distinct_ports),
                "distinct_dests": int(distinct_dests),
                "window_seconds": settings.port_scan_window_seconds,
            },
            cooldown_minutes=15,
        ))
    return findings
