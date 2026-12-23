"""Приёмка на настоящем ClickHouse. Все изменения ограничены копиями и БД test_*."""

import csv
import shutil
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from analytics_raw.loader import load
from analytics_raw.snapshot import SOURCES, SnapshotError, read_files
from analytics_raw.storage import Store, connect


DATA = Path("/opt/airflow/data")


def read(name, directory=DATA):
    with (directory / f"{name}.csv").open(encoding="utf-8-sig", newline="") as file:
        rows = csv.reader(file)
        assert tuple(next(rows)) == SOURCES[name].columns
        return list(rows)


class RawIntegration(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.restore()
        self.client = connect()
        self.addCleanup(self.client.close)
        self.store = self.isolated()
        self.raw, self.log = self.store.raw, f"{self.store.meta}.load_log"
        self.version = self.total = 0

    def isolated(self):
        prefix = f"test_{uuid4().hex}_"
        store = Store(self.client, prefix=prefix)
        self.assertEqual((store.raw, store.meta), (prefix + "raw", prefix + "meta"))
        for database in (store.meta, store.raw):
            self.addCleanup(self.client.command, f"DROP DATABASE IF EXISTS {database} SYNC")
        store.prepare()
        return store

    def restore(self):
        for name in SOURCES:
            shutil.copyfile(DATA / f"{name}.csv", self.directory / f"{name}.csv")

    def write(self, name, rows, ending="\n"):
        with (self.directory / f"{name}.csv").open("w", encoding="utf-8", newline="") as file:
            writer = csv.writer(file, lineterminator=ending)
            writer.writerow(SOURCES[name].columns)
            writer.writerows(rows)

    def query(self, sql):
        return self.client.query(sql).result_rows

    def count_physical(self, added):
        self.total += added
        counts = " UNION ALL ".join(f"SELECT count() FROM {self.raw}.{name}" for name in SOURCES)
        self.assertEqual(sum(row[0] for row in self.query(counts)), self.total)

    def check_current(self, directory=None, clean=False):
        if clean:
            other = self.isolated()
            load(other, self.directory, "full")
        for name, source in SOURCES.items():
            fields = ", ".join(source.columns)
            current = Counter(self.query(f"SELECT {fields} FROM {self.raw}.current_{name}"))
            self.assertEqual(current, Counter(map(tuple, read(name, directory or self.directory))), name)
            if clean:
                full = Counter(self.query(f"SELECT {fields} FROM {other.raw}.current_{name}"))
                self.assertEqual(current, full, name)

    def ingest(self, label, inserted, *, resumed=False):
        version = load(self.store, self.directory, label)
        status = "raw_ready" if inserted or resumed else "checked"
        if status == "raw_ready":
            self.assertGreater(version, self.version)
        else:
            self.assertEqual(version, self.version)
        self.version = version
        self.count_physical(inserted)
        records = self.query(
            f"SELECT source, inserted_rows, new_keys, changed_keys FROM {self.log} "
            f"WHERE run_id='{label}' AND status='{status}' AND batch_version={version}"
        )
        self.assertCountEqual([row[0] for row in records], ["", *SOURCES])
        metrics = {name: counts for name, *counts in records}
        self.assertEqual(metrics.pop("")[0], inserted)
        self.assertEqual(sum(counts[0] for counts in metrics.values()), inserted)
        return metrics

    def test_full_snapshot(self):
        metrics = self.ingest("first", 12563)
        self.assertEqual(sum(row[1] for row in metrics.values()), 12557)
        events = ("deposits", "bets", "withdrawals")
        self.assertEqual(sum(metrics[name][0] for name in events), 10075)
        self.store.prepare()
        self.ingest("repeat", 0)
        self.check_current()
        self.assertEqual(self.query(f"""
            SELECT (SELECT countIf(registration_date = '') FROM {self.raw}.registrations),
                   (SELECT countIf(toDecimal64(amount_cur, 2) < 0) FROM {self.raw}.deposits),
                   (SELECT countIf(payment_provider_id = '') FROM {self.raw}.withdrawals),
                   (SELECT countIf(toDecimal64(bet_amount_cur, 2) = 0) FROM {self.raw}.bets),
                   (SELECT count() FROM (SELECT currency_date, currency FROM {self.raw}.currency_rates
                    GROUP BY currency_date, currency HAVING count() = 2 AND uniqExact(cur_to_usd_rate) = 2))
        """), [(3, 12, 15, 5, 6)])

    def test_daily_snapshots(self):
        for step, (day, events, rate_keys, rate_rows, added, total) in enumerate([
            ("09", 9921, 1324, 1330, 12321, 12321),
            ("10", 11, 4, 4, 15, 12336),
            ("11", 10, 4, 4, 14, 12350),
            ("11", 0, 0, 0, 0, 12350),
            ("31", 133, 80, 80, 213, 12563),
        ]):
            for name, source in SOURCES.items():
                for i, field in enumerate(source.columns):
                    if field.endswith("_date"):
                        self.write(name, [r for r in read(name) if not r[i] or r[i] <= f"2025-12-{day}"])
            metrics = self.ingest(f"day_{step}", added)
            self.assertEqual(sum(metrics[n][0] for n in ("deposits", "bets", "withdrawals")), events)
            self.assertEqual(metrics["currency_rates"], [rate_rows, rate_keys, 0])
            self.assertEqual(self.total, total)
        self.check_current(clean=True)

    def test_deposit_history(self):
        self.ingest("first", 12563)
        rows = read("deposits")
        self.write("deposits", reversed(rows), ending="\r\n")
        self.ingest("reordered", 0)
        self.write("deposits", reversed(rows))
        self.ingest("lf", 0)
        next(row for row in rows if row[0] == "2699")[2] = "2025-11-30"
        self.write("deposits", rows)
        self.ingest("correct", 1)
        self.ingest("repeat", 0)
        self.check_current()
        self.restore()
        self.ingest("restore", 1)
        self.assertEqual(self.query(
            f"SELECT deposit_date FROM {self.raw}.deposits WHERE id = '2699' ORDER BY batch_version"
        ), [("2025-12-10",), ("2025-11-30",), ("2025-12-10",)])
        self.check_current(clean=True)

    def test_rate_multiplicity(self):
        self.ingest("first", 12563)
        self.check_current()
        rows = read("currency_rates")
        variant = ["2025-02-16", "EUR", "1.0770"]
        rows.remove(variant)
        for count in (1, 2, 3):
            self.write("currency_rates", rows)
            metrics = self.ingest(f"variants_{count}", count)
            self.assertEqual(metrics["currency_rates"], [count, 0, 1])
            self.check_current(clean=count == 3)
            rows.append(variant)

    def test_invalid_snapshots(self):
        self.ingest("first", 12563)
        # Даже корректное изменение другого файла не должно попасть в RAW.
        self.change_names("games")
        path = self.directory / "payment_providers.csv"
        original = path.read_bytes()
        header, first, rest = original.split(b"\n", 2)
        for case, content in {
            "missing": None,
            "header": b"bad," + original,
            "deleted": header + b"\n" + rest,
            "duplicate": original.rstrip() + b"\n" + first,
            "empty_key": original.rstrip() + b"\n,invalid",
            "short_row": original.rstrip() + b"\n1",
            "unclosed_quote": original.rstrip() + b'\n11,"bad',
        }.items():
            with self.subTest(case=case):
                if content is None:
                    path.unlink()
                else:
                    path.write_bytes(content)
                with self.assertRaisesRegex(SnapshotError, "payment_providers"):
                    load(self.store, self.directory, case)
                self.assertEqual(self.query(
                    f"SELECT count() FROM {self.log} WHERE run_id='{case}' AND source='' "
                    "AND status='failed' AND error != ''"
                ), [(1,)])
                self.count_physical(0)
                self.check_current(DATA)

    def change_names(self, name):
        rows = read(name)
        for row in rows[:2]:
            row[1] += " changed"
        self.write(name, rows)

    def test_file_changed_during_read(self):
        read_bytes = Path.read_bytes

        def replace_after_read(path):
            data = read_bytes(path)
            if path == self.directory / "games.csv":
                self.change_names("games")
            return data

        with patch.object(Path, "read_bytes", replace_after_read):
            with self.assertRaisesRegex(SnapshotError, "games.csv"):
                read_files(self.directory)

    def interrupt(self, after="games", partial=False):
        self.ingest("first", 12563)
        self.change_names("games")
        self.change_names("games_providers")
        insert = self.store.insert_rows

        def lose_ack(source, batch, rows):
            insert(source, batch, rows[:1] if partial else rows)
            if source.name == after:
                raise ConnectionError("lost INSERT acknowledgement")

        with patch.object(self.store, "insert_rows", side_effect=lose_ack):
            with self.assertRaises(ConnectionError):
                load(self.store, self.directory, "interrupted")
        written = 1 if partial else (2 if after == "games" else 4)
        self.count_physical(written)
        self.check_current(DATA)
        [(version, inserted)] = self.query(
            f"SELECT batch_version, inserted_rows FROM {self.log} "
            "WHERE run_id='interrupted' AND source='' AND status='failed'"
        )
        self.assertEqual(inserted, written)
        self.assertGreater(version, self.version)
        return version

    def test_resume(self):
        pending = self.interrupt()
        self.ingest("resume", 2)
        self.assertEqual(self.version, pending)
        self.check_current(clean=True)

    def test_partial_source(self):
        pending = self.interrupt(partial=True)
        self.ingest("resume", 3)
        self.assertEqual(self.version, pending)
        self.check_current(clean=True)

    def test_resume_after_last_insert(self):
        pending = self.interrupt(after="games_providers")
        self.ingest("resume", 0, resumed=True)
        self.assertEqual(self.version, pending)
        self.check_current(clean=True)

    def test_lost_ready_ack(self):
        self.ingest("first", 12563)
        self.change_names("games")
        self.change_names("games_providers")
        record = self.store.record

        def lose_ack(run_id, attempt_id, batch, checksums, counts, status, error=""):
            record(run_id, attempt_id, batch, checksums, counts, status, error)
            if status == "raw_ready":
                raise ConnectionError("lost META acknowledgement")

        with patch.object(self.store, "record", side_effect=lose_ack):
            self.ingest("lost_ack", 4)
        self.assertEqual(self.query(
            f"SELECT count() FROM {self.log} WHERE status='failed'"
        ), [(0,)])
        self.ingest("repeat", 0)
        self.check_current(clean=True)

    def test_abandon(self):
        pending = self.interrupt()
        self.restore()
        self.change_names("payment_providers")
        self.ingest("different", 2)
        self.assertGreater(self.version, pending)
        self.check_current(clean=True)
        self.assert_abandoned(pending)

    def test_return_to_ready_snapshot(self):
        pending = self.interrupt()
        self.restore()
        self.ingest("unchanged", 0)
        self.assert_abandoned(pending)
        self.check_current()

    def assert_abandoned(self, version):
        self.assertEqual(self.query(
            f"SELECT count() FROM {self.log} WHERE source='' "
            f"AND status='abandoned' AND batch_version={version}"
        ), [(1,)])


if __name__ == "__main__":
    unittest.main(verbosity=2)
