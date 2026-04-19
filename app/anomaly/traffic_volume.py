"""Per-device hourly traffic volume z-score.

Compares the most recent complete hour's byte count per LAN device against its
mean/stddev over the trailing 30 days of same-hour-of-day samples. Flags if the
z-score exceeds TRAFFIC_VOLUME_ZSCORE.
"""
from __future__ import annotations

from sqlalchemy import text

from app.anomaly import Finding
from app.config import settings

NAME = "traffic_volume"
SEVERITY = "warn"


async def run(conn) -> list[Finding]:
    if not settings.lan_subnets:
        return []

    rows = await conn.execute(
        text("""
            WITH lan AS (SELECT unnest(CAST(:lans AS TEXT[]))::cidr AS cidr),
            latest AS (
                SELECT src_ip, bytes_sum
                  FROM device_traffic_hourly
                 WHERE bucket = time_bucket('1 hour', NOW() - INTERVAL '1 hour')
                   AND EXISTS (SELECT 1 FROM lan WHERE src_ip <<= lan.cidr)
            ),
            baseline AS (
                SELECT
                    src_ip,
                    AVG(bytes_sum)::FLOAT      AS mean_bytes,
                    STDDEV_POP(bytes_sum)::FLOAT AS sd_bytes,
                    COUNT(*)                   AS samples
                  FROM device_traffic_hourly
                 WHERE bucket >= NOW() - INTERVAL '30 days'
                   AND bucket <  time_bucket('1 hour', NOW() - INTERVAL '1 hour')
                   AND EXTRACT(HOUR FROM bucket) = EXTRACT(HOUR FROM NOW() - INTERVAL '1 hour')
                 GROUP BY src_ip
            )
            SELECT
                l.src_ip,
                l.bytes_sum,
                b.mean_bytes,
                b.sd_bytes,
                b.samples
              FROM latest l
              JOIN baseline b USING (src_ip)
             WHERE b.samples >= 7
               AND b.sd_bytes > 0
               AND ((l.bytes_sum - b.mean_bytes) / NULLIF(b.sd_bytes, 0)) >= :z
        """),
        {"lans": settings.lan_subnets, "z": settings.traffic_volume_zscore},
    )

    findings: list[Finding] = []
    for src_ip, bytes_sum, mean_bytes, sd_bytes, samples in rows.all():
        z = (float(bytes_sum) - float(mean_bytes)) / float(sd_bytes) if sd_bytes else 0.0
        findings.append(Finding(
            rule=NAME,
            severity=SEVERITY,
            subject=str(src_ip),
            title=f"Traffic spike from {src_ip}: {int(bytes_sum):,} bytes (z={z:.1f})",
            details={
                "src_ip": str(src_ip),
                "bytes_sum": int(bytes_sum),
                "baseline_mean_bytes": float(mean_bytes),
                "baseline_sd_bytes": float(sd_bytes),
                "baseline_samples": int(samples),
                "zscore": round(z, 2),
            },
            cooldown_minutes=60,
        ))
    return findings
