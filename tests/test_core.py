"""Интеграционная приёмка CORE на ClickHouse с действующим загрузчиком и dbt."""

import csv
import shutil
import subprocess
import tempfile
import unittest
from collections import Counter
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import clickhouse_connect

from analytics_raw.loader import load
from analytics_raw.storage import Store


DATA = Path("/opt/airflow/data")
FILES = (
    "registrations",
    "deposits",
    "withdrawals",
    "bets",
    "currency_rates",
    "games",
    "games_providers",
    "payment_providers",
)
CORE_TABLES = (
    "dim_players",
    "dim_game_providers",
    "dim_games",
    "dim_payment_providers",
    "dim_currency_rates",
    "fct_deposits",
    "fct_withdrawals",
    "fct_bets",
    "fct_player_activity",
)


def connect():
    import os

    return clickhouse_connect.get_client(
        host=os.environ["CLICKHOUSE_HOST"],
        port=int(os.environ["CLICKHOUSE_HTTP_PORT"]),
        username=os.environ["CLICKHOUSE_USER"],
        password=os.environ["CLICKHOUSE_PASSWORD"],
        settings={"async_insert": 0},
    )


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.reader(file)
        header = next(reader)
        return header, list(reader)


def write_csv(path, header, rows):
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


class CoreIntegration(unittest.TestCase):
    def setUp(self):
        self.tmpdir = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.directory = self.tmpdir / "data"
        self.directory.mkdir()
        self.restore()
        self.client = connect()
        self.addCleanup(self.client.close)
        self.prefix = f"test_{uuid4().hex[:12]}_"
        self.store = Store(self.client, prefix=self.prefix)
        self.raw = self.store.raw
        self.meta = self.store.meta
        self.core = self.prefix + "core"
        self.extra_dbs = set()
        self.addCleanup(self.cleanup_databases)
        self.store.prepare()
        self.client.command(f"CREATE DATABASE {self.core}")
        self.baseline_loaded = False

    def cleanup_databases(self):
        mart_dbs = {self.mart_db(self.core)}
        for name in self.extra_dbs:
            mart_dbs.add(self.mart_db(name))
        for name in [*sorted(mart_dbs), self.core, *sorted(self.extra_dbs), self.raw, self.meta]:
            self.client.command(f"DROP DATABASE IF EXISTS {name} SYNC")

    @staticmethod
    def mart_db(core_schema):
        if core_schema.endswith("_core"):
            return core_schema[:-5] + "_mart"
        return core_schema + "_mart"

    def restore(self):
        for name in FILES:
            shutil.copyfile(DATA / f"{name}.csv", self.directory / f"{name}.csv")

    def load_snapshot(self, label):
        return load(self.store, self.directory, label)

    def dbt(self, *args, target_schema=None, expect_success=True):
        schema = target_schema or self.core
        workdir = tempfile.mkdtemp(dir=self.tmpdir)
        environment = {
            **__import__("os").environ,
            "DBT_RAW_DATABASE": self.raw,
            "DBT_TARGET_SCHEMA": schema,
            "DBT_PROFILES_DIR": "/opt/airflow/dbt",
            "DBT_TARGET_PATH": f"{workdir}/target",
            "DBT_LOG_PATH": f"{workdir}/logs",
        }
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

    def build(self, target_schema=None, expect_success=True):
        return self.dbt("build", target_schema=target_schema, expect_success=expect_success)

    def ensure_baseline(self):
        if not self.baseline_loaded:
            self.restore()
            self.load_snapshot("baseline")
            output = self.build(self.core)
            self.assertIn("Completed successfully", output)
            self.baseline_loaded = True

    def new_core_db(self, suffix):
        name = f"{self.prefix}{suffix}_core"
        self.client.command(f"CREATE DATABASE {name}")
        self.extra_dbs.add(name)
        return name

    def query(self, sql, parameters=None):
        return self.client.query(sql, parameters=parameters or {}).result_rows

    def scalar(self, sql, parameters=None):
        return self.query(sql, parameters)[0][0]

    def table_snapshot(self, schema):
        result = {}
        for table in CORE_TABLES:
            query = self.client.query(f"SELECT * FROM `{schema}`.`{table}`")
            result[table] = (
                tuple(query.column_names),
                Counter(tuple(row) for row in query.result_rows),
            )
        return result

    def assert_core_equal(self, left_schema, right_schema):
        left = self.table_snapshot(left_schema)
        right = self.table_snapshot(right_schema)
        for table in CORE_TABLES:
            self.assertEqual(left[table][0], right[table][0], table)
            self.assertEqual(left[table][1], right[table][1], table)

    def fact_map(self, schema, table, columns):
        rows = self.query(f"SELECT id, {', '.join(columns)} FROM `{schema}`.`{table}`")
        return {row[0]: row[1:] for row in rows}

    def now_micros(self):
        return int(self.scalar("SELECT toUnixTimestamp64Micro(now64(6))"))

    def insert_rows_since(self, table_fragment, since_micros):
        pattern = f"%insert into `{self.core}`.`{table_fragment}`%"
        self.client.command("SYSTEM FLUSH LOGS")
        value = self.scalar(
            """
            SELECT coalesce(sum(written_rows), 0)
            FROM system.query_log
            WHERE type = 'QueryFinish'
              AND query_kind = 'Insert'
              AND toUnixTimestamp64Micro(event_time_microseconds) >= {since:UInt64}
              AND query LIKE {pattern:String}
            """,
            {"since": int(since_micros), "pattern": pattern},
        )
        return int(value)

    def modify_csv(self, name, change):
        path = self.directory / f"{name}.csv"
        header, rows = read_csv(path)
        change(rows)
        write_csv(path, header, rows)

    def test_baseline_snapshot_controls(self):
        self.ensure_baseline()
        counts = {
            "dim_players": 1000,
            "dim_game_providers": 10,
            "dim_games": 50,
            "dim_payment_providers": 11,
            "dim_currency_rates": 1460,
            "fct_deposits": 2737,
            "fct_withdrawals": 1321,
            "fct_bets": 6017,
            "fct_player_activity": 6608,
        }
        for table, expected in counts.items():
            self.assertEqual(self.scalar(f"SELECT count() FROM `{self.core}`.`{table}`"), expected, table)

        self.assertEqual(
            self.query(
                f"SELECT payment_provider_key, payment_provider_id, provider_name, is_unknown "
                f"FROM `{self.core}`.dim_payment_providers WHERE is_unknown = 1"
            ),
            [(-1, None, "Unknown", 1)],
        )
        sums = self.query(
            f"""
            SELECT
                (SELECT toString(sum(amount_usd)) FROM `{self.core}`.fct_deposits WHERE is_successful_deposit = 1),
                (SELECT toString(sum(amount_usd)) FROM `{self.core}`.fct_withdrawals WHERE is_valid_withdrawal = 1),
                (SELECT toString(sum(bet_amount_usd)) FROM `{self.core}`.fct_bets WHERE is_bet_metric_eligible = 1),
                (SELECT toString(sum(win_amount_usd)) FROM `{self.core}`.fct_bets),
                (SELECT count() FROM `{self.core}`.fct_withdrawals WHERE payment_provider_key = -1),
                (SELECT toString(sum(amount_usd)) FROM `{self.core}`.fct_withdrawals WHERE payment_provider_key = -1)
            """
        )[0]
        self.assertEqual(
            sums,
            (
                "209073.026752",
                "126844.936005",
                "32939.030922",
                "27910.763853",
                15,
                "1224.916517",
            ),
        )
        activity = self.query(
            f"""
            SELECT
                sum(deposit_events), sum(withdrawal_events), sum(bet_events),
                sum(deposit_events) + sum(withdrawal_events) + sum(bet_events),
                count(), uniqExact(player_id),
                countIf(has_deposit = 1), countIf(has_withdrawal = 1), countIf(has_bet = 1)
            FROM `{self.core}`.fct_player_activity
            """
        )[0]
        self.assertEqual(activity, (2725, 1321, 6017, 10063, 6608, 425, 2725, 1321, 3814))
        self.assertEqual(
            self.query(
                f"SELECT deposit_events, withdrawal_events, bet_events, has_deposit, has_withdrawal, has_bet "
                f"FROM `{self.core}`.fct_player_activity WHERE player_id = 188 AND activity_date = '2025-06-19'"
            ),
            [(0, 0, 1, 0, 0, 1)],
        )
        unknown = self.query(
            f"SELECT payment_provider_id, payment_provider_key, is_payment_provider_unknown, is_valid_withdrawal "
            f"FROM `{self.core}`.fct_withdrawals WHERE payment_provider_key = -1"
        )
        self.assertEqual(len(unknown), 15)
        self.assertTrue(all(row == (None, -1, 1, 1) for row in unknown))

    def test_repeat_build_zero_logical_delta(self):
        self.ensure_baseline()
        before = self.table_snapshot(self.core)
        since = self.now_micros()
        output = self.build(self.core)
        self.assertIn("Completed successfully", output)
        self.assertEqual(before, self.table_snapshot(self.core))
        for table, count in (("fct_deposits", 2737), ("fct_withdrawals", 1321), ("fct_bets", 6017)):
            new_data_rows = self.insert_rows_since(f"{table}__dbt_new_data", since)
            self.assertEqual(new_data_rows, 0, table)
            legacy_copy_rows = self.insert_rows_since(f"{table}__dbt_tmp", since)
            self.assertEqual(legacy_copy_rows, count, table)

    def test_deposit_date_move_and_partial_resume(self):
        self.ensure_baseline()
        self.assertEqual(
            self.query(
                f"SELECT toString(event_date), amount_cur, rate_to_usd, toString(source_rate_date), amount_usd, "
                f"is_successful_deposit FROM `{self.core}`.fct_deposits WHERE id = 2699"
            ),
            [("2025-12-10", Decimal("6356.31"), Decimal("0.0122"), "2025-12-10", Decimal("77.546982"), 1)],
        )

        def move(rows):
            row = next(item for item in rows if item[0] == "2699")
            row[2] = "2025-11-30"

        self.modify_csv("deposits", move)
        self.load_snapshot("date_move")
        raw_log_before = self.scalar(f"SELECT count() FROM `{self.meta}`.load_log")

        # Имитируем прерывание после обновления одного факта: остальные факты и активность ещё старые.
        self.dbt("run", "--select", "fct_deposits")
        self.assertEqual(
            self.query(
                f"SELECT toString(event_date), amount_cur, rate_to_usd, toString(source_rate_date), amount_usd, "
                f"is_successful_deposit FROM `{self.core}`.fct_deposits WHERE id = 2699"
            ),
            [("2025-11-30", Decimal("6356.31"), Decimal("0.0121"), "2025-11-30", Decimal("76.911351"), 1)],
        )
        self.assertEqual(
            self.query(
                f"SELECT toString(activity_date) FROM `{self.core}`.fct_player_activity "
                "WHERE player_id = 359 AND activity_date IN ('2025-11-30', '2025-12-10') ORDER BY activity_date"
            ),
            [("2025-12-10",)],
        )

        # Повторный полный build с тем же RAW завершает расчёт без новых событий RAW.
        self.build(self.core)
        self.assertEqual(
            self.query(
                f"SELECT toString(activity_date), deposit_events, withdrawal_events, bet_events, has_deposit "
                f"FROM `{self.core}`.fct_player_activity WHERE player_id = 359 "
                "AND activity_date IN ('2025-11-30', '2025-12-10') ORDER BY activity_date"
            ),
            [("2025-11-30", 1, 0, 0, 1)],
        )
        self.assertEqual(self.scalar(f"SELECT count() FROM `{self.meta}`.load_log"), raw_log_before)

        clean = self.new_core_db("clean_date_move")
        self.build(clean)
        self.assert_core_equal(self.core, clean)

    def test_deposit_sign_change_and_restore(self):
        self.ensure_baseline()

        def negate(rows):
            row = next(item for item in rows if item[0] == "2699")
            row[4] = "-" + row[4] if not row[4].startswith("-") else row[4]

        self.modify_csv("deposits", negate)
        self.load_snapshot("negative_deposit")
        self.build(self.core)
        self.assertEqual(
            self.query(
                f"SELECT count(), amount_cur, amount_usd, is_successful_deposit, deposit_exclusion_reason "
                f"FROM `{self.core}`.fct_deposits WHERE id = 2699 GROUP BY amount_cur, amount_usd, "
                "is_successful_deposit, deposit_exclusion_reason"
            ),
            [(1, Decimal("-6356.31"), Decimal("-77.546982"), 0, "non_positive_deposit")],
        )
        self.assertEqual(
            self.scalar(f"SELECT count() FROM `{self.core}`.fct_deposits WHERE is_successful_deposit = 1"),
            2724,
        )
        self.assertEqual(
            self.scalar(
                f"SELECT sum(amount_usd) FROM `{self.core}`.fct_deposits WHERE is_successful_deposit = 1"
            ),
            Decimal("208995.479770"),
        )
        self.assertEqual(
            self.scalar(
                f"SELECT count() FROM `{self.core}`.fct_player_activity "
                "WHERE player_id = 359 AND activity_date = '2025-12-10'"
            ),
            0,
        )

        self.restore()
        self.load_snapshot("restore_deposit")
        self.build(self.core)
        self.assertEqual(
            self.query(
                f"SELECT amount_cur, amount_usd, is_successful_deposit, deposit_exclusion_reason "
                f"FROM `{self.core}`.fct_deposits WHERE id = 2699"
            ),
            [(Decimal("6356.31"), Decimal("77.546982"), 1, None)],
        )
        self.assertEqual(
            self.scalar(f"SELECT count() FROM `{self.core}`.fct_deposits WHERE is_successful_deposit = 1"),
            2725,
        )
        self.assertEqual(
            self.scalar(
                f"SELECT sum(amount_usd) FROM `{self.core}`.fct_deposits WHERE is_successful_deposit = 1"
            ),
            Decimal("209073.026752"),
        )
        self.assertEqual(
            self.query(
                f"SELECT deposit_events, has_deposit FROM `{self.core}`.fct_player_activity "
                "WHERE player_id = 359 AND activity_date = '2025-12-10'"
            ),
            [(1, 1)],
        )

    def test_rate_fix_recalculates_affected_operations(self):
        self.ensure_baseline()
        columns_dep = ("amount_cur", "amount_usd", "rate_to_usd", "source_rate_date", "rate_status")
        columns_bet = (
            "bet_amount_cur",
            "win_amount_cur",
            "bet_amount_usd",
            "win_amount_usd",
            "rate_to_usd",
            "source_rate_date",
            "rate_status",
        )
        before = {
            "deposits": self.fact_map(self.core, "fct_deposits", columns_dep),
            "withdrawals": self.fact_map(self.core, "fct_withdrawals", columns_dep),
            "bets": self.fact_map(self.core, "fct_bets", columns_bet),
        }

        def fix_rate(rows):
            matches = [row for row in rows if row[0] == "2025-02-15" and row[1] == "EUR"]
            self.assertEqual(len(matches), 1)
            matches[0][2] = "1.0919"

        self.modify_csv("currency_rates", fix_rate)
        self.load_snapshot("rate_fix")
        self.build(self.core)

        self.assertEqual(
            self.query(
                f"SELECT toString(currency_date), currency_code, toString(rate_to_usd), status, "
                f"toString(source_rate_date), rate_age_days FROM `{self.core}`.dim_currency_rates "
                "WHERE currency_code = 'EUR' AND currency_date IN ('2025-02-15', '2025-02-16') ORDER BY currency_date"
            ),
            [
                ("2025-02-15", "EUR", "1.0919", "exact", "2025-02-15", 0),
                ("2025-02-16", "EUR", "1.0919", "fallback_conflict", "2025-02-15", 1),
            ],
        )
        self.assertEqual(
            self.scalar(
                f"SELECT count() FROM `{self.core}`.stg_currency_rates "
                "WHERE currency_date = '2025-02-16' AND currency_code = 'EUR'"
            ),
            2,
        )

        expected = {
            "deposits": ("fct_deposits", (0,), Decimal("3.035800"), 3),
            "withdrawals": ("fct_withdrawals", (0,), Decimal("1.472600"), 2),
            "bets": ("fct_bets", (0, 1), Decimal("0.520600"), 12),
        }
        changed_ids = {}
        for name, (table, preserved_idx, expected_delta, expected_changed) in expected.items():
            after = self.fact_map(self.core, table, columns_bet if name == "bets" else columns_dep)
            self.assertEqual(set(before[name]), set(after), name)
            changed = []
            for key, old in before[name].items():
                new = after[key]
                for idx in preserved_idx:
                    self.assertEqual(old[idx], new[idx], (name, key, "source amount changed"))
                value_index = 2 if name == "bets" else 1
                if old[value_index] != new[value_index]:
                    changed.append(key)
            self.assertEqual(len(changed), expected_changed, name)
            changed_ids[name] = changed
            delta = sum(
                (after[key][2 if name == "bets" else 1] - before[name][key][2 if name == "bets" else 1]
                 for key in changed),
                Decimal("0"),
            )
            self.assertEqual(delta, expected_delta, name)
        changed_dates = self.query(
            f"SELECT DISTINCT toString(event_date) FROM `{self.core}`.fct_bets "
            f"WHERE id IN ({', '.join(str(int(key)) for key in changed_ids['bets'])}) ORDER BY event_date"
        )
        self.assertEqual([row[0] for row in changed_dates], ["2025-02-15", "2025-02-16"])

        before_repeat = self.table_snapshot(self.core)
        since = self.now_micros()
        self.build(self.core)
        self.assertEqual(before_repeat, self.table_snapshot(self.core))
        for table in ("fct_deposits", "fct_withdrawals", "fct_bets"):
            self.assertEqual(self.insert_rows_since(f"{table}__dbt_new_data", since), 0)

        clean = self.new_core_db("clean_rate_fix")
        self.build(clean)
        self.assert_core_equal(self.core, clean)

    def test_unknown_nonzero_provider_reference_fails_separately(self):
        self.ensure_baseline()

        def unknown_provider(rows):
            rows[0][3] = "999"

        self.modify_csv("withdrawals", unknown_provider)
        self.load_snapshot("unknown_nonzero_provider")
        output = self.build(self.core, expect_success=False)
        self.assertIn("test_core_fact_provider_keys", output)
        self.assertIn("relationships_fct_withdrawals_payment_provider_key", output)


if __name__ == "__main__":
    unittest.main(verbosity=2)
