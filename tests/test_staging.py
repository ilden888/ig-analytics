"""Проверка SQL-моделей STAGING через dbt на изолированных синтетических данных."""

import os
import subprocess
import tempfile
import unittest
from datetime import datetime, timezone
from uuid import uuid4

import clickhouse_connect


FIELDS = {
    "registrations": ("player_id", "registration_date", "registration_type_name", "country_code"),
    "deposits": ("id", "player_id", "deposit_date", "payment_provider_id", "amount_cur", "currency_code"),
    "withdrawals": ("id", "player_id", "withdrawal_date", "payment_provider_id", "amount_cur", "currency_code"),
    "bets": ("id", "player_id", "game_date", "bet_amount_cur", "win_amount_cur", "currency", "game_id"),
    "currency_rates": ("currency_date", "currency", "cur_to_usd_rate"),
    "games": ("game_id", "game_name", "provider_id"),
    "games_providers": ("provider_id", "provider_name"),
    "payment_providers": ("provider_id", "provider_name"),
}
AUDIT = ("batch_version", "batch_id", "source", "row_hash", "loaded_at")


def connect():
    return clickhouse_connect.get_client(
        host=os.environ["CLICKHOUSE_HOST"],
        port=int(os.environ["CLICKHOUSE_HTTP_PORT"]),
        username=os.environ["CLICKHOUSE_USER"],
        password=os.environ["CLICKHOUSE_PASSWORD"],
        settings={"async_insert": 0},
    )


