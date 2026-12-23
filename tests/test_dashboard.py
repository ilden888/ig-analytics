"""Тесты расчётов, фильтров, форматирования и согласованного чтения дашборда."""

import os
import unittest
from datetime import date
from decimal import Decimal

from analytics_dashboard import charts, data_access, formatting, metrics, models
from analytics_dashboard.config import ClickHouseConfig
from analytics_dashboard.models import (
    BetCountryRow,
    BetProviderRow,
    ConversionRow,
    DataContractError,
    MartData,
    PaymentCountryRow,
    PaymentProviderRow,
    RetentionRow,
)


def make_data(**overrides):
    values = dict(
        payments_by_country=(
            PaymentCountryRow(date(2025, 1, 1), "DE", 2, Decimal("100.123456"), 1, Decimal("20.50")),
            PaymentCountryRow(date(2025, 2, 1), "FR", 0, Decimal("0"), 1, Decimal("7.00")),
        ),
        payments_by_provider=(
            PaymentProviderRow(date(2025, 1, 1), 1, "Comet", 1, Decimal("50.00"), 0, Decimal("0")),
            PaymentProviderRow(date(2025, 1, 1), 2, "Echo Pay", 1, Decimal("50.123456"), 0, Decimal("0")),
            PaymentProviderRow(date(2025, 1, 1), -1, "Unknown", 0, Decimal("0"), 1, Decimal("20.50")),
            PaymentProviderRow(date(2025, 2, 1), 2, "Echo Pay", 0, Decimal("0"), 1, Decimal("7.00")),
        ),
        bets_by_country=(
            BetCountryRow(date(2025, 1, 1), "DE", 2, Decimal("10"), Decimal("5"), Decimal("5")),
            BetCountryRow(date(2025, 2, 1), "DE", 3, Decimal("30"), Decimal("10"), Decimal("9")),
            BetCountryRow(date(2025, 1, 1), "FR", 1, Decimal("4"), Decimal("4"), Decimal("4")),
        ),
        bets_by_provider=(
            BetProviderRow(date(2025, 1, 1), 1, "Lumen Labs", 2, Decimal("10"), Decimal("5"), Decimal("5")),
            BetProviderRow(date(2025, 2, 1), 1, "Lumen Labs", 2, Decimal("20"), Decimal("10"), Decimal("9")),
            BetProviderRow(date(2025, 1, 1), 2, "Nimbus Arcade", 1, Decimal("4"), Decimal("4"), Decimal("4")),
            BetProviderRow(date(2025, 2, 1), 2, "Nimbus Arcade", 1, Decimal("10"), Decimal("10"), Decimal("10")),
        ),
        conversion_daily=(
            ConversionRow(date(2025, 1, 1), 2, 0, 0, Decimal("0"), None),
            ConversionRow(date(2025, 1, 2), 4, 2, 1, Decimal("0.5"), Decimal("0.5")),
            ConversionRow(date(2025, 2, 1), 4, 3, 2, Decimal("0.75"), Decimal("0.666666")),
        ),
        retention_daily=(
            RetentionRow(date(2025, 1, 1), 2, date(2025, 2, 8), 1, 0, Decimal("0")),
            RetentionRow(date(2025, 1, 15), 3, date(2025, 2, 8), 1, 3, Decimal("1")),
            RetentionRow(date(2025, 2, 1), 4, date(2025, 2, 8), 0, None, None),
        ),
    )
    values.update(overrides)
    return MartData(**values)


