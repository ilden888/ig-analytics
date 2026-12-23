"""Проверки лёгкого healthcheck компонентов Airflow через HTTP API."""

import json
import os
import subprocess
import sys
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def healthcheck_script():
    candidates = [
        os.environ.get("HEALTHCHECK_SCRIPT"),
        "/opt/airflow/healthcheck.py",
        str(Path.cwd() / "airflow" / "healthcheck.py"),
    ]
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return candidate
    raise RuntimeError("healthcheck.py не найден; задайте HEALTHCHECK_SCRIPT")


class FakeHealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        delay = getattr(self.server, "delay", 0)
        if delay:
            time.sleep(delay)
        status = getattr(self.server, "status_code", 200)
        body = getattr(self.server, "body", b"{}")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body)
        except BrokenPipeError:
            pass

    def log_message(self, *_args):
        return


class FakeHealthServer:
    def __init__(self, body=None, status_code=200, delay=0):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), FakeHealthHandler)
        self.server.daemon_threads = True
        self.server.status_code = status_code
        self.server.delay = delay
        self.server.body = (
            json.dumps(body).encode("utf-8") if isinstance(body, (dict, list)) else body
        )
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    @property
    def url(self):
        return f"http://127.0.0.1:{self.server.server_address[1]}/api/v2/monitor/health"

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *_exc):
        self.server.shutdown()
        self.server.server_close()


def run_check(component, url, timeout=2.0):
    return subprocess.run(
        [
            sys.executable,
            healthcheck_script(),
            component,
            "--url",
            url,
            "--timeout",
            str(timeout),
        ],
        text=True,
        capture_output=True,
        timeout=10,
    )


class HealthcheckTests(unittest.TestCase):
    def test_healthy_scheduler_ignores_unhealthy_and_missing_triggerer(self):
        payload = {
            "metadatabase": {"status": "healthy"},
            "scheduler": {"status": "healthy"},
            "dag_processor": {"status": "healthy"},
            "triggerer": {"status": "unhealthy", "instances": None},
        }
        with FakeHealthServer(payload) as server:
            result = run_check("scheduler", server.url)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("scheduler", result.stdout)
        payload_without_triggerer = {k: v for k, v in payload.items() if k != "triggerer"}
        with FakeHealthServer(payload_without_triggerer) as server:
            result = run_check("metadatabase", server.url)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("metadatabase", result.stdout)

    def test_scheduler_and_dag_processor_check_different_keys(self):
        payload = {
            "scheduler": {"status": "unhealthy"},
            "dag_processor": {"status": "healthy"},
        }
        with FakeHealthServer(payload) as server:
            scheduler = run_check("scheduler", server.url)
            self.assertNotEqual(scheduler.returncode, 0)
            self.assertIn("scheduler", scheduler.stderr)
            dag_processor = run_check("dag_processor", server.url)
            self.assertEqual(dag_processor.returncode, 0, dag_processor.stderr)
            self.assertIn("dag_processor", dag_processor.stdout)

    def test_http_200_with_unhealthy_component_fails(self):
        payload = {"metadatabase": {"status": "healthy"}, "scheduler": {"status": "unhealthy"}}
        with FakeHealthServer(payload) as server:
            result = run_check("scheduler", server.url)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("scheduler", result.stderr)
            self.assertIn("unhealthy", result.stderr)

    def test_missing_null_and_wrong_type_fail(self):
        cases = [
            {"metadatabase": {"status": "healthy"}},
            {"scheduler": None},
            {"scheduler": {"status": None}},
            {"scheduler": {"status": "healthy-but-not"}},
            {"scheduler": "healthy"},
            [],
        ]
        for payload in cases:
            with self.subTest(payload=payload), FakeHealthServer(payload) as server:
                result = run_check("scheduler", server.url)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("scheduler", result.stderr)

    def test_invalid_json_fails(self):
        with FakeHealthServer(b"{not json") as server:
            result = run_check("dag_processor", server.url)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("dag_processor", result.stderr)
            self.assertIn("JSON", result.stderr)

    def test_http_error_fails(self):
        with FakeHealthServer({"scheduler": {"status": "healthy"}}, status_code=503) as server:
            result = run_check("scheduler", server.url)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("scheduler", result.stderr)
            self.assertIn("503", result.stderr)

    def test_unavailable_api_fails(self):
        import socket

        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        result = run_check("dag_processor", f"http://127.0.0.1:{port}/api/v2/monitor/health")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("dag_processor", result.stderr)

    def test_timeout_fails(self):
        payload = {"scheduler": {"status": "healthy"}}
        with FakeHealthServer(payload, delay=1.0) as server:
            result = run_check("scheduler", server.url, timeout=0.2)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("scheduler", result.stderr)
            self.assertIn("тайм-аут", result.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
