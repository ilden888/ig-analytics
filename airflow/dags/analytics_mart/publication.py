"""Журнал публикаций витрин, проверка готовности и артефактов dbt."""

from __future__ import annotations

import json
import logging
import os
import re
import uuid
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
ARTIFACT_ROOT = "/tmp/analytics-dbt"
ARTIFACT_TARGET_TEMPLATE = (
    "/tmp/analytics-dbt/{{ run_id | replace('/', '_') }}/"
    "{{ ti.task_id | replace('.', '_') }}/try-{{ ti.try_number }}/target"
)
ARTIFACT_LOG_TEMPLATE = (
    "/tmp/analytics-dbt/{{ run_id | replace('/', '_') }}/"
    "{{ ti.task_id | replace('.', '_') }}/try-{{ ti.try_number }}/logs"
)
EXPECTED_STATES = {"updating", "ready", "failed", "confirmed"}
ALLOWED_PARAMS = {"data_through", "force_recalculate"}

EXPECTED_LOG_COLUMNS = {
    "event_time": "DateTime64(6, 'UTC')",
    "event_no": "UInt64",
    "event_id": "String",
    "run_id": "String",
    "attempt_id": "String",
    "publication_id": "String",
    "batch_version": "UInt64",
    "batch_id": "String",
    "params_mode": "String",
    "data_through": "Nullable(Date)",
    "force_recalculate": "UInt8",
    "state": "String",
    "error": "String",
}

EXPECTED_STATUS_COLUMNS = {
    "state": "String",
    "is_readable": "UInt8",
    "publication_id": "Nullable(String)",
    "batch_version": "Nullable(UInt64)",
    "batch_id": "Nullable(String)",
    "params_mode": "Nullable(String)",
    "data_through": "Nullable(Date)",
    "run_id": "Nullable(String)",
    "attempt_id": "Nullable(String)",
    "updated_at": "Nullable(DateTime64(6, 'UTC'))",
    "error": "Nullable(String)",
}

# Контракт шести витрин.
EXPECTED_MARTS = {
    "mart_payments_by_country": {
        "month": "Date",
        "country_code": "Nullable(String)",
        "deposit_count": "UInt64",
        "deposit_sum_usd": "Decimal(38, 6)",
        "withdrawal_count": "UInt64",
        "withdrawal_sum_usd": "Decimal(38, 6)",
    },
    "mart_payments_by_provider": {
        "month": "Date",
        "payment_provider_key": "Nullable(Int64)",
        "payment_provider_name": "Nullable(String)",
        "deposit_count": "UInt64",
        "deposit_sum_usd": "Decimal(38, 6)",
        "withdrawal_count": "UInt64",
        "withdrawal_sum_usd": "Decimal(38, 6)",
    },
    "mart_bets_by_country": {
        "month": "Date",
        "country_code": "Nullable(String)",
        "bet_count": "UInt64",
        "bet_sum_usd": "Decimal(38, 6)",
        "bet_avg_usd": "Decimal(38, 18)",
        "bet_median_usd": "Decimal(38, 7)",
    },
    "mart_bets_by_provider": {
        "month": "Date",
        "game_provider_id": "Nullable(UInt32)",
        "game_provider_name": "Nullable(String)",
        "bet_count": "UInt64",
        "bet_sum_usd": "Decimal(38, 6)",
        "bet_avg_usd": "Decimal(38, 18)",
        "bet_median_usd": "Decimal(38, 7)",
    },
    "mart_conversion_daily": {
        "registration_date": "Date",
        "registrations": "UInt64",
        "depositors": "UInt64",
        "depositors_with_bet": "UInt64",
        "cr_reg_to_dep": "Nullable(Decimal(38, 18))",
        "cr_dep_to_bet": "Nullable(Decimal(38, 18))",
    },
    "mart_retention_daily": {
        "registration_date": "Date",
        "registrations": "UInt64",
        "data_through": "Nullable(Date)",
        "is_mature_d7": "UInt8",
        "retained_d7": "Nullable(UInt64)",
        "retention_d7": "Nullable(Decimal(38, 18))",
    },
}


class PublicationError(RuntimeError):
    """Контролируемая ошибка проверки или публикации витрин."""