def data_tuples(data: MartData) -> dict[str, list[tuple]]:
    return {
        data_access.SQL_PAYMENTS_BY_COUNTRY: [
            (r.month, r.country_code, r.deposit_count, r.deposit_sum_usd, r.withdrawal_count, r.withdrawal_sum_usd)
            for r in data.payments_by_country
        ],
        data_access.SQL_PAYMENTS_BY_PROVIDER: [
            (
                r.month,
                r.payment_provider_key,
                r.payment_provider_name,
                r.deposit_count,
                r.deposit_sum_usd,
                r.withdrawal_count,
                r.withdrawal_sum_usd,
            )
            for r in data.payments_by_provider
        ],
        data_access.SQL_BETS_BY_COUNTRY: [
            (r.month, r.country_code, r.bet_count, r.bet_sum_usd, r.bet_avg_usd, r.bet_median_usd)
            for r in data.bets_by_country
        ],
        data_access.SQL_BETS_BY_PROVIDER: [
            (
                r.month,
                r.game_provider_id,
                r.game_provider_name,
                r.bet_count,
                r.bet_sum_usd,
                r.bet_avg_usd,
                r.bet_median_usd,
            )
            for r in data.bets_by_provider
        ],
        data_access.SQL_CONVERSION_DAILY: [
            (r.registration_date, r.registrations, r.depositors, r.depositors_with_bet, r.cr_reg_to_dep, r.cr_dep_to_bet)
            for r in data.conversion_daily
        ],
        data_access.SQL_RETENTION_DAILY: [
            (r.registration_date, r.registrations, r.data_through, r.is_mature_d7, r.retained_d7, r.retention_d7)
            for r in data.retention_daily
        ],
    }


def status_row(
    state="ready",
    readable=1,
    publication_id="pub-A",
    batch_version=1,
    params_mode="default",
    data_through=None,
    updated_at="2026-01-01 10:00:00",
):
    return [(state, readable, publication_id, batch_version, params_mode, data_through, updated_at)]


class FakeDatabaseError(Exception):
    def __init__(self, message="error", code=None):
        super().__init__(message)
        self.code = code


class ScriptedReader:
    def __init__(self, responses):
        self.responses = list(responses)
        self.queries = []

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def query(self, sql):
        self.queries.append(sql)
        if not self.responses:
            raise AssertionError(f"Неожиданный запрос: {sql}")
        response = self.responses.pop(0)
        if isinstance(response, BaseException):
            raise response
        return response


class SequenceFactory:
    def __init__(self, readers):
        self.readers = list(readers)
        self.created = 0

    def __call__(self):
        reader = self.readers[self.created]
        self.created += 1
        return reader


def ready_responses(data, pub="pub-A", status=None):
    rows = data_tuples(data)
    return [
        status or status_row("ready", 1, pub),
        rows[data_access.SQL_PAYMENTS_BY_COUNTRY],
        rows[data_access.SQL_PAYMENTS_BY_PROVIDER],
        rows[data_access.SQL_BETS_BY_COUNTRY],
        rows[data_access.SQL_BETS_BY_PROVIDER],
        rows[data_access.SQL_CONVERSION_DAILY],
        rows[data_access.SQL_RETENTION_DAILY],
        status or status_row("ready", 1, pub),
    ]


class FormattingTests(unittest.TestCase):
    def test_numbers_money_and_percent(self):
        self.assertEqual(formatting.format_money_2(Decimal("209073.026752")), "209 073,03")
        self.assertEqual(formatting.format_money_2(Decimal("126844.936005")), "126 844,94")
        self.assertEqual(formatting.format_money_6(Decimal("984.407710")), "984,407710")
        self.assertEqual(formatting.format_money_6(Decimal("22.357632")), "22,357632")
        self.assertEqual(formatting.format_median(Decimal("4.7482375")), "4,7482375")
        self.assertEqual(formatting.format_median(Decimal("2.0648800")), "2,06488")
        self.assertEqual(formatting.format_avg(Decimal("4.660373833333333333")), "4,660373833333")
        self.assertEqual(formatting.format_avg(Decimal("4.356546280000000000")), "4,35654628")
        self.assertEqual(formatting.format_percent(Decimal("0.4002")), "40,02 %")
        self.assertEqual(formatting.format_conversion(399, 997), "40,02 %")
        self.assertEqual(formatting.format_conversion(359, 399), "89,97 %")
        self.assertEqual(formatting.format_conversion(359, 997), "36,01 %")
        self.assertEqual(formatting.format_conversion(181, 997), "18,15 %")
        self.assertEqual(formatting.format_conversion(0, 2), "0,00 %")
        self.assertEqual(formatting.format_conversion(0, 0), "—")
        self.assertEqual(formatting.format_conversion(0, 1), "0,00 %")
        self.assertEqual(formatting.format_count(6012), "6 012")
        self.assertEqual(formatting.operations_label(1), "1 операция")
        self.assertEqual(formatting.operations_label(1321), "1 321 операция")
        self.assertEqual(formatting.operations_label(2725), "2 725 операций")
        self.assertEqual(formatting.players_label(181), "181 игрок")
        self.assertEqual(formatting.format_date(date(2025, 12, 29)), "29.12.2025")
        self.assertEqual(formatting.format_date(None), "не определена")
        self.assertEqual(
            formatting.format_period_months(date(2025, 1, 1), date(2025, 12, 1)),
            "январь – декабрь 2025 года",
        )
        self.assertEqual(
            formatting.format_period_months(date(2024, 12, 1), date(2025, 1, 1)),
            "декабрь 2024 – январь 2025",
        )


