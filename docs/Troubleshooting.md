---
title: Troubleshooting
tags: [troubleshooting, ops]
---

# Troubleshooting

Quick triage for things that don't behave.

## "No data is arriving"

Check in this order:

1. **Is the container up?**
   ```bash
   docker compose ps
   ```
   Both `pfsense_logger_app` and `pfsense_logger_db` should be `running`.

2. **Is the listener bound?**
   ```bash
   docker compose exec app ss -ulpn | grep 514
   docker compose exec app ss -tlpn | grep 514
   ```
   You should see both UDP and TCP lines.

3. **Is syslog arriving from pfSense?**
   On the UnRAID host:
   ```bash
   tcpdump -ni any udp port 514
   ```
   If nothing appears, the issue is upstream — re-check [[pfSense Setup]].

4. **Is the parser loaded?**
   ```bash
   docker compose logs app | grep "loaded parser"
   ```
   Expect one line per entry in `ENABLED_PARSERS`.

5. **Is the program tag being recognized?**
   Turn up verbosity:
   ```env
   LOG_LEVEL=DEBUG
   ```
   Restart and watch for `no parser for program=<tag>` lines. That's the listener telling you something came in but no parser claimed it.

## "Everything runs but the UI shows zeros"

Check that events are actually hitting the DB:

```bash
docker compose exec db psql -U $POSTGRES_USER $POSTGRES_DB -c \
  "SELECT COUNT(*) FROM firewall_events WHERE time >= NOW() - INTERVAL '10 minutes';"
```

If that returns > 0 but the UI shows 0:
- Your browser is probably hitting a stale page — hard-refresh.
- Check `docker compose logs app` for DB errors during insert.

If it returns 0:
- Parsers may be dropping lines silently. Set `LOG_LEVEL=DEBUG` and look for `could not parse` warnings.

## "Port 514 already in use"

```
Error starting userland proxy: listen udp4 0.0.0.0:514: bind: address already in use
```

Something else on the host owns the port. Common culprits on UnRAID:
- Default rsyslog
- `syslog-ng` plugin

Either stop that service or remap:

```env
SYSLOG_UDP_PORT=10514
SYSLOG_TCP_PORT=10514
```

Then reconfigure pfSense to target `10514`.

## "`relation \"firewall_events\" does not exist`"

The schema wasn't applied. That usually means the app started before the DB was ready. The Compose file has a `depends_on` with `condition: service_healthy`, but if you're running the app outside Compose against an external DB:

```bash
docker compose logs app | grep "schema applied"
```

If you don't see that line, restart the app — `apply_schema()` runs on startup and is idempotent.

## "Timescale policy errors on upgrade"

```
ERROR: compression policy already exists for hypertable "..."
```

Benign — the schema loader treats `already exists` / `duplicate` errors as non-fatal. If something else is raising, paste the full error into an issue.

## "Anomaly engine isn't emitting"

- Confirm the rule is loaded: `docker compose logs app | grep "loaded anomaly rule"`.
- Check the cooldown: a rule won't re-fire for the same `(rule, subject)` within its `cooldown_minutes`.
- For [[Anomaly Rules#traffic_volume|traffic_volume]] specifically: it needs ≥ 7 same-hour historical samples — don't expect it to fire during the first week.
- Sanity-query the rule's SQL directly in `psql`.

## "The DB is getting huge"

Expected growth is a few GB/year — see [[Database Schema#Storage expectations|storage expectations]]. If it's growing faster:

1. **DNS query logging is by far the biggest contributor.** If you enabled it and don't need per-query history, disable it in pfSense (see [[pfSense Setup#Enabling the DNS resolver log|pfSense Setup]]) and truncate:
   ```sql
   TRUNCATE TABLE dns_events;
   REFRESH MATERIALIZED VIEW dns_hourly;
   ```
2. **Check that compression is active** on older chunks:
   ```sql
   SELECT hypertable_name, compression_enabled, num_chunks,
          (SELECT COUNT(*) FROM timescaledb_information.chunks c
            WHERE c.hypertable_name = h.hypertable_name AND c.is_compressed) AS compressed
     FROM timescaledb_information.hypertables h;
   ```
   If `compressed` is always 0, the compression policy isn't running — check `SELECT * FROM timescaledb_information.jobs;`.

## "I want to start over"

```bash
docker compose down -v   # -v drops the pgdata volume
docker compose up -d
```

> [!danger] This deletes everything.
> Every parsed event, every anomaly, every device approval. No undo.

## Enabling verbose logs

```env
LOG_LEVEL=DEBUG
```

Then `docker compose logs -f app`. Parser-level traces, dispatch misses, and SQL errors all surface here.

Related: [[Deployment]] · [[Configuration]] · [[Architecture]]

#troubleshooting #ops
