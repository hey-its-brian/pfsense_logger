---
title: Parsers
tags: [parsers, reference, plugins]
---

# Parsers

A parser is a Python module that claims one or more syslog program tags and turns incoming lines into typed rows in the database.

Enabled set: `ENABLED_PARSERS` in `.env` (default `filterlog,dhcpd,unbound`).

Want to add one? See [[Adding a Parser]].

## How dispatch works

```mermaid
sequenceDiagram
    participant PF as pfSense
    participant SYS as Syslog listener
    participant REG as Parser registry
    participant MOD as Parser module
    participant DB as TimescaleDB

    PF->>SYS: <134>Nov 14 22:05:11 pfSense filterlog[123]: 49,,,...
    SYS->>SYS: extract program="filterlog"
    SYS->>REG: resolve("filterlog")
    REG-->>SYS: filterlog module
    SYS->>MOD: parse(event, conn)
    MOD->>DB: INSERT INTO firewall_events (...)
```

Unknown program tags are dropped silently (they show up in DEBUG logs). This is intentional — pfSense sends *every* subsystem's syslog, not just the ones we care about.

## Built-ins

### `filterlog`

> pfSense firewall decisions — the main source for connection analysis.

- **Tags handled:** `filterlog`
- **Target table:** [[Database Schema#firewall_events|firewall_events]]
- **Format:** positional CSV documented in the [Netgate docs](https://docs.netgate.com/pfsense/en/latest/monitoring/logs/raw-filter-format.html).
- Handles both IPv4 and IPv6, TCP/UDP/ICMP. TCP flags and sequence info land in `extra` JSONB.

Sample line:
```
49,,,1000000103,igc1,match,block,in,4,0x0,,64,12345,0,DF,6,tcp,60,203.0.113.5,192.168.1.10,43210,22,0,S,...
```

Extracts action (`block`), direction (`in`), protocol (`tcp`), src/dst IP + port, length, and the IP version.

### `dhcpd`

> ISC dhcpd lease lifecycle. Maintains the `devices` registry.

- **Tags handled:** `dhcpd`
- **Target tables:** [[Database Schema#dhcp_events|dhcp_events]], [[Database Schema#devices|devices]], [[Database Schema#device_ip_history|device_ip_history]]

Event types recognized: `DISCOVER`, `OFFER`, `REQUEST`, `ACK`, `NAK`, `RELEASE`, `EXPIRE`.

On `ACK` and `REQUEST`, the parser upserts into `devices` (creating new MAC rows and bumping `last_seen`) and records the `(mac, ip)` pair in `device_ip_history`. This is what powers the [[Anomaly Rules#new_device|new_device]] rule and the [[Web UI#Devices — `/devices`|devices page]].

### `unbound`

> DNS queries from pfSense's built-in Unbound resolver, or any external Unbound that forwards here.

- **Tags handled:** `unbound`
- **Target table:** [[Database Schema#dns_events|dns_events]]

Requires `log-queries: yes` in the resolver's custom options — see [[pfSense Setup#Enabling the DNS resolver log|pfSense Setup]].

The `resolver_tag` column is set to the sending host's name (or IP), so when you later add a Raspberry Pi running Unbound, its queries are distinguishable from the pfSense ones without any code changes.

## Testing locally

Every parser has a pure `_parse()` helper tested against fixtures:

```bash
.venv/bin/pytest tests/test_parsers.py -v
```

Fixtures live in `tests/fixtures/`. They're also the reference for what each parser expects.

## Adding a new one

See [[Adding a Parser]].

Planned:
- [[Adding a Parser|Pi-hole FTL / external Unbound]]
- [[Adding a Parser|TP-Link Omada]]

Related: [[Architecture]] · [[Database Schema]] · [[Adding a Parser]]

#parsers #plugins
