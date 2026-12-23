#!/usr/bin/env python3
"""Лёгкая проверка здоровья компонентов Airflow через HTTP API (только stdlib)."""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from typing import Any

DEFAULT_URL = "http://airflow-apiserver:8080/api/v2/monitor/health"
DEFAULT_TIMEOUT = 10.0


class HealthCheckError(RuntimeError):
    """Ошибка проверки состояния компонента Airflow."""


def parse_payload(raw: bytes) -> Any:
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HealthCheckError(f"некорректный JSON ответа API: {type(exc).__name__}") from None


def evaluate_health(payload: Any, component: str) -> str:
    """Проверяет только запрошенный компонент и не требует наличия triggerer."""
    if not isinstance(payload, dict):
        raise HealthCheckError("ответ API не является JSON-объектом")
    entry = payload.get(component)
    if not isinstance(entry, dict):
        raise HealthCheckError(f"в ответе API отсутствует компонент {component!r} или он имеет неверный тип")
    status = entry.get("status")
    if status != "healthy":
        raise HealthCheckError(f"компонент {component!r} имеет статус {status!r}, ожидался 'healthy'")
    return status


def fetch_health(url: str, timeout: float) -> Any:
    request = urllib.request.Request(url, headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status_code = getattr(response, "status", None) or response.getcode()
            if status_code != 200:
                raise HealthCheckError(f"HTTP {status_code} от {url}")
            raw = response.read()
    except HealthCheckError:
        raise
    except urllib.error.HTTPError as exc:
        raise HealthCheckError(f"HTTP {exc.code} от {url}") from None
    except urllib.error.URLError as exc:
        reason = exc.reason
        if isinstance(reason, TimeoutError) or "timed out" in str(reason).lower():
            raise HealthCheckError(f"тайм-аут HTTP-запроса к {url} ({timeout:g} с)") from None
        raise HealthCheckError(f"API недоступен по {url}: {reason}") from None
    except (TimeoutError, OSError) as exc:
        if isinstance(exc, TimeoutError) or "timed out" in str(exc).lower():
            raise HealthCheckError(f"тайм-аут HTTP-запроса к {url} ({timeout:g} с)") from None
        raise HealthCheckError(f"ошибка сети при запросе к {url}: {type(exc).__name__}") from None
    return parse_payload(raw)


def check_component(component: str, url: str = DEFAULT_URL, timeout: float = DEFAULT_TIMEOUT) -> str:
    payload = fetch_health(url, timeout)
    return evaluate_health(payload, component)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Проверка компонента Airflow через monitor/health API")
    parser.add_argument("component", help="Ключ компонента в ответе API, например metadatabase, scheduler или dag_processor")
    parser.add_argument("--url", default=DEFAULT_URL, help="URL /api/v2/monitor/health")
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT, help="Тайм-аут запроса в секундах")
    args = parser.parse_args(argv)
    if args.timeout <= 0:
        print(f"healthcheck {args.component}: FAIL (timeout должен быть положительным)", file=sys.stderr)
        return 1
    try:
        check_component(args.component, args.url, args.timeout)
    except HealthCheckError as exc:
        print(f"healthcheck {args.component}: FAIL: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:  # защита от неожиданных ошибок, чтобы healthcheck не стал healthy
        print(f"healthcheck {args.component}: FAIL: {type(exc).__name__}", file=sys.stderr)
        return 1
    print(f"healthcheck {args.component}: healthy")
    return 0


if __name__ == "__main__":
    sys.exit(main())
