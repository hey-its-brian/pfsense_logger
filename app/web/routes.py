"""FastAPI web routes. Server-rendered Jinja; HTMX for partial refreshes."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import text

from app.config import settings
from app.db import SessionLocal

TEMPLATE_DIR = Path(__file__).parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATE_DIR))

router = APIRouter()


def _base_context(request: Request) -> dict:
    return {
        "request": request,
        "app_host": settings.app_host,
        "enabled_parsers": settings.enabled_parsers,
        "enabled_rules": settings.enabled_anomaly_rules,
    }


@router.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    async with SessionLocal() as session:
        now = datetime.now(timezone.utc)
        since = now - timedelta(hours=24)

        counts = {}
        for table in ("firewall_events", "dhcp_events", "dns_events"):
            r = await session.execute(
                text(f"SELECT COUNT(*) FROM {table} WHERE time >= :since"),
                {"since": since},
            )
            counts[table] = r.scalar() or 0

        r = await session.execute(
            text("SELECT COUNT(*) FROM devices"))
        device_count = r.scalar() or 0

        r = await session.execute(
            text("""
                SELECT id, time, rule, severity, subject, title
                  FROM anomalies
                 WHERE acknowledged_at IS NULL
              ORDER BY time DESC
                 LIMIT 25
            """))
        anomalies = r.mappings().all()

    return templates.TemplateResponse(
        "dashboard.html",
        {**_base_context(request), "counts": counts,
         "device_count": device_count, "anomalies": anomalies},
    )


@router.get("/devices", response_class=HTMLResponse)
async def devices(request: Request):
    async with SessionLocal() as session:
        r = await session.execute(
            text("""
                SELECT mac, vendor, current_ip, current_hostname, label,
                       is_approved, first_seen, last_seen
                  FROM devices
              ORDER BY last_seen DESC NULLS LAST
                 LIMIT 500
            """))
        rows = r.mappings().all()
    return templates.TemplateResponse(
        "devices.html", {**_base_context(request), "devices": rows},
    )


@router.post("/devices/{mac}/approve")
async def approve_device(mac: str, label: str = Form(default="")):
    async with SessionLocal() as session:
        async with session.begin():
            await session.execute(
                text("""
                    UPDATE devices
                       SET is_approved = TRUE,
                           label = COALESCE(NULLIF(:label, ''), label)
                     WHERE mac = :mac
                """),
                {"mac": mac.lower(), "label": label},
            )
    return RedirectResponse(url="/devices", status_code=303)


@router.get("/anomalies", response_class=HTMLResponse)
async def anomalies(request: Request, show: str = "open"):
    where = "WHERE acknowledged_at IS NULL" if show == "open" else ""
    async with SessionLocal() as session:
        r = await session.execute(text(f"""
            SELECT id, time, rule, severity, subject, title, details, acknowledged_at
              FROM anomalies
              {where}
          ORDER BY time DESC
             LIMIT 500
        """))
        rows = r.mappings().all()
    return templates.TemplateResponse(
        "anomalies.html",
        {**_base_context(request), "anomalies": rows, "show": show},
    )


@router.post("/anomalies/{anomaly_id}/ack")
async def ack_anomaly(anomaly_id: int):
    async with SessionLocal() as session:
        async with session.begin():
            await session.execute(
                text("UPDATE anomalies SET acknowledged_at = NOW() WHERE id = :id"),
                {"id": anomaly_id},
            )
    return RedirectResponse(url="/anomalies", status_code=303)


@router.get("/events", response_class=HTMLResponse)
async def events(request: Request, q: str = "", limit: int = 100):
    limit = max(1, min(int(limit), 1000))
    params = {"limit": limit}
    clauses = ["time >= NOW() - INTERVAL '24 hours'"]
    if q:
        # search by IP literal (src or dst) or protocol
        clauses.append("(host(src_ip) = :q OR host(dst_ip) = :q OR protocol = :q)")
        params["q"] = q
    where = " AND ".join(clauses)
    async with SessionLocal() as session:
        r = await session.execute(text(f"""
            SELECT time, action, direction, protocol, src_ip, src_port,
                   dst_ip, dst_port, length, iface
              FROM firewall_events
             WHERE {where}
          ORDER BY time DESC
             LIMIT :limit
        """), params)
        rows = r.mappings().all()
    return templates.TemplateResponse(
        "events.html",
        {**_base_context(request), "events": rows, "q": q, "limit": limit},
    )


@router.get("/health")
async def health():
    async with SessionLocal() as session:
        await session.execute(text("SELECT 1"))
    return {"status": "ok"}
