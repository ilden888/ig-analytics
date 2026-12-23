"""Хранилище одного писателя. Все идентификаторы таблиц берём из контракта."""

import os
import re
from collections import Counter, defaultdict
from dataclasses import astuple, dataclass, fields

import clickhouse_connect

from .snapshot import SOURCES, Row, Source, digest


class IntegrityError(RuntimeError):
    """Контролируемая диагностика без текста запросов и параметров подключения."""


def connect():
    return clickhouse_connect.get_client(
        host=os.environ["CLICKHOUSE_HOST"],
        port=int(os.environ["CLICKHOUSE_HTTP_PORT"]),
        username=os.environ["CLICKHOUSE_USER"],
        password=os.environ["CLICKHOUSE_PASSWORD"],
        settings={"async_insert": 0},
    )


@dataclass(frozen=True)
class Batch:
    version: int
    id: str
    checksum: str


@dataclass
class Counts:
    read_rows: int = 0
    new_rows: int = 0
    changed_rows: int = 0
    unchanged_rows: int = 0
    inserted_rows: int = 0
    new_keys: int = 0
    changed_keys: int = 0


METRICS = tuple(f.name for f in fields(Counts))
LOG_COLUMNS = (
    "run_id", "attempt_id", "batch_version", "batch_id", "source", "checksum",
    "status", "error", *METRICS,
)
RAW_COLUMNS = ("batch_version", "batch_id", "source", "row_hash")