def _check_identifier(value: str, label: str) -> str:
    if not isinstance(value, str) or not IDENTIFIER.fullmatch(value):
        raise PublicationError(f"Некорректное имя базы {label}")
    return value


def derive_mart_schema(core_schema: str) -> str:
    """Повторяет правило dbt-макроса generate_schema_name для схемы mart."""
    if core_schema == "core":
        return "mart"
    if core_schema.startswith(("test_", "demo_")):
        if core_schema.endswith("_core"):
            return core_schema[:-5] + "_mart"
        return core_schema + "_mart"
    raise PublicationError(
        f"Невозможно вывести изолированную схему mart из DBT_TARGET_SCHEMA={core_schema}"
    )


@dataclass(frozen=True)
class PipelineConfig:
    raw_db: str = "raw"
    core_db: str = "core"
    mart_db: str = "mart"
    meta_db: str = "meta"

    def __post_init__(self) -> None:
        for label in ("raw_db", "core_db", "mart_db", "meta_db"):
            _check_identifier(getattr(self, label), label)

    @classmethod
    def from_env(cls) -> "PipelineConfig":
        raw_db = os.getenv("DBT_RAW_DATABASE", "raw")
        core_db = os.getenv("DBT_TARGET_SCHEMA", "core")
        return cls(
            raw_db=raw_db,
            core_db=core_db,
            mart_db=derive_mart_schema(core_db),
            meta_db=os.getenv("DBT_META_DATABASE", "meta"),
        )


def sanitize_error(error: Any) -> str:
    text = " ".join(str(error).split()) or "ошибка без описания"
    return text[:500]


def safe_exception_message(exc: BaseException) -> str:
    if isinstance(exc, PublicationError):
        return sanitize_error(exc)
    return f"Внутренняя ошибка этапа публикации: {type(exc).__name__}"


def validate_data_through(value: Any) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("data_through должен быть строкой ISO YYYY-MM-DD или null")
    if (
        len(value) != 10
        or value[4] != "-"
        or value[7] != "-"
        or not value[0:4].isascii()
        or not value[5:7].isascii()
        or not value[8:10].isascii()
        or not value[0:4].isdigit()
        or not value[5:7].isdigit()
        or not value[8:10].isdigit()
    ):
        raise ValueError("data_through должен быть строкой ISO YYYY-MM-DD")
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        raise ValueError("data_through не является корректной календарной датой") from None
    if parsed.isoformat() != value:
        raise ValueError("data_through должен быть строкой ISO YYYY-MM-DD")
    return value


def normalize_params(
    data_through: Any = None,
    force_recalculate: Any = False,
    conf: Any = None,
) -> dict[str, Any]:
    """Проверяет и нормализует параметры DAG, включая conf запуска."""
    if conf is not None:
        if not isinstance(conf, dict):
            raise ValueError("conf запуска DAG должен быть JSON-объектом")
        unknown = sorted(set(conf) - ALLOWED_PARAMS)
        if unknown:
            raise ValueError("Неизвестные параметры запуска: " + ", ".join(unknown))
        if "data_through" in conf:
            data_through = conf["data_through"]
        if "force_recalculate" in conf:
            force_recalculate = conf["force_recalculate"]
    data_through = validate_data_through(data_through)
    if not isinstance(force_recalculate, bool):
        raise ValueError("force_recalculate должен быть boolean")
    return {
        "data_through": data_through,
        "params_mode": "explicit" if data_through is not None else "default",
        "force_recalculate": force_recalculate,
    }


def extract_dag_params(context: dict[str, Any]) -> dict[str, Any]:
    params = context.get("params") or {}
    dag_run = context.get("dag_run")
    conf = getattr(dag_run, "conf", None) if dag_run is not None else None
    return normalize_params(
        data_through=params.get("data_through"),
        force_recalculate=params.get("force_recalculate", False),
        conf=conf,
    )


def _params_date(params: dict[str, Any]) -> date | None:
    value = params.get("data_through")
    return date.fromisoformat(value) if value else None


def attempt_identity(run_id: str) -> dict[str, str]:
    if not run_id:
        raise PublicationError("Не передан run_id DAG")
    return {
        "attempt_id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"analytics_daily:attempt:{run_id}")),
        "publication_id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"analytics_daily:publication:{run_id}")),
    }


def normalize_run_id(run_id: str) -> str:
    return run_id.replace("/", "_")


