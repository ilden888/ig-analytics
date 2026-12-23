"""Единое форматирование чисел, процентов, дат и периодов на русском языке."""

from __future__ import annotations

from datetime import date
from decimal import Decimal, ROUND_HALF_UP

MONTHS_SHORT = (
    "Янв", "Фев", "Мар", "Апр", "Май", "Июн",
    "Июл", "Авг", "Сен", "Окт", "Ноя", "Дек",
)
MONTHS_NOMINATIVE = (
    "январь", "февраль", "март", "апрель", "май", "июнь",
    "июль", "август", "сентябрь", "октябрь", "ноябрь", "декабрь",
)


def _decimal(value: Decimal | int | str) -> Decimal:
    return value if isinstance(value, Decimal) else Decimal(str(value))


def _group_integer(text: str) -> str:
    sign = ""
    if text.startswith("-"):
        sign = "-"
        text = text[1:]
    groups = []
    while len(text) > 3:
        groups.append(text[-3:])
        text = text[:-3]
    groups.append(text)
    return sign + " ".join(reversed(groups))


def format_decimal(
    value: Decimal | int | str,
    *,
    places: int | None = None,
    trim: bool = False,
    min_places: int = 0,
) -> str:
    """Форматирует Decimal без перехода через float; пробелы в разрядах, запятая в дробной части."""
    number = _decimal(value)
    if places is not None:
        quantum = Decimal(1).scaleb(-places)
        number = number.quantize(quantum, rounding=ROUND_HALF_UP)
    text = format(number, "f")
    sign = ""
    if text.startswith("-"):
        sign = "-"
        text = text[1:]
    if "." in text:
        integer_part, fractional = text.split(".", 1)
    else:
        integer_part, fractional = text, ""
    if trim:
        fractional = fractional.rstrip("0")
        if len(fractional) < min_places:
            fractional = fractional + "0" * (min_places - len(fractional))
        if not fractional:
            fractional = "0" * min_places if min_places else ""
    return sign + _group_integer(integer_part) + ("," + fractional if fractional else "")


def format_count(value: int) -> str:
    return _group_integer(str(int(value)))


def format_money_2(value: Decimal) -> str:
    return format_decimal(value, places=2)


def format_usd_2(value: Decimal) -> str:
    return f"{format_money_2(value)} USD"


def format_money_6(value: Decimal) -> str:
    return format_decimal(value, places=6)


def format_avg(value: Decimal) -> str:
    """Средняя в USD: до 12 дробных знаков, лишние нули не показываем."""
    return format_decimal(value, places=12, trim=True)


def format_median(value: Decimal) -> str:
    """Точная медиана: до 7 дробных знаков, без потери значащих цифр."""
    return format_decimal(value, places=7, trim=True)


def format_usd_exact_6(value: Decimal) -> str:
    return f"{format_money_6(value)} USD"


def format_percent(ratio: Decimal | None) -> str:
    if ratio is None:
        return "—"
    percent = _decimal(ratio) * Decimal(100)
    return f"{format_decimal(percent, places=2)} %"


def format_ratio(numerator: Decimal | int, denominator: Decimal | int) -> Decimal | None:
    denominator_decimal = _decimal(denominator)
    if denominator_decimal == 0:
        return None
    return _decimal(numerator) / denominator_decimal


def format_conversion(numerator: Decimal | int, denominator: Decimal | int) -> str:
    return format_percent(format_ratio(numerator, denominator))


def format_date(value: date | None) -> str:
    if value is None:
        return "не определена"
    return value.strftime("%d.%m.%Y")


def format_month_short(month: date) -> str:
    return f"{MONTHS_SHORT[month.month - 1]} {month.year}"


def format_month_nominative(month: date) -> str:
    return f"{MONTHS_NOMINATIVE[month.month - 1]} {month.year}"


def format_period_months(start: date | None, end: date | None) -> str:
    if start is None or end is None:
        return "период не определён"
    start_month = date(start.year, start.month, 1)
    end_month = date(end.year, end.month, 1)
    if start_month == end_month:
        return f"{MONTHS_NOMINATIVE[start_month.month - 1]} {start_month.year} года"
    if start_month.year == end_month.year:
        return (
            f"{MONTHS_NOMINATIVE[start_month.month - 1]} – "
            f"{MONTHS_NOMINATIVE[end_month.month - 1]} {start_month.year} года"
        )
    return (
        f"{MONTHS_NOMINATIVE[start_month.month - 1]} {start_month.year} – "
        f"{MONTHS_NOMINATIVE[end_month.month - 1]} {end_month.year}"
    )


def plural_ru(value: int, one: str, few: str, many: str) -> str:
    number = abs(int(value))
    if number % 10 == 1 and number % 100 != 11:
        return one
    if 2 <= number % 10 <= 4 and not 12 <= number % 100 <= 14:
        return few
    return many


def operations_label(count: int) -> str:
    return f"{format_count(count)} {plural_ru(count, 'операция', 'операции', 'операций')}"


def bets_label(count: int) -> str:
    return f"{format_count(count)} {plural_ru(count, 'ставка', 'ставки', 'ставок')}"


def players_label(count: int) -> str:
    return f"{format_count(count)} {plural_ru(count, 'игрок', 'игрока', 'игроков')}"


def cohorts_label(count: int) -> str:
    return f"{format_count(count)} {plural_ru(count, 'когорта', 'когорты', 'когорт')}"
