---
title: Web UI
tags: [ui, web, reference]
---

# Web UI

The built-in UI is deliberately minimal — server-rendered Jinja with HTMX for live refresh. Four pages, one common header.

Served at `http://<APP_HOST>:${WEB_PORT}` (default `:8080`).

## Dashboard — `/`

- 24-hour event counts per source (firewall / DHCP / DNS).
- Total known device count.
- Most recent 25 open (unacknowledged) anomalies.
- Badges showing which parsers and rules are active.
- Auto-refreshes the anomaly table every 30 seconds via HTMX.

Use this as your daily health check.

## Devices — `/devices`

- Every MAC learned from DHCP, 500 most recently seen first.
- Columns: MAC, current IP, current hostname, user label, vendor, first seen, last seen, status.
- **Approve** a device to mark it known — approved devices no longer fire [[Anomaly Rules#new_device|new_device]] alerts.
- Labels are free text; useful for "kid's laptop", "work phone", etc.

> [!tip] Approving in bulk
> There's no bulk UI yet. For an initial sweep you can update directly:
> ```sql
> UPDATE devices SET is_approved = TRUE;
> ```
> from `docker compose exec db psql -U $POSTGRES_USER $POSTGRES_DB`.

## Anomalies — `/anomalies`

- Toggle **Open** / **All**.
- Columns: time, rule, severity (info / warn / alert), subject (the MAC or IP that triggered), title, state, ack button.
- **Acknowledge** marks an anomaly handled. It stays in the database for history and shows in the **All** view.

Severity coloring:
- `info` — grey (notable but not actionable, e.g. first contact with a new destination)
- `warn` — amber (review when convenient)
- `alert` — red (act now; e.g. port scan in progress)

## Events — `/events`

- Last 24 hours of raw firewall events.
- Filter box accepts an IP literal (matches src OR dst) or a protocol name (`tcp`, `udp`, `icmp`).
- Blocked actions are colored red so scroll-scanning works.

This is the "raw packet log" view. For longer-range queries you'll want the [[Database Schema#Continuous aggregates|hourly aggregates]].

## Health — `/health`

JSON endpoint for uptime monitors:

```bash
curl http://<APP_HOST>:8080/health
# → {"status":"ok"}
```

Returns 200 once the DB connection is live.

## Planned

See `TODO.md`:
- Device detail page (history timeline per MAC).
- DNS query search.
- Anomaly rule configuration from the UI.
- Source picker ([[Home|the "choose app logs to ingest" item]]).

Related: [[Architecture]] · [[Anomaly Rules]] · [[Database Schema]]

#ui