class MetricsTests(unittest.TestCase):
    def test_payments_filters_groups_and_zeroes(self):
        data = make_data()
        country = metrics.payment_records(data, metrics.CUT_COUNTRY)
        self.assertEqual([item[0] for item in metrics.payment_group_options(data, metrics.CUT_COUNTRY)], ["DE", "FR"])
        provider_options = metrics.payment_group_options(data, metrics.CUT_PROVIDER)
        self.assertIn((-1, "Unknown"), provider_options)
        self.assertIn((2, "Echo Pay"), provider_options)

        jan_de = metrics.filter_payments(country, date(2025, 1, 1), date(2025, 1, 1), ["DE"])
        self.assertEqual(len(jan_de), 1)
        self.assertEqual(jan_de[0].deposit_count, 2)
        self.assertEqual(jan_de[0].withdrawal_count, 1)
        self.assertEqual(metrics.summarize_payments(jan_de).deposit_sum_usd, Decimal("100.123456"))
        self.assertEqual(metrics.filter_payments(country, date(2025, 2, 1), date(2025, 1, 1)), [])

        provider = metrics.payment_records(data, metrics.CUT_PROVIDER)
        unknown = metrics.filter_payments(provider, date(2025, 1, 1), date(2025, 1, 1), [-1])
        self.assertEqual(len(unknown), 1)
        self.assertEqual(unknown[0].group_name, "Unknown")
        self.assertEqual((unknown[0].deposit_count, unknown[0].withdrawal_count), (0, 1))
        echo_feb = metrics.filter_payments(provider, date(2025, 2, 1), date(2025, 2, 1), [2])
        self.assertEqual((echo_feb[0].deposit_count, echo_feb[0].withdrawal_count), (0, 1))
        self.assertEqual(echo_feb[0].deposit_sum_usd, Decimal("0"))

        monthly = metrics.payments_monthly(provider)
        self.assertEqual([row.month for row in monthly], [date(2025, 1, 1), date(2025, 2, 1)])
        self.assertEqual(monthly[0].withdrawal_sum_usd, Decimal("20.50"))

        comparison = metrics.payments_group_comparison(provider)
        self.assertEqual(comparison[0].group_name, "Echo Pay")
        empty = metrics.filter_payments(country, date(2025, 1, 1), date(2025, 1, 1), ["FR"])
        self.assertEqual(empty, [])

    def test_bets_weighted_average_and_median_are_not_aggregated(self):
        data = make_data()
        records = metrics.bet_records(data, metrics.CUT_COUNTRY)
        self.assertEqual([item[0] for item in metrics.bet_group_options(data, metrics.CUT_COUNTRY)], ["DE", "FR"])
        self.assertEqual(metrics.default_bet_group(data, metrics.CUT_COUNTRY), "DE")
        de = metrics.filter_bets(records, date(2025, 1, 1), date(2025, 2, 1), "DE")
        self.assertEqual(len(de), 2)
        summary = metrics.summarize_bets(de)
        self.assertEqual(summary.bet_count, 5)
        self.assertEqual(summary.bet_sum_usd, Decimal("40"))
        self.assertEqual(summary.weighted_avg_usd, Decimal("8"))
        self.assertEqual([r.bet_median_usd for r in de], [Decimal("5"), Decimal("9")])
        self.assertEqual(metrics.filter_bets(records, date(2025, 2, 1), date(2025, 2, 1), "FR"), [])

        provider = metrics.bet_records(data, metrics.CUT_PROVIDER)
        self.assertEqual(metrics.default_bet_group(data, metrics.CUT_PROVIDER), 1)
        comparison = metrics.bets_comparison(provider, date(2025, 1, 1))
        self.assertEqual([r.group_name for r in comparison], ["Lumen Labs", "Nimbus Arcade"])
        self.assertEqual(comparison[0].bet_median_usd, Decimal("5"))

    def test_funnel_ratios_zero_denominator_and_empty_filter(self):
        data = make_data()
        rows = data.conversion_daily
        jan = metrics.filter_conversion(rows, date(2025, 1, 1), date(2025, 1, 31))
        self.assertEqual(len(jan), 2)
        daily = metrics.conversion_daily_series(jan)
        self.assertEqual(daily[0].reg_to_dep, Decimal("0"))
        self.assertIsNone(daily[0].dep_to_bet)
        self.assertEqual(daily[1].reg_to_dep, Decimal("0.5"))
        self.assertEqual(daily[1].dep_to_bet, Decimal("0.5"))
        all_summary = metrics.summarize_conversion(rows)
        self.assertEqual(
            (all_summary.registrations, all_summary.depositors, all_summary.depositors_with_bet),
            (10, 5, 3),
        )
        self.assertEqual(all_summary.reg_to_dep, Decimal("0.5"))
        self.assertEqual(all_summary.dep_to_bet, Decimal("0.6"))
        self.assertEqual(all_summary.end_to_end, Decimal("0.3"))
        empty = metrics.filter_conversion(rows, date(2025, 5, 1), date(2025, 5, 2))
        self.assertEqual(empty, [])
        self.assertIsNone(metrics.summarize_conversion(empty).reg_to_dep)
        self.assertEqual(metrics.filter_conversion(rows, date(2025, 2, 1), date(2025, 1, 1)), [])

    def test_retention_mature_immature_boundary_and_monthly(self):
        data = make_data()
        rows = data.retention_daily
        self.assertEqual(metrics.retention_boundary(rows), date(2025, 2, 8))
        summary = metrics.summarize_retention(rows)
        self.assertEqual((summary.numerator, summary.denominator), (3, 5))
        self.assertEqual(summary.share, Decimal("0.6"))
        self.assertEqual((summary.mature_cohorts, summary.immature_cohorts), (2, 1))
        daily = metrics.retention_daily_series(rows)
        self.assertEqual((daily[0].is_mature, daily[0].retained_d7, daily[0].share), (True, 0, Decimal("0")))
        self.assertEqual((daily[2].is_mature, daily[2].retained_d7, daily[2].share), (False, None, None))

        monthly = metrics.retention_monthly_series(rows)
        self.assertEqual(len(monthly), 1)
        self.assertEqual(monthly[0].month, date(2025, 1, 1))
        self.assertEqual((monthly[0].numerator, monthly[0].denominator), (3, 5))

        feb_only = metrics.filter_retention(rows, date(2025, 2, 1), date(2025, 2, 28))
        feb_summary = metrics.summarize_retention(feb_only)
        self.assertFalse(feb_summary.has_mature)
        self.assertIsNone(feb_summary.share)
        self.assertEqual(feb_summary.immature_cohorts, 1)

        unknown_boundary = make_data(
            retention_daily=(
                RetentionRow(date(2025, 1, 1), 2, None, 0, None, None),
            )
        )
        self.assertIsNone(metrics.retention_boundary(unknown_boundary.retention_daily))
        mixed = make_data(
            retention_daily=(
                RetentionRow(date(2025, 1, 1), 2, date(2025, 2, 1), 1, 1, Decimal("0.5")),
                RetentionRow(date(2025, 1, 2), 2, date(2025, 2, 2), 1, 1, Decimal("0.5")),
            )
        )
        with self.assertRaises(DataContractError):
            metrics.retention_boundary(mixed.retention_daily)

    def test_overview_uses_single_payment_cut_and_actual_boundary(self):
        data = make_data()
        overview = metrics.build_overview(data)
        self.assertEqual(overview.payments.deposit_sum_usd, Decimal("100.123456"))
        self.assertEqual(overview.payments.withdrawal_sum_usd, Decimal("27.50"))
        self.assertEqual(overview.payments.deposit_count, 2)
        self.assertEqual(overview.bets.bet_count, 6)
        self.assertEqual(overview.bets.bet_sum_usd, Decimal("44"))
        self.assertEqual(overview.funnel.registrations, 10)
        self.assertEqual(overview.funnel.end_to_end, Decimal("0.3"))
        self.assertEqual(overview.retention.numerator, 3)
        self.assertEqual(overview.retention.denominator, 5)
        self.assertEqual(overview.data_through, date(2025, 2, 8))
        self.assertEqual(overview.operations_start, date(2025, 1, 1))
        self.assertEqual(overview.operations_end, date(2025, 2, 1))
        self.assertEqual(overview.registrations_start, date(2025, 1, 1))
        self.assertEqual(overview.registrations_end, date(2025, 2, 1))
        self.assertEqual([point.month for point in overview.retention_months], [date(2025, 1, 1)])

        no_mature = make_data(
            retention_daily=(
                RetentionRow(date(2025, 2, 1), 4, None, 0, None, None),
            ),
            conversion_daily=(
                ConversionRow(date(2025, 2, 1), 4, 0, 0, Decimal("0"), None),
            ),
        )
        no_mature_overview = metrics.build_overview(no_mature)
        self.assertFalse(no_mature_overview.retention.has_mature)
        self.assertIsNone(no_mature_overview.data_through)
        self.assertEqual(no_mature_overview.retention_months, ())