class StagingIntegration(unittest.TestCase):
    def setUp(self):
        uid = uuid4().hex[:12]
        self.raw_db = f"test_{uid}_raw"
        self.core_db = f"test_{uid}_core"
        self.mart_db = f"test_{uid}_mart"
        self.client = connect()
        self.addCleanup(self.client.close)
        self.addCleanup(self.drop_database, self.raw_db)
        self.addCleanup(self.drop_database, self.core_db)
        self.addCleanup(self.drop_database, self.mart_db)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.client.command(f"CREATE DATABASE {self.raw_db}")
        self.client.command(f"CREATE DATABASE {self.core_db}")
        for source, fields in FIELDS.items():
            columns = ", ".join(f"{field} String" for field in fields)
            audit = (
                "batch_version UInt64, batch_id String, source String, "
                "row_hash String, loaded_at DateTime64(6, 'UTC')"
            )
            self.client.command(
                f"CREATE TABLE {self.raw_db}.current_{source} "
                f"({columns}, {audit}) ENGINE = MergeTree ORDER BY tuple()"
            )

    def drop_database(self, name):
        self.client.command(f"DROP DATABASE IF EXISTS {name} SYNC")

    def insert(self, source, rows):
        fields = FIELDS[source]
        data = []
        for number, row in enumerate(rows):
            self.assertEqual(len(row), len(fields))
            audit = (1, "test_batch", source, f"hash_{source}_{number}", datetime(2025, 1, 1, tzinfo=timezone.utc))
            data.append((*row, *audit))
        self.client.insert(
            f"{self.raw_db}.current_{source}",
            data,
            column_names=(*fields, *AUDIT),
        )

    def dbt(self, *args, expect_success=True):
        environment = os.environ.copy()
        environment.update(
            {
                "DBT_RAW_DATABASE": self.raw_db,
                "DBT_TARGET_SCHEMA": self.core_db,
                "DBT_PROFILES_DIR": "/opt/airflow/dbt",
                "DBT_TARGET_PATH": os.path.join(self.tmp.name, "target"),
                "DBT_LOG_PATH": os.path.join(self.tmp.name, "logs"),
            }
        )
        result = subprocess.run(
            [
                "/opt/dbt-venv/bin/dbt",
                *args,
                "--no-partial-parse",
                "--project-dir",
                "/opt/airflow/dbt",
                "--profiles-dir",
                "/opt/airflow/dbt",
            ],
            env=environment,
            text=True,
            capture_output=True,
        )
        output = result.stdout + result.stderr
        if expect_success:
            self.assertEqual(result.returncode, 0, output)
        else:
            self.assertNotEqual(result.returncode, 0, output)
        return output

    def query(self, sql):
        return self.client.query(sql).result_rows

    def scalar(self, sql):
        return self.query(sql)[0][0]

    def base_dictionaries(self, with_currency_usd=False):
        self.insert("games_providers", [("1", "Game Provider")])
        self.insert("games", [("1", "Game", "1")])
        self.insert("payment_providers", [("1", "Payment Provider"), ("2", "Second Provider")])
        if with_currency_usd:
            self.insert("currency_rates", [("2025-01-01", "USD", "1.0000")])

    def test_duplicate_identical_rate_variants_preserved(self):
        self.insert(
            "currency_rates",
            [("2025-01-01", "EUR", "1.1000"), ("2025-01-01", "EUR", "1.1000")],
        )
        output = self.dbt("build")
        self.assertIn("Completed successfully", output)
        self.assertEqual(self.scalar(f"SELECT count() FROM {self.core_db}.stg_currency_rates"), 2)
        self.assertEqual(
            self.query(
                f"SELECT currency_date, currency_code, toString(rate_to_usd), source_rate_date, rate_age_days, "
                f"is_fallback, status, valid_positive_values FROM {self.core_db}.stg_fx_rates_daily"
            ),
            [(datetime(2025, 1, 1).date(), "EUR", "1.1", datetime(2025, 1, 1).date(), 0, 0, "exact", 1)],
        )
        self.assertEqual(
            self.scalar(
                f"SELECT count() FROM {self.core_db}.stg_quality_issues "
                "WHERE reason_code = 'conflicting_currency_rate'"
            ),
            0,
        )

    def test_conflict_uses_previous_unambiguous_rate(self):
        self.insert(
            "currency_rates",
            [
                ("2025-02-15", "EUR", "1.0819"),
                ("2025-02-16", "EUR", "1.0770"),
                ("2025-02-16", "EUR", "1.0818"),
            ],
        )
        self.dbt("build")
        self.assertEqual(
            self.query(
                f"SELECT toString(rate_to_usd), source_rate_date, rate_age_days, is_fallback, status, "
                f"source_rows, valid_positive_values FROM {self.core_db}.stg_fx_rates_daily "
                "WHERE currency_date = '2025-02-16' AND currency_code = 'EUR'"
            ),
            [("1.0819", datetime(2025, 2, 15).date(), 1, 1, "fallback_conflict", 2, 2)],
        )
        issues = self.query(
            f"SELECT source, row_key, reason_code, severity, action FROM {self.core_db}.stg_quality_issues "
            "WHERE source = 'currency_rates'"
        )
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0][1], "2025-02-16|EUR")
        self.assertEqual(issues[0][2], "conflicting_currency_rate")

    def test_fallback_three_days_and_no_chain_fourth_day(self):
        self.base_dictionaries(with_currency_usd=False)
        self.insert("registrations", [("1", "2025-01-01", "standard", "US")])
        self.insert("currency_rates", [("2025-01-01", "EUR", "1.2500")])
        self.insert(
            "deposits",
            [
                ("1", "1", "2025-01-02", "1", "10.00", "USD"),
                ("2", "1", "2025-01-03", "1", "10.00", "USD"),
                ("3", "1", "2025-01-04", "1", "10.00", "USD"),
                ("4", "1", "2025-01-05", "1", "10.00", "USD"),
            ],
        )
        self.dbt("build")
        rows = self.query(
            f"SELECT toString(currency_date), status, toString(rate_to_usd), "
            f"toString(source_rate_date), toString(rate_age_days), is_fallback "
            f"FROM {self.core_db}.stg_fx_rates_daily WHERE currency_code = 'EUR' ORDER BY currency_date"
        )
        self.assertEqual(
            rows,
            [
                ("2025-01-01", "exact", "1.25", "2025-01-01", "0", 0),
                ("2025-01-02", "fallback_missing", "1.25", "2025-01-01", "1", 1),
                ("2025-01-03", "fallback_missing", "1.25", "2025-01-01", "2", 1),
                ("2025-01-04", "fallback_missing", "1.25", "2025-01-01", "3", 1),
                ("2025-01-05", "unresolved", None, None, None, 0),
            ],
        )
        usd = self.query(
            f"SELECT toString(currency_date), status, toString(rate_to_usd), toString(source_rate_date), "
            f"toString(rate_age_days), is_fallback FROM {self.core_db}.stg_fx_rates_daily "
            "WHERE currency_code = 'USD' ORDER BY currency_date"
        )
        self.assertEqual(len(usd), 5)
        self.assertTrue(all(row[1:] == ("usd", "1", row[0], "0", 0) for row in usd))
        self.assertEqual(self.query(f"SELECT count() FROM {self.core_db}.stg_deposits"), [(4,)])

    def test_future_rate_is_not_used_for_previous_day(self):
        self.base_dictionaries()
        self.insert("registrations", [("1", "2025-01-01", "standard", "US")])
        self.insert("deposits", [("1", "1", "2025-01-01", "1", "10.00", "USD")])
        self.insert("currency_rates", [("2025-01-03", "EUR", "1.2000")])
        self.dbt("build")
        rows = self.query(
            f"SELECT toString(currency_date), status, toString(rate_to_usd), toString(source_rate_date) "
            f"FROM {self.core_db}.stg_fx_rates_daily WHERE currency_code = 'EUR' ORDER BY currency_date"
        )
        self.assertEqual(
            rows,
            [
                ("2025-01-01", "unresolved", None, None),
                ("2025-01-02", "unresolved", None, None),
                ("2025-01-03", "exact", "1.2", "2025-01-03"),
            ],
        )

    def test_unresolved_rate_for_positive_operation_fails_coverage_test(self):
        self.base_dictionaries()
        self.insert("registrations", [("1", "2025-01-01", "standard", "US")])
        self.insert("currency_rates", [("2025-01-01", "EUR", "1.2500")])
        self.insert("deposits", [("1", "1", "2025-01-05", "1", "10.00", "EUR")])
        output = self.dbt("build", expect_success=False)
        self.assertIn("test_fx_event_coverage", output)
        self.assertIn("Got 1 result", output)
        self.assertEqual(
            self.scalar(
                f"SELECT count() FROM {self.core_db}.stg_fx_rates_daily "
                "WHERE currency_code = 'EUR' AND status = 'unresolved'"
            ),
            1,
        )

    def test_zero_bet_and_withdrawal_without_provider_flags(self):
        self.base_dictionaries()
        self.insert("registrations", [("1", "2025-01-01", "standard", "US")])
        self.insert("withdrawals", [("1", "1", "2025-01-01", "", "5.00", "USD")])
        self.insert("bets", [("1", "1", "2025-01-01", "0.00", "0.00", "USD", "1")])
        self.dbt("build")
        self.assertEqual(
            self.query(
                f"SELECT is_payment_provider_unknown, toString(payment_provider_id), is_valid_withdrawal "
                f"FROM {self.core_db}.stg_withdrawals"
            ),
            [(1, None, 1)],
        )
        self.assertEqual(
            self.query(
                f"SELECT is_game_activity, toString(game_activity_exclusion_reason), "
                f"is_bet_metric_eligible, bet_metric_exclusion_reason, toString(win_amount_cur), "
                f"toString(win_amount_validation_reason) FROM {self.core_db}.stg_bets"
            ),
            [(1, None, 0, "zero_bet", "0", None)],
        )
        issues = self.query(
            f"SELECT source, reason_code FROM {self.core_db}.stg_quality_issues ORDER BY source, reason_code"
        )
        self.assertEqual(
            issues,
            [("bets", "zero_bet"), ("withdrawals", "missing_payment_provider")],
        )
        self.assertEqual(self.query(f"SELECT count() FROM {self.core_db}.stg_withdrawals"), [(1,)])
        self.assertEqual(self.query(f"SELECT count() FROM {self.core_db}.stg_bets"), [(1,)])


if __name__ == "__main__":
    unittest.main(verbosity=2)
