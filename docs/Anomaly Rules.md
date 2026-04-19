---
title: Anomaly Rules
tags: [anomaly, rules, detection, reference]
---

# Anomaly Rules

Each rule is a Python module that runs on a timer and emits findings when its conditions fire. Findings land in [[Database Schema#anomalies|anomalies]] and show up in the [[Web UI#Anomalies — `/anomalies`|Anomalies page]].

Enabled set: `ENABLED_ANOMALY_RULES` in `.env` (default: all four below).

## How the engine works

```mermaid
flowchart TB
    T[Timer<br/>ANOMALY_EVAL_INTERVAL_SECONDS] --> L[Engine loop]
    L --> R1[Rule: new_device]
    L --> R2[Rule: outbound_drift]
    L --> R3[Rule: port_scan]
    L --> R4[Rule: traffic_volume]
    R1 --> F[Findings]
    R2 --> F
    R3 --> F
    R4 --> F
    F --> D{Already fired<br/>within cooldown?}
    D -->|yes| X[Drop]
    D -->|no| W[Insert into anomalies]
```

Every rule returns a list of `Finding` objects. The engine dedupes by `(rule, subject)` within each finding's `cooldown_minutes` window so you don't get spammed.

## Built-ins

### `new_device`
**Severity:** `warn` · **Cooldown:** 24 h per MAC

Looks at `devices` rows created within `DEVICE_BASELINE_MINUTES` that are still `is_approved = FALSE`. Fires once per MAC per day until you approve it from the [[Web UI#Devices — `/devices`|devices page]].

Tune via:
- `DEVICE_BASELINE_MINUTES` — how long the grace window is.

Use case: catch an unknown phone or IoT device hopping onto Wi-Fi.

### `outbound_drift`
**Severity:** `info` · **Cooldown:** 60 min per source IP

For each LAN-resident source IP, compares the last hour of `(src_ip, dst_ip, dst_port)` tuples in [[Database Schema#Continuous aggregates|firewall_hourly]] against the trailing 30 days. Emits when a device contacts a destination/port combination it has never hit before.

Tune via:
- `LAN_SUBNETS` — which source IPs we scope to.

Use case: a camera that's always talked to the manufacturer cloud suddenly phones a different host on port 443. Probably benign (CDN change) — occasionally not.

### `port_scan`
**Severity:** `alert` · **Cooldown:** 15 min per source IP

Counts blocked firewall events per source IP inside `PORT_SCAN_WINDOW_SECONDS`. Fires when a single source hits at least `PORT_SCAN_DISTINCT_PORTS` distinct ports on at least `PORT_SCAN_DISTINCT_DESTS` distinct hosts.

Tune via:
- `PORT_SCAN_WINDOW_SECONDS` (default `60`)
- `PORT_SCAN_DISTINCT_PORTS` (default `15`)
- `PORT_SCAN_DISTINCT_DESTS` (default `3`)

Use case: classic recon signal from the internet; also catches internal malware sweeping the LAN.

### `traffic_volume`
**Severity:** `warn` · **Cooldown:** 60 min per source IP

Takes the most recent complete hour's bytes for each LAN device from `device_traffic_hourly`. Compares to that same device's trailing 30 days of same-hour-of-day samples (mean + stddev). Fires when the z-score ≥ `TRAFFIC_VOLUME_ZSCORE`.

Tune via:
- `TRAFFIC_VOLUME_ZSCORE` (default `3.0`; expects ~0.3% false-positive rate on normal traffic).

Requires at least 7 same-hour historical samples before it can fire — so this rule is quiet during the first week after deployment.

Use case: device exfiltrating data; a compromised endpoint running unexpected uploads.

## Finding schema

Every rule emits `Finding` objects with these fields:

| Field | Purpose |
|---|---|
| `rule` | Module name. |
| `severity` | `info` / `warn` / `alert`. |
| `subject` | The entity being flagged (MAC or IP). Used for dedup. |
| `title` | One-line human summary shown in the UI. |
| `details` | JSONB payload — rule-specific context. |
| `cooldown_minutes` | Dedup window per `(rule, subject)`. |

## Acknowledgement lifecycle

- Every finding starts with `acknowledged_at = NULL` (shows as **open**).
- The [[Web UI#Anomalies — `/anomalies`|Anomalies page]] has an Acknowledge button.
- Acknowledged findings stay in the DB for history — they just drop out of the default Open view.
- Acknowledging does **not** suppress future findings of the same rule + subject — that's the cooldown window's job.

## Adding a new rule

See [[Adding an Anomaly Rule]].

Planned (from `TODO.md`):
- Geo/ASN drift (needs a GeoIP database — deferred).
- "Never seen this user-agent / server-cert" rules once DNS + TLS metadata are richer.

Related: [[Architecture]] · [[Database Schema]] · [[Configuration#Anomaly tuning|Anomaly tuning]]

#anomaly #rules
