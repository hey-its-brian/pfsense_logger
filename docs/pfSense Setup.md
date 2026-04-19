---
title: pfSense Setup
tags: [pfsense, configuration, syslog]
---

# pfSense Setup

Configure pfSense to forward its logs to pfsense_logger.

## Required

1. **Status → System Logs → Settings** (the settings *tab*, not the main log viewer).
2. Scroll to **Remote Logging Options**.
3. Check **Send log messages to remote syslog server**.
4. **Source Address:** leave as *Default (any)* unless you have a specific management VLAN.
5. **IP Protocol:** IPv4 (or IPv6 if that's how you reach the container host).
6. **Remote log servers:** enter the app host and port:
   ```
   192.168.1.155:514
   ```
   Use the value you set as `APP_HOST` / `SYSLOG_UDP_PORT` in your `.env`.
7. **Remote Syslog Contents:** check the boxes corresponding to the parsers you enabled:

| Parser | pfSense checkbox |
|---|---|
| [[Parsers#filterlog\|filterlog]] | **Firewall events** |
| [[Parsers#dhcpd\|dhcpd]]         | **DHCP service events** |
| [[Parsers#unbound\|unbound]]     | **DNS Resolver events** |

8. **Save**.

> [!tip] Verifying traffic arrives
> After saving, tail the container logs:
> ```
> docker compose logs -f app
> ```
> You should see lines like `INFO app.parsers — loaded parser filterlog` on startup and per-event DEBUG traces if you set `LOG_LEVEL=DEBUG`.

## Enabling the DNS resolver log

The pfSense Unbound service does **not** log queries by default. To get DNS events:

1. **Services → DNS Resolver → General Settings**
2. Scroll to **Display Custom Options** (enable it if hidden).
3. Add to **Custom options**:
   ```
   server:
     log-queries: yes
     log-replies: yes
   ```
4. **Save** → **Apply Changes**.

> [!warning] Log volume
> DNS query logging is chatty — a busy home can produce 500k+ events/day. The [[Database Schema|hourly aggregate]] keeps it bounded, but if you're space-conscious, leave it off initially and enable it once you've verified the firewall + DHCP pipeline works.

## Optional: restrict source

In pfsense_logger's `.env`, set:

```env
SYSLOG_ALLOWED_SOURCES=192.168.1.1
```

This causes the listener to silently drop syslog from any other IP — useful if your container is reachable from untrusted networks.

See [[Configuration#SYSLOG_ALLOWED_SOURCES|Configuration]] for CIDR syntax.

## Forwarding from other sources

Anything that can send BSD syslog can feed pfsense_logger. Point the source at `<APP_HOST>:514`; if its program tag matches one of the loaded parsers it will be ingested automatically.

Planned first-class integrations:
- Pi-hole + external Unbound on Raspberry Pi ([[Adding a Parser|guide]])
- TP-Link Omada controller (APs + switches)

See `TODO.md` in the repo root.

Related: [[Deployment]] · [[Parsers]] · [[Troubleshooting]]

#pfsense
