"""Emit an anomaly the first time a MAC is observed (from DHCP)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import text

from app.anomaly import Finding
from app.config import settings

NAME = "new_device"
SEVERITY = "warn"


async def run(conn) -> list[Finding]:
    baseline_window = timedelta(minutes=settings.device_baseline_minutes)
    # Anything whose first_seen is within the baseline window AND has not yet
    # been marked approved is a candidate "new" device.
    since = datetime.now(timezone.utc) - baseline_window
    rows = await conn.execute(
        text("""
            SELECT mac, current_ip, current_hostname, first_seen
              FROM devices
             WHERE first_seen > :since
               AND is_approved = FALSE
        """),
        {"since": since},
    )
    findings: list[Finding] = []
    for mac, ip, hostname, first_seen in rows.all():
        findings.append(Finding(
            rule=NAME,
            severity=SEVERITY,
            subject=mac,
            title=f"New device on LAN: {hostname or mac} ({ip})",
            details={
                "mac": mac,
                "ip": str(ip) if ip else None,
                "hostname": hostname,
                "first_seen": first_seen.isoformat() if first_seen else None,
            },
            cooldown_minutes=60 * 24,  # one alert per day per MAC
        ))
    return findings
