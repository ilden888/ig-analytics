"""Контракт полных снимков и сравнение с последним готовым состоянием RAW."""

import csv
import hashlib
import io
import json
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

Row = tuple[str, ...]


@dataclass(frozen=True)
class Source:
    name: str
    key: Row
    fields: Row

    @property
    def columns(self) -> Row:
        return self.key + self.fields


SOURCES = {
    source.name: source
    for source in (
        Source("registrations", ("player_id",),
               ("registration_date", "registration_type_name", "country_code")),
        Source("deposits", ("id",),
               ("player_id", "deposit_date", "payment_provider_id", "amount_cur", "currency_code")),
        Source("withdrawals", ("id",),
               ("player_id", "withdrawal_date", "payment_provider_id", "amount_cur", "currency_code")),
        Source("bets", ("id",),
               ("player_id", "game_date", "bet_amount_cur", "win_amount_cur", "currency", "game_id")),
        Source("currency_rates", ("currency_date", "currency"), ("cur_to_usd_rate",)),
        Source("games", ("game_id",), ("game_name", "provider_id")),
        Source("games_providers", ("provider_id",), ("provider_name",)),
        Source("payment_providers", ("provider_id",), ("provider_name",)),
    )
}


class SnapshotError(ValueError):
    """Нельзя принять снимок целиком."""


@dataclass
class Delta:
    rows: list[Row] = field(default_factory=list)
    new_rows: int = 0
    changed_rows: int = 0
    new_keys: int = 0
    changed_keys: int = 0


def _stamp(path: Path) -> tuple[int, ...]:
    stat = path.stat()
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns


def read_files(directory: Path) -> dict[str, bytes]:
    """Проверяем весь набор до и после чтения, включая замену файлов по имени."""
    paths = {name: directory / f"{name}.csv" for name in SOURCES}
    before = {}
    files = {}
    try:
        for name, path in paths.items():
            before[name] = _stamp(path)
        for name, path in paths.items():
            files[name] = path.read_bytes()
        for name, path in paths.items():
            if _stamp(path) != before[name]:
                raise SnapshotError(f"{name}.csv изменился во время чтения снимка")
    except OSError as exc:
        reason = "файл отсутствует" if isinstance(exc, FileNotFoundError) else "ошибка чтения"
        raise SnapshotError(f"{name}.csv — {reason}") from None
    return files


def parse(source: Source, data: bytes) -> list[Row]:
    filename = f"{source.name}.csv"
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise SnapshotError(f"{filename} — неверная кодировка, ожидается UTF-8") from None

    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    rows = []
    seen = set()
    try:
        if tuple(next(reader, ())) != source.columns:
            raise SnapshotError(f"{filename} — неверный заголовок, ожидается {','.join(source.columns)}")
        for values in reader:
            location = f"{filename}, строка {reader.line_num}"
            if len(values) != len(source.columns):
                raise SnapshotError(f"{location} — неверное число полей")
            row = tuple(values)
            key = row[:len(source.key)]
            if not all(value.strip() for value in key):
                raise SnapshotError(f"{location} — пустой ключ")
            if source.name != "currency_rates" and key in seen:
                raise SnapshotError(f"{location} — повтор ключа {ascii(key)[:80]}")
            seen.add(key)
            rows.append(row)
    except csv.Error:
        raise SnapshotError(f"{filename}, строка {reader.line_num} — повреждён CSV") from None
    return rows


def digest(row: Row) -> str:
    payload = json.dumps(row, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _groups(source: Source, rows: list[Row]) -> dict[Row, list[Row]]:
    # Сортировка устраняет зависимость от порядка строк, сохраняя кратность курсов.
    groups = defaultdict(list)
    for row in sorted(rows):
        groups[row[:len(source.key)]].append(row)
    return groups


def compare(source: Source, rows: list[Row], current: list[Row]) -> Delta:
    previous = _groups(source, current)
    incoming = _groups(source, rows)
    missing = previous.keys() - incoming.keys()
    if missing:
        examples = ", ".join(ascii(key)[:80] for key in sorted(missing)[:3])
        raise SnapshotError(f"{source.name}.csv — пропало ключей {len(missing)}, примеры {examples}")

    delta = Delta()
    for key, group in incoming.items():
        if key not in previous:
            delta.new_keys += 1
            delta.new_rows += len(group)
        elif previous[key] != group:
            delta.changed_keys += 1
            delta.changed_rows += len(group)
        else:
            continue
        delta.rows.extend(group)
    return delta
