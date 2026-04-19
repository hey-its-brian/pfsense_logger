---
title: Database Schema
tags: [database, timescaledb, schema, reference]
---

# Database Schema

Storage is PostgreSQL + [TimescaleDB](https://docs.timescale.com/). The schema is defined once in `app/schema.sql` and applied idempotently at startup.

## Hypertables (raw events)

Time-partitioned tables — TimescaleDB automatically creates daily/weekly chunks so queries stay fast as the table grows.

### `firewall_events`

One row per pfSense filterlog entry.

| Column | Type | Notes |
|---|---|---|
| `time` | `TIMESTAMPTZ` | Partition key; receive time. |
| `source_host` | `TEXT` | IP the syslog packet came from. |
| `rule_number`, `sub_rule`, `tracker` | `INT` / `BIGINT` | pfSense rule identifiers. |
| `iface` | `TEXT` | Real interface, e.g. `igc1`. |
| `reason`, `action`, `direction` | `TEXT` | `match`, `pass`/`block`/`reject`, `in`/`out`. |
| `ip_version` | `SMALLINT` | 4 or 6. |
| `protocol` | `TEXT` | `tcp`, `udp`, `icmp`, etc. |
| `src_ip`, `dst_ip` | `INET` | Native IP type — supports CIDR containment queries. |
| `src_port`, `dst_port`, `length` | `INT` | |
| `tcp_flags` | `TEXT` | e.g. `S`, `FA`. |
| `extra` | `JSONB` | Anything the parser couldn't map to a typed column. |

Indexes: `(src_ip, time DESC)`, `(dst_ip, time DESC)`, `(action, time DESC)`.

### `dhcp_events`

ISC dhcpd lease lifecycle.

| Column | Type | Notes |
|---|---|---|
| `time` | `TIMESTAMPTZ` | |
| `event_type` | `TEXT` | `DISCOVER`, `OFFER`, `REQUEST`, `ACK`, `NAK`, `RELEASE`, `EXPIRE`. |
| `mac` | `TEXT` | Lowercased, colon-separated. |
| `ip` | `INET` | |
| `hostname`, `iface` | `TEXT` | |

Indexes: `(mac, time DESC)`, `(ip, time DESC)`.

### `dns_events`

Unbound queries (pfSense's bundled resolver and any external Unbound that points at us).

| Column | Type | Notes |
|---|---|---|
| `time` | `TIMESTAMPTZ` | |
| `resolver_tag` | `TEXT` | Hostname or source IP of the resolver — lets you distinguish pfSense vs a remote Pi-hole. |
| `client_ip` | `INET` | Device that made the query. |
| `qname` | `TEXT` | Trailing dot stripped. |
| `qtype`, `qclass`, `rcode` | `TEXT` | |

Indexes: `(client_ip, time DESC)`, `(qname, time DESC)`.

## Relational tables

### `devices`

Mutable registry, one row per MAC. Maintained by the [[Parsers#dhcpd|dhcpd parser]] on `REQUEST`/`ACK`.

| Column | Type | Notes |
|---|---|---|
| `mac` | `TEXT PRIMARY KEY` | |
| `vendor` | `TEXT` | OUI lookup (future). |
| `current_ip`, `current_hostname` | `INET` / `TEXT` | Last known. |
| `first_seen`, `last_seen` | `TIMESTAMPTZ` | |
| `label` | `TEXT` | User-assigned friendly name. |
| `is_approved` | `BOOLEAN` | Gates the [[Anomaly Rules#new_device\|new_device]] rule. |
| `notes` | `TEXT` | Free-form. |

### `device_ip_history`

Append-on-change log of `(mac, ip, hostname)` tuples. One row per unique `(mac, ip)` with first/last-seen markers. Useful for answering "when did this device last use `192.168.1.42`?"

### `anomalies`

One row per fired finding; primary source for the [[Web UI#Anomalies — `/anomalies`|Anomalies page]].

| Column | Type | Notes |
|---|---|---|
| `id` | `BIGSERIAL` | |
| `time` | `TIMESTAMPTZ` | Fire time. |
| `rule` | `TEXT` | Matches a module name in `app/anomaly/`. |
| `severity` | `TEXT` | `info` / `warn` / `alert`. |
| `subject` | `TEXT` | MAC or IP that triggered. |
| `title` | `TEXT` | Human summary. |
| `details` | `JSONB` | Rule-specific payload. |
| `acknowledged_at` | `TIMESTAMPTZ` | Null until the user acks. |

## Continuous aggregates

TimescaleDB materialized views that refresh automatically. These are what the [[Anomaly Rules#outbound_drift|outbound_drift]] and [[Anomaly Rules#traffic_volume|traffic_volume]] rules compare against, and they're what make "indefinite history" cheap.

| View | Grouping | Key metrics |
|---|---|---|
| `firewall_hourly` | `(bucket, src_ip, dst_ip, dst_port, protocol, action)` | `event_count`, `bytes_sum` |
| `device_traffic_hourly` | `(bucket, src_ip)` | `event_count`, `bytes_sum` (pass only) |
| `dns_hourly` | `(bucket, client_ip, qname, qtype)` | `query_count` |

Refresh policy: every 5 minutes, covering the last 2 hours.

## Retention & compression

```mermaid
timeline
    title Lifecycle of a firewall event
    Ingest       : row inserted into firewall_events
    Minutes      : aggregated into firewall_hourly + device_traffic_hourly
    RAW_RETENTION_DAYS : row compressed in place (10–20× smaller)
    Forever      : hourly aggregates remain
```

- Compression policy runs automatically for each hypertable after `RAW_RETENTION_DAYS`.
- Rows are **not deleted** — they stay compressed and are still queryable, just with higher CPU cost.
- Hourly aggregates have no retention policy by default (`AGGREGATE_RETENTION_DAYS` unset = indefinite).

> [!info] Why not just delete old rows?
> Compression keeps historical queries possible ("has this device ever contacted this IP?") while costing almost nothing on disk. You rarely need the raw row; when you do, Timescale decompresses the relevant chunk transparently.

## Storage expectations

Rough home-network numbers with compression enabled:

| Source | Events/day | Year of compressed storage |
|---|---|---|
| Firewall | 100k–500k | 0.4–2 GB |
| DHCP | <1k | negligible |
| DNS | 50k–500k | 1–10 GB |

Quiet households: under 2 GB/year. Busy: 10–15 GB/year.

## Querying directly

```bash
docker compose exec db psql -U $POSTGRES_USER $POSTGRES_DB
```

Useful starters:

```sql
-- Top talkers in the last hour
SELECT src_ip, SUM(bytes_sum) AS bytes
  FROM device_traffic_hourly
 WHERE bucket >= NOW() - INTERVAL '1 hour'
 GROUP BY 1 ORDER BY bytes DESC LIMIT 20;

-- Destinations a MAC has ever contacted
SELECT DISTINCT dst_ip, dst_port
  FROM firewall_hourly
 WHERE src_ip = (SELECT current_ip FROM devices WHERE mac = 'aa:bb:cc:dd:ee:ff');

-- Most common DNS lookups per device, today
SELECT client_ip, qname, SUM(query_count) AS n
  FROM dns_hourly
 WHERE bucket >= CURRENT_DATE
 GROUP BY 1,2 ORDER BY n DESC LIMIT 50;
```

Related: [[Configuration#Retention|Retention config]] · [[Anomaly Rules]]

#database #timescaledb