def normalize_task_id(task_id: str) -> str:
    return task_id.replace(".", "_")


def artifact_target_dir(root: str | Path, run_id: str, task_id: str, try_number: int) -> Path:
    return (
        Path(root)
        / normalize_run_id(run_id)
        / normalize_task_id(task_id)
        / f"try-{int(try_number)}"
        / "target"
    )


class MartStore:
    """Хранилище журнала публикаций и проверок состояния витрин в ClickHouse."""

    def __init__(self, client: Any, config: PipelineConfig | None = None):
        self.client = client
        self.config = config or PipelineConfig.from_env()

    @property
    def log_table(self) -> str:
        return f"`{self.config.meta_db}`.`mart_run_log`"

    @property
    def status_view(self) -> str:
        return f"`{self.config.meta_db}`.`mart_status`"

    def prepare(self) -> None:
        self.client.command(f"CREATE DATABASE IF NOT EXISTS {self.config.meta_db}")
        self.client.command(
            f"""
            CREATE TABLE IF NOT EXISTS {self.log_table} (
                event_time DateTime64(6, 'UTC') DEFAULT now64(6),
                event_no UInt64,
                event_id String,
                run_id String,
                attempt_id String,
                publication_id String,
                batch_version UInt64,
                batch_id String,
                params_mode String,
                data_through Nullable(Date),
                force_recalculate UInt8,
                state String,
                error String
            ) ENGINE = MergeTree
            ORDER BY event_no
            """
        )
        self.client.command(
            f"""
            CREATE OR REPLACE VIEW {self.status_view} SQL SECURITY DEFINER AS
            SELECT
                multiIf(
                    count() = 0, 'not_published',
                    argMax(log.state, log.event_no) = 'ready', 'ready',
                    argMax(log.state, log.event_no) = 'updating', 'updating',
                    argMax(log.state, log.event_no) = 'failed', 'failed',
                    'not_published'
                ) AS state,
                toUInt8(count() > 0 AND argMax(log.state, log.event_no) = 'ready') AS is_readable,
                if(count() = 0, cast(null as Nullable(String)), argMax(log.publication_id, log.event_no)) AS publication_id,
                if(count() = 0, cast(null as Nullable(UInt64)), argMax(log.batch_version, log.event_no)) AS batch_version,
                if(count() = 0, cast(null as Nullable(String)), argMax(log.batch_id, log.event_no)) AS batch_id,
                if(count() = 0, cast(null as Nullable(String)), argMax(log.params_mode, log.event_no)) AS params_mode,
                if(
                    count() = 0 OR argMax(ifNull(toString(log.data_through), ''), log.event_no) = '',
                    cast(null as Nullable(Date)),
                    toDate(argMax(ifNull(toString(log.data_through), ''), log.event_no))
                ) AS data_through,
                if(count() = 0, cast(null as Nullable(String)), argMax(log.run_id, log.event_no)) AS run_id,
                if(count() = 0, cast(null as Nullable(String)), argMax(log.attempt_id, log.event_no)) AS attempt_id,
                if(
                    count() = 0,
                    cast(null as Nullable(DateTime64(6, 'UTC'))),
                    argMax(log.event_time, log.event_no)
                ) AS updated_at,
                if(
                    count() = 0 OR argMax(log.state, log.event_no) != 'failed',
                    cast(null as Nullable(String)),
                    argMax(log.error, log.event_no)
                ) AS error
            FROM (
                SELECT *
                FROM {self.log_table}
                WHERE state IN ('updating', 'ready', 'failed')
            ) AS log
            """
        )
        self._check_schema()

    def _check_schema(self) -> None:
        objects = dict(
            self.client.query(
                "SELECT name, engine FROM system.tables "
                "WHERE database = {db:String} AND name IN ('mart_run_log', 'mart_status')",
                parameters={"db": self.config.meta_db},
            ).result_rows
        )
        expected_engines = {"mart_run_log": "MergeTree", "mart_status": "View"}
        for name, engine in expected_engines.items():
            if objects.get(name) != engine:
                raise PublicationError(
                    f"Несовместимая схема {self.config.meta_db}.{name}: ожидался движок {engine}"
                )
        rows = self.client.query(
            "SELECT table, name, type FROM system.columns "
            "WHERE database = {db:String} AND table IN ('mart_run_log', 'mart_status')",
            parameters={"db": self.config.meta_db},
        ).result_rows
        actual: dict[str, dict[str, str]] = {"mart_run_log": {}, "mart_status": {}}
        for table, column, column_type in rows:
            actual[table][column] = column_type
        if actual["mart_run_log"] != EXPECTED_LOG_COLUMNS:
            raise PublicationError("Несовместимые колонки или типы META.mart_run_log")
        if actual["mart_status"] != EXPECTED_STATUS_COLUMNS:
            raise PublicationError("Несовместимые колонки или типы META.mart_status")

    def _next_event_no(self) -> int:
        value = self.client.query(
            f"SELECT coalesce(max(event_no), 0) + 1 FROM {self.log_table}"
        ).result_rows[0][0]
        return int(value)

    def _append_event(
        self,
        *,
        run_id: str,
        attempt_id: str,
        publication_id: str,
        batch_info: dict[str, Any],
        params: dict[str, Any],
        state: str,
        error: str = "",
    ) -> dict[str, Any]:
        if state not in EXPECTED_STATES:
            raise PublicationError(f"Неизвестное состояние журнала: {state}")
        event_no = self._next_event_no()
        event_id = str(uuid.uuid4())
        row = (
            event_no,
            event_id,
            run_id,
            attempt_id,
            publication_id,
            int(batch_info["batch_version"]),
            str(batch_info["batch_id"]),
            str(params["params_mode"]),
            _params_date(params),
            int(bool(params["force_recalculate"])),
            state,
            sanitize_error(error) if error else "",
        )
        self.client.insert(
            f"{self.config.meta_db}.mart_run_log",
            [row],
            column_names=(
                "event_no",
                "event_id",
                "run_id",
                "attempt_id",
                "publication_id",
                "batch_version",
                "batch_id",
                "params_mode",
                "data_through",
                "force_recalculate",
                "state",
                "error",
            ),
        )
        return {
            "event_no": event_no,
            "event_id": event_id,
            "run_id": run_id,
            "attempt_id": attempt_id,
            "publication_id": publication_id,
            "batch_version": int(batch_info["batch_version"]),
            "batch_id": str(batch_info["batch_id"]),
            "params_mode": params["params_mode"],
            "data_through": params["data_through"],
            "state": state,
            "error": sanitize_error(error) if error else "",
        }

    def _events(self, publication_id: str) -> list[dict[str, Any]]:
        rows = self.client.query(
            f"""
            SELECT event_no, event_id, run_id, attempt_id, publication_id, batch_version,
                   batch_id, params_mode, data_through, state, error
            FROM {self.log_table}
            WHERE publication_id = {{publication_id:String}}
            ORDER BY event_no
            """,
            parameters={"publication_id": publication_id},
        ).result_rows
        result = []
        for row in rows:
            result.append(
                {
                    "event_no": int(row[0]),
                    "event_id": row[1],
                    "run_id": row[2],
                    "attempt_id": row[3],
                    "publication_id": row[4],
                    "batch_version": int(row[5]),
                    "batch_id": row[6],
                    "params_mode": row[7],
                    "data_through": row[8],
                    "state": row[9],
                    "error": row[10],
                }
            )
        return result

    def begin_calculation(
        self,
        *,
        run_id: str,
        attempt_id: str,
        publication_id: str,
        batch_info: dict[str, Any],
        params: dict[str, Any],
    ) -> dict[str, Any]:
        events = self._events(publication_id)
        if events:
            latest = events[-1]
            if latest["state"] in ("updating", "ready"):
                return {
                    "publication_id": publication_id,
                    "attempt_id": attempt_id,
                    "state": latest["state"],
                    "already_recorded": True,
                }
            raise PublicationError(
                "Попытка публикации уже завершилась ошибкой; требуется новый запуск DAG"
            )
        event = self._append_event(
            run_id=run_id,
            attempt_id=attempt_id,
            publication_id=publication_id,
            batch_info=batch_info,
            params=params,
            state="updating",
        )
        return {
            "publication_id": publication_id,
            "attempt_id": attempt_id,
            "state": "updating",
            "event_no": event["event_no"],
            "already_recorded": False,
        }

    def mark_ready(
        self,
        *,
        run_id: str,
        attempt_id: str,
        publication_id: str,
        batch_info: dict[str, Any],
        params: dict[str, Any],
    ) -> dict[str, Any]:
        events = self._events(publication_id)
        for event in events:
            if event["state"] == "ready":
                return {
                    "publication_id": publication_id,
                    "attempt_id": event["attempt_id"],
                    "state": "ready",
                    "already_recorded": True,
                    "event_no": event["event_no"],
                }
        if not events or events[-1]["state"] != "updating":
            raise PublicationError("Нет активной попытки обновления для подтверждения публикации")
        event = self._append_event(
            run_id=run_id,
            attempt_id=attempt_id,
            publication_id=publication_id,
            batch_info=batch_info,
            params=params,
            state="ready",
        )
        return {
            "publication_id": publication_id,
            "attempt_id": attempt_id,
            "state": "ready",
            "already_recorded": False,
            "event_no": event["event_no"],
        }

    def mark_failed(
        self,
        *,
        run_id: str,
        attempt_id: str,
        publication_id: str,
        batch_info: dict[str, Any],
        params: dict[str, Any],
        error: str,
    ) -> dict[str, Any]:
        events = self._events(publication_id)
        for event in events:
            if event["state"] == "failed" and event["run_id"] == run_id:
                return {
                    "publication_id": publication_id,
                    "attempt_id": event["attempt_id"],
                    "state": "failed",
                    "already_recorded": True,
                    "event_no": event["event_no"],
                }
        event = self._append_event(
            run_id=run_id,
            attempt_id=attempt_id,
            publication_id=publication_id,
            batch_info=batch_info,
            params=params,
            state="failed",
            error=error,
        )
        return {
            "publication_id": publication_id,
            "attempt_id": attempt_id,
            "state": "failed",
            "already_recorded": False,
            "event_no": event["event_no"],
            "error": event["error"],
        }

    def mark_confirmed(
        self,
        *,
        run_id: str,
        attempt_id: str,
        publication_id: str,
        batch_info: dict[str, Any],
        params: dict[str, Any],
    ) -> dict[str, Any]:
        events = self._events(publication_id)
        if not any(event["state"] == "ready" for event in events):
            raise PublicationError("Нельзя подтвердить отсутствующую готовую публикацию")
        for event in events:
            if event["state"] == "confirmed" and event["run_id"] == run_id:
                return {
                    "publication_id": publication_id,
                    "attempt_id": event["attempt_id"],
                    "state": "ready",
                    "confirmed": True,
                    "already_recorded": True,
                    "event_no": event["event_no"],
                }
        event = self._append_event(
            run_id=run_id,
            attempt_id=attempt_id,
            publication_id=publication_id,
            batch_info=batch_info,
            params=params,
            state="confirmed",
        )
        return {
            "publication_id": publication_id,
            "attempt_id": attempt_id,
            "state": "ready",
            "confirmed": True,
            "already_recorded": False,
            "event_no": event["event_no"],
        }

    def status(self) -> dict[str, Any]:
        row = self.client.query(
            f"""
            SELECT state, is_readable, publication_id, batch_version, batch_id,
                   params_mode, data_through, run_id, attempt_id, updated_at, error
            FROM {self.status_view}
            """
        ).result_rows
        if not row:
            raise PublicationError("Представление meta.mart_status не вернуло состояние")
        values = row[0]
        return {
            "state": values[0],
            "is_readable": int(values[1]),
            "publication_id": values[2],
            "batch_version": int(values[3]) if values[3] is not None else None,
            "batch_id": values[4],
            "params_mode": values[5],
            "data_through": values[6],
            "run_id": values[7],
            "attempt_id": values[8],
            "updated_at": values[9],
            "error": values[10],
        }

    def latest_ready_batch(self) -> dict[str, Any] | None:
        rows = self.client.query(
            f"""
            SELECT batch_version, batch_id, checksum
            FROM `{self.config.meta_db}`.`load_log`
            WHERE source = '' AND status IN ('raw_ready', 'checked')
            ORDER BY batch_version DESC, event_time DESC, attempt_id DESC
            LIMIT 1
            """
        ).result_rows
        if not rows:
            return None
        return {
            "batch_version": int(rows[0][0]),
            "batch_id": rows[0][1],
            "checksum": rows[0][2],
        }

    def mart_catalog_issues(self) -> list[str]:
        actual_objects = dict(
            self.client.query(
                "SELECT name, engine FROM system.tables WHERE database = {db:String}",
                parameters={"db": self.config.mart_db},
            ).result_rows
        )
        issues: list[str] = []
        for table, expected_columns in EXPECTED_MARTS.items():
            engine = actual_objects.get(table)
            if engine is None:
                issues.append(f"missing_table:{table}")
                continue
            if engine != "MergeTree":
                issues.append(f"wrong_engine:{table}:{engine}")
        for table in sorted(set(actual_objects) - set(EXPECTED_MARTS)):
            issues.append(f"unexpected_object:{table}")

        rows = self.client.query(
            "SELECT table, name, type FROM system.columns WHERE database = {db:String}",
            parameters={"db": self.config.mart_db},
        ).result_rows
        actual_columns: dict[str, dict[str, str]] = {}
        for table, column, column_type in rows:
            actual_columns.setdefault(table, {})[column] = column_type
        for table, expected_columns in EXPECTED_MARTS.items():
            if table not in actual_objects:
                continue
            actual = actual_columns.get(table, {})
            for column, expected_type in expected_columns.items():
                if column not in actual:
                    issues.append(f"missing_column:{table}.{column}")
                elif actual[column] != expected_type:
                    issues.append(
                        f"wrong_column_type:{table}.{column}:{actual[column]}!={expected_type}"
                    )
            for column in sorted(set(actual) - set(expected_columns)):
                issues.append(f"unexpected_column:{table}.{column}")
        return issues


