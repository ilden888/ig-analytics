"""Типы данных дашборда: строки витрин, статус публикации и результат согласованного чтения."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any


class DataContractError(RuntimeError):
    """Нарушение контракта витрины или статуса публикации."""


@dataclass(frozen=True)
class MartStatus:
    state: str
    is_readable: int
    publication_id: str | None
    batch_version: int | None
    params_mode: str | None
    data_through: date | None
    updated_at: datetime | None

    @property
    def readable(self) -> bool:
        return (
            self.state == "ready"
            and self.is_readable == 1
            and isinstance(self.publication_id, str)
            and bool(self.publication_id.strip())
        )


@dataclass(frozen=True)
class PaymentCountryRow:
    month: date
    country_code: str | None
    deposit_count: int
    deposit_sum_usd: Decimal
    withdrawal_count: int
    withdrawal_sum_usd: Decimal


@dataclass(frozen=True)
class PaymentProviderRow:
    month: date
    payment_provider_key: int | None
    payment_provider_name: str | None
    deposit_count: int
    deposit_sum_usd: Decimal
    withdrawal_count: int
    withdrawal_sum_usd: Decimal


@dataclass(frozen=True)
class BetCountryRow:
    month: date
    country_code: str | None
    bet_count: int
    bet_sum_usd: Decimal
    bet_avg_usd: Decimal
    bet_median_usd: Decimal


@dataclass(frozen=True)
class BetProviderRow:
    month: date
    game_provider_id: int | None
    game_provider_name: str | None
    bet_count: int
    bet_sum_usd: Decimal
    bet_avg_usd: Decimal
    bet_median_usd: Decimal


@dataclass(frozen=True)
class ConversionRow:
    registration_date: date
    registrations: int
    depositors: int
    depositors_with_bet: int
    cr_reg_to_dep: Decimal | None
    cr_dep_to_bet: Decimal | None


@dataclass(frozen=True)
class RetentionRow:
    registration_date: date
    registrations: int
    data_through: date | None
    is_mature_d7: int
    retained_d7: int | None
    retention_d7: Decimal | None


@dataclass(frozen=True)
class MartData:
    payments_by_country: tuple[PaymentCountryRow, ...]
    payments_by_provider: tuple[PaymentProviderRow, ...]
    bets_by_country: tuple[BetCountryRow, ...]
    bets_by_provider: tuple[BetProviderRow, ...]
    conversion_daily: tuple[ConversionRow, ...]
    retention_daily: tuple[RetentionRow, ...]


@dataclass(frozen=True)
class LoadOutcome:
    kind: str  # ready, waiting, updating, failed, error
    status: MartStatus | None = None
    data: MartData | None = None
    safe_reason: str | None = None

    @property
    def has_data(self) -> bool:
        return self.kind == "ready" and self.data is not None
