"""Согласованное чтение статуса публикации и шести витрин ClickHouse."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Callable, ContextManager

from .config import ClickHouseConfig
from .models import (
    BetCountryRow,
    BetProviderRow,
    ConversionRow,
    DataContractError,
    LoadOutcome,
    MartData,
    MartStatus,
    PaymentCountryRow,
    PaymentProviderRow,
    RetentionRow,
)

STATUS_SQL = """
SELECT state, is_readable, publication_id, batch_version,
       params_mode, data_through, updated_at
FROM meta.mart_status
""".strip()

SQL_PAYMENTS_BY_COUNTRY = """
SELECT month, country_code, deposit_count, deposit_sum_usd,
       withdrawal_count, withdrawal_sum_usd
FROM mart.mart_payments_by_country
""".strip()

SQL_PAYMENTS_BY_PROVIDER = """
SELECT month, payment_provider_key, payment_provider_name,
       deposit_count, deposit_sum_usd, withdrawal_count, withdrawal_sum_usd
FROM mart.mart_payments_by_provider
""".strip()

SQL_BETS_BY_COUNTRY = """
SELECT month, country_code, bet_count, bet_sum_usd,
       bet_avg_usd, bet_median_usd
FROM mart.mart_bets_by_country
""".strip()

SQL_BETS_BY_PROVIDER = """
SELECT month, game_provider_id, game_provider_name, bet_count,
       bet_sum_usd, bet_avg_usd, bet_median_usd
FROM mart.mart_bets_by_provider
""".strip()

SQL_CONVERSION_DAILY = """
SELECT registration_date, registrations, depositors, depositors_with_bet,
       cr_reg_to_dep, cr_dep_to_bet
FROM mart.mart_conversion_daily
""".strip()

SQL_RETENTION_DAILY = """
SELECT registration_date, registrations, data_through, is_mature_d7,
       retained_d7, retention_d7