class Store:
    def __init__(self, client, prefix: str = ""):
        if prefix and not re.fullmatch(r"(?:test|demo)_[a-z0-9]+_", prefix):
            raise ValueError("Недопустимый префикс базы")
        self.client = client
        self.raw = prefix + "raw"
        self.meta = prefix + "meta"

    def prepare(self):
        """Инициализация работает независимо от первого старта тома ClickHouse."""
        execute = self.client.command
        for database in (self.raw, self.meta):
            execute(f"CREATE DATABASE IF NOT EXISTS {database}")
        metrics = ", ".join(f"{name} UInt64" for name in METRICS)
        execute(f"""
            CREATE TABLE IF NOT EXISTS {self.meta}.load_log (
                event_time DateTime64(6, 'UTC') DEFAULT now64(6),
                run_id String, attempt_id String, batch_version UInt64, batch_id String,
                source String, checksum String, status String, error String, {metrics}
            ) ENGINE = MergeTree ORDER BY (batch_version, source, event_time, attempt_id)
        """)
        for name, source in SOURCES.items():
            columns = ", ".join(f"{column} String" for column in source.columns)
            key = ", ".join(source.key)
            execute(f"""
                CREATE TABLE IF NOT EXISTS {self.raw}.{name} (
                    {columns}, batch_version UInt64, batch_id String, source String,
                    row_hash String, loaded_at DateTime64(6, 'UTC') DEFAULT now64(6)
                ) ENGINE = MergeTree ORDER BY ({key}, batch_version)
            """)
            # Равенство максимуму оставляет ВСЕ строки победившей версии ключа.
            execute(f"""
                CREATE VIEW IF NOT EXISTS {self.raw}.current_{name} AS
                SELECT * FROM {self.raw}.{name}
                WHERE (batch_version, batch_id) IN (
                    SELECT batch_version, batch_id FROM {self.meta}.load_log
                    WHERE source = '' AND status = 'raw_ready'
                )
                QUALIFY batch_version = max(batch_version) OVER (PARTITION BY {key})
            """)
        self._check_tables()

    def _check_tables(self):
        tables = self.client.query(f"""
            SELECT database, name, engine, sorting_key FROM system.tables
            WHERE database IN ('{self.meta}', '{self.raw}')
        """).result_rows
        expected = {(self.meta, "load_log", "MergeTree", "batch_version, source, event_time, attempt_id")}
        for name, source in SOURCES.items():
            expected.add((self.raw, name, "MergeTree", ", ".join((*source.key, "batch_version"))))
            expected.add((self.raw, "current_" + name, "View", ""))
        if missing := expected.difference(tables):
            raise IntegrityError(f"Несовместимая схема ClickHouse, ожидалось {sorted(missing)}")

        actual = defaultdict(dict)
        for db, table, column, kind in self.client.query(f"""
            SELECT database, table, name, type FROM system.columns
            WHERE database IN ('{self.meta}', '{self.raw}')
        """).result_rows:
            actual[db, table][column] = kind
        for db, table, _, _ in expected:
            if db == self.meta:
                types = dict.fromkeys(LOG_COLUMNS, "String")
                types.update(dict.fromkeys(METRICS, "UInt64"))
                timestamp = "event_time"
            else:
                source = SOURCES[table.removeprefix("current_")]
                types = dict.fromkeys((*source.columns, *RAW_COLUMNS), "String")
                timestamp = "loaded_at"
            types["batch_version"] = "UInt64"
            types[timestamp] = "DateTime64(6, 'UTC')"
            if actual[db, table] != types:
                raise IntegrityError(f"{db}.{table} — колонки или их типы не совпадают с контрактом")

    def head(self) -> tuple[Batch, str] | None:
        """Версия не переиспользуется даже после отказа от незавершённого пакета."""
        rows = self.client.query(f"""
            SELECT batch_version, batch_id, checksum, status FROM {self.meta}.load_log
            WHERE source = '' AND status IN ('started', 'raw_ready', 'abandoned')
            ORDER BY batch_version DESC, status != 'started' DESC LIMIT 1
        """).result_rows
        if rows:
            version, batch_id, checksum, status = rows[0]
            return Batch(version, batch_id, checksum), status
        return None

    def manifest(self) -> tuple[Batch | None, dict[str, tuple[str, int]]]:
        """Хеши и размеры последнего проверенного снимка, включая проверку без дельты."""
        rows = self.client.query(f"""
            SELECT batch_version, batch_id, source, checksum, read_rows
            FROM {self.meta}.load_log
            WHERE status IN ('raw_ready', 'checked') AND attempt_id = (
                SELECT attempt_id FROM {self.meta}.load_log
                WHERE source = '' AND status IN ('raw_ready', 'checked')
                ORDER BY batch_version DESC, event_time DESC LIMIT 1
            )
        """).result_rows
        if not rows:
            return None, {}
        files = {name: (checksum, count) for _, _, name, checksum, count in rows if name}
        if files.keys() != SOURCES.keys() or len(rows) != len(SOURCES) + 1:
            raise IntegrityError("Неполный журнал успешной загрузки")
        batch = next(Batch(v, i, h) for v, i, name, h, _ in rows if not name)
        return batch, files

    def record(self, run_id, attempt_id, batch, checksums, counts, status, error=""):
        # Один синхронный INSERT маленького блока в одну непартиционированную таблицу.
        data = []
        for name, stats in counts.items():
            data.append((run_id, attempt_id, batch.version, batch.id, name,
                         checksums.get(name, ""), status, error, *astuple(stats)))
        totals = [sum(getattr(c, metric) for c in counts.values()) for metric in METRICS]
        data.append((run_id, attempt_id, batch.version, batch.id, "",
                     batch.checksum, status, error, *totals))
        self.client.insert(f"{self.meta}.load_log", data, column_names=LOG_COLUMNS)

    def is_complete(self, attempt_id: str) -> bool:
        return bool(self.client.command(f"""
            SELECT count() FROM {self.meta}.load_log
            WHERE attempt_id = {{attempt:String}} AND source = '' AND status IN ('raw_ready','checked')
        """, parameters={"attempt": attempt_id}))

    def current(self, source: Source) -> list[Row]:
        columns = ", ".join(source.columns)
        return self.client.query(f"SELECT {columns} FROM {self.raw}.current_{source.name}").result_rows

    def written(self, source: Source, batch: Batch) -> Counter[Row]:
        columns = ", ".join((*source.columns, *RAW_COLUMNS))
        rows = self.client.query(f"""
            SELECT {columns} FROM {self.raw}.{source.name}
            WHERE batch_version = {{version:UInt64}}
        """, parameters={"version": batch.version}).result_rows
        result = Counter()
        for row in rows:
            values = row[:len(source.columns)]
            if row[len(source.columns):] != (batch.version, batch.id, source.name, digest(values)):
                raise IntegrityError(f"{source.name} — некорректные атрибуты пакета")
            result[values] += 1
        return result

    def insert_rows(self, source: Source, batch: Batch, rows: list[Row]):
        data = [(*row, batch.version, batch.id, source.name, digest(row)) for row in rows]
        self.client.insert(f"{self.raw}.{source.name}", data,
                           column_names=(*source.columns, *RAW_COLUMNS))

    def verify(self, version: int):
        batch, files = self.manifest()
        if not batch or batch.version != version:
            raise IntegrityError("Не найдена ожидаемая готовая версия RAW")
        return self.check_counts(files)

    def check_counts(self, files: dict[str, tuple[str, int]]) -> dict[str, int]:
        query = " UNION ALL ".join(
            f"SELECT '{name}', count() FROM {self.raw}.current_{name}" for name in SOURCES
        )
        actual = dict(self.client.query(query).result_rows)
        for name, (_, expected) in files.items():
            if actual[name] != expected:
                raise IntegrityError(f"{name} — ожидалось {expected} строк, получено {actual[name]}")
        return actual
