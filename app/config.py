"""Centralized configuration. Every runtime knob lives here as an env var."""
from __future__ import annotations

from ipaddress import IPv4Network, IPv6Network, ip_network
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _split_csv(value: str | list[str] | None) -> list[str]:
    if value is None or value == "":
        return []
    if isinstance(value, list):
        return [v.strip() for v in value if str(v).strip()]
    return [v.strip() for v in str(value).split(",") if v.strip()]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Host / deployment
    app_host: str = "192.168.1.155"
    tz: str = "UTC"
    log_level: str = "INFO"

    # Web UI
    web_bind: str = "0.0.0.0"
    web_port: int = 8080

    # Syslog
    syslog_bind: str = "0.0.0.0"
    syslog_udp_port: int = 514
    syslog_tcp_port: int = 514
    syslog_protocols: list[str] = Field(default_factory=lambda: ["udp", "tcp"])
    syslog_allowed_sources: list[str] = Field(default_factory=list)

    # Topology
    lan_subnets: list[str] = Field(
        default_factory=lambda: ["192.168.1.0/24", "10.0.0.0/8", "172.16.0.0/12"]
    )

    # Plugin selection
    enabled_parsers: list[str] = Field(
        default_factory=lambda: ["filterlog", "dhcpd", "unbound"]
    )
    enabled_anomaly_rules: list[str] = Field(
        default_factory=lambda: ["new_device", "outbound_drift", "port_scan", "traffic_volume"]
    )

    # Anomaly tuning
    device_baseline_minutes: int = 1440
    port_scan_window_seconds: int = 60
    port_scan_distinct_ports: int = 15
    port_scan_distinct_dests: int = 3
    traffic_volume_zscore: float = 3.0
    anomaly_eval_interval_seconds: int = 60

    # Retention
    raw_retention_days: int = 90
    aggregate_retention_days: int | None = None

    # DB
    postgres_host: str = "db"
    postgres_port: int = 5432
    postgres_db: str = "pfsense_logger"
    postgres_user: str = "pfsense_logger"
    postgres_password: str = "change-me-please"

    @field_validator(
        "syslog_protocols",
        "syslog_allowed_sources",
        "lan_subnets",
        "enabled_parsers",
        "enabled_anomaly_rules",
        mode="before",
    )
    @classmethod
    def _parse_csv(cls, value):
        return _split_csv(value)

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def lan_networks(self) -> list[IPv4Network | IPv6Network]:
        return [ip_network(s, strict=False) for s in self.lan_subnets]

    @property
    def allowed_source_networks(self) -> list[IPv4Network | IPv6Network]:
        return [ip_network(s, strict=False) for s in self.syslog_allowed_sources]

    def protocol_enabled(self, proto: Literal["udp", "tcp"]) -> bool:
        return proto in {p.lower() for p in self.syslog_protocols}


settings = Settings()
