"""Интеграционная приёмка six marts на ClickHouse и независимая сверка с Python."""

import csv
import os
import shutil
import subprocess
import tempfile
import unittest
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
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
MART_TABLES = (
    "mart_payments_by_country",
    "mart_payments_by_provider",
    "mart_bets_by_country",
    "mart_bets_by_provider",
    "mart_conversion_daily",
    "mart_retention_daily",
)
TOLERANCE = Decimal("0.000000000001")


def connect():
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


def parse_date(value):
    value = value.strip()
    return date.fromisoformat(value) if value else None


def parse_decimal(value):
    try:
        return Decimal(value.strip())
    except Exception:
        return None


def reference_marts(directory, data_through_override=None):
    """Независимый расчёт шести витрин из CSV на Python Decimal и точной медиане."""
    def load_rows(name):
        with (directory / f"{name}.csv").open(encoding="utf-8-sig", newline="") as file:
            return list(csv.DictReader(file))

    registrations = load_rows("registrations")
    deposits_raw = load_rows("deposits")
    withdrawals_raw = load_rows("withdrawals")
    bets_raw = load_rows("bets")
    rates_raw = load_rows("currency_rates")
    games_raw = load_rows("games")
    game_providers_raw = load_rows("games_providers")
    payment_providers_raw = load_rows("payment_providers")

    players = {}
    for row in registrations:
        player_id = int(row["player_id"].strip())
        reg_date = parse_date(row["registration_date"])
        players[player_id] = {
            "registration_date": reg_date,
            "country_code": row["country_code"].strip().upper() or None,
            "eligible": reg_date is not None,
        }

    game_providers = {int(row["provider_id"]): row["provider_name"].strip() for row in game_providers_raw}
    games = {int(row["game_id"]): int(row["provider_id"]) for row in games_raw}
    payment_providers = {
        int(row["provider_id"]): row["provider_name"].strip() for row in payment_providers_raw
    }
    payment_providers[-1] = "Unknown"

    valid_rates = defaultdict(set)
    all_rate_dates = set()
    rate_currencies = set()
    for row in rates_raw:
        day = parse_date(row["currency_date"])
        currency = row["currency"].strip().upper()
        if day:
            all_rate_dates.add(day)
        if currency:
            rate_currencies.add(currency)
        value = parse_decimal(row["cur_to_usd_rate"])
        if day and currency and value is not None and value > 0:
            valid_rates[(day, currency)].add(value)

    event_dates_for_bound = {"deposits": [], "withdrawals": [], "bets": []}
    all_dates_for_calendar = set(all_rate_dates)
    currencies = set(rate_currencies)

    deposits = []
    for row in deposits_raw:
        day = parse_date(row["deposit_date"])
        if day:
            event_dates_for_bound["deposits"].append(day)
            all_dates_for_calendar.add(day)
        currency = row["currency_code"].strip().upper()
        if currency:
            currencies.add(currency)
        player_id = int(row["player_id"].strip()) if row["player_id"].strip().isdigit() else None
        amount = parse_decimal(row["amount_cur"])
        provider_raw = row["payment_provider_id"].strip()
        provider_id = int(provider_raw) if provider_raw.isdigit() else None
        unknown = provider_raw == ""
        valid = (
            row["id"].strip().isdigit()
            and player_id in players
            and day is not None
            and currency
            and amount is not None
            and (unknown or provider_id is not None)
        )
        deposits.append(
            {
                "id": int(row["id"]) if row["id"].strip().isdigit() else None,
                "player_id": player_id,
                "date": day,
                "amount": amount,
                "currency": currency,
                "valid": valid,
                "successful": valid and amount > 0,
                "provider_key": -1 if unknown else provider_id,
            }
        )

    withdrawals = []
    for row in withdrawals_raw:
        day = parse_date(row["withdrawal_date"])
        if day:
            event_dates_for_bound["withdrawals"].append(day)
            all_dates_for_calendar.add(day)
        currency = row["currency_code"].strip().upper()
        if currency:
            currencies.add(currency)
        player_id = int(row["player_id"].strip()) if row["player_id"].strip().isdigit() else None
        amount = parse_decimal(row["amount_cur"])
        provider_raw = row["payment_provider_id"].strip()
        provider_id = int(provider_raw) if provider_raw.isdigit() else None
        unknown = provider_raw == ""
        valid = (
            row["id"].strip().isdigit()
            and player_id in players
            and day is not None
            and currency
            and amount is not None
            and amount > 0
            and (unknown or provider_id is not None)
        )
        withdrawals.append(
            {
                "id": int(row["id"]) if row["id"].strip().isdigit() else None,
                "player_id": player_id,
                "date": day,
                "amount": amount,
                "currency": currency,
                "valid": valid,
                "provider_key": -1 if unknown else provider_id,
            }
        )

    bets = []
    for row in bets_raw:
        day = parse_date(row["game_date"])
        if day:
            event_dates_for_bound["bets"].append(day)
            all_dates_for_calendar.add(day)
        currency = row["currency"].strip().upper()
        if currency:
            currencies.add(currency)
        player_id = int(row["player_id"].strip()) if row["player_id"].strip().isdigit() else None
        game_id = int(row["game_id"]) if row["game_id"].strip().isdigit() else None
        bet_amount = parse_decimal(row["bet_amount_cur"])
        win_amount = parse_decimal(row["win_amount_cur"])
        game_activity = (
            row["id"].strip().isdigit()
            and player_id in players
            and day is not None
            and game_id in games
            and currency
            and bet_amount is not None
            and win_amount is not None
            and bet_amount >= 0
        )
        bets.append(
            {
                "id": int(row["id"]) if row["id"].strip().isdigit() else None,
                "player_id": player_id,
                "date": day,
                "currency": currency,
                "bet_amount": bet_amount,
                "win_amount": win_amount,
                "game_id": game_id,
                "game_activity": game_activity,
                "eligible": game_activity and bet_amount > 0,
            }
        )

    rate_cache = {}

    def resolve_rate(day, currency):
        if day is None or not currency:
            return None, None, None, None, None
        key = (day, currency)
        if key in rate_cache:
            return rate_cache[key]
        if currency == "USD":
            result = (Decimal("1.0000"), day, 0, False, "usd")
        else:
            values = valid_rates.get((day, currency), set())
            if len(values) == 1:
                result = (next(iter(values)), day, 0, False, "exact")
            else:
                reason = "fallback_conflict" if len(values) > 1 else "fallback_missing"
                result = (None, None, None, False, "unresolved")
                for shift in (1, 2, 3):
                    previous = day - timedelta(days=shift)
                    previous_values = valid_rates.get((previous, currency), set())
                    if len(previous_values) == 1:
                        result = (next(iter(previous_values)), previous, shift, True, reason)
                        break
        rate_cache[key] = result
        return result

    month_start = lambda day: day.replace(day=1)

    payments_country = {}
    payments_provider = {}

    def ensure_payment_country(key):
        if key not in payments_country:
            payments_country[key] = {
                "deposit_count": 0,
                "deposit_sum_usd": Decimal(0),
                "withdrawal_count": 0,
                "withdrawal_sum_usd": Decimal(0),
            }
        return payments_country[key]

    def ensure_payment_provider(key, name):
        if key not in payments_provider:
            payments_provider[key] = {
                "payment_provider_name": name,
                "deposit_count": 0,
                "deposit_sum_usd": Decimal(0),
                "withdrawal_count": 0,
                "withdrawal_sum_usd": Decimal(0),
            }
        return payments_provider[key]

    for row in deposits:
        if not row["successful"] or row["player_id"] not in players:
            continue
        rate = resolve_rate(row["date"], row["currency"])[0]
        if rate is None:
            continue
        amount_usd = row["amount"] * rate
        month = month_start(row["date"])
        country = players[row["player_id"]]["country_code"]
        entry = ensure_payment_country((month, country))
        entry["deposit_count"] += 1
        entry["deposit_sum_usd"] += amount_usd
        provider_key = row["provider_key"]
        entry_p = ensure_payment_provider((month, provider_key), payment_providers.get(provider_key))
        entry_p["deposit_count"] += 1
        entry_p["deposit_sum_usd"] += amount_usd

    for row in withdrawals:
        if not row["valid"] or row["player_id"] not in players:
            continue
        rate = resolve_rate(row["date"], row["currency"])[0]
        if rate is None:
            continue
        amount_usd = row["amount"] * rate
        month = month_start(row["date"])
        country = players[row["player_id"]]["country_code"]
        entry = ensure_payment_country((month, country))
        entry["withdrawal_count"] += 1
        entry["withdrawal_sum_usd"] += amount_usd
        provider_key = row["provider_key"]
        entry_p = ensure_payment_provider((month, provider_key), payment_providers.get(provider_key))
        entry_p["withdrawal_count"] += 1
        entry_p["withdrawal_sum_usd"] += amount_usd

    bet_values_country = defaultdict(list)
    bet_values_provider = defaultdict(list)
    bet_provider_names = {}
    for row in bets:
        if not row["eligible"] or row["player_id"] not in players:
            continue
        rate = resolve_rate(row["date"], row["currency"])[0]
        if rate is None:
            continue
        amount_usd = row["bet_amount"] * rate
        month = month_start(row["date"])
        country = players[row["player_id"]]["country_code"]
        bet_values_country[(month, country)].append(amount_usd)
        provider_id = games[row["game_id"]]
        bet_values_provider[(month, provider_id)].append(amount_usd)
        bet_provider_names[provider_id] = game_providers.get(provider_id)

    def bet_statistics(values):
        ordered = sorted(values)
        count = len(ordered)
        total = sum(ordered, Decimal(0))
        average = total / Decimal(count)
        if count % 2 == 1:
            median = ordered[count // 2]
        else:
            median = (ordered[count // 2 - 1] + ordered[count // 2]) / Decimal(2)
        return count, total, average, median

    bets_country = {}
    for (month, country), values in bet_values_country.items():
        count, total, average, median = bet_statistics(values)
        bets_country[(month, country)] = {
            "bet_count": count,
            "bet_sum_usd": total,
            "bet_avg_usd": average,
            "bet_median_usd": median,
        }
    bets_provider = {}
    for (month, provider_id), values in bet_values_provider.items():
        count, total, average, median = bet_statistics(values)
        bets_provider[(month, provider_id)] = {
            "game_provider_name": bet_provider_names.get(provider_id),
            "bet_count": count,
            "bet_sum_usd": total,
            "bet_avg_usd": average,
            "bet_median_usd": median,
        }

    first_deposit = {}
    for row in deposits:
        if not row["successful"]:
            continue
        player = players.get(row["player_id"])
        if player is None or player["registration_date"] is None:
            continue
        if row["date"] < player["registration_date"]:
            continue
        current = first_deposit.get(row["player_id"])
        if current is None or row["date"] < current:
            first_deposit[row["player_id"]] = row["date"]

    last_bet = {}
    for row in bets:
        if not row["game_activity"]:
            continue
        current = last_bet.get(row["player_id"])
        if current is None or row["date"] > current:
            last_bet[row["player_id"]] = row["date"]

    cohorts = defaultdict(list)
    for player_id, player in players.items():
        if player["eligible"]:
            cohorts[player["registration_date"]].append(player_id)

    conversion = {}
    for registration_date, player_ids in cohorts.items():
        registrations_count = len(player_ids)
        depositors = 0
        depositors_with_bet = 0
        for player_id in player_ids:
            first = first_deposit.get(player_id)
            if first is None:
                continue
            depositors += 1
            last = last_bet.get(player_id)
            if last is not None and last >= first:
                depositors_with_bet += 1
        cr_reg = (
            Decimal(depositors) / Decimal(registrations_count) if registrations_count > 0 else None
        )
        cr_dep = Decimal(depositors_with_bet) / Decimal(depositors) if depositors > 0 else None
        conversion[registration_date] = {
            "registrations": registrations_count,
            "depositors": depositors,
            "depositors_with_bet": depositors_with_bet,
            "cr_reg_to_dep": cr_reg,
            "cr_dep_to_bet": cr_dep,
        }

    activity = set()
    for row in deposits:
        if row["successful"]:
            activity.add((row["player_id"], row["date"]))
    for row in withdrawals:
        if row["valid"]:
            activity.add((row["player_id"], row["date"]))
    for row in bets:
        if row["game_activity"]:
            activity.add((row["player_id"], row["date"]))

    if data_through_override is not None:
        data_through = data_through_override
    else:
        stream_max = {}
        for name, dates in event_dates_for_bound.items():
            stream_max[name] = max(dates) if dates else None
        if any(value is None for value in stream_max.values()):
            data_through = None
        else:
            data_through = min(stream_max.values())

    retention = {}
    for registration_date, player_ids in cohorts.items():
        target = registration_date + timedelta(days=7)
        mature = data_through is not None and target <= data_through
        retained = sum(1 for player_id in player_ids if (player_id, target) in activity) if mature else None
        retention_value = (
            Decimal(retained) / Decimal(len(player_ids)) if mature and player_ids else None
        )
        retention[registration_date] = {
            "registrations": len(player_ids),
            "data_through": data_through,
            "is_mature_d7": int(mature),
            "retained_d7": retained,
            "retention_d7": retention_value,
        }

    return {
        "mart_payments_by_country": payments_country,
        "mart_payments_by_provider": payments_provider,
        "mart_bets_by_country": bets_country,
        "mart_bets_by_provider": bets_provider,
        "mart_conversion_daily": conversion,
        "mart_retention_daily": retention,
    }


class MartIntegration(unittest.TestCase):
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
        self.mart = self.mart_schema(self.core)
        self.extra_cores = set()
        self.addCleanup(self.cleanup_databases)
        self.store.prepare()
        self.client.command(f"CREATE DATABASE {self.core}")
        self.baseline_loaded = False

    @staticmethod
    def mart_schema(core_schema):
        if core_schema.endswith("_core"):
            return core_schema[:-5] + "_mart"
        return core_schema + "_mart"

    def cleanup_databases(self):
        databases = {self.raw, self.meta, self.core, self.mart}
        for core_db in self.extra_cores:
            databases.add(core_db)
            databases.add(self.mart_schema(core_db))
        for name in sorted(databases):
            self.client.command(f"DROP DATABASE IF EXISTS {name} SYNC")

    def restore(self):
        for name in FILES:
            shutil.copyfile(DATA / f"{name}.csv", self.directory / f"{name}.csv")

    def load_snapshot(self, label):
        return load(self.store, self.directory, label)

    def dbt(self, *args, target_schema=None, vars=None, expect_success=True, raw_schema=None):
        schema = target_schema or self.core
        workdir = tempfile.mkdtemp(dir=self.tmpdir)
        environment = os.environ.copy()
        environment.update(
            {
                "DBT_RAW_DATABASE": raw_schema or self.raw,
                "DBT_TARGET_SCHEMA": schema,
                "DBT_PROFILES_DIR": "/opt/airflow/dbt",
                "DBT_TARGET_PATH": f"{workdir}/target",
                "DBT_LOG_PATH": f"{workdir}/logs",
            }
        )
        command = [
            "/opt/dbt-venv/bin/dbt",
            *args,
            "--no-partial-parse",
            "--project-dir",
            "/opt/airflow/dbt",
            "--profiles-dir",
            "/opt/airflow/dbt",
        ]
        if vars:
            import json

            command.extend(["--vars", json.dumps(vars)])
        result = subprocess.run(command, env=environment, text=True, capture_output=True)
        output = result.stdout + result.stderr
        if expect_success:
            self.assertEqual(result.returncode, 0, output)
        else:
            self.assertNotEqual(result.returncode, 0, output)
        return output

    def build(self, target_schema=None, vars=None, expect_success=True):
        return self.dbt("build", target_schema=target_schema, vars=vars, expect_success=expect_success)

    def ensure_baseline(self):
        if not self.baseline_loaded:
            self.restore()
            self.load_snapshot("baseline")
            self.build(self.core)
            self.baseline_loaded = True

    def new_core_db(self, suffix):
        name = f"{self.prefix}{suffix}_core"
        self.client.command(f"CREATE DATABASE {name}")
        self.extra_cores.add(name)
        return name

    def query(self, sql, parameters=None):
        return self.client.query(sql, parameters=parameters or {}).result_rows

    def scalar(self, sql, parameters=None):
        return self.query(sql, parameters)[0][0]

    def table_snapshot(self, schema, tables=MART_TABLES):
        result = {}
        for table in tables:
            query = self.client.query(f"SELECT * FROM `{schema}`.`{table}`")
            result[table] = (
                tuple(query.column_names),
                Counter(tuple(row) for row in query.result_rows),
            )
        return result

    def assert_tables_equal(self, left_schema, right_schema):
        left = self.table_snapshot(left_schema)
        right = self.table_snapshot(right_schema)
        for table in MART_TABLES:
            self.assertEqual(left[table][0], right[table][0], table)
            self.assertEqual(left[table][1], right[table][1], table)

    def read_mart_rows(self, schema, table, columns):
        rows = self.query(f"SELECT {', '.join(columns)} FROM `{schema}`.`{table}`")
        return [dict(zip(columns, row)) for row in rows]

    def compare_with_reference(self, schema, reference):
        keys = {
            "mart_payments_by_country": ("month", "country_code"),
            "mart_payments_by_provider": ("month", "payment_provider_key"),
            "mart_bets_by_country": ("month", "country_code"),
            "mart_bets_by_provider": ("month", "game_provider_id"),
            "mart_conversion_daily": ("registration_date",),
            "mart_retention_daily": ("registration_date",),
        }
        approximate = {"bet_avg_usd", "cr_reg_to_dep", "cr_dep_to_bet", "retention_d7"}
        checked = 0
        for table, key_fields in keys.items():
            expected = reference[table]
            fields = tuple(next(iter(expected.values()), {}))
            actual = {}
            duplicates = set()
            for row in self.read_mart_rows(schema, table, [*key_fields, *fields]):
                key = tuple(row[column] for column in key_fields)
                key = key if len(key) > 1 else key[0]
                if key in actual:
                    duplicates.add(key)
                actual[key] = row
            self.assertFalse(duplicates, (table, "дубли", duplicates))
            self.assertFalse(expected.keys() - actual.keys(), (table, "пропущенные ключи", expected.keys() - actual.keys()))
            self.assertFalse(actual.keys() - expected.keys(), (table, "лишние ключи", actual.keys() - expected.keys()))
            for key, row in expected.items():
                for field, value in row.items():
                    received = actual[key][field]
                    label = (table, key, field, value, received)
                    if field in approximate and value is not None and received is not None:
                        self.assertLessEqual(abs(received - value), TOLERANCE, label)
                    else:
                        self.assertEqual(received, value, label)
                    checked += 1
        return checked

    def test_baseline_independent_reference(self):
        self.ensure_baseline()
        tables = self.client.query(
            f"SELECT name, engine FROM system.tables WHERE database = '{self.mart}' ORDER BY name"
        ).result_rows
        self.assertEqual([row[0] for row in tables], sorted(MART_TABLES))
        self.assertTrue(all(row[1] == "MergeTree" for row in tables))
        expected_counts = {
            "mart_payments_by_country": 72,
            "mart_payments_by_provider": 127,
            "mart_bets_by_country": 72,
            "mart_bets_by_provider": 120,
            "mart_conversion_daily": 309,
            "mart_retention_daily": 309,
        }
        for table, expected in expected_counts.items():
            self.assertEqual(self.scalar(f"SELECT count() FROM `{self.mart}`.`{table}`"), expected, table)
        self.assertEqual(sum(expected_counts.values()), 1009)
        self.assertEqual(self.compare_with_reference(self.mart, reference_marts(self.directory)), 4901)

        summary = self.query(
            f"""
            SELECT
                (SELECT sum(deposit_count) FROM `{self.mart}`.mart_payments_by_country),
                (SELECT toString(sum(deposit_sum_usd)) FROM `{self.mart}`.mart_payments_by_country),
                (SELECT sum(withdrawal_count) FROM `{self.mart}`.mart_payments_by_country),
                (SELECT toString(sum(withdrawal_sum_usd)) FROM `{self.mart}`.mart_payments_by_country),
                (SELECT count() FROM `{self.mart}`.mart_payments_by_provider WHERE deposit_count > 0 AND withdrawal_count = 0),
                (SELECT count() FROM `{self.mart}`.mart_payments_by_provider WHERE deposit_count = 0 AND withdrawal_count > 0),
                (SELECT sum(bet_count) FROM `{self.mart}`.mart_bets_by_country),
                (SELECT toString(sum(bet_sum_usd)) FROM `{self.mart}`.mart_bets_by_country),
                (SELECT sum(bet_count) FROM `{self.mart}`.mart_bets_by_provider),
                (SELECT toString(sum(bet_sum_usd)) FROM `{self.mart}`.mart_bets_by_provider)
            """
        )[0]
        self.assertEqual(
            summary,
            (2725, "209073.026752", 1321, "126844.936005", 4, 7, 6012, "32939.030922", 6012, "32939.030922"),
        )
        funnel = self.query(
            f"SELECT sum(registrations), sum(depositors), sum(depositors_with_bet), countIf(cr_dep_to_bet IS NULL) "
            f"FROM `{self.mart}`.mart_conversion_daily"
        )[0]
        self.assertEqual(funnel, (997, 399, 359, 74))
        retention = self.query(
            f"SELECT count(), countIf(is_mature_d7 = 1), sum(retained_d7), countIf(is_mature_d7 = 1 AND retained_d7 = 0), "
            f"uniqExact(toString(data_through)) FROM `{self.mart}`.mart_retention_daily"
        )[0]
        self.assertEqual(retention, (309, 309, 181, 168, 1))

        self.assertEqual(
            self.query(
                f"SELECT bet_count, toString(bet_sum_usd), toString(bet_avg_usd), toString(bet_median_usd) "
                f"FROM `{self.mart}`.mart_bets_by_country WHERE month = '2025-01-01' AND country_code = 'DE'"
            ),
            [(6, "27.962243", "4.660373833333333333", "4.7482375")],
        )
        self.assertEqual(
            self.query(
                f"SELECT deposit_count, toString(deposit_sum_usd), withdrawal_count, toString(withdrawal_sum_usd) "
                f"FROM `{self.mart}`.mart_payments_by_country WHERE month = '2025-01-01' AND country_code = 'DE'"
            ),
            [(14, "984.40771", 1, "22.357632")],
        )
        self.assertEqual(
            self.query(
                f"SELECT deposit_count, toString(deposit_sum_usd), withdrawal_count "
                f"FROM `{self.mart}`.mart_payments_by_provider "
                "WHERE month = '2025-01-01' AND payment_provider_key = 2"
            ),
            [(27, "1294.404943", 0)],
        )
        self.assertEqual(
            self.query(
                f"SELECT payment_provider_name, deposit_count, withdrawal_count, toString(withdrawal_sum_usd) "
                f"FROM `{self.mart}`.mart_payments_by_provider "
                "WHERE month = '2025-02-01' AND payment_provider_key = -1"
            ),
            [("Unknown", 0, 3, "171.431802")],
        )
        self.assertEqual(
            self.query(
                f"SELECT sum(deposit_count), sum(withdrawal_count), toString(sum(withdrawal_sum_usd)) "
                f"FROM `{self.mart}`.mart_payments_by_provider WHERE payment_provider_key = -1"
            ),
            [(0, 15, "1224.916517")],
        )
        self.assertEqual(
            self.query(
                f"SELECT registrations, depositors, toString(cr_reg_to_dep), toString(cr_dep_to_bet) "
                f"FROM `{self.mart}`.mart_conversion_daily WHERE registration_date = '2025-01-01'"
            ),
            [(2, 0, "0", None)],
        )
        self.assertEqual(
            self.query(
                f"SELECT retained_d7, is_mature_d7, toString(retention_d7) "
                f"FROM `{self.mart}`.mart_retention_daily WHERE registration_date = '2025-01-01'"
            ),
            [(0, 1, "0")],
        )
        self.assertEqual(
            self.query(
                f"SELECT registrations, depositors, depositors_with_bet, toString(cr_dep_to_bet) "
                f"FROM `{self.mart}`.mart_conversion_daily WHERE registration_date = '2025-04-23'"
            ),
            [(4, 3, 3, "1")],
        )
        self.assertEqual(
            self.query(
                f"SELECT retained_d7, is_mature_d7, toString(retention_d7) "
                f"FROM `{self.mart}`.mart_retention_daily WHERE registration_date = '2025-04-23'"
            ),
            [(3, 1, "0.75")],
        )

    def restrict_snapshot(self, cutoff):
        """Ограничить копии источников датой снимка включительно, сохранив пустые даты."""
        for name in FILES:
            header, rows = read_csv(DATA / f"{name}.csv")
            date_columns = [index for index, field in enumerate(header) if field.endswith("_date")]
            if date_columns:
                rows = [
                    row
                    for row in rows
                    if all(not row[index].strip() or row[index].strip() <= cutoff for index in date_columns)
                ]
            write_csv(self.directory / f"{name}.csv", header, rows)

    def write_synthetic_snapshot(self, rows_by_source):
        """Собрать синтетический снимок с исходными заголовками всех восьми CSV."""
        for name in FILES:
            header, _ = read_csv(DATA / f"{name}.csv")
            write_csv(self.directory / f"{name}.csv", header, rows_by_source.get(name, []))

    def test_data_through_parameter_and_validation(self):
        self.ensure_baseline()
        other_tables = [table for table in MART_TABLES if table != "mart_retention_daily"]
        other_before = self.table_snapshot(self.mart, other_tables)

        summary_sql = (
            f"SELECT count(), countIf(is_mature_d7 = 1), countIf(retained_d7 = 0), "
            f"uniqExact(toString(data_through)) FROM `{self.mart}`.mart_retention_daily"
        )
        row_sql = (
            f"SELECT data_through, is_mature_d7, retained_d7, toString(retention_d7) "
            f"FROM `{self.mart}`.mart_retention_daily WHERE registration_date = '2025-11-30'"
        )
        self.assertEqual(self.query(summary_sql), [(309, 309, 168, 1)])
        self.assertEqual(
            self.query(f"SELECT DISTINCT data_through FROM `{self.mart}`.mart_retention_daily"),
            [(date(2025, 12, 29),)],
        )
        self.assertEqual(
            self.query(row_sql),
            [(date(2025, 12, 29), 1, 0, "0")],
        )

        self.build(vars={"data_through": "2025-12-06"})
        self.assertEqual(
            self.query(
                f"SELECT count(), countIf(is_mature_d7 = 1), countIf(is_mature_d7 = 0 AND retained_d7 IS NULL AND retention_d7 IS NULL) "
                f"FROM `{self.mart}`.mart_retention_daily"
            ),
            [(309, 308, 1)],
        )
        self.assertEqual(self.query(row_sql), [(date(2025, 12, 6), 0, None, None)])
        self.assertEqual(self.table_snapshot(self.mart, other_tables), other_before)

        self.build(vars={"data_through": "2025-12-07"})
        self.assertEqual(
            self.query(
                f"SELECT count(), countIf(is_mature_d7 = 1), countIf(is_mature_d7 = 1 AND retained_d7 = 0) "
                f"FROM `{self.mart}`.mart_retention_daily"
            ),
            [(309, 309, 168)],
        )
        self.assertEqual(self.query(row_sql), [(date(2025, 12, 7), 1, 0, "0")])
        self.assertEqual(self.table_snapshot(self.mart, other_tables), other_before)

        before_invalid = self.table_snapshot(self.mart, ["mart_retention_daily"])
        for invalid in ("2025-02-30", "2025-13-01", "2025-1-01", "06.12.2025", "2025-12-06T00:00:00", ""):
            output = self.build(vars={"data_through": invalid}, expect_success=False)
            self.assertIn("Error", output, invalid)
            self.assertEqual(self.table_snapshot(self.mart, ["mart_retention_daily"]), before_invalid, invalid)
        self.build(vars={"data_through": 20251206}, expect_success=False)

        self.build()
        self.assertEqual(self.query(summary_sql), [(309, 309, 168, 1)])
        self.assertEqual(
            self.query(f"SELECT DISTINCT data_through FROM `{self.mart}`.mart_retention_daily"),
            [(date(2025, 12, 29),)],
        )
        self.assertEqual(self.table_snapshot(self.mart, other_tables), other_before)

    def test_daily_snapshots_cohort_changes_and_repeat(self):
        expected = {
            "2025-12-09": (5, 1, 0),
            "2025-12-10": (5, 2, 0),
            "2025-12-11": (5, 2, 1),
        }
        versions = []
        for index, (cutoff, counts) in enumerate(expected.items()):
            self.restrict_snapshot(cutoff)
            versions.append(self.load_snapshot(f"cohort_snapshot_{index}"))
            self.build()
            row = self.query(
                f"SELECT registrations, depositors, depositors_with_bet "
                f"FROM `{self.mart}`.mart_conversion_daily WHERE registration_date = '2025-11-19'"
            )
            self.assertEqual(row, [counts], cutoff)
            self.compare_with_reference(self.mart, reference_marts(self.directory))

        last_snapshot = self.table_snapshot(self.mart)
        repeated_version = self.load_snapshot("cohort_snapshot_repeat")
        self.assertEqual(repeated_version, versions[-1])
        self.build()
        self.assertEqual(self.table_snapshot(self.mart), last_snapshot)
        self.assertEqual(
            self.query(
                f"SELECT registrations, depositors, depositors_with_bet "
                f"FROM `{self.mart}`.mart_conversion_daily WHERE registration_date = '2025-11-19'"
            ),
            [(5, 2, 1)],
        )

    def test_deposit_date_move_and_full_rebuild_parity(self):
        for cutoff in ("2025-12-09", "2025-12-10", "2025-12-11"):
            self.restrict_snapshot(cutoff)
            self.load_snapshot(f"sequence_{cutoff}")
            self.build()
        self.ensure_baseline()
        self.assertEqual(
            self.query(
                f"SELECT toString(event_date), toString(amount_usd) FROM `{self.core}`.fct_deposits WHERE id = 2699"
            ),
            [("2025-12-10", "77.546982")],
        )
        country = self.scalar(
            f"SELECT p.country_code FROM `{self.core}`.dim_players AS p "
            f"INNER JOIN `{self.core}`.fct_deposits AS d ON d.player_id = p.player_id WHERE d.id = 2699"
        )
        provider_key = self.scalar(
            f"SELECT payment_provider_key FROM `{self.core}`.fct_deposits WHERE id = 2699"
        )

        def payment_row(table, month, is_country):
            if is_country:
                predicate = "country_code = {value:String}"
                value = country
            else:
                predicate = "payment_provider_key = {value:Int64}"
                value = int(provider_key)
            rows = self.query(
                f"SELECT deposit_count, toString(deposit_sum_usd), withdrawal_count, toString(withdrawal_sum_usd) "
                f"FROM `{self.mart}`.`{table}` "
                f"WHERE month = toDate({{month:String}}) AND {predicate}",
                {"month": month, "value": value},
            )
            self.assertEqual(len(rows), 1, (table, month, value))
            count, deposit_sum, withdrawal_count, withdrawal_sum = rows[0]
            return count, Decimal(deposit_sum), withdrawal_count, Decimal(withdrawal_sum)

        cuts = (
            ("mart_payments_by_country", True),
            ("mart_payments_by_provider", False),
        )
        baseline = {}
        for table, is_country in cuts:
            for month in ("2025-11-01", "2025-12-01"):
                baseline[table, month] = payment_row(table, month, is_country)

        def move_deposit(rows):
            row = next(item for item in rows if item[0] == "2699")
            row[2] = "2025-11-30"

        self.modify_or_rewrite("deposits", move_deposit)
        self.load_snapshot("date_move")
        self.build()
        self.assertEqual(
            self.query(
                f"SELECT toString(event_date), toString(amount_usd) FROM `{self.core}`.fct_deposits WHERE id = 2699"
            ),
            [("2025-11-30", "76.911351")],
        )
        for table, is_country in cuts:
            nov_before = baseline[table, "2025-11-01"]
            dec_before = baseline[table, "2025-12-01"]
            self.assertEqual(
                payment_row(table, "2025-11-01", is_country),
                (
                    nov_before[0] + 1,
                    nov_before[1] + Decimal("76.911351"),
                    nov_before[2],
                    nov_before[3],
                ),
                (table, "november"),
            )
            self.assertEqual(
                payment_row(table, "2025-12-01", is_country),
                (
                    dec_before[0] - 1,
                    dec_before[1] - Decimal("77.546982"),
                    dec_before[2],
                    dec_before[3],
                ),
                (table, "december"),
            )

        self.assertEqual(self.scalar(
            f"SELECT count() FROM `{self.raw}`.deposits WHERE id = '2699'"
        ), 2)
        for table, _ in cuts:
            self.assertEqual(self.query(
                f"SELECT sum(deposit_count), sum(deposit_sum_usd), "
                "sumIf(deposit_count, month = '2025-11-01'), "
                "sumIf(deposit_count, month = '2025-12-01') "
                f"FROM `{self.mart}`.`{table}`"
            ), [(2725, Decimal("209072.391121"), 179, 70)])

        self.compare_with_reference(self.mart, reference_marts(self.directory))
        clean = self.new_core_db("clean_date_move")
        clean_store = Store(self.client, prefix=f"test_{uuid4().hex[:12]}_")
        for database in (clean_store.meta, clean_store.raw):
            self.addCleanup(self.client.command, f"DROP DATABASE IF EXISTS {database} SYNC")
        clean_store.prepare()
        load(clean_store, self.directory, "clean_date_move")
        self.dbt("build", target_schema=clean, raw_schema=clean_store.raw)
        clean_mart = self.mart_schema(clean)
        self.assert_tables_equal(self.mart, clean_mart)
        for table in MART_TABLES:
            left = self.scalar(f"SELECT count() FROM `{self.mart}`.`{table}`")
            right = self.scalar(f"SELECT count() FROM `{clean_mart}`.`{table}`")
            self.assertEqual(left, right, table)

    def modify_or_rewrite(self, name, change):
        header, rows = read_csv(self.directory / f"{name}.csv")
        change(rows)
        write_csv(self.directory / f"{name}.csv", header, rows)

    def test_synthetic_cohort_activity_and_zero_bet_cases(self):
        self.write_synthetic_snapshot(
            {
                "registrations": [
                    ("101", "2025-01-01", "standard", "US"),
                    ("102", "2025-01-01", "standard", "US"),
                    ("103", "2025-01-01", "standard", "US"),
                    ("104", "2025-01-01", "standard", "US"),
                    ("105", "2025-01-01", "standard", "US"),
                    ("106", "2025-01-01", "standard", "US"),
                    ("107", "2025-01-01", "standard", "US"),
                ],
                "deposits": [
                    ("1", "101", "2025-01-01", "1", "10.00", "USD"),
                    ("2", "102", "2025-01-03", "1", "20.00", "USD"),
                    ("3", "103", "2025-01-02", "2", "30.00", "USD"),
                    ("4", "105", "2025-01-02", "1", "40.00", "USD"),
                    ("5", "105", "2025-01-08", "1", "5.00", "USD"),
                    ("6", "106", "2025-01-02", "2", "60.00", "USD"),
                    ("7", "107", "2025-01-02", "2", "70.00", "USD"),
                ],
                "withdrawals": [
                    ("1", "105", "2025-01-08", "", "7.00", "USD"),
                ],
                "bets": [
                    ("1", "101", "2025-01-01", "4.00", "0.00", "USD", "1"),
                    ("2", "102", "2025-01-02", "2.00", "0.00", "USD", "1"),
                    ("3", "102", "2025-01-04", "6.00", "0.00", "USD", "1"),
                    ("4", "103", "2025-01-01", "8.00", "0.00", "USD", "2"),
                    ("5", "104", "2025-01-02", "1.00", "0.00", "USD", "1"),
                    ("6", "104", "2025-01-08", "3.00", "0.00", "USD", "1"),
                    ("7", "105", "2025-01-08", "1.50", "0.00", "USD", "1"),
                    ("8", "105", "2025-01-08", "2.50", "0.00", "USD", "1"),
                    ("9", "106", "2025-01-07", "2.50", "0.00", "USD", "2"),
                    ("10", "106", "2025-01-09", "3.50", "0.00", "USD", "2"),
                    ("11", "107", "2025-01-03", "0.00", "0.00", "USD", "1"),
                    ("12", "107", "2025-01-08", "0.00", "0.00", "USD", "1"),
                ],
                "games_providers": [("1", "GP One"), ("2", "GP Two")],
                "games": [("1", "Game One", "1"), ("2", "Game Two", "2")],
                "payment_providers": [("1", "Pay One"), ("2", "Pay Two")],
            }
        )
        self.load_snapshot("synthetic_cohort")
        self.build()

        funnel = self.query(
            f"SELECT registrations, depositors, depositors_with_bet, cr_reg_to_dep, cr_dep_to_bet "
            f"FROM `{self.mart}`.mart_conversion_daily WHERE registration_date = '2025-01-01'"
        )
        self.assertEqual(len(funnel), 1)
        registrations, depositors, depositors_with_bet, cr_reg, cr_dep = funnel[0]
        self.assertEqual((registrations, depositors, depositors_with_bet), (7, 6, 5))
        self.assertLessEqual(abs(cr_reg - Decimal(6) / Decimal(7)), TOLERANCE)
        self.assertLessEqual(abs(cr_dep - Decimal(5) / Decimal(6)), TOLERANCE)
        retention = self.query(
            f"SELECT data_through, is_mature_d7, retained_d7, retention_d7 "
            f"FROM `{self.mart}`.mart_retention_daily WHERE registration_date = '2025-01-01'"
        )
        self.assertEqual(len(retention), 1)
        data_through, is_mature, retained, retention_value = retention[0]
        self.assertEqual((data_through, is_mature, retained), (date(2025, 1, 8), 1, 3))
        self.assertLessEqual(abs(retention_value - Decimal(3) / Decimal(7)), TOLERANCE)
        self.assertEqual(
            self.query(
                f"SELECT payment_provider_name, deposit_count, withdrawal_count, toString(withdrawal_sum_usd) "
                f"FROM `{self.mart}`.mart_payments_by_provider WHERE month = '2025-01-01' AND payment_provider_key = -1"
            ),
            [("Unknown", 0, 1, "7")],
        )
        self.assertEqual(
            self.query(
                f"SELECT sum(bet_count), toString(sum(bet_sum_usd)) FROM `{self.mart}`.mart_bets_by_country"
            ),
            [(10, "34")],
        )
        self.compare_with_reference(self.mart, reference_marts(self.directory))

    def test_synthetic_exact_median_even_and_odd(self):
        self.write_synthetic_snapshot(
            {
                "registrations": [
                    ("201", "2025-01-09", "standard", "US"),
                    ("202", "2025-01-09", "standard", "US"),
                    ("203", "2025-01-09", "standard", "DE"),
                ],
                "deposits": [
                    ("1", "201", "2025-01-10", "1", "10.00", "USD"),
                    ("2", "202", "2025-01-10", "1", "20.00", "USD"),
                    ("3", "203", "2025-01-10", "1", "30.00", "USD"),
                ],
                "withdrawals": [
                    ("1", "201", "2025-01-11", "1", "1.00", "USD"),
                ],
                "bets": [
                    ("1", "201", "2025-01-10", "1.01", "0.00", "EUR", "1"),
                    ("2", "201", "2025-01-10", "1.02", "0.00", "EUR", "1"),
                    ("3", "202", "2025-01-10", "1.10", "0.00", "EUR", "1"),
                    ("4", "202", "2025-01-10", "1.03", "0.00", "EUR", "1"),
                    ("5", "203", "2025-01-11", "9.00", "0.00", "USD", "2"),
                    ("6", "203", "2025-01-11", "2.00", "0.00", "USD", "2"),
                    ("7", "203", "2025-01-11", "5.00", "0.00", "USD", "2"),
                ],
                "currency_rates": [("2025-01-10", "EUR", "0.0123")],
                "games_providers": [("1", "GP One"), ("2", "GP Two")],
                "games": [("1", "Game One", "1"), ("2", "Game Two", "2")],
                "payment_providers": [("1", "Pay One")],
            }
        )
        self.load_snapshot("synthetic_median")
        self.build()

        even = self.query(
            f"SELECT bet_count, toString(bet_sum_usd), toString(bet_avg_usd), toString(bet_median_usd) "
            f"FROM `{self.mart}`.mart_bets_by_country WHERE month = '2025-01-01' AND country_code = 'US'"
        )
        self.assertEqual(even, [(4, "0.051168", "0.012792", "0.0126075")])
        odd = self.query(
            f"SELECT bet_count, toString(bet_sum_usd), bet_avg_usd, bet_median_usd "
            f"FROM `{self.mart}`.mart_bets_by_country WHERE month = '2025-01-01' AND country_code = 'DE'"
        )
        self.assertEqual(len(odd), 1)
        count, total, average, median = odd[0]
        self.assertEqual((count, Decimal(total), median), (3, Decimal("16"), Decimal("5")))
        self.assertLessEqual(abs(average - Decimal("5.333333333333333333")), TOLERANCE)

        provider_even = self.query(
            f"SELECT game_provider_name, bet_count, toString(bet_sum_usd), toString(bet_avg_usd), toString(bet_median_usd) "
            f"FROM `{self.mart}`.mart_bets_by_provider WHERE month = '2025-01-01' AND game_provider_id = 1"
        )
        self.assertEqual(provider_even, [("GP One", 4, "0.051168", "0.012792", "0.0126075")])
        provider_odd = self.query(
            f"SELECT game_provider_name, bet_count, bet_median_usd "
            f"FROM `{self.mart}`.mart_bets_by_provider WHERE month = '2025-01-01' AND game_provider_id = 2"
        )
        self.assertEqual(provider_odd, [("GP Two", 3, Decimal("5"))])
        self.compare_with_reference(self.mart, reference_marts(self.directory))

    def test_synthetic_missing_stream_leaves_maturity_unconfirmed(self):
        self.write_synthetic_snapshot(
            {
                "registrations": [("301", "2025-02-01", "standard", "US")],
                "deposits": [("1", "301", "2025-02-02", "1", "10.00", "USD")],
                "withdrawals": [],
                "bets": [("1", "301", "2025-02-02", "1.00", "0.00", "USD", "1")],
                "games_providers": [("1", "GP One")],
                "games": [("1", "Game One", "1")],
                "payment_providers": [("1", "Pay One")],
            }
        )
        self.load_snapshot("synthetic_missing_stream")
        self.build()
        self.assertEqual(
            self.query(
                f"SELECT data_through, is_mature_d7, retained_d7, retention_d7 "
                f"FROM `{self.mart}`.mart_retention_daily"
            ),
            [(None, 0, None, None)],
        )
        self.compare_with_reference(self.mart, reference_marts(self.directory))

        self.build(vars={"data_through": "2025-02-09"})
        self.assertEqual(
            self.query(
                f"SELECT data_through, is_mature_d7, retained_d7, toString(retention_d7) "
                f"FROM `{self.mart}`.mart_retention_daily"
            ),
            [(date(2025, 2, 9), 1, 0, "0")],
        )
        self.compare_with_reference(
            self.mart, reference_marts(self.directory, data_through_override=date(2025, 2, 9))
        )

    def test_data_through_uses_pre_filter_event_dates(self):
        self.write_synthetic_snapshot(
            {
                "registrations": [("401", "2025-03-01", "standard", "US")],
                "deposits": [
                    ("1", "401", "2025-03-05", "1", "10.00", "USD"),
                    ("2", "401", "2025-03-09", "1", "-5.00", "USD"),
                ],
                "withdrawals": [("1", "401", "2025-03-08", "1", "1.00", "USD")],
                "bets": [("1", "401", "2025-03-08", "1.00", "0.00", "USD", "1")],
                "games_providers": [("1", "GP One")],
                "games": [("1", "Game One", "1")],
                "payment_providers": [("1", "Pay One")],
            }
        )
        self.load_snapshot("synthetic_pre_filter_boundary")
        self.build()
        self.assertEqual(
            self.query(
                f"SELECT data_through, is_mature_d7, retained_d7, toString(retention_d7) "
                f"FROM `{self.mart}`.mart_retention_daily"
            ),
            [(date(2025, 3, 8), 1, 1, "1")],
        )
        self.assertEqual(
            self.query(
                f"SELECT registrations, depositors, depositors_with_bet "
                f"FROM `{self.mart}`.mart_conversion_daily"
            ),
            [(1, 1, 1)],
        )
        self.compare_with_reference(self.mart, reference_marts(self.directory))


if __name__ == "__main__":
    unittest.main(verbosity=2)
