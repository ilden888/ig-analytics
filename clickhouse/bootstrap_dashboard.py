"""Идемпотентно подготавливает view статуса и read-only пользователя для дашборда."""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

import clickhouse_connect

sys.path.insert(0, str(Path(__file__).resolve().parent))
from publication import MartStore, PipelineConfig  # noqa: E402

IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
MART_TABLES = (
    "mart_payments_by_country",
    "mart_payments_by_provider",
    "mart_bets_by_country",
    "mart_bets_by_provider",
    "mart_conversion_daily",
    "mart_retention_daily",
)


def _sql_string(value: str) -> str:
    return "'" + value.replace("\\", "\\\\").replace("'", "\\'") + "'"


def main() -> None:
    user = os.getenv("DASHBOARD_CLICKHOUSE_USER", "dashboard_reader")
    password = os.getenv("DASHBOARD_CLICKHOUSE_PASSWORD", "dashboard_local")
    if not IDENTIFIER.fullmatch(user):
        raise ValueError("Недопустимое имя read-only пользователя дашборда")
    if not password:
        raise ValueError("Пустой пароль read-only пользователя дашборда")

    host = os.getenv("CLICKHOUSE_HOST", "clickhouse")
    port = int(os.getenv("CLICKHOUSE_HTTP_PORT", "8123"))
    admin_user = os.getenv("CLICKHOUSE_USER", "airflow")
    admin_password = os.getenv("CLICKHOUSE_PASSWORD", "clickhouse_local")

    if user.casefold() in {"default", admin_user.casefold()}:
        raise ValueError("Для дашборда требуется отдельный пользователь ClickHouse")

    client = clickhouse_connect.get_client(
        host=host,
        port=port,
        username=admin_user,
        password=admin_password,
        connect_timeout=5,
        send_receive_timeout=10,
    )
    try:
        config = PipelineConfig(raw_db="raw", core_db="core", mart_db="mart", meta_db="meta")
        MartStore(client, config).prepare()
        quoted_user = f"`{user}`"
        client.command(
            f"CREATE USER IF NOT EXISTS {quoted_user} "
            f"IDENTIFIED WITH sha256_password BY {_sql_string(password)}"
        )
        allowed = {("mart", table) for table in MART_TABLES}
        allowed.add(("meta", "mart_status"))
        grants = client.query(
            "SELECT access_type, database, table, column, grant_option FROM system.grants "
            "WHERE user_name = {reader:String} AND is_partial_revoke = 0",
            parameters={"reader": user},
        ).result_rows
        roles = client.command(
            "SELECT count() FROM system.role_grants WHERE user_name = {reader:String}",
            parameters={"reader": user},
        )
        if roles or any(
            access != "SELECT" or (database, table) not in allowed or column or grantable
            for access, database, table, column, grantable in grants
        ):
            raise ValueError("У пользователя дашборда есть права вне согласованного набора")
        client.command(
            f"ALTER USER {quoted_user} "
            f"IDENTIFIED WITH sha256_password BY {_sql_string(password)}"
        )
        for table in MART_TABLES:
            client.command(f"GRANT SELECT ON mart.`{table}` TO {quoted_user}")
        client.command(f"GRANT SELECT ON meta.`mart_status` TO {quoted_user}")
    finally:
        try:
            client.close()
        except Exception:
            pass
    print("Read-only пользователь дашборда подготовлен")


if __name__ == "__main__":
    main()