class DataAccessTests(unittest.TestCase):
    def test_retention_rejects_mixed_known_and_unknown_boundary(self):
        data = make_data(retention_daily=(
            RetentionRow(date(2025, 1, 1), 2, date(2025, 2, 8), 1, 0, Decimal("0")),
            RetentionRow(date(2025, 1, 2), 3, None, 0, None, None),
        ))
        with self.assertRaisesRegex(DataContractError, "Граница наблюдения"):
            data_access.validate_mart_data(data)

    def test_queries_are_explicit_and_only_read_allowed_objects(self):
        allowed = {
            "meta.mart_status",
            "mart.mart_payments_by_country",
            "mart.mart_payments_by_provider",
            "mart.mart_bets_by_country",
            "mart.mart_bets_by_provider",
            "mart.mart_conversion_daily",
            "mart.mart_retention_daily",
        }
        queries = [
            data_access.STATUS_SQL,
            data_access.SQL_PAYMENTS_BY_COUNTRY,
            data_access.SQL_PAYMENTS_BY_PROVIDER,
            data_access.SQL_BETS_BY_COUNTRY,
            data_access.SQL_BETS_BY_PROVIDER,
            data_access.SQL_CONVERSION_DAILY,
            data_access.SQL_RETENTION_DAILY,
        ]
        for sql in queries:
            self.assertNotIn("*", sql)
            self.assertNotIn("raw.", sql)
            self.assertNotIn("core.", sql)
            found = [name for name in allowed if name in sql]
            self.assertEqual(len(found), 1, sql)

    def test_ready_snapshot_requires_matching_status_b(self):
        data = make_data()
        reader = ScriptedReader(ready_responses(data, "pub-A"))
        factory = SequenceFactory([reader])
        outcome = data_access.load_consistent_snapshot(factory, max_attempts=1)
        self.assertEqual(outcome.kind, "ready")
        self.assertTrue(outcome.has_data)
        self.assertEqual(outcome.status.publication_id, "pub-A")
        self.assertEqual(outcome.data, data)
        self.assertEqual(len(reader.queries), 8)

    def test_ready_then_updating_discards_buffer(self):
        data = make_data()
        responses = ready_responses(data, "pub-A")[:-1] + [status_row("updating", 0, "pub-A")]
        outcome = data_access.load_consistent_snapshot(SequenceFactory([ScriptedReader(responses)]))
        self.assertEqual(outcome.kind, "updating")
        self.assertIsNone(outcome.data)
        self.assertFalse(outcome.has_data)

    def test_ready_then_failed_discards_buffer(self):
        data = make_data()
        responses = ready_responses(data, "pub-A")[:-1] + [status_row("failed", 0, "pub-A")]
        outcome = data_access.load_consistent_snapshot(SequenceFactory([ScriptedReader(responses)]))
        self.assertEqual(outcome.kind, "failed")
        self.assertIsNone(outcome.data)

    def test_ready_a_to_ready_b_retries_and_returns_only_b(self):
        data_a = make_data()
        data_b = make_data(
            payments_by_country=(
                PaymentCountryRow(date(2025, 3, 1), "US", 5, Decimal("777.000000"), 2, Decimal("10.00")),
            ),
            payments_by_provider=(
                PaymentProviderRow(date(2025, 3, 1), 1, "Comet", 5, Decimal("777.000000"), 2, Decimal("10.00")),
            ),
            bets_by_country=(
                BetCountryRow(date(2025, 3, 1), "US", 1, Decimal("2"), Decimal("2"), Decimal("2")),
            ),
            bets_by_provider=(
                BetProviderRow(date(2025, 3, 1), 1, "Lumen Labs", 1, Decimal("2"), Decimal("2"), Decimal("2")),
            ),
            conversion_daily=(
                ConversionRow(date(2025, 3, 1), 3, 2, 1, Decimal("0.66"), Decimal("0.5")),
            ),
            retention_daily=(
                RetentionRow(date(2025, 3, 1), 3, date(2025, 4, 1), 1, 1, Decimal("0.33")),
            ),
        )
        first = ScriptedReader(ready_responses(data_a, "pub-A")[:-1] + [status_row("ready", 1, "pub-B")])
        second = ScriptedReader(ready_responses(data_b, "pub-B"))
        outcome = data_access.load_consistent_snapshot(SequenceFactory([first, second]), max_attempts=2)
        self.assertEqual(outcome.kind, "ready")
        self.assertEqual(outcome.status.publication_id, "pub-B")
        self.assertEqual(outcome.data, data_b)
        self.assertNotEqual(outcome.data, data_a)

    def test_ready_a_to_ready_b_mismatch_exhausted_has_no_data(self):
        data = make_data()
        first = ScriptedReader(ready_responses(data, "pub-A")[:-1] + [status_row("ready", 1, "pub-B")])
        second = ScriptedReader(ready_responses(data, "pub-A")[:-1] + [status_row("ready", 1, "pub-B")])
        outcome = data_access.load_consistent_snapshot(SequenceFactory([first, second]), max_attempts=2)
        self.assertEqual(outcome.kind, "updating")
        self.assertIsNone(outcome.data)
        self.assertEqual(outcome.safe_reason, "publication_changed")

    def test_table_read_exception_discards_all_and_recovery_works(self):
        data = make_data()
        responses = ready_responses(data)
        responses[4] = FakeDatabaseError("one mart failed", code=60)
        broken = ScriptedReader(responses)
        outcome = data_access.load_consistent_snapshot(SequenceFactory([broken]), max_attempts=1)
        self.assertEqual(outcome.kind, "error")
        self.assertIsNone(outcome.data)
        self.assertEqual(outcome.safe_reason, "read_failed")
        self.assertEqual(len(broken.queries), 5)

        good = ScriptedReader(ready_responses(data, "pub-A"))
        recovered = data_access.load_consistent_snapshot(SequenceFactory([good]), max_attempts=1)
        self.assertEqual(recovered.kind, "ready")
        self.assertEqual(recovered.data, data)

    def test_missing_status_view_is_waiting_and_timeout_is_error(self):
        missing = ScriptedReader([FakeDatabaseError("UNKNOWN_TABLE", code=60)])
        outcome = data_access.load_consistent_snapshot(SequenceFactory([missing]))
        self.assertEqual(outcome.kind, "waiting")
        self.assertEqual(outcome.safe_reason, "missing_view")
        self.assertIsNone(outcome.data)

        timeout = ScriptedReader([TimeoutError("timed out")])
        outcome = data_access.load_consistent_snapshot(SequenceFactory([timeout]))
        self.assertEqual(outcome.kind, "error")
        self.assertIsNone(outcome.data)

    def test_invalid_status_and_contract_errors_leave_no_partial_data(self):
        for rows in (
            status_row("ready", 0, "pub-A"),
            status_row("ready", 1, ""),
            status_row("updating", 1, "pub-A"),
            status_row("unknown", 0, None),
            status_row("ready", 1, "pub-A") * 2,
        ):
            outcome = data_access.load_consistent_snapshot(
                SequenceFactory([ScriptedReader([rows])])
            )
            self.assertEqual(outcome.kind, "error")
            self.assertIsNone(outcome.data)

        data = make_data(
            retention_daily=(
                RetentionRow(date(2025, 1, 1), 2, date(2025, 2, 1), 1, 1, Decimal("0.5")),
                RetentionRow(date(2025, 1, 2), 2, date(2025, 2, 2), 1, 1, Decimal("0.5")),
            )
        )
        outcome = data_access.load_consistent_snapshot(
            SequenceFactory([ScriptedReader(ready_responses(data))])
        )
        self.assertEqual(outcome.kind, "error")
        self.assertEqual(outcome.safe_reason, "invalid_data")
        self.assertIsNone(outcome.data)

    def test_sequence_ready_updating_ready_new_publication_no_cache(self):
        data_a = make_data()
        data_b = make_data(
            retention_daily=(
                RetentionRow(date(2025, 1, 1), 2, date(2025, 2, 1), 1, 1, Decimal("0.5")),
            ),
            conversion_daily=(
                ConversionRow(date(2025, 1, 1), 2, 1, 1, Decimal("0.5"), Decimal("1")),
            ),
        )
        outcome_a = data_access.load_consistent_snapshot(
            SequenceFactory([ScriptedReader(ready_responses(data_a, "pub-A"))]),
            max_attempts=1,
        )
        outcome_updating = data_access.load_consistent_snapshot(
            SequenceFactory([ScriptedReader([status_row("updating", 0, "pub-A")])]),
            max_attempts=1,
        )
        outcome_b = data_access.load_consistent_snapshot(
            SequenceFactory([ScriptedReader(ready_responses(data_b, "pub-B"))]),
            max_attempts=1,
        )
        self.assertEqual(outcome_a.kind, "ready")
        self.assertEqual(outcome_a.status.publication_id, "pub-A")
        self.assertEqual(outcome_updating.kind, "updating")
        self.assertIsNone(outcome_updating.data)
        self.assertEqual(outcome_b.kind, "ready")
        self.assertEqual(outcome_b.status.publication_id, "pub-B")
        self.assertEqual(outcome_b.data, data_b)
        self.assertNotEqual(outcome_a.data, outcome_b.data)