FROM mart.mart_retention_daily
""".strip()

ALLOWED_STATES = {"not_published", "updating", "ready", "failed"}
MANY_ATTEMPTS_REASON = "publication_changed"


class InvalidStatusError(ValueError):
    """Строка meta.mart_status не соответствует контракту."""


def _as_date(value: Any, *, allow_none: bool = False) -> date | None:
    if value is None:
        if allow_none:
            return None
        raise DataContractError("Ожидалась дата")
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        return date.fromisoformat(value[:10])
    raise DataContractError("Некорректный тип даты")


def _as_datetime(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            return None
    return None


def _as_decimal(value: Any) -> Decimal:
    if isinstance(value, Decimal):
        return value
    if value is None:
        raise DataContractError("Ожидалось числовое значение")
    return Decimal(str(value))


def _as_optional_decimal(value: Any) -> Decimal | None:
    return None if value is None else _as_decimal(value)


def _as_int(value: Any) -> int:
    if value is None or isinstance(value, bool):
        raise DataContractError("Ожидалось целое значение")
    return int(value)


def _as_optional_int(value: Any) -> int | None:
    return None if value is None else _as_int(value)


def _as_str(value: Any) -> str:
    if not isinstance(value, str) or value == "":
        raise DataContractError("Ожидалась непустая строка")
    return value


def _as_optional_str(value: Any) -> str | None:
    if value is None or value == "":
        return None
    return str(value)


def _is_missing_relation_error(exc: BaseException) -> bool:
    code = getattr(exc, "code", None)
    if code in (60, 81):
        return True
    text = str(exc).upper()
    return "UNKNOWN_TABLE" in text or "UNKNOWN_DATABASE" in text or "DOES NOT EXIST" in text


def _validate_status_row(rows: list[tuple[Any, ...]]) -> MartStatus:
    if len(rows) != 1:
        raise InvalidStatusError("Ожидалась ровно одна строка статуса")
    row = rows[0]
    if len(row) != 7:
        raise InvalidStatusError("Некорректное число колонок статуса")
    state, readable, publication_id, batch_version, params_mode, data_through, updated_at = row
    if not isinstance(state, str) or state not in ALLOWED_STATES:
        raise InvalidStatusError("Неизвестное состояние публикации")
    try:
        readable_int = _as_int(readable)
    except (DataContractError, TypeError, ValueError):
        raise InvalidStatusError("is_readable должен быть 0 или 1") from None
    if readable_int not in (0, 1):
        raise InvalidStatusError("is_readable должен быть 0 или 1")
    if state == "ready":
        if readable_int != 1:
            raise InvalidStatusError("ready без is_readable=1")
        if not isinstance(publication_id, str) or not publication_id.strip():
            raise InvalidStatusError("ready без publication_id")
    else:
        if readable_int != 0:
            raise InvalidStatusError("Непрочитанная публикация не может иметь is_readable=1")
    if publication_id is not None and not isinstance(publication_id, str):
        raise InvalidStatusError("Некорректный publication_id")
    try:
        batch_version_int = (
            int(batch_version) if batch_version is not None and not isinstance(batch_version, bool) else None
        )
    except (TypeError, ValueError):
        raise InvalidStatusError("Некорректный batch_version") from None
    try:
        data_through_date = _as_date(data_through, allow_none=True)
    except (DataContractError, ValueError):
        raise InvalidStatusError("Некорректный data_through") from None
    if params_mode is not None and not isinstance(params_mode, str):
        raise InvalidStatusError("Некорректный params_mode")
    return MartStatus(
        state=state,
        is_readable=readable_int,
        publication_id=publication_id,
        batch_version=batch_version_int,
        params_mode=params_mode,
        data_through=data_through_date,
        updated_at=_as_datetime(updated_at),
    )


def _read_status(reader: Any) -> MartStatus:
    rows = reader.query(STATUS_SQL)
    return _validate_status_row([tuple(row) for row in rows])


def _read_mart_data(reader: Any) -> MartData:
    payments_country_rows = reader.query(SQL_PAYMENTS_BY_COUNTRY)
    payments_provider_rows = reader.query(SQL_PAYMENTS_BY_PROVIDER)
    bets_country_rows = reader.query(SQL_BETS_BY_COUNTRY)
    bets_provider_rows = reader.query(SQL_BETS_BY_PROVIDER)
    conversion_rows = reader.query(SQL_CONVERSION_DAILY)
    retention_rows = reader.query(SQL_RETENTION_DAILY)
    try:
        data = MartData(
            payments_by_country=tuple(
                PaymentCountryRow(
                    month=_as_date(row[0]),
                    country_code=_as_optional_str(row[1]),
                    deposit_count=_as_int(row[2]),
                    deposit_sum_usd=_as_decimal(row[3]),
                    withdrawal_count=_as_int(row[4]),
                    withdrawal_sum_usd=_as_decimal(row[5]),
                )
                for row in payments_country_rows
            ),
            payments_by_provider=tuple(
                PaymentProviderRow(
                    month=_as_date(row[0]),
                    payment_provider_key=_as_optional_int(row[1]),
                    payment_provider_name=_as_optional_str(row[2]),
                    deposit_count=_as_int(row[3]),
                    deposit_sum_usd=_as_decimal(row[4]),
                    withdrawal_count=_as_int(row[5]),
                    withdrawal_sum_usd=_as_decimal(row[6]),
                )
                for row in payments_provider_rows
            ),
            bets_by_country=tuple(
                BetCountryRow(
                    month=_as_date(row[0]),
                    country_code=_as_optional_str(row[1]),
                    bet_count=_as_int(row[2]),
                    bet_sum_usd=_as_decimal(row[3]),
                    bet_avg_usd=_as_decimal(row[4]),
                    bet_median_usd=_as_decimal(row[5]),
                )
                for row in bets_country_rows
            ),
            bets_by_provider=tuple(
                BetProviderRow(
                    month=_as_date(row[0]),
                    game_provider_id=_as_optional_int(row[1]),
                    game_provider_name=_as_optional_str(row[2]),
                    bet_count=_as_int(row[3]),
                    bet_sum_usd=_as_decimal(row[4]),
                    bet_avg_usd=_as_decimal(row[5]),
                    bet_median_usd=_as_decimal(row[6]),
                )
                for row in bets_provider_rows
            ),
            conversion_daily=tuple(
                ConversionRow(
                    registration_date=_as_date(row[0]),
                    registrations=_as_int(row[1]),
                    depositors=_as_int(row[2]),
                    depositors_with_bet=_as_int(row[3]),
                    cr_reg_to_dep=_as_optional_decimal(row[4]),
                    cr_dep_to_bet=_as_optional_decimal(row[5]),
                )
                for row in conversion_rows
            ),
            retention_daily=tuple(
                RetentionRow(
                    registration_date=_as_date(row[0]),
                    registrations=_as_int(row[1]),
                    data_through=_as_date(row[2], allow_none=True),
                    is_mature_d7=_as_int(row[3]),
                    retained_d7=_as_optional_int(row[4]),
                    retention_d7=_as_optional_decimal(row[5]),
                )
                for row in retention_rows
            ),
        )
    except (IndexError, TypeError, ValueError, DataContractError) as exc:
        raise DataContractError("Некорректная структура строк витрин") from exc
    validate_mart_data(data)
    return data


def validate_mart_data(data: MartData) -> None:
    boundaries: set[date | None] = set()
    for row in data.retention_daily:
        boundaries.add(row.data_through)
        if row.is_mature_d7 not in (0, 1):
            raise DataContractError("Некорректный флаг зрелости D7")
        if row.is_mature_d7 == 1:
            if row.retained_d7 is None or row.retention_d7 is None:
                raise DataContractError("У зрелой когорты отсутствуют значения D7")
        else:
            if row.retained_d7 is not None or row.retention_d7 is not None:
                raise DataContractError("У незрелой когорты не должно быть значений D7")
    if len(boundaries) > 1:
        raise DataContractError("Граница наблюдения D7 различается в строках витрины")


class ClickHouseReader:
    """Одно короткоживущее соединение ClickHouse с ограничением времени ожидания."""

    def __init__(self, config: ClickHouseConfig):
        self._config = config
        self._client: Any = None

    def __enter__(self) -> "ClickHouseReader":
        import clickhouse_connect

        self._client = clickhouse_connect.get_client(
            host=self._config.host,
            port=self._config.port,
            username=self._config.username,
            password=self._config.password,
            connect_timeout=self._config.connect_timeout,
            send_receive_timeout=self._config.query_timeout,
            settings={"async_insert": 0},
        )
        return self

    def query(self, sql: str) -> list[tuple[Any, ...]]:
        if self._client is None:
            raise RuntimeError("Соединение не открыто")
        max_execution_time = max(1, int(round(self._config.query_timeout)))
        result = self._client.query(sql, settings={"max_execution_time": max_execution_time})
        return [tuple(row) for row in result.result_rows]

    def __exit__(self, exc_type: Any, exc: Any, traceback: Any) -> None:
        client = self._client
        self._client = None
        if client is not None:
            try:
                client.close()
            except Exception:
                pass


def load_consistent_snapshot(
    reader_factory: Callable[[], ContextManager[Any]],
    max_attempts: int = 2,
) -> LoadOutcome:
    """
    Читает статус A, все шесть витрин в буфер и статус B без кэша.

    Готовые данные возвращаются только при совпадении publication_id и разрешённом чтении
    в обоих статусах. При любом сбое буфер отбрасывается.
    """
    if max_attempts < 1:
        raise ValueError("max_attempts должен быть положительным")
    last_status: MartStatus | None = None
    for _ in range(max_attempts):
        try:
            with reader_factory() as reader:
                status_a = _read_status(reader)
                if status_a.state == "failed":
                    return LoadOutcome("failed", status=status_a)
                if status_a.state == "updating":
                    return LoadOutcome("updating", status=status_a)
                if status_a.state == "not_published":
                    return LoadOutcome("waiting", status=status_a)
                if not status_a.readable:
                    return LoadOutcome("error", status=status_a, safe_reason="invalid_status")

                try:
                    data = _read_mart_data(reader)
                except DataContractError:
                    return LoadOutcome("error", status=status_a, safe_reason="invalid_data")
                except Exception:
                    return LoadOutcome("error", status=status_a, safe_reason="read_failed")

                status_b = _read_status(reader)
                if status_b.state == "failed":
                    return LoadOutcome("failed", status=status_b)
                if status_b.state == "updating":
                    return LoadOutcome("updating", status=status_b)
                if status_b.state == "not_published":
                    return LoadOutcome("waiting", status=status_b)
                if not status_b.readable:
                    return LoadOutcome("error", status=status_b, safe_reason="invalid_status")

                if status_b.publication_id == status_a.publication_id:
                    try:
                        validate_mart_data(data)
                    except DataContractError:
                        return LoadOutcome("error", status=status_b, safe_reason="invalid_data")
                    return LoadOutcome("ready", status=status_b, data=data)

                last_status = status_b
                continue
        except InvalidStatusError:
            return LoadOutcome("error", safe_reason="invalid_status")
        except Exception as exc:
            if _is_missing_relation_error(exc):
                return LoadOutcome("waiting", safe_reason="missing_view")
            return LoadOutcome("error", safe_reason="unavailable")

    return LoadOutcome("updating", status=last_status, safe_reason=MANY_ATTEMPTS_REASON)
