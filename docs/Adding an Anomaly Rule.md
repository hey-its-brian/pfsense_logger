---
title: Adding an Anomaly Rule
tags: [anomaly, extending, plugins, howto]
---

# Adding an Anomaly Rule

Rules follow the same plugin pattern as [[Adding a Parser|parsers]]. Each rule is a Python module that implements a small async callable.

## Steps

### 1. Create `app/anomaly/<name>.py`

```python
NAME = "<name>"
SEVERITY = "info"  # or "warn" / "alert"

async def run(conn) -> list[Finding]:
    # run a single SQL query (or several), build Findings, return them.
    ...
```

`conn` is an active `AsyncSession` inside a transaction. Keep queries narrow — the engine calls you every `ANOMALY_EVAL_INTERVAL_SECONDS` (default 60).

### 2. Add the name to `ENABLED_ANOMALY_RULES`

```env
ENABLED_ANOMALY_RULES=new_device,outbound_drift,port_scan,traffic_volume,<name>
```

Restart. You'll see:

```
INFO app.anomaly — loaded anomaly rule <name>
```

## Example: skeleton for a new rule

Below: a rule that flags any LAN device doing outbound DNS queries to a resolver that isn't your configured one.

```python
# app/anomaly/rogue_resolver.py
"""Flag LAN devices resolving DNS via servers other than the approved resolver."""
from __future__ import annotations

from sqlalchemy import text

from app.anomaly import Finding
from app.config import settings

NAME = "rogue_resolver"
SEVERITY = "warn"

APPROVED_RESOLVERS = {"192.168.1.1", "192.168.1.2"}


async def run(conn) -> list[Finding]:
    rows = await conn.execute(text("""
        SELECT src_ip, dst_ip, COUNT(*) AS ct
          FROM firewall_events
         WHERE time >= NOW() - INTERVAL '1 hour'
           AND protocol = 'udp'
           AND dst_port = 53
           AND EXISTS (
               SELECT 1 FROM unnest(CAST(:lans AS TEXT[])) cidr
                WHERE src_ip <<= cidr::inet
           )
           AND NOT (host(dst_ip) = ANY(:approved))
         GROUP BY 1, 2
    """), {
        "lans": settings.lan_subnets,
        "approved": list(APPROVED_RESOLVERS),
    })

    findings: list[Finding] = []
    for src_ip, dst_ip, ct in rows.all():
        findings.append(Finding(
            rule=NAME, severity=SEVERITY,
            subject=str(src_ip),
            title=f"{src_ip} used external resolver {dst_ip} ({ct} queries)",
            details={"src_ip": str(src_ip), "dst_ip": str(dst_ip), "count": int(ct)},
            cooldown_minutes=120,
        ))
    return findings
```

## Conventions

- **Return findings, don't insert them.** The engine handles dedup + insert via `emit()`.
- **Scope queries to the last eval window.** Reading "all history" on every tick will not scale.
- **Use continuous aggregates when possible.** `firewall_hourly` / `device_traffic_hourly` / `dns_hourly` are what give you cheap long-range comparisons.
- **Pick `subject` carefully.** It's the dedup key; MAC is best when you have it, source IP otherwise.
- **Set `cooldown_minutes` to match the lifetime of the condition.** A port-scan burst clears in minutes (→ 15 min); a new-device observation is persistent (→ 24 h).

## Testing

There's no DB-level test scaffolding in v1. You have two practical options:

1. **Manual:** spin up the stack, generate the condition synthetically, check the Anomalies page.
2. **SQL-first:** paste your rule's query into `psql` and check the rows. The rest is mechanical translation into a `Finding`.

A proper test harness with a throwaway TimescaleDB container is tracked in `TODO.md`.

## Things that are easy once you know

- Access env-configurable thresholds via `from app.config import settings` — this keeps your rule [[Configuration|reusable by other operators]].
- The `Finding.details` JSONB is free-form; stuff whatever would help during investigation (packet counts, baseline stats, timestamps).
- Severity is just a string — the UI only colors `info` / `warn` / `alert`. Adding new severities requires a small CSS change in `app/web/templates/base.html`.

Related: [[Anomaly Rules]] · [[Database Schema]] · [[Adding a Parser]]

#extending #howto
