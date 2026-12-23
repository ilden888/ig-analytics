"""Интеграционные проверки журнала публикаций и решений оркестрации в изолированных схемах."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4

import clickhouse_connect

from analytics_mart.publication import (
    MartStore,
    PipelineConfig,
    PublicationError,
    confirm_reuse,
    derive_mart_schema,
    evaluate_reuse,
    normalize_params,
    normalize_run_id,
    normalize_task_id,
    record_calculation_failure,
    start_calculation,
    validate_and_publish,
    validate_data_through,
    verify_dbt_artifacts,
)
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


def connect():
    return clickhouse_connect.get_client(
        host=os.environ["CLICKHOUSE_HOST"],
        port=int(os.environ["CLICKHOUSE_HTTP_PORT"]),
        username=os.environ["CLICKHOUSE_USER"],
        password=os.environ["CLICKHOUSE_PASSWORD"],
        settings={"async_insert": 0},
    )


class OrchestrationIntegration(unittest.TestCase):
    def setUp(self):
        self.tmpdir = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.directory = self.tmpdir / "data"
        self.directory.mkdir()
        for name in FILES:
            shutil.copyfile(DATA / f"{name}.csv", self.directory / f"{name}.csv")
        self.client = connect()
        self.addCleanup(self.client.close)
        self.prefix = f"test_{uuid4().hex[:12]}_"
        self.store = Store(self.client, prefix=self.prefix)
        self.raw = self.store.raw
        self.meta = self.store.meta
        self.core = self.prefix + "core"
        self.mart = self.prefix + "mart"
        self.addCleanup(self.cleanup)
        self.store.prepare()
        self.client.command(f"CREATE DATABASE {self.core}")
        self.config = PipelineConfig(
            raw_db=self.raw,
            core_db=self.core,
            mart_db=self.mart,
            meta_db=self.meta,
        )
        self.publications = MartStore(self.client, self.config)

    def cleanup(self):
        for name in (self.mart, self.core, self.raw, self.meta):
            self.client.command(f"DROP DATABASE IF EXISTS {name} SYNC")

    def load_snapshot(self, label):
        return load(self.store, self.directory, label)

    def batch_info(self):
        batch = self.publications.latest_ready_batch()
        self.assertIsNotNone(batch)
        return {"batch_version": batch["batch_version"], "batch_id": batch["batch_id"]}

    def modify_csv(self, name, change):
        path = self.directory / f"{name}.csv"
        with path.open(encoding="utf-8-sig", newline="") as file:
            import csv

            reader = csv.reader(file)
            header = next(reader)
            rows = list(reader)
        change(header, rows)
        with path.open("w", encoding="utf-8", newline="") as file:
            import csv

            writer = csv.writer(file, lineterminator="\n")
            writer.writerow(header)
            writer.writerows(rows)

    def dbt_build(self):
        target = self.tmpdir / "dbt_target"
        logs = self.tmpdir / "dbt_logs"
        environment = os.environ.copy()
        environment.update(
            {
                "DBT_RAW_DATABASE": self.raw,
                "DBT_TARGET_SCHEMA": self.core,
                "DBT_PROFILES_DIR": "/opt/airflow/dbt",
                "DBT_TARGET_PATH": str(target),
                "DBT_LOG_PATH": str(logs),
            }
        )
        result = subprocess.run(
            [
                "/opt/dbt-venv/bin/dbt",
                "build",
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
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return target

    def make_artifacts(self, target, run_id, omit_model=None, omit_test=None):
        manifest = json.loads((target / "manifest.json").read_text(encoding="utf-8"))
        run_results = json.loads((target / "run_results.json").read_text(encoding="utf-8"))
        by_id = {result["unique_id"]: result for result in run_results["results"]}
        nodes = manifest["nodes"]
        root = self.tmpdir / "artifacts"
        run_root = root / normalize_run_id(run_id)
        for node_id, node in nodes.items():
            if node.get("resource_type") != "model" or node_id == omit_model:
                continue
            task_dir = run_root / normalize_task_id(
                f"dbt.{node['name']}_run"
            ) / "try-1" / "target"
            task_dir.mkdir(parents=True, exist_ok=True)
            (task_dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            payload = {"args": {"which": "run"}, "results": [by_id[node_id]]}
            (task_dir / "run_results.json").write_text(json.dumps(payload), encoding="utf-8")
        test_results = [
            by_id[node_id]
            for node_id, node in nodes.items()
            if node.get("resource_type") == "test" and node_id != omit_test
        ]
        test_dir = run_root / "dbt_dbt_test" / "try-1" / "target"
        test_dir.mkdir(parents=True, exist_ok=True)
        (test_dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        (test_dir / "run_results.json").write_text(
            json.dumps({"args": {"which": "test"}, "results": test_results}),
            encoding="utf-8",
        )
        return root

    def test_prepare_and_initial_status_idempotent(self):
        self.publications.prepare()
        self.publications.prepare()
        status = self.publications.status()
        self.assertEqual(status["state"], "not_published")
        self.assertEqual(status["is_readable"], 0)
        self.assertIsNone(status["publication_id"])
        self.assertIsNone(status["batch_version"])
        self.assertIsNone(status["data_through"])
        columns = dict(
            self.client.query(
                "SELECT name, type FROM system.columns "
                "WHERE database = {db:String} AND table = 'mart_status'",
                parameters={"db": self.meta},
            ).result_rows
        )
        self.assertEqual(columns["state"], "String")
        self.assertEqual(columns["is_readable"], "UInt8")
        self.assertEqual(columns["data_through"], "Nullable(Date)")

    def test_params_and_schema_derivation(self):
        self.assertEqual(derive_mart_schema("core"), "mart")
        self.assertEqual(derive_mart_schema("test_abc_core"), "test_abc_mart")
        self.assertEqual(derive_mart_schema("test_abc"), "test_abc_mart")
        self.assertEqual(derive_mart_schema("demo_x_core"), "demo_x_mart")
        with self.assertRaises(PublicationError):
            derive_mart_schema("prod_core")
        self.assertEqual(validate_data_through("2024-02-29"), "2024-02-29")
        for bad in ("2025-02-30", "2025-13-01", "2025-1-01", "06.12.2025", "", 20251206):
            with self.assertRaises(ValueError, msg=str(bad)):
                validate_data_through(bad)
        self.assertEqual(
            normalize_params(conf={"data_through": None}),
            {"data_through": None, "params_mode": "default", "force_recalculate": False},
        )
        self.assertEqual(
            normalize_params(conf={"data_through": "2025-12-06", "force_recalculate": True}),
            {"data_through": "2025-12-06", "params_mode": "explicit", "force_recalculate": True},
        )
        with self.assertRaises(ValueError):
            normalize_params(conf={"unknown": 1})
        with self.assertRaises(ValueError):
            normalize_params(conf={"force_recalculate": "true"})
        with self.assertRaises(ValueError):
            normalize_params(conf={"data_through": "2025-02-30"})

    def test_decision_reuse_params_and_missing_marts(self):
        self.load_snapshot("baseline")
        self.dbt_build()
        self.publications.prepare()
        batch = self.batch_info()
        default_params = normalize_params()
        explicit_params = normalize_params(conf={"data_through": "2025-12-06"})

        reusable, reason = evaluate_reuse(self.publications, batch, default_params)
        self.assertFalse(reusable)
        self.assertEqual(reason, "publication_not_published")

        run_id = "manual__decision-1"
        first = start_calculation(self.publications, run_id, batch, default_params)
        self.assertEqual(self.publications.status()["state"], "updating")
        self.assertEqual(self.publications.status()["is_readable"], 0)
        duplicate = start_calculation(self.publications, run_id, batch, default_params)
        self.assertEqual(duplicate["publication_id"], first["publication_id"])
        self.assertTrue(duplicate["already_recorded"])

        self.publications.mark_ready(
            run_id=run_id,
            attempt_id=first["attempt_id"],
            publication_id=first["publication_id"],
            batch_info=batch,
            params=default_params,
        )
        ready = self.publications.status()
        self.assertEqual((ready["state"], ready["is_readable"]), ("ready", 1))
        reusable, reason = evaluate_reuse(self.publications, batch, default_params)
        self.assertTrue(reusable, reason)

        confirmed = confirm_reuse(
            self.publications, "manual__decision-2", batch, default_params
        )
        self.assertEqual(confirmed["publication_id"], first["publication_id"])
        self.assertTrue(confirmed["reused"])
        after_confirm = self.publications.status()
        self.assertEqual(after_confirm["publication_id"], first["publication_id"])
        self.assertEqual((after_confirm["state"], after_confirm["is_readable"]), ("ready", 1))
        repeated_confirm = confirm_reuse(
            self.publications, "manual__decision-2", batch, default_params
        )
        self.assertTrue(repeated_confirm["already_recorded"])

        reusable, reason = evaluate_reuse(self.publications, batch, explicit_params)
        self.assertFalse(reusable)
        self.assertEqual(reason, "calculation_params_changed")
        reusable, reason = evaluate_reuse(
            self.publications, batch, dict(default_params, force_recalculate=True)
        )
        self.assertFalse(reusable)
        self.assertEqual(reason, "force_recalculate")
        reusable, reason = evaluate_reuse(
            self.publications,
            {"batch_version": batch["batch_version"] + 1, "batch_id": batch["batch_id"]},
            default_params,
        )
        self.assertFalse(reusable)
        self.assertEqual(reason, "raw_version_changed")

        self.client.command(f"RENAME TABLE {self.mart}.mart_bets_by_country TO {self.mart}.hidden_bets")
        reusable, reason = evaluate_reuse(self.publications, batch, default_params)
        self.assertFalse(reusable)
        self.assertEqual(reason, "mart_catalog_invalid")

    def test_status_reflects_explicit_and_default_data_through(self):
        self.publications.prepare()
        batch = {"batch_version": 1, "batch_id": "batch-data-through"}
        date_values = []

        def publish(run_id, params):
            started = start_calculation(self.publications, run_id, batch, params)
            self.publications.mark_ready(
                run_id=run_id,
                attempt_id=started["attempt_id"],
                publication_id=started["publication_id"],
                batch_info=batch,
                params=params,
            )
            return self.publications.status()

        from datetime import date

        explicit = publish("manual__explicit", normalize_params(conf={"data_through": "2025-12-06"}))
        self.assertEqual(explicit["params_mode"], "explicit")
        self.assertEqual(explicit["data_through"], date(2025, 12, 6))
        default = publish("manual__default", normalize_params())
        self.assertEqual(default["params_mode"], "default")
        self.assertIsNone(default["data_through"])
        self.assertEqual((default["state"], default["is_readable"]), ("ready", 1))
        date_values.append(explicit["data_through"])
        date_values.append(default["data_through"])
        self.assertEqual(date_values, [date(2025, 12, 6), None])

    def test_failure_closes_access_and_recovery_opens_new_publication(self):
        self.publications.prepare()
        batch = {"batch_version": 1, "batch_id": "batch-one"}
        params = normalize_params()
        first = start_calculation(self.publications, "manual__run-ready", batch, params)
        self.publications.mark_ready(
            run_id="manual__run-ready",
            attempt_id=first["attempt_id"],
            publication_id=first["publication_id"],
            batch_info=batch,
            params=params,
        )
        ready_pub = self.publications.status()["publication_id"]

        second = start_calculation(self.publications, "manual__run-fail", batch, params)
        self.assertNotEqual(second["publication_id"], ready_pub)
        status = self.publications.status()
        self.assertEqual((status["state"], status["is_readable"]), ("updating", 0))
        self.assertEqual(status["publication_id"], second["publication_id"])

        record_calculation_failure(
            self.publications,
            "manual__run-fail",
            batch,
            params,
            error="контролируемый сбой",
        )
        failed = self.publications.status()
        self.assertEqual((failed["state"], failed["is_readable"]), ("failed", 0))
        self.assertEqual(failed["error"], "контролируемый сбой")
        with self.assertRaises(PublicationError):
            self.publications.mark_ready(
                run_id="manual__run-fail",
                attempt_id=second["attempt_id"],
                publication_id=second["publication_id"],
                batch_info=batch,
                params=params,
            )
        record_calculation_failure(
            self.publications,
            "manual__run-fail",
            batch,
            params,
            error="повторная запись сбоя",
        )
        events = self.client.query(
            f"SELECT event_no, state, run_id FROM `{self.meta}`.mart_run_log ORDER BY event_no"
        ).result_rows
        self.assertEqual(
            [(row[1], row[2]) for row in events],
            [
                ("updating", "manual__run-ready"),
                ("ready", "manual__run-ready"),
                ("updating", "manual__run-fail"),
                ("failed", "manual__run-fail"),
            ],
        )

        recovered = start_calculation(self.publications, "manual__run-recover", batch, params)
        self.assertNotEqual(recovered["publication_id"], second["publication_id"])
        self.publications.mark_ready(
            run_id="manual__run-recover",
            attempt_id=recovered["attempt_id"],
            publication_id=recovered["publication_id"],
            batch_info=batch,
            params=params,
        )
        final = self.publications.status()
        self.assertEqual((final["state"], final["is_readable"]), ("ready", 1))
        self.assertEqual(final["publication_id"], recovered["publication_id"])
        self.assertNotEqual(final["publication_id"], ready_pub)

    def test_changed_ready_package_rejects_old_attempt(self):
        self.publications.prepare()
        self.load_snapshot("first")
        batch_v1 = self.batch_info()
        params = normalize_params()
        started = start_calculation(self.publications, "manual__old-batch", batch_v1, params)
        self.assertEqual(self.publications.status()["state"], "updating")

        def touch_deposit(header, rows):
            index = header.index("id")
            date_index = header.index("deposit_date")
            row = next(item for item in rows if item[index] == "2699")
            row[date_index] = "2025-11-30"

        self.modify_csv("deposits", touch_deposit)
        self.load_snapshot("second")
        batch_v2 = self.batch_info()
        self.assertEqual(batch_v2["batch_version"], batch_v1["batch_version"] + 1)
        self.assertNotEqual(batch_v2["batch_id"], batch_v1["batch_id"])

        with self.assertRaises(PublicationError) as caught:
            validate_and_publish(
                self.publications,
                "manual__old-batch",
                batch_v1,
                params,
                begin_info=started,
                artifact_root=self.tmpdir / "no-artifacts",
            )
        self.assertIn("изменилась", str(caught.exception))
        status = self.publications.status()
        self.assertEqual((status["state"], status["is_readable"]), ("failed", 0))
        self.assertEqual(status["publication_id"], started["publication_id"])
        self.assertEqual(status["batch_version"], batch_v1["batch_version"])
        latest = self.client.query(
            f"SELECT state, publication_id, error FROM `{self.meta}`.mart_run_log "
            "ORDER BY event_no DESC LIMIT 1"
        ).result_rows[0]
        self.assertEqual(latest[0], "failed")
        self.assertEqual(latest[1], started["publication_id"])
        self.assertIn("изменилась", latest[2])

        reusable, reason = evaluate_reuse(self.publications, batch_v1, params)
        self.assertFalse(reusable)
        self.assertEqual(reason, "publication_failed")

    def test_publication_validates_artifacts_catalog_and_is_idempotent(self):
        self.publications.prepare()
        self.load_snapshot("baseline")
        target = self.dbt_build()
        batch = self.batch_info()
        params = normalize_params()
        run_id = "manual__publish-ok"
        started = start_calculation(self.publications, run_id, batch, params)
        artifacts = self.make_artifacts(target, run_id)

        coverage = verify_dbt_artifacts(artifacts, run_id)
        self.assertEqual(coverage["models"], 25)
        self.assertEqual(coverage["tests"], 163)

        result = validate_and_publish(
            self.publications,
            run_id,
            batch,
            params,
            begin_info=started,
            artifact_root=artifacts,
        )
        self.assertEqual(result["state"], "ready")
        self.assertEqual(result["publication_id"], started["publication_id"])
        status = self.publications.status()
        self.assertEqual((status["state"], status["is_readable"]), ("ready", 1))
        self.assertEqual(status["data_through"], None)
        self.assertEqual(status["params_mode"], "default")
        ready_events = self.client.query(
            f"SELECT count() FROM `{self.meta}`.mart_run_log WHERE state = 'ready'"
        ).result_rows[0][0]
        self.assertEqual(ready_events, 1)

        repeated = validate_and_publish(
            self.publications,
            run_id,
            batch,
            params,
            begin_info=started,
            artifact_root=artifacts,
        )
        self.assertEqual(repeated["publication_id"], started["publication_id"])
        ready_events = self.client.query(
            f"SELECT count() FROM `{self.meta}`.mart_run_log WHERE state = 'ready'"
        ).result_rows[0][0]
        self.assertEqual(ready_events, 1)

        manifest = json.loads((target / "manifest.json").read_text(encoding="utf-8"))
        first_model = next(
            node_id for node_id, node in manifest["nodes"].items()
            if node.get("resource_type") == "model"
        )
        first_test = next(
            node_id for node_id, node in manifest["nodes"].items()
            if node.get("resource_type") == "test"
        )
        failed_run = "manual__publish-bad-artifacts"
        failed_started = start_calculation(self.publications, failed_run, batch, params)
        bad_artifacts = self.make_artifacts(
            target, failed_run, omit_model=first_model, omit_test=first_test
        )
        with self.assertRaises(PublicationError):
            validate_and_publish(
                self.publications,
                failed_run,
                batch,
                params,
                begin_info=failed_started,
                artifact_root=bad_artifacts,
            )
        failed = self.publications.status()
        self.assertEqual((failed["state"], failed["is_readable"]), ("failed", 0))
        self.assertEqual(failed["publication_id"], failed_started["publication_id"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