def evaluate_reuse(
    store: MartStore,
    batch_info: dict[str, Any],
    params: dict[str, Any],
) -> tuple[bool, str]:
    """Решает, можно ли подтвердить уже готовую публикацию без расчёта."""
    if params["force_recalculate"]:
        return False, "force_recalculate"
    status = store.status()
    if status["state"] != "ready" or status["is_readable"] != 1 or not status["publication_id"]:
        return False, f"publication_{status['state']}"
    if (
        status["batch_version"] != int(batch_info["batch_version"])
        or status["batch_id"] != batch_info["batch_id"]
    ):
        return False, "raw_version_changed"
    params_date = _params_date(params)
    if status["params_mode"] != params["params_mode"] or status["data_through"] != params_date:
        return False, "calculation_params_changed"
    latest = store.latest_ready_batch()
    if (
        latest is None
        or latest["batch_version"] != int(batch_info["batch_version"])
        or latest["batch_id"] != batch_info["batch_id"]
    ):
        return False, "raw_pair_changed"
    issues = store.mart_catalog_issues()
    if issues:
        return False, "mart_catalog_invalid"
    return True, "confirmed_ready_publication"


def start_calculation(
    store: MartStore,
    run_id: str,
    batch_info: dict[str, Any],
    params: dict[str, Any],
) -> dict[str, Any]:
    identity = attempt_identity(run_id)
    return store.begin_calculation(
        run_id=run_id,
        attempt_id=identity["attempt_id"],
        publication_id=identity["publication_id"],
        batch_info=batch_info,
        params=params,
    )


