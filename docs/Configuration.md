---
title: Configuration
tags: [configuration, environment, reference]
---

# Configuration

Every runtime knob is an environment variable. Values are typically set in a `.env` file next to `docker-compose.yml`; see `.env.example` for the canonical template.

> [!info] Where these are read
> The `Settings` object in `app/config.py` loads from environment first, then `.env`, and falls back to the hard-coded defaults shown below. Values that look like lists are comma-separated strings (`a,b,c`).

## Deployment host

| Var | Default | Purpose |
|---|---|---|
| `APP_HOST` | `192.168.1.155` | Informational — displayed in the UI and README. |
| `TZ` | `UTC` | Timezone for log timestamps displayed in the UI. |
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR`. |

## Web UI

| Var | Default | Purpose |
|---|---|---|
| `WEB_BIND` | `0.0.0.0` | Interface the FastAPI server binds to. |
| `WEB_PORT` | `8080` | HTTP port exposed by the container. |

## Syslog listener

| Var | Default | Purpose |
|---|---|---|
| `SYSLOG_BIND` | `0.0.0.0` | Interface the syslog server binds to. |
| `SYSLOG_UDP_PORT` | `514` | UDP listen port. |
| `SYSLOG_TCP_PORT` | `514` | TCP listen port. |
| `SYSLOG_PROTOCOLS` | `udp,tcp` | Remove either value to disable that transport. |
| `SYSLOG_ALLOWED_SOURCES` | *(empty)* | CSV of IPs / CIDRs. Empty = accept from anywhere reachable. |

### `SYSLOG_ALLOWED_SOURCES`

CIDR notation accepted. Examples:
```env
SYSLOG_ALLOWED_SOURCES=192.168.1.1
SYSLOG_ALLOWED_SOURCES=192.168.1.0/24,10.0.0.0/8
```

## Network topology

| Var | Default | Purpose |
|---|---|---|
| `LAN_SUBNETS` | `192.168.1.0/24,10.0.0.0/8,172.16.0.0/12` | CIDRs considered "inside" your network. Used by [[Anomaly Rules#outbound_drift\|outbound_drift]] and [[Anomaly Rules#traffic_volume\|traffic_volume]] to scope per-device checks. |

## Plugin selection

| Var | Default | Purpose |
|---|---|---|
| `ENABLED_PARSERS` | `filterlog,dhcpd,unbound` | Each name must match a module in `app/parsers/`. Omitting one disables that source. |
| `ENABLED_ANOMALY_RULES` | `new_device,outbound_drift,port_scan,traffic_volume` | Each name must match a module in `app/anomaly/`. |

See [[Adding a Parser]] and [[Adding an Anomaly Rule]] for how to extend these lists.

## Anomaly tuning

| Var | Default | Purpose |
|---|---|---|
| `DEVICE_BASELINE_MINUTES` | `1440` | A MAC must be known for this long before it stops firing "new device" alerts. |
| `PORT_SCAN_WINDOW_SECONDS` | `60` | Sliding window for port-scan detection. |
| `PORT_SCAN_DISTINCT_PORTS` | `15` | Minimum distinct destination ports to trigger. |
| `PORT_SCAN_DISTINCT_DESTS` | `3` | Minimum distinct destination hosts to trigger. |
| `TRAFFIC_VOLUME_ZSCORE` | `3.0` | Std-dev multiplier for the traffic-volume spike rule. |
| `ANOMALY_EVAL_INTERVAL_SECONDS` | `60` | How often the engine sweeps all rules. |

> [!tip] Tuning guidance
> - **Too many port-scan alerts?** Raise `PORT_SCAN_DISTINCT_PORTS` or widen the window.
> - **Too many traffic-volume alerts?** Raise `TRAFFIC_VOLUME_ZSCORE` (3.0 → 4.0).
> - **Missing a real incident?** Lower the threshold *or* cross-check it against the raw `firewall_events` hypertable directly.

## Retention

| Var | Default | Purpose |
|---|---|---|
| `RAW_RETENTION_DAYS` | `90` | After N days, raw-event rows are compressed in place (10–20× smaller). |
| `AGGREGATE_RETENTION_DAYS` | *(unset)* | Leave empty for indefinite retention on hourly aggregates. |

See [[Database Schema#Retention & compression|Database Schema]] for how the policies work.

## Database

| Var | Default | Purpose |
|---|---|---|
| `POSTGRES_HOST` | `db` | Service name in docker-compose; override if connecting to external Postgres. |
| `POSTGRES_PORT` | `5432` | |
| `POSTGRES_DB` | `pfsense_logger` | |
| `POSTGRES_USER` | `pfsense_logger` | |
| `POSTGRES_PASSWORD` | `change-me-please` | **Override this.** |

> [!danger] Change the password
> The default password is intentionally obvious. Do not leave it on a host that's reachable beyond your LAN.

Related: [[Deployment]] · [[Parsers]] · [[Anomaly Rules]]

#configuration #reference
