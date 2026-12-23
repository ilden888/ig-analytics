"""Построение графиков Plotly. Decimal преобразуется в float только здесь, перед отрисовкой."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from math import ceil, floor, log10
from typing import Iterable

import plotly.graph_objects as go

from .formatting import (
    MONTHS_SHORT,
    format_avg,
    format_count,
    format_date,
    format_decimal,
    format_median,
    format_money_2,
    format_month_short,
    format_percent,
    format_usd_2,
    operations_label,
)
from .metrics import (
    BetRecord,
    ConversionDayPoint,
    PaymentGroupSummary,
    PaymentMonthSummary,
    RetentionMonthPoint,
    RetentionPoint,
)

COLOR_DEPOSIT = "#2563EB"
COLOR_WITHDRAWAL = "#0D9488"
COLOR_AVERAGE = "#2563EB"
COLOR_MEDIAN = "#7C3AED"
COLOR_D7 = "#9FD9D1"
COLOR_GRID = "#DCE5F1"
COLOR_TEXT = "#16324F"
PLOT_CONFIG = {"displayModeBar": False, "responsive": True}


def _month_labels(months: list[date]) -> list[str]:
    if len({month.year for month in months}) <= 1:
        return [MONTHS_SHORT[month.month - 1] for month in months]
    return [format_month_short(month) for month in months]


def _date_axis_ticks(values: list[date], *, max_ticks: int = 7) -> tuple[list[str], list[str]]:
    months = sorted({date(value.year, value.month, 1) for value in values})
    if not months:
        return [], []
    step = max(1, ceil(len(months) / max_ticks))
    selected = months[::step]
    if selected[-1] != months[-1]:
        selected.append(months[-1])
    multi_year = len({month.year for month in months}) > 1
    tickvals = [month.isoformat() for month in selected]
    ticktext = [
        format_month_short(month) if multi_year else MONTHS_SHORT[month.month - 1]
        for month in selected
    ]
    return tickvals, ticktext


def _base_layout(fig: go.Figure, *, height: int, legend: bool = True) -> go.Figure:
    fig.update_layout(
        height=height,
        margin=dict(l=10, r=14, t=34 if legend else 14, b=12),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Arial, Helvetica, sans-serif", size=12, color=COLOR_TEXT),
        hoverlabel=dict(bgcolor="#FFFFFF", bordercolor=COLOR_GRID, font=dict(color=COLOR_TEXT)),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right",
            x=1,
            font=dict(size=12),
        ),
        showlegend=legend,
    )
    fig.update_xaxes(
        showgrid=False,
        linecolor=COLOR_GRID,
        tickfont=dict(color="#4B647E", size=11),
        title_font=dict(size=12),
    )
    fig.update_yaxes(
        gridcolor=COLOR_GRID,
        linecolor=COLOR_GRID,
        zeroline=False,
        tickfont=dict(color="#4B647E", size=11),
        title_font=dict(size=12),
    )
    return fig


def _nice_step(raw_step: float) -> float:
    if raw_step <= 0:
        return 1.0
    exponent = floor(log10(raw_step))
    magnitude = 10 ** exponent
    fraction = raw_step / magnitude
    if fraction <= 1:
        nice = 1
    elif fraction <= 2:
        nice = 2
    elif fraction <= 2.5:
        nice = 2.5
    elif fraction <= 5:
        nice = 5
    else:
        nice = 10
    return nice * magnitude


def _axis_ticks(
    max_value: float,
    *,
    target: int = 5,
    kind: str = "number",
) -> tuple[list[float], list[str], float]:
    if max_value <= 0:
        return [0.0], ["0"], 1.0
    step = _nice_step(max_value / max(target, 1))
    top = ceil(max_value / step) * step
    if top < max_value:
        top += step
    values = []
    labels = []
    count = int(round(top / step))
    for index in range(count + 1):
        value = index * step
        values.append(value)
        if kind == "percent":
            labels.append(format_decimal(Decimal(str(round(value, 6))), places=1, trim=True) + " %")
        elif kind == "amount_thousands":
            labels.append(format_decimal(Decimal(str(round(value, 3))), places=1, trim=True))
        elif kind == "count":
            labels.append(format_count(int(round(value))))
        else:
            labels.append(format_decimal(Decimal(str(round(value, 3))), places=2, trim=True))
    return values, labels, top


def _apply_axis(fig: go.Figure, axis: str, max_value: float, *, kind: str, title: str) -> None:
    tickvals, ticktext, top = _axis_ticks(max_value, kind=kind)
    update = fig.update_xaxes if axis == "x" else fig.update_yaxes
    update(
        tickmode="array",
        tickvals=tickvals,
        ticktext=ticktext,
        range=[0, top * 1.08] if axis in ("x", "y") else None,
        title_text=title,
    )
    if axis == "y":
        fig.update_yaxes(rangemode="tozero")


def payments_monthly_figure(monthly: Iterable[PaymentMonthSummary], measure: str) -> go.Figure:
    rows = list(monthly)
    labels = _month_labels([row.month for row in rows])
    if measure == "amount":
        deposit_values = [float(row.deposit_sum_usd / Decimal(1000)) for row in rows]
        withdrawal_values = [float(row.withdrawal_sum_usd / Decimal(1000)) for row in rows]
        deposit_custom = [
            (format_usd_2(row.deposit_sum_usd), operations_label(row.deposit_count), format_month_short(row.month))
            for row in rows
        ]
        withdrawal_custom = [
            (format_usd_2(row.withdrawal_sum_usd), operations_label(row.withdrawal_count), format_month_short(row.month))
            for row in rows
        ]
        deposit_hover = (
            "<b>%{customdata[2]}</b><br>Депозиты: %{customdata[0]}<br>%{customdata[1]}<extra></extra>"
        )
        withdrawal_hover = (
            "<b>%{customdata[2]}</b><br>Выводы: %{customdata[0]}<br>%{customdata[1]}<extra></extra>"
        )
        y_title = "тыс. USD"
        kind = "amount_thousands"
    else:
        deposit_values = [int(row.deposit_count) for row in rows]
        withdrawal_values = [int(row.withdrawal_count) for row in rows]
        deposit_custom = [(operations_label(row.deposit_count), format_month_short(row.month)) for row in rows]
        withdrawal_custom = [(operations_label(row.withdrawal_count), format_month_short(row.month)) for row in rows]
        deposit_hover = "<b>%{customdata[1]}</b><br>Депозиты: %{customdata[0]}<extra></extra>"
        withdrawal_hover = "<b>%{customdata[1]}</b><br>Выводы: %{customdata[0]}<extra></extra>"
        y_title = "операций"
        kind = "count"

    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            name="Депозиты",
            x=labels,
            y=deposit_values,
            customdata=deposit_custom,
            marker_color=COLOR_DEPOSIT,
            hovertemplate=deposit_hover,
        )
    )
    fig.add_trace(
        go.Bar(
            name="Выводы",
            x=labels,
            y=withdrawal_values,
            customdata=withdrawal_custom,
            marker_color=COLOR_WITHDRAWAL,
            hovertemplate=withdrawal_hover,
        )
    )
    _base_layout(fig, height=290, legend=True)
    fig.update_layout(barmode="group", bargap=0.28, bargroupgap=0.06)
    max_value = max([*deposit_values, *withdrawal_values, 0]) or 1
    _apply_axis(fig, "y", max_value, kind=kind, title=y_title)
    return fig


def payments_groups_figure(groups: Iterable[PaymentGroupSummary], period_label: str = "") -> go.Figure:
    rows = list(groups)
    names = [row.group_name for row in rows]
    deposit_values = [float(row.deposit_sum_usd / Decimal(1000)) for row in rows]
    withdrawal_values = [float(row.withdrawal_sum_usd / Decimal(1000)) for row in rows]
    deposit_custom = [(format_usd_2(row.deposit_sum_usd), operations_label(row.deposit_count)) for row in rows]
    withdrawal_custom = [
        (format_usd_2(row.withdrawal_sum_usd), operations_label(row.withdrawal_count)) for row in rows
    ]
    period_suffix = f" · {period_label}" if period_label else ""
    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            name="Депозиты",
            y=names,
            x=deposit_values,
            orientation="h",
            customdata=deposit_custom,
            marker_color=COLOR_DEPOSIT,
            hovertemplate=f"<b>%{{y}}</b>{period_suffix}<br>Депозиты: %{{customdata[0]}}<br>%{{customdata[1]}}<extra></extra>",
        )
    )
    fig.add_trace(
        go.Bar(
            name="Выводы",
            y=names,
            x=withdrawal_values,
            orientation="h",
            customdata=withdrawal_custom,
            marker_color=COLOR_WITHDRAWAL,
            hovertemplate=f"<b>%{{y}}</b>{period_suffix}<br>Выводы: %{{customdata[0]}}<br>%{{customdata[1]}}<extra></extra>",
        )
    )
    height = max(290, min(620, 44 * len(rows) + 130))
    _base_layout(fig, height=height, legend=True)
    fig.update_layout(barmode="group", bargap=0.25)
    max_value = max([*deposit_values, *withdrawal_values, 0]) or 1
    tickvals, ticktext, top = _axis_ticks(max_value, kind="amount_thousands")
    fig.update_xaxes(
        tickmode="array",
        tickvals=tickvals,
        ticktext=ticktext,
        range=[0, top * 1.1],
        title_text="тыс. USD",
    )
    fig.update_yaxes(autorange="reversed")
    return fig


def bets_monthly_figure(records: Iterable[BetRecord], group_name: str) -> go.Figure:
    rows = list(records)
    labels = _month_labels([row.month for row in rows])
    avg_values = [float(row.bet_avg_usd) for row in rows]
    median_values = [float(row.bet_median_usd) for row in rows]
    avg_custom = [
        (
            format_avg(row.bet_avg_usd) + " USD",
            format_count(row.bet_count),
            format_median(row.bet_median_usd) + " USD",
            format_month_short(row.month),
        )
        for row in rows
    ]
    median_custom = [
        (
            format_median(row.bet_median_usd) + " USD",
            format_count(row.bet_count),
            format_avg(row.bet_avg_usd) + " USD",
            format_month_short(row.month),
        )
        for row in rows
    ]
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            name="Средняя",
            mode="lines+markers",
            x=labels,
            y=avg_values,
            customdata=avg_custom,
            line=dict(color=COLOR_AVERAGE, width=2.5),
            marker=dict(size=7),
            connectgaps=False,
            hovertemplate=(
                f"<b>{group_name}</b> · %{{customdata[3]}}<br>Средняя: %{{customdata[0]}}"
                "<br>Ставок: %{customdata[1]}<br>Медиана: %{customdata[2]}<extra></extra>"
            ),
        )
    )
    fig.add_trace(
        go.Scatter(
            name="Медиана",
            mode="lines+markers",
            x=labels,
            y=median_values,
            customdata=median_custom,
            line=dict(color=COLOR_MEDIAN, width=2.5),
            marker=dict(size=7, symbol="diamond"),
            connectgaps=False,
            hovertemplate=(
                f"<b>{group_name}</b> · %{{customdata[3]}}<br>Медиана: %{{customdata[0]}}"
                "<br>Ставок: %{customdata[1]}<br>Средняя: %{customdata[2]}<extra></extra>"
            ),
        )
    )
    _base_layout(fig, height=330, legend=True)
    max_value = max([*avg_values, *median_values, 0]) or 1
    _apply_axis(fig, "y", max_value, kind="usd", title="USD")
    return fig


def bets_comparison_figure(records: Iterable[BetRecord], month_label: str) -> go.Figure:
    rows = list(records)
    names = [row.group_name for row in rows]
    avg_values = [float(row.bet_avg_usd) for row in rows]
    median_values = [float(row.bet_median_usd) for row in rows]
    avg_custom = [
        (format_avg(row.bet_avg_usd) + " USD", format_median(row.bet_median_usd) + " USD", format_count(row.bet_count))
        for row in rows
    ]
    median_custom = [
        (format_median(row.bet_median_usd) + " USD", format_avg(row.bet_avg_usd) + " USD", format_count(row.bet_count))
        for row in rows
    ]
    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            name="Средняя",
            y=names,
            x=avg_values,
            orientation="h",
            customdata=avg_custom,
            marker_color=COLOR_AVERAGE,
            hovertemplate=(
                f"<b>%{{y}}</b> · {month_label}<br>Средняя: %{{customdata[0]}}"
                "<br>Медиана: %{customdata[1]}<br>Ставок: %{customdata[2]}<extra></extra>"
            ),
        )
    )
    fig.add_trace(
        go.Bar(
            name="Медиана",
            y=names,
            x=median_values,
            orientation="h",
            customdata=median_custom,
            marker_color=COLOR_MEDIAN,
            hovertemplate=(
                f"<b>%{{y}}</b> · {month_label}<br>Медиана: %{{customdata[0]}}"
                "<br>Средняя: %{customdata[1]}<br>Ставок: %{customdata[2]}<extra></extra>"
            ),
        )
    )
    height = max(290, min(650, 42 * len(rows) + 130))
    _base_layout(fig, height=height, legend=True)
    fig.update_layout(barmode="group", bargap=0.25)
    max_value = max([*avg_values, *median_values, 0]) or 1
    tickvals, ticktext, top = _axis_ticks(max_value, kind="usd")
    fig.update_xaxes(
        tickmode="array",
        tickvals=tickvals,
        ticktext=ticktext,
        range=[0, top * 1.1],
        title_text="USD",
    )
    fig.update_yaxes(autorange="reversed")
    return fig


def funnel_daily_figure(points: Iterable[ConversionDayPoint]) -> go.Figure:
    rows = list(points)
    x = [row.registration_date.isoformat() for row in rows]
    reg_to_dep = [float(row.reg_to_dep * 100) if row.reg_to_dep is not None else None for row in rows]
    dep_to_bet = [float(row.dep_to_bet * 100) if row.dep_to_bet is not None else None for row in rows]
    reg_custom = [
        (
            format_percent(row.reg_to_dep),
            format_count(row.registrations),
            format_count(row.depositors),
            format_date(row.registration_date),
        )
        for row in rows
    ]
    dep_custom = [
        (
            format_percent(row.dep_to_bet),
            format_count(row.depositors),
            format_count(row.depositors_with_bet),
            format_date(row.registration_date),
        )
        for row in rows
    ]
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            name="Регистрация → депозит",
            mode="lines",
            x=x,
            y=reg_to_dep,
            customdata=reg_custom,
            line=dict(color=COLOR_AVERAGE, width=2),
            connectgaps=False,
            hovertemplate=(
                "<b>%{customdata[3]}</b><br>Регистрация → депозит: %{customdata[0]}"
                "<br>Регистраций: %{customdata[1]}, депозиторов: %{customdata[2]}<extra></extra>"
            ),
        )
    )
    fig.add_trace(
        go.Scatter(
            name="Депозит → ставка",
            mode="lines",
            x=x,
            y=dep_to_bet,
            customdata=dep_custom,
            line=dict(color=COLOR_WITHDRAWAL, width=2),
            connectgaps=False,
            hovertemplate=(
                "<b>%{customdata[3]}</b><br>Депозит → ставка: %{customdata[0]}"
                "<br>Депозиторов: %{customdata[1]}, со ставкой: %{customdata[2]}<extra></extra>"
            ),
        )
    )
    _base_layout(fig, height=330, legend=True)
    tickvals, ticktext = _date_axis_ticks([row.registration_date for row in rows])
    fig.update_xaxes(title_text="Дата регистрации", tickmode="array", tickvals=tickvals, ticktext=ticktext)
    tickvals, ticktext, top = _axis_ticks(100.0, kind="percent")
    fig.update_yaxes(
        tickmode="array",
        tickvals=tickvals,
        ticktext=ticktext,
        range=[0, min(100.0, top * 1.02)],
        title_text="%",
    )
    return fig


def _retention_hover(date_value: date, point_kind: str) -> str:
    return (
        f"<b>{{x}}</b><br>{point_kind}: %{{y:.2f}} %<br>"
        "%{customdata[0]} из %{customdata[1]} игроков<br>"
        "Активность: допустимый депозит, вывод или ставка ровно на D7<extra></extra>"
    )


def retention_overview_figure(points: Iterable[RetentionMonthPoint]) -> go.Figure:
    rows = [row for row in points if row.share is not None]
    labels = _month_labels([row.month for row in rows])
    values = [float(row.share * 100) for row in rows]
    texts = [format_percent(row.share) for row in rows]
    custom = [
        (
            format_percent(row.share),
            format_count(row.numerator),
            format_count(row.denominator),
            format_month_short(row.month),
        )
        for row in rows
    ]
    fig = go.Figure(
        go.Bar(
            x=labels,
            y=values,
            text=texts,
            textposition="outside",
            cliponaxis=False,
            marker_color=COLOR_D7,
            customdata=custom,
            hovertemplate=(
                "<b>%{customdata[3]}</b><br>Удержание D7: %{customdata[0]}<br>"
                "%{customdata[1]} из %{customdata[2]} игроков<br>"
                "Активность: допустимый депозит, вывод или ставка ровно на D7<extra></extra>"
            ),
        )
    )
    _base_layout(fig, height=255, legend=False)
    fig.update_yaxes(visible=False, rangemode="tozero", range=[0, max([*values, 1]) * 1.25])
    fig.update_xaxes(tickfont=dict(size=11))
    fig.update_layout(margin=dict(l=14, r=14, t=24, b=10))
    return fig


def retention_daily_figure(points: Iterable[RetentionPoint]) -> go.Figure:
    rows = [row for row in points if row.is_mature and row.share is not None]
    x = [row.registration_date.isoformat() for row in rows]
    values = [float(row.share * 100) for row in rows]
    custom = [
        (
            format_percent(row.share),
            format_count(row.numerator or 0),
            format_count(row.denominator or 0),
            format_date(row.registration_date),
        )
        for row in rows
    ]
    fig = go.Figure(
        go.Bar(
            x=x,
            y=values,
            marker_color=COLOR_D7,
            customdata=custom,
            hovertemplate=(
                "<b>%{customdata[3]}</b><br>Удержание D7: %{customdata[0]}<br>"
                "%{customdata[1]} из %{customdata[2]} игроков<br>"
                "Активность: допустимый депозит, вывод или ставка ровно на D7<extra></extra>"
            ),
        )
    )
    _base_layout(fig, height=330, legend=False)
    date_ticks, date_labels = _date_axis_ticks([row.registration_date for row in rows])
    fig.update_xaxes(title_text="Дата регистрации", tickmode="array", tickvals=date_ticks, ticktext=date_labels)
    tickvals, ticktext, top = _axis_ticks(max(values) if values else 100.0, kind="percent")
    fig.update_yaxes(tickmode="array", tickvals=tickvals, ticktext=ticktext, range=[0, top * 1.05])
    return fig


def retention_monthly_detail_figure(points: Iterable[RetentionMonthPoint]) -> go.Figure:
    fig = retention_overview_figure(points)
    rows = [row for row in points if row.share is not None]
    values = [float(row.share * 100) for row in rows]
    tickvals, ticktext, top = _axis_ticks(max(values) if values else 100.0, kind="percent")
    fig.update_yaxes(visible=True, tickmode="array", tickvals=tickvals, ticktext=ticktext, range=[0, top * 1.1])
    fig.update_xaxes(title_text="Месяц регистрации")
    return fig


__all__ = [
    "PLOT_CONFIG",
    "payments_monthly_figure",
    "payments_groups_figure",
    "bets_monthly_figure",
    "bets_comparison_figure",
    "funnel_daily_figure",
    "retention_overview_figure",
    "retention_daily_figure",
    "retention_monthly_detail_figure",
]
