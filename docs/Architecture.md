---
title: Architecture
tags: [architecture, design]
---

# Architecture

pfsense_logger is a single FastAPI process that hosts three concurrent workloads:

1. **Syslog listener** (UDP + TCP on port 514 by default)
2. **Web UI / API** (HTTP on port 8080 by default)
3. **Anomaly engine loop** (periodic evaluator)

A separate [[Database Schema|TimescaleDB]] container provides durable storage with native time-series compression and continuous aggregates.

## Data flow

```mermaid
flowchart LR
    subgraph Sources
        PF[pfSense<br/>filterlog / dhcpd / unbound]
        EXT[Other devices<br/>e.g. Pi-hole, Omada]
    end

    subgraph App["pfsense_logger container"]
        SYS[Syslog listener<br/>UDP + TCP :514]
        PAR{Parser registry}
        P1[filterlog.py]
        P2[dhcpd.py]
        P3[unbound.py]
        WEB[FastAPI + Jinja<br/>:8080]
        ANO[Anomaly engine<br/>every N seconds]
    end

    subgraph DB["TimescaleDB container"]
        HT[(Hypertables<br/>firewall_events<br/>dhcp_events<br/>dns_events)]
        CAG[(Continuous aggregates<br/>*_hourly)]
        DEV[(devices / anomalies)]
    end

    PF -->|syslog| SYS
    EXT -->|syslog| SYS
    SYS --> PAR
    PAR --> P1 --> HT
    PAR --> P2 --> HT
    PAR --> P2 -.maintains.-> DEV
    PAR --> P3 --> HT
    HT -->|refresh policy| CAG
    ANO -->|reads| CAG
    ANO -->|reads| HT
    ANO -->|writes| DEV
    WEB -->|reads| HT
    WEB -->|reads| CAG
    WEB -->|reads| DEV
```

## Components

### Syslog listener — `app/syslog_server.py`
- Accepts BSD-style syslog lines (RFC3164-ish, permissive).
- Parses `program[pid]: message` framing.
- Optional source allowlist via `SYSLOG_ALLOWED_SOURCES`.
- Dispatches each line to the parser registered for that program tag.

### Parser registry — `app/parsers/__init__.py`
- Dynamic module loader driven by `ENABLED_PARSERS`.
- Each module declares `TAGS = [...]` and `async def parse(event, conn)`.
- See [[Parsers]] and [[Adding a Parser]].

### Anomaly engine — `app/anomaly/engine.py`
- Loads modules listed in `ENABLED_ANOMALY_RULES`.
- Runs every `ANOMALY_EVAL_INTERVAL_SECONDS`.
- Dedupes findings per-subject via a cooldown window.
- See [[Anomaly Rules]] and [[Adding an Anomaly Rule]].

### Web UI — `app/web/`
- FastAPI + Jinja templates; HTMX for partial refresh.
- See [[Web UI]] for page-by-page behavior.

### Configuration — `app/config.py`
- Single `Settings` object, loaded from environment (with `.env` file support).
- See [[Configuration]] for the full reference.

## Concurrency model

> [!note] Single-process design
> The web server, syslog listener, and anomaly loop all share one asyncio event loop. That keeps memory low and avoids cross-process coordination. Every DB write uses its own short-lived session.

If ingest volume ever exceeds a single process, the syslog listener can be split into a dedicated worker — the parser modules are already loop-agnostic.

## Durability guarantees

- Each parsed event is persisted inside a transaction before the listener acknowledges the next line.
- UDP syslog is lossy by protocol; use TCP (`SYSLOG_PROTOCOLS=tcp`) if you want guaranteed delivery from the source.
- The database volume is the only stateful dependency — back it up like any Postgres.

Related: [[Deployment]] · [[Troubleshooting]]

#architecture
