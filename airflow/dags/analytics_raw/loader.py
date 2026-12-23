"""Планирование, дозапись и подтверждение одного полного снимка."""

import hashlib
import logging
from collections import Counter
from pathlib import Path
from uuid import uuid4

from .snapshot import SOURCES, Row, SnapshotError, compare, digest, parse, read_files
from .storage import Batch, Counts, IntegrityError, Store

log = logging.getLogger(__name__)


def _plan(
    store: Store,
    files: dict[str, bytes],
    checksums: dict[str, str],
    previous: dict[str, tuple[str, int]],
    counts: dict[str, Counts],
) -> dict[str, list[Row]]:
    """До первого INSERT в RAW должны пройти проверки всех восьми источников."""
    changes = {}
    for name, source in SOURCES.items():
        stats = counts[name]
        if name in previous and previous[name][0] == checksums[name]:
            stats.read_rows = stats.unchanged_rows = previous[name][1]
            changes[name] = []
            continue

        rows = parse(source, files[name])
        stats.read_rows = len(rows)
        delta = compare(source, rows, store.current(source))
        stats.new_keys, stats.changed_keys = delta.new_keys, delta.changed_keys
        stats.new_rows, stats.changed_rows = delta.new_rows, delta.changed_rows
        stats.unchanged_rows = len(rows) - delta.new_rows - delta.changed_rows
        changes[name] = delta.rows
    return changes


def _write(store: Store, batch: Batch, changes: dict[str, list[Row]], counts: dict[str, Counts]):
    for name, source in SOURCES.items():
        expected = Counter(changes[name])
        written = store.written(source, batch)
        if written - expected:
            raise IntegrityError(f"{name} — лишние строки в незавершённом пакете")
        missing = expected - written
        if not missing:
            continue
        # Даже при потере ответа INSERT мог выполниться. Считаем по факту записи.
        try:
            store.insert_rows(source, batch, list(missing.elements()))
        finally:
            actual = store.written(source, batch)
            counts[name].inserted_rows = actual.total() - written.total()
        if actual != expected:
            raise IntegrityError(f"{name} — не совпадает состав записанной дельты")


def load(store: Store, directory: Path, run_id: str) -> int:
    """Один вызов — отдельная попытка. В XCom достаточно номера готовой версии."""
    attempt_id = str(uuid4())
    counts = {name: Counts() for name in SOURCES}
    checksums = {}
    batch = Batch(0, "", "")  # Сбой до выделения версии.
    phase = "чтение входа"
    try:
        files = read_files(directory)
        checksums = {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}
        checksum = digest(tuple(checksums[name] for name in SOURCES))
        batch = Batch(0, "", checksum)
        phase = "проверка состояния RAW и META"
        head = store.head()
        pending = head[0] if head and head[1] == "started" else None
        if pending and pending.checksum != checksum:
            store.record(run_id, attempt_id, pending, {}, {}, "abandoned",
                         "Снимок изменился до завершения загрузки")
            pending = None

        ready, previous = store.manifest()
        if ready:
            store.check_counts(previous)
        phase = "сравнение снимков"
        changes = _plan(store, files, checksums, previous, counts)
        if ready and not pending and not any(changes.values()):
            batch = Batch(ready.version, ready.id, checksum)
            status = "checked"
        else:
            version = head[0].version + 1 if head else 1
            batch = pending or Batch(version, str(uuid4()), checksum)
            phase = "регистрация пакета"
            store.record(run_id, attempt_id, batch, checksums, counts, "started")
            phase = "запись и сверка дельты RAW"
            _write(store, batch, changes, counts)
            status = "raw_ready"

        phase = "подтверждение результата в META"
        store.record(run_id, attempt_id, batch, checksums, counts, status)
    except Exception as exc:
        try:
            # Потеря подтверждения самого маркера готовности тоже возможна.
            if store.is_complete(attempt_id):
                return batch.version
            detail = str(exc) if isinstance(exc, (SnapshotError, IntegrityError)) else type(exc).__name__
            reason = f"{phase} — {detail}"
            store.record(run_id, attempt_id, batch, checksums, counts, "failed", reason)
        except Exception:
            log.error("META недоступна для регистрации ошибки попытки %s", attempt_id)
        raise

    log.info("RAW %s, версия %d, попытка %s, вставлено %d",
             status, batch.version, attempt_id, sum(c.inserted_rows for c in counts.values()))
    return batch.version
