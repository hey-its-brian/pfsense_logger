---
title: Adding a Parser
tags: [parsers, extending, plugins, howto]
---

# Adding a Parser

Parsers are plain Python modules. Writing one is a three-file change: the module itself, an `ENABLED_PARSERS` update, and a fixtures-backed test.

## Steps

### 1. Create `app/parsers/<name>.py`

Every parser module must export:

```python
TAGS = ["program_name_in_syslog"]  # e.g. ["dhcpd"], ["unbound"], ["omada"]

async def parse(event, conn) -> None:
    # event is a SyslogEvent (see app/parsers/__init__.py)
    # conn is an active SQLAlchemy AsyncSession; you're inside a transaction.
    ...
```

The `TAGS` list tells the registry which syslog program tags this parser claims. Most sources use a single tag (matching the binary name), but you can list several if the same device emits different tags for different subsystems.

### 2. Add it to `ENABLED_PARSERS`

```env
ENABLED_PARSERS=filterlog,dhcpd,unbound,<name>
```

Restart the container. On startup you should see:

```
INFO app.parsers — loaded parser <name> (tags=['program_name_in_syslog'])
```

### 3. Write a fixtures-backed test

Put a few real log lines in `tests/fixtures/<name>.txt`, then add a test that exercises your pure parse helper:

```python
from app.parsers.<name> import _parse

def test_parses_basic_event():
    rec = _parse("… your fixture line …")
    assert rec is not None
    assert rec["expected_field"] == "expected_value"
```

Keep the DB-writing `parse()` function thin — put the interesting logic in a pure `_parse()` so it's easy to test.

## Example: skeleton for a new source

```python
# app/parsers/example.py
"""Example parser for a hypothetical `widgetd` log format:
    widgetd: device=xyz status=ok rssi=-62
"""
from __future__ import annotations

import json
import re

from sqlalchemy import text

from app.parsers import SyslogEvent

TAGS = ["widgetd"]

_LINE_RE = re.compile(r"device=(?P<device>\S+)\s+status=(?P<status>\S+)\s+rssi=(?P<rssi>-?\d+)")


def _parse(msg: str) -> dict | None:
    m = _LINE_RE.search(msg)
    if not m:
        return None
    return {
        "device": m.group("device"),
        "status": m.group("status"),
        "rssi": int(m.group("rssi")),
    }


async def parse(event: SyslogEvent, conn) -> None:
    rec = _parse(event.message)
    if rec is None:
        return
    await conn.execute(
        text("""
            INSERT INTO widget_events (time, source_host, device, status, rssi, extra)
            VALUES (:time, :source_host, :device, :status, :rssi, CAST(:extra AS JSONB))
        """),
        {
            "time": event.received_at,
            "source_host": event.source_host,
            "device": rec["device"],
            "status": rec["status"],
            "rssi": rec["rssi"],
            "extra": json.dumps({}),
        },
    )
```

If the source needs its own table, add it to `app/schema.sql` — the loader is idempotent so existing deployments pick up the new table on the next restart.

## Conventions

- **Be forgiving.** Parsers should handle variant formats without crashing; return `None` from `_parse()` on malformed input and let the caller skip it.
- **Prefer typed columns over JSONB.** `INET`, `INTEGER`, `TEXT` let you query and index. Stash the overflow in `extra`.
- **Lowercase MACs** so the devices table stays consistent.
- **Strip trailing dots** from DNS names.
- **Don't hard-code network topology.** If your parser needs "is this a LAN IP" checks, read `settings.lan_networks` from `app.config`.

## Planned integrations

From `TODO.md`:

- **Pi-hole / external Unbound** — drop-in for the `unbound` parser; may just need a different `TAGS` list if Pi-hole relabels the program.
- **TP-Link Omada** — client association events, roaming, switch port state, PoE.

Add yours there when you start working on it.

Related: [[Parsers]] · [[Architecture]] · [[Database Schema]]

#extending #plugins #howto
