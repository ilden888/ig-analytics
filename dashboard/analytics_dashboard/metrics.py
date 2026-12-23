"""Расчёт показателей и фильтрация витрин в памяти с сохранением Decimal."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any, Iterable

from .formatting import (
    format_month_short,
    format_period_months,
)
from .models import (
    BetCountryRow,
    BetProviderRow,
    ConversionRow,
    DataContractError,
    MartData,
    PaymentCountryRow,
    PaymentProviderRow,
    RetentionRow,
)

ZERO = Decimal("0")
CUT_COUNTRY = "country"
CUT_PROVIDER = "provider"


def _ratio(numerator: Decimal | int, denominator: Decimal | int) -> Decimal | None:
    denominator_decimal = Decimal(denominator) if not isinstance(denominator, Decimal) else denominator
    if denominator_decimal == 0:
        return None
    numerator_decimal = Decimal(numerator) if not isinstance(numerator, Decimal) else numerator
    return numerator_decimal / denominator_decimal


def _month_start(value: date) -> date:
    return date(value.year, value.month, 1)


def _dedupe_labels(items: list[tuple[Any, str]]) -> dict[Any, str]:
    keys_by_label: dict[str, set[Any]] = {}
    for key, label in items:
        keys_by_label.setdefault(label, set()).add(key)
    result = {}
    for key, label in items:
        if len(keys_by_label.get(label, set())) > 1:
            result[key] = f"{label} (ID {key})"
        else:
            result[key] = label
    return result


# ---------------------------------------------------------------------------
# Платежи


@dataclass(frozen=True)
class PaymentRecord:
    month: date
    group_key: Any
    group_name: str
    deposit_count: int
    deposit_sum_usd: Decimal
    withdrawal_count: int
    withdrawal_sum_usd: Decimal


@dataclass(frozen=True)
class PaymentSummary:
    deposit_count: int
    deposit_sum_usd: Decimal
    withdrawal_count: int
    withdrawal_sum_usd: Decimal


@dataclass(frozen=True)
class PaymentMonthSummary:
    month: date
    deposit_count: int
    deposit_sum_usd: Decimal
    withdrawal_count: int
    withdrawal_sum_usd: Decimal


@dataclass(frozen=True)
class PaymentGroupSummary:
    group_key: Any
    group_name: str
    deposit_count: int
    deposit_sum_usd: Decimal
    withdrawal_count: int
    withdrawal_sum_usd: Decimal


def _country_label(value: str | None) -> str:
    return value if value else "Не указана"


def _provider_label(key: int | None, name: str | None) -> str:
    if name:
        return name
    if key == -1:
        return "Unknown"
    if key is None:
        return "Не указан"
    return f"Провайдер {key}"


def payment_records(data: MartData, cut: str) -> list[PaymentRecord]:
    if cut == CUT_COUNTRY:
        labels = _dedupe_labels(
            [(row.country_code, _country_label(row.country_code)) for row in data.payments_by_country]
        )
        return [
            PaymentRecord(
                month=row.month,
                group_key=row.country_code,
                group_name=labels[row.country_code],
                deposit_count=int(row.deposit_count),
                deposit_sum_usd=row.deposit_sum_usd,
                withdrawal_count=int(row.withdrawal_count),
                withdrawal_sum_usd=row.withdrawal_sum_usd,
            )
            for row in data.payments_by_country
        ]
    if cut == CUT_PROVIDER:
        labels = _dedupe_labels(
            [
                (row.payment_provider_key, _provider_label(row.payment_provider_key, row.payment_provider_name))
                for row in data.payments_by_provider
            ]
        )
        return [
            PaymentRecord(
                month=row.month,
                group_key=row.payment_provider_key,
                group_name=labels[row.payment_provider_key],
                deposit_count=int(row.deposit_count),
                deposit_sum_usd=row.deposit_sum_usd,
                withdrawal_count=int(row.withdrawal_count),
                withdrawal_sum_usd=row.withdrawal_sum_usd,
            )
            for row in data.payments_by_provider
        ]
    raise ValueError(f"Неизвестный разрез платежей: {cut}")


def payment_group_options(data: MartData, cut: str) -> list[tuple[Any, str]]:
    labels: dict[Any, str] = {}
    for record in payment_records(data, cut):
        labels.setdefault(record.group_key, record.group_name)
    return sorted(labels.items(), key=lambda item: (item[1].casefold(), str(item[0])))


def payment_months(data: MartData, cut: str) -> list[date]:
    return sorted({record.month for record in payment_records(data, cut)})


def filter_payments(
    records: Iterable[PaymentRecord],
    start_month: date,
    end_month: date,
    selected_keys: Iterable[Any] | None = None,
) -> list[PaymentRecord]:
    start = _month_start(start_month)
    end = _month_start(end_month)
    if start > end:
        return []
    selected = set(selected_keys) if selected_keys else None
    result = [
        record
        for record in records
        if start <= record.month <= end
        and (selected is None or record.group_key in selected)
    ]
    return sorted(result, key=lambda record: (record.month, record.group_name, str(record.group_key)))


def summarize_payments(records: Iterable[PaymentRecord]) -> PaymentSummary:
    rows = list(records)
    return PaymentSummary(
        deposit_count=sum(record.deposit_count for record in rows),
        deposit_sum_usd=sum((record.deposit_sum_usd for record in rows), ZERO),
        withdrawal_count=sum(record.withdrawal_count for record in rows),
        withdrawal_sum_usd=sum((record.withdrawal_sum_usd for record in rows), ZERO),
    )


def payments_monthly(records: Iterable[PaymentRecord]) -> list[PaymentMonthSummary]:
    grouped: dict[date, list[PaymentRecord]] = {}
    for record in records:
        grouped.setdefault(record.month, []).append(record)
    result = []
    for month in sorted(grouped):
        summary = summarize_payments(grouped[month])
        result.append(
            PaymentMonthSummary(
                month=month,
                deposit_count=summary.deposit_count,
                deposit_sum_usd=summary.deposit_sum_usd,
                withdrawal_count=summary.withdrawal_count,
                withdrawal_sum_usd=summary.withdrawal_sum_usd,
            )
        )
    return result


def payments_group_comparison(records: Iterable[PaymentRecord]) -> list[PaymentGroupSummary]:
    grouped: dict[tuple[Any, str], list[PaymentRecord]] = {}
    for record in records:
        grouped.setdefault((record.group_key, record.group_name), []).append(record)
    result = []
    for (key, name), rows in grouped.items():
        summary = summarize_payments(rows)
        result.append(
            PaymentGroupSummary(
                group_key=key,
                group_name=name,
                deposit_count=summary.deposit_count,
                deposit_sum_usd=summary.deposit_sum_usd,
                withdrawal_count=summary.withdrawal_count,
                withdrawal_sum_usd=summary.withdrawal_sum_usd,
            )
        )
    result.sort(
        key=lambda row: (-(row.deposit_sum_usd + row.withdrawal_sum_usd), row.group_name)
    )
    return result


# ---------------------------------------------------------------------------
# Ставки


@dataclass(frozen=True)
class BetRecord:
    month: date
    group_key: Any
    group_name: str
    bet_count: int
    bet_sum_usd: Decimal
    bet_avg_usd: Decimal
    bet_median_usd: Decimal


@dataclass(frozen=True)
class BetSummary:
    bet_count: int
    bet_sum_usd: Decimal
    weighted_avg_usd: Decimal | None


def _game_provider_label(key: int | None, name: str | None) -> str:
    if name:
        return name
    if key is None:
        return "Не указан"
    return f"Провайдер {key}"


def bet_records(data: MartData, cut: str) -> list[BetRecord]:
    if cut == CUT_COUNTRY:
        labels = _dedupe_labels(
            [(row.country_code, _country_label(row.country_code)) for row in data.bets_by_country]
        )
        return [
            BetRecord(
                month=row.month,
                group_key=row.country_code,
                group_name=labels[row.country_code],
                bet_count=int(row.bet_count),
                bet_sum_usd=row.bet_sum_usd,
                bet_avg_usd=row.bet_avg_usd,
                bet_median_usd=row.bet_median_usd,
            )
            for row in data.bets_by_country
        ]
    if cut == CUT_PROVIDER:
        labels = _dedupe_labels(
            [
                (row.game_provider_id, _game_provider_label(row.game_provider_id, row.game_provider_name))
                for row in data.bets_by_provider
            ]
        )
        return [
            BetRecord(
                month=row.month,
                group_key=row.game_provider_id,
                group_name=labels[row.game_provider_id],
                bet_count=int(row.bet_count),
                bet_sum_usd=row.bet_sum_usd,
                bet_avg_usd=row.bet_avg_usd,
                bet_median_usd=row.bet_median_usd,
            )
            for row in data.bets_by_provider
        ]
    raise ValueError(f"Неизвестный разрез ставок: {cut}")


def bet_group_options(data: MartData, cut: str) -> list[tuple[Any, str]]:
    labels: dict[Any, str] = {}
    for record in bet_records(data, cut):
        labels.setdefault(record.group_key, record.group_name)
    return sorted(labels.items(), key=lambda item: (item[1].casefold(), str(item[0])))


def default_bet_group(data: MartData, cut: str) -> Any | None:
    totals: dict[tuple[Any, str], int] = {}
    for record in bet_records(data, cut):
        key = (record.group_key, record.group_name)
        totals[key] = totals.get(key, 0) + record.bet_count
    if not totals:
        return None
    best = max(totals.items(), key=lambda item: (item[1], item[0][1]))
    return best[0][0]


def bet_months(data: MartData, cut: str) -> list[date]:
    return sorted({record.month for record in bet_records(data, cut)})


def filter_bets(
    records: Iterable[BetRecord],
    start_month: date,
    end_month: date,
    group_key: Any,
) -> list[BetRecord]:
    start = _month_start(start_month)
    end = _month_start(end_month)
    if start > end:
        return []
    return sorted(
        (
            record
            for record in records
            if start <= record.month <= end and record.group_key == group_key
        ),
        key=lambda record: record.month,
    )


def summarize_bets(records: Iterable[BetRecord]) -> BetSummary:
    rows = list(records)
    bet_count = sum(record.bet_count for record in rows)
    bet_sum = sum((record.bet_sum_usd for record in rows), ZERO)
    return BetSummary(
        bet_count=bet_count,
        bet_sum_usd=bet_sum,
        weighted_avg_usd=_ratio(bet_sum, bet_count),
    )


def bets_comparison(records: Iterable[BetRecord], month: date) -> list[BetRecord]:
    target = _month_start(month)
    result = [record for record in records if record.month == target]
    result.sort(key=lambda record: (-record.bet_count, record.group_name, str(record.group_key)))
    return result


# ---------------------------------------------------------------------------
# Воронка


@dataclass(frozen=True)
class FunnelSummary:
    registrations: int
    depositors: int
    depositors_with_bet: int
    reg_to_dep: Decimal | None
    dep_to_bet: Decimal | None
    end_to_end: Decimal | None


@dataclass(frozen=True)
class ConversionDayPoint:
    registration_date: date
    registrations: int
    depositors: int
    depositors_with_bet: int
    reg_to_dep: Decimal | None
    dep_to_bet: Decimal | None
    end_to_end: Decimal | None


def filter_conversion(
    rows: Iterable[ConversionRow],
    start_date: date,
    end_date: date,
) -> list[ConversionRow]:
    if start_date > end_date:
        return []
    return sorted(
        (row for row in rows if start_date <= row.registration_date <= end_date),
        key=lambda row: row.registration_date,
    )


def summarize_conversion(rows: Iterable[ConversionRow]) -> FunnelSummary:
    items = list(rows)
    registrations = sum(int(row.registrations) for row in items)
    depositors = sum(int(row.depositors) for row in items)
    depositors_with_bet = sum(int(row.depositors_with_bet) for row in items)
    return FunnelSummary(
        registrations=registrations,
        depositors=depositors,
        depositors_with_bet=depositors_with_bet,
        reg_to_dep=_ratio(depositors, registrations),
        dep_to_bet=_ratio(depositors_with_bet, depositors),
        end_to_end=_ratio(depositors_with_bet, registrations),
    )


def conversion_daily_series(rows: Iterable[ConversionRow]) -> list[ConversionDayPoint]:
    result = []
    for row in sorted(rows, key=lambda item: item.registration_date):
        result.append(
            ConversionDayPoint(
                registration_date=row.registration_date,
                registrations=int(row.registrations),
                depositors=int(row.depositors),
                depositors_with_bet=int(row.depositors_with_bet),
                reg_to_dep=_ratio(row.depositors, row.registrations),
                dep_to_bet=_ratio(row.depositors_with_bet, row.depositors),
                end_to_end=_ratio(row.depositors_with_bet, row.registrations),
            )
        )
    return result


# ---------------------------------------------------------------------------
# Удержание D7


@dataclass(frozen=True)
class RetentionSummary:
    numerator: int
    denominator: int
    share: Decimal | None
    mature_cohorts: int
    total_cohorts: int
    immature_cohorts: int
    has_mature: bool


@dataclass(frozen=True)
class RetentionPoint:
    registration_date: date
    registrations: int
    is_mature: bool
    retained_d7: int | None
    numerator: int | None
    denominator: int | None
    share: Decimal | None


@dataclass(frozen=True)
class RetentionMonthPoint:
    month: date
    numerator: int
    denominator: int
    share: Decimal | None
    mature_cohorts: int


def filter_retention(
    rows: Iterable[RetentionRow],
    start_date: date,
    end_date: date,
) -> list[RetentionRow]:
    if start_date > end_date:
        return []
    return sorted(
        (row for row in rows if start_date <= row.registration_date <= end_date),
        key=lambda row: row.registration_date,
    )


def retention_boundary(rows: Iterable[RetentionRow]) -> date | None:
    values = {row.data_through for row in rows if row.data_through is not None}
    if len(values) > 1:
        raise DataContractError("Граница наблюдения D7 различается в строках витрины")
    return next(iter(values)) if values else None


def summarize_retention(rows: Iterable[RetentionRow]) -> RetentionSummary:
    items = list(rows)
    mature = [row for row in items if int(row.is_mature_d7) == 1]
    immature = [row for row in items if int(row.is_mature_d7) == 0]
    numerator = sum(int(row.retained_d7 or 0) for row in mature)
    denominator = sum(int(row.registrations) for row in mature)
    return RetentionSummary(
        numerator=numerator,
        denominator=denominator,
        share=_ratio(numerator, denominator),
        mature_cohorts=len(mature),
        total_cohorts=len(items),
        immature_cohorts=len(immature),
        has_mature=bool(mature),
    )


def retention_daily_series(rows: Iterable[RetentionRow]) -> list[RetentionPoint]:
    result = []
    for row in sorted(rows, key=lambda item: item.registration_date):
        mature = int(row.is_mature_d7) == 1
        retained = int(row.retained_d7) if mature and row.retained_d7 is not None else None
        denominator = int(row.registrations) if mature else None
        result.append(
            RetentionPoint(
                registration_date=row.registration_date,
                registrations=int(row.registrations),
                is_mature=mature,
                retained_d7=retained,
                numerator=retained,
                denominator=denominator,
                share=_ratio(retained, denominator) if mature and retained is not None else None,
            )
        )
    return result


def retention_monthly_series(rows: Iterable[RetentionRow]) -> list[RetentionMonthPoint]:
    grouped: dict[date, list[RetentionRow]] = {}
    for row in rows:
        if int(row.is_mature_d7) != 1:
            continue
        month = _month_start(row.registration_date)
        grouped.setdefault(month, []).append(row)
    result = []
    for month in sorted(grouped):
        items = grouped[month]
        numerator = sum(int(row.retained_d7 or 0) for row in items)
        denominator = sum(int(row.registrations) for row in items)
        result.append(
            RetentionMonthPoint(
                month=month,
                numerator=numerator,
                denominator=denominator,
                share=_ratio(numerator, denominator),
                mature_cohorts=len(items),
            )
        )
    return result


# ---------------------------------------------------------------------------
# Обзор


@dataclass(frozen=True)
class OverviewSummary:
    operations_start: date | None
    operations_end: date | None
    registrations_start: date | None
    registrations_end: date | None
    payments: PaymentSummary
    bets: BetSummary
    funnel: FunnelSummary
    retention: RetentionSummary
    data_through: date | None
    payment_months: tuple[PaymentMonthSummary, ...]
    retention_months: tuple[RetentionMonthPoint, ...]
    has_operations: bool


def operations_period(data: MartData) -> tuple[date | None, date | None]:
    months: set[date] = set()
    months.update(row.month for row in data.payments_by_country)
    months.update(row.month for row in data.payments_by_provider)
    months.update(row.month for row in data.bets_by_country)
    months.update(row.month for row in data.bets_by_provider)
    if not months:
        return None, None
    return min(months), max(months)


def registrations_period(data: MartData) -> tuple[date | None, date | None]:
    dates = [row.registration_date for row in data.conversion_daily]
    dates.extend(row.registration_date for row in data.retention_daily)
    if not dates:
        return None, None
    start = _month_start(min(dates))
    end = _month_start(max(dates))
    return start, end


def overview_periods(data: MartData) -> tuple[str, str]:
    operations_start, operations_end = operations_period(data)
    registrations_start, registrations_end = registrations_period(data)
    return (
        format_period_months(operations_start, operations_end),
        format_period_months(registrations_start, registrations_end),
    )


def build_overview(data: MartData) -> OverviewSummary:
    payment_records_country = payment_records(data, CUT_COUNTRY)
    bet_records_country = bet_records(data, CUT_COUNTRY)
    operations_start, operations_end = operations_period(data)
    registrations_start, registrations_end = registrations_period(data)
    return OverviewSummary(
        operations_start=operations_start,
        operations_end=operations_end,
        registrations_start=registrations_start,
        registrations_end=registrations_end,
        payments=summarize_payments(payment_records_country),
        bets=summarize_bets(bet_records_country),
        funnel=summarize_conversion(data.conversion_daily),
        retention=summarize_retention(data.retention_daily),
        data_through=retention_boundary(data.retention_daily),
        payment_months=tuple(payments_monthly(payment_records_country)),
        retention_months=tuple(retention_monthly_series(data.retention_daily)),
        has_operations=bool(payment_records_country or bet_records_country),
    )


def month_label(month: date) -> str:
    return format_month_short(month)
