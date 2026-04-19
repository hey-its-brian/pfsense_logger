---
title: pfsense_logger
tags: [index, home]
---

# pfsense_logger

A self-hosted syslog ingest + anomaly-detection service for pfSense and related network gear. Runs as a Docker container, keeps parsed history indefinitely in TimescaleDB, and flags inconsistencies in device behavior over time.

> [!info] Reading order
> If you're setting up for the first time, walk the docs in this order:
> 1. [[Architecture]] — the mental model
> 2. [[Deployment]] — get the container running
> 3. [[pfSense Setup]] — point your gateway at it
> 4. [[Configuration]] — tune to your network
> 5. Everything else is reference.

## Map

### Using the app
- [[Architecture]] — components and data flow
- [[Deployment]] — Docker Compose, UnRAID, volumes
- [[pfSense Setup]] — remote syslog configuration
- [[Configuration]] — environment variable reference
- [[Web UI]] — what each page does

### Reference
- [[Database Schema]] — tables, hypertables, continuous aggregates, retention
- [[Parsers]] — built-in log parsers
- [[Anomaly Rules]] — built-in detection rules

### Extending
- [[Adding a Parser]] — wire up a new log source
- [[Adding an Anomaly Rule]] — write a new detector

### Ops
- [[Troubleshooting]] — when things don't behave

## Quick sanity check

```bash
cp .env.example .env
docker compose up -d
curl -s http://<APP_HOST>:8080/health
```

A healthy response means the app is up, the DB is reachable, and the schema has been applied.

## Project state

See `TODO.md` in the repo root for the roadmap. v1 covers pfSense firewall + DHCP + Unbound. Planned sources include [[Adding a Parser|Pi-hole, external Unbound, TP-Link Omada]].

#index