class ConfigAndChartTests(unittest.TestCase):
    def test_config_from_env_and_hidden_password(self):
        old = {key: os.environ.get(key) for key in (
            "CLICKHOUSE_HOST", "CLICKHOUSE_HTTP_PORT", "DASHBOARD_CLICKHOUSE_USER",
            "DASHBOARD_CLICKHOUSE_PASSWORD", "DASHBOARD_CLICKHOUSE_CONNECT_TIMEOUT",
            "DASHBOARD_CLICKHOUSE_QUERY_TIMEOUT",
        )}
        try:
            os.environ.update(
                {
                    "CLICKHOUSE_HOST": "db",
                    "CLICKHOUSE_HTTP_PORT": "18123",
                    "DASHBOARD_CLICKHOUSE_USER": "reader",
                    "DASHBOARD_CLICKHOUSE_PASSWORD": "super-secret",
                    "DASHBOARD_CLICKHOUSE_CONNECT_TIMEOUT": "3",
                    "DASHBOARD_CLICKHOUSE_QUERY_TIMEOUT": "7",
                }
            )
            config = ClickHouseConfig.from_env()
            self.assertEqual((config.host, config.port, config.username), ("db", 18123, "reader"))
            self.assertEqual((config.connect_timeout, config.query_timeout), (3.0, 7.0))
            self.assertNotIn("super-secret", repr(config))
        finally:
            for key, value in old.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value

    def test_charts_build_with_gaps_and_exact_hover_text(self):
        data = make_data()
        funnel_points = metrics.conversion_daily_series(data.conversion_daily)
        fig = charts.funnel_daily_figure(funnel_points)
        self.assertEqual(len(fig.data), 2)
        self.assertIn(None, list(fig.data[1].y))
        self.assertFalse(fig.data[0].connectgaps)
        self.assertFalse(fig.data[1].connectgaps)
        self.assertEqual(fig.data[0].customdata[0][3], "01.01.2025")
        self.assertIn("%{customdata[3]}", fig.data[0].hovertemplate)

        retention_points = metrics.retention_daily_series(data.retention_daily)
        fig = charts.retention_daily_figure(retention_points)
        self.assertEqual(len(fig.data), 1)
        self.assertIn("Активность: допустимый депозит, вывод или ставка ровно на D7", fig.data[0].hovertemplate)
        self.assertEqual(fig.data[0].customdata[0][3], "01.01.2025")
        monthly_d7 = metrics.retention_monthly_series(data.retention_daily)
        fig = charts.retention_overview_figure(monthly_d7)
        self.assertEqual(len(fig.data), 1)
        self.assertEqual(list(fig.data[0].y), [60.0])
        self.assertEqual(fig.data[0].customdata[0][3], "Янв 2025")

        bets = metrics.bet_records(data, metrics.CUT_COUNTRY)
        de = metrics.filter_bets(bets, date(2025, 1, 1), date(2025, 2, 1), "DE")
        fig = charts.bets_monthly_figure(de, "DE")
        self.assertEqual(len(fig.data), 2)
        self.assertEqual([trace.name for trace in fig.data], ["Средняя", "Медиана"])
        self.assertIn("DE", fig.data[0].hovertemplate)
        self.assertEqual(fig.data[0].customdata[0][3], "Янв 2025")
        self.assertEqual(fig.data[1].customdata[0][3], "Янв 2025")
        comparison = metrics.bets_comparison(metrics.bet_records(data, metrics.CUT_PROVIDER), date(2025, 1, 1))
        fig = charts.bets_comparison_figure(comparison, "Янв 2025")
        self.assertEqual(len(fig.data), 2)

        payments = metrics.payment_records(data, metrics.CUT_COUNTRY)
        monthly = metrics.payments_monthly(payments)
        fig = charts.payments_monthly_figure(monthly, "amount")
        self.assertEqual([trace.name for trace in fig.data], ["Депозиты", "Выводы"])
        self.assertEqual(fig.data[0].customdata[0][2], "Янв 2025")
        groups = metrics.payments_group_comparison(payments)
        fig = charts.payments_groups_figure(groups, "январь – февраль 2025 года")
        self.assertEqual(len(fig.data), 2)
        self.assertIn("январь – февраль 2025 года", fig.data[0].hovertemplate)


if __name__ == "__main__":
    unittest.main(verbosity=2)
