# pfsense_logger

Ingest pfSense (and friends) syslog, parse it into a time-series database,
keep structured history forever, and flag inconsistencies.

**Sources ingested (v1):** pfSense firewall filterlog, ISC dhcpd, Unbound DNS.
**Anomaly rules (v1):** new device on LAN, per-device outbound drift,
port-scan burst, per-device traffic-volume z-score.

Designed to run as a Docker container on UnRAID (or anywhere Docker runs).
Every knob is an environment variable — see `.env.example`.

---

## Quick start

```bash
cp .env.example .env
# edit .env to taste — at minimum change POSTGRES_PASSWORD
docker compose up -d
```

The web UI is then on `http://<APP_HOST>:<WEB_PORT>` (default `:8080`) and
the syslog listener accepts UDP + TCP on port 514 by default.

### Point pfSense at it

On your pfSense box:

1. **Status → System Logs → Settings**
2. Scroll to **Remote Logging Options**
3. Check **Send log messages to remote syslog server**
4. **Remote log servers:** `APP_HOST:514` (e.g. `192.168.1.155:514`)
5. **Remote Syslog Contents:** check
   - *Firewall events*
   - *DHCP service events*
   - *DNS Resolver events* (if you use Unbound on pfSense)
6. Save.

Data should begin appearing within a minute.

---

## How "indefinite" history works

- **Raw parsed events** (every packet decision, every DHCP handshake, every
  DNS query) live in TimescaleDB hypertables, uncompressed for
  `RAW_RETENTION_DAYS` (default 90), then compressed in place. You keep them
  forever; disk cost just goes way down.
- **Hourly continuous aggregates** (`firewall_hourly`, `device_traffic_hourly`,
  `dns_hourly`) summarize forever on their own. These are what the anomaly
  engine compares against when asking "has this device *ever* done X?"
- The raw syslog lines themselves are **not** retained — only the parsed data.

Typical home-network disk use: **under 2 GB/year** quiet, **10–15 GB/year** busy.

---

## Configuration

All runtime settings come from environment variables. See `.env.example` for
the full list; a few highlights:

| Var | Default | Notes |
|---|---|---|
| `APP_HOST` | `192.168.1.155` | Informational — the IP your gateway targets. |
| `SYSLOG_UDP_PORT` / `SYSLOG_TCP_PORT` | `514` | Listener port(s). |
| `SYSLOG_PROTOCOLS` | `udp,tcp` | Remove to disable a transport. |
| `SYSLOG_ALLOWED_SOURCES` | *(empty)* | Restrict to e.g. `192.168.1.0/24`. |
| `LAN_SUBNETS` | `192.168.1.0/24,10.0.0.0/8,172.16.0.0/12` | CIDRs considered "inside". |
| `ENABLED_PARSERS` | `filterlog,dhcpd,unbound` | One entry per parser module. |
| `ENABLED_ANOMALY_RULES` | `new_device,outbound_drift,port_scan,traffic_volume` | |
| `DEVICE_BASELINE_MINUTES` | `1440` | How long a MAC must be known to stop firing "new device". |
| `PORT_SCAN_*` | *(see .env)* | Threshold tuning for the port-scan detector. |
| `TRAFFIC_VOLUME_ZSCORE` | `3.0` | How extreme a spike must be to flag. |
| `RAW_RETENTION_DAYS` | `90` | After this many days, raw events are compressed. |

---

## Extending: add a new log source

Parsers are plain Python modules. To add a new source (Pi-hole, Omada, etc.):

1. Create `app/parsers/<name>.py` exporting:
   ```python
   TAGS = ["program_tag_from_syslog"]
   async def parse(event: SyslogEvent, conn) -> None: ...
   ```
2. Add `<name>` to `ENABLED_PARSERS` in `.env`.
3. Restart the container.

Same pattern for anomaly rules under `app/anomaly/` — expose `NAME`, `SEVERITY`,
and `async def run(conn) -> list[Finding]`, then add the name to
`ENABLED_ANOMALY_RULES`.

See `TODO.md` for the planned extensions.

---

## Development

```bash
python3.13 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/pytest
```

The parsers have unit tests against fixture files (`tests/fixtures/`) —
good reference for the log formats each one expects.
