"""Настройки подключения дашборда к ClickHouse из переменных окружения."""

from __future__ import annotations

import os
from dataclasses import dataclass, field


def _env_float(name: str, default: float, minimum: float = 0.5) -> float:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = float(raw)
    except ValueError:
        return default
    return value if value >= minimum else default


@dataclass(frozen=True)
class ClickHouseConfig:
    host: str = "clickhouse"
    port: int = 8123
    username: str = "dashboard_reader"
    password: str = field(default="", repr=False)
    connect_timeout: float = 2.0
    query_timeout: float = 5.0

    @classmethod
    def from_env(cls) -> "ClickHouseConfig":
        try:
            port = int(os.getenv("CLICKHOUSE_HTTP_PORT", "8123"))
        except ValueError:
            port = 8123
        return cls(
            host=os.getenv("CLICKHOUSE_HOST", "clickhouse") or "clickhouse",
            port=port if 1 <= port <= 65535 else 8123,
            username=os.getenv("DASHBOARD_CLICKHOUSE_USER", "dashboard_reader") or "dashboard_reader",
            password=os.getenv("DASHBOARD_CLICKHOUSE_PASSWORD", "dashboard_local"),
            connect_timeout=_env_float("DASHBOARD_CLICKHOUSE_CONNECT_TIMEOUT", 2.0),
            query_timeout=_env_float("DASHBOARD_CLICKHOUSE_QUERY_TIMEOUT", 5.0),
        )
