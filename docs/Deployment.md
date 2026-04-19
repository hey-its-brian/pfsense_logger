---
title: Deployment
tags: [deployment, docker, unraid, ops]
---

# Deployment

pfsense_logger ships as a Docker Compose stack: one app container + one TimescaleDB container.

## Prerequisites

- Docker + Docker Compose (or UnRAID with the Compose plugin)
- A free syslog port on the host (514 by default)
- Outbound DNS for image pulls
- ~2 GB disk to start; grows with retention — see [[Database Schema#Storage expectations|storage expectations]]

## Local / generic Docker host

```bash
git clone <this repo>
cd pfsense_logger

cp .env.example .env
# edit .env — at minimum change POSTGRES_PASSWORD

docker compose up -d
docker compose logs -f app
```

The web UI is on `http://<host>:${WEB_PORT}` (default `8080`). The syslog listener binds to `${SYSLOG_UDP_PORT}` / `${SYSLOG_TCP_PORT}` (default `514/udp` and `514/tcp`).

> [!tip] Health check
> `curl http://<host>:8080/health` returns `{"status":"ok"}` once the DB is reachable and the schema is applied.

## UnRAID

Two good options:

### Option A — Compose Manager (recommended)

1. Install **Compose Manager** from Community Apps.
2. Add a new stack, paste in the contents of `docker-compose.yml` and `.env`.
3. **Deploy**.

### Option B — Docker CLI on the UnRAID shell

```bash
cd /mnt/user/appdata/pfsense_logger
# copy the repo (or at least docker-compose.yml, Dockerfile, app/, .env) here
docker compose up -d
```

> [!warning] Port 514
> UnRAID itself does not listen on 514 by default, but some plugins (e.g. `syslog-ng`) do. Check with `ss -ulpn | grep 514` on the host before deploying — if another service is holding the port, either disable it or change `SYSLOG_UDP_PORT` / `SYSLOG_TCP_PORT`.

## Volumes

The Compose file declares one named volume:

- `pgdata` → `/var/lib/postgresql/data` on the TimescaleDB container.

**Back this up.** It contains every parsed event and every anomaly ever recorded.

On UnRAID you can point it at an array path instead:

```yaml
volumes:
  - /mnt/user/appdata/pfsense_logger/pgdata:/var/lib/postgresql/data
```

## Ports

| Purpose | Default env var | Default | Notes |
|---|---|---|---|
| Web UI | `WEB_PORT` | `8080` | HTTP only. Put behind a reverse proxy for TLS. |
| Syslog UDP | `SYSLOG_UDP_PORT` | `514` | Classic syslog. |
| Syslog TCP | `SYSLOG_TCP_PORT` | `514` | Use if you need delivery guarantees. |

> [!note] Privileged port
> Port 514 is below 1024. Docker handles the bind for you; no extra capabilities needed. If you remap to a non-privileged port on the host, pfSense will need to target the new port.

## Upgrading

```bash
git pull
docker compose build app
docker compose up -d
```

The schema loader is idempotent — it applies only missing objects on startup. No manual migrations needed for v1.

## Backups

- **Database:** `docker compose exec db pg_dump -U $POSTGRES_USER $POSTGRES_DB > backup.sql`
- **Config:** `.env` + `docker-compose.yml`
- Nothing else is stateful.

Related: [[Architecture]] · [[Configuration]] · [[Troubleshooting]]

#deployment