def _latest_try_artifacts(task_dir: Path) -> dict[str, Any] | None:
    try_dirs = []
    for entry in task_dir.iterdir():
        if not entry.is_dir() or not entry.name.startswith("try-"):
            continue
        try:
            number = int(entry.name[4:])
        except ValueError:
            continue
        target = entry / "target"
        run_results = target / "run_results.json"
        if run_results.is_file():
            try_dirs.append((number, target, run_results))
    if not try_dirs:
        return None
    _, target, run_results = max(try_dirs, key=lambda item: item[0])
    try:
        data = json.loads(run_results.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise PublicationError(f"Повреждён run_results.json в артефактах dbt: {type(exc).__name__}") from None
    if not isinstance(data, dict) or not isinstance(data.get("results"), list):
        raise PublicationError("Некорректная структура run_results.json в артефактах dbt")
    manifest_path = target / "manifest.json"
    if not manifest_path.is_file():
        raise PublicationError("В артефактах dbt отсутствует manifest.json текущего запуска")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise PublicationError(f"Повреждён manifest.json в артефактах dbt: {type(exc).__name__}") from None
    return {
        "task_dir": task_dir.name,
        "which": data.get("args", {}).get("which"),
        "results": data["results"],
        "manifest": manifest,
    }


def verify_dbt_artifacts(root: str | Path, run_id: str) -> dict[str, int]:
    """Проверяет по артефактам конкретного запуска, что Cosmos выполнил все активные модели и тесты."""
    run_root = Path(root) / normalize_run_id(run_id)
    if not run_root.is_dir():
        raise PublicationError("Артефакты dbt текущего запуска не найдены")
    model_entries: list[dict[str, Any]] = []
    test_entries: list[dict[str, Any]] = []
    for task_dir in sorted(run_root.iterdir()):
        if not task_dir.is_dir():
            continue
        artifacts = _latest_try_artifacts(task_dir)
        if artifacts is None:
            continue
        if artifacts["which"] == "run":
            model_entries.append(artifacts)
        elif artifacts["which"] == "test":
            test_entries.append(artifacts)
    if len(test_entries) != 1:
        raise PublicationError(
            f"Ожидалась одна задача dbt test в артефактах запуска, найдено {len(test_entries)}"
        )
    test_entry = test_entries[0]
    manifest = test_entry["manifest"]
    nodes = manifest.get("nodes") if isinstance(manifest, dict) else None
    if not isinstance(nodes, dict):
        raise PublicationError("В manifest.json текущего запуска отсутствуют узлы")
    expected_models = {
        node_id for node_id, node in nodes.items() if node.get("resource_type") == "model"
    }
    expected_tests = {
        node_id for node_id, node in nodes.items() if node.get("resource_type") == "test"
    }
    if not expected_models or not expected_tests:
        raise PublicationError("В manifest.json текущего запуска не найдены модели или тесты")

    model_results = [result for entry in model_entries for result in entry["results"]]
    actual_models = [str(result.get("unique_id")) for result in model_results]
    if len(actual_models) != len(expected_models) or set(actual_models) != expected_models:
        missing = sorted(expected_models - set(actual_models))
        extra = sorted(set(actual_models) - expected_models)
        raise PublicationError(
            "Набор выполненных моделей не совпадает с manifest: "
            f"missing={missing[:5]}, extra={extra[:5]}"
        )
    bad_models = [
        str(result.get("unique_id"))
        for result in model_results
        if result.get("status") != "success"
    ]
    if bad_models:
        raise PublicationError("Не все модели завершились успешно: " + ", ".join(bad_models[:5]))

    test_results = test_entry["results"]
    actual_tests = [str(result.get("unique_id")) for result in test_results]
    if len(actual_tests) != len(expected_tests) or set(actual_tests) != expected_tests:
        missing = sorted(expected_tests - set(actual_tests))
        extra = sorted(set(actual_tests) - expected_tests)
        raise PublicationError(
            "Набор выполненных проверок dbt не совпадает с manifest: "
            f"missing={missing[:5]}, extra={extra[:5]}"
        )
    bad_tests = [
        str(result.get("unique_id"))
        for result in test_results
        if result.get("status") not in ("pass", "success")
    ]
    if bad_tests:
        raise PublicationError("Не все проверки dbt завершились успешно: " + ", ".join(bad_tests[:5]))
    return {
        "models": len(expected_models),
        "tests": len(expected_tests),
        "model_tasks": len(model_entries),
        "test_tasks": len(test_entries),
    }


def validate_and_publish(
    store: MartStore,
    run_id: str,
    batch_info: dict[str, Any],
    params: dict[str, Any],
    begin_info: dict[str, Any] | None = None,
    artifact_root: str | Path = ARTIFACT_ROOT,
) -> dict[str, Any]:
    """Проверяет неизменность RAW, покрытие dbt и каталог mart, затем атомарно открывает публикацию."""
    identity = attempt_identity(run_id)
    publication_id = (begin_info or {}).get("publication_id") or identity["publication_id"]
    attempt_id = (begin_info or {}).get("attempt_id") or identity["attempt_id"]
    try:
        latest = store.latest_ready_batch()
        if latest is None:
            raise PublicationError("В META нет подтверждённой готовой версии RAW")
        if (
            latest["batch_version"] != int(batch_info["batch_version"])
            or latest["batch_id"] != batch_info["batch_id"]
        ):
            raise PublicationError(
                "Готовая версия RAW изменилась за время расчёта: "
                f"ожидалась {batch_info['batch_version']}:{batch_info['batch_id']}, "
                f"найдена {latest['batch_version']}:{latest['batch_id']}"
            )
        coverage = verify_dbt_artifacts(artifact_root, run_id)
        issues = store.mart_catalog_issues()
        if issues:
            raise PublicationError(
                "Каталог витрин не соответствует контракту: " + "; ".join(issues[:5])
            )
        confirmed = store.latest_ready_batch()
        if confirmed is None or (
            confirmed["batch_version"], confirmed["batch_id"]
        ) != (latest["batch_version"], latest["batch_id"]):
            raise PublicationError("Готовая версия RAW изменилась во время проверки витрин")
        store.mark_ready(
            run_id=run_id,
            attempt_id=attempt_id,
            publication_id=publication_id,
            batch_info=batch_info,
            params=params,
        )
        return {
            "publication_id": publication_id,
            "attempt_id": attempt_id,
            "state": "ready",
            "is_readable": 1,
            "batch_version": int(batch_info["batch_version"]),
            "batch_id": batch_info["batch_id"],
            "params_mode": params["params_mode"],
            "data_through": params["data_through"],
            "models": coverage["models"],
            "tests": coverage["tests"],
        }
    except Exception as exc:
        error = safe_exception_message(exc)
        try:
            store.mark_failed(
                run_id=run_id,
                attempt_id=attempt_id,
                publication_id=publication_id,
                batch_info=batch_info,
                params=params,
                error=error,
            )
        except Exception as failure_exc:
            log.warning("Не удалось записать состояние failed: %s", type(failure_exc).__name__)
        if isinstance(exc, PublicationError):
            raise
        raise PublicationError(error) from None


def confirm_reuse(
    store: MartStore,
    run_id: str,
    batch_info: dict[str, Any],
    params: dict[str, Any],
) -> dict[str, Any]:
    """Подтверждает готовую публикацию без расчёта; при сбое закрывает доступ."""
    identity = attempt_identity(run_id)
    publication_id = identity["publication_id"]
    try:
        reusable, reason = evaluate_reuse(store, batch_info, params)
        if not reusable:
            raise PublicationError(f"Повторное использование публикации отклонено: {reason}")
        status = store.status()
        if status["state"] != "ready" or status["is_readable"] != 1 or not status["publication_id"]:
            raise PublicationError("Публикация перестала быть готовой до подтверждения")
        publication_id = status["publication_id"]
        confirmed = store.mark_confirmed(
            run_id=run_id,
            attempt_id=identity["attempt_id"],
            publication_id=publication_id,
            batch_info=batch_info,
            params=params,
        )
        after = store.status()
        if (
            after["state"] != "ready"
            or after["is_readable"] != 1
            or after["publication_id"] != publication_id
        ):
            raise PublicationError("Состояние публикации изменилось во время подтверждения")
        return {
            "publication_id": publication_id,
            "attempt_id": identity["attempt_id"],
            "state": "ready",
            "readable": True,
            "reused": True,
            "already_recorded": bool(confirmed.get("already_recorded")),
            "batch_version": int(batch_info["batch_version"]),
            "batch_id": batch_info["batch_id"],
            "params_mode": params["params_mode"],
            "data_through": params["data_through"],
        }
    except Exception as exc:
        error = safe_exception_message(exc)
        try:
            status = store.status()
            target_publication = status.get("publication_id") or publication_id
            store.mark_failed(
                run_id=run_id,
                attempt_id=identity["attempt_id"],
                publication_id=target_publication,
                batch_info=batch_info,
                params=params,
                error=error,
            )
        except Exception as failure_exc:
            log.warning("Не удалось закрыть публикацию после сбоя: %s", type(failure_exc).__name__)
        if isinstance(exc, PublicationError):
            raise
        raise PublicationError(error) from None


def record_calculation_failure(
    store: MartStore,
    run_id: str,
    batch_info: dict[str, Any],
    params: dict[str, Any],
    error: str = "Расчёт или проверка витрин не завершены; публикация не подтверждена",
) -> dict[str, Any]:
    identity = attempt_identity(run_id)
    return store.mark_failed(
        run_id=run_id,
        attempt_id=identity["attempt_id"],
        publication_id=identity["publication_id"],
        batch_info=batch_info,
        params=params,
        error=error,
    )
