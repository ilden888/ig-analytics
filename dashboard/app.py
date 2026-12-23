"""Streamlit-дашборд аналитики игроков: обзор, платежи, ставки, воронка и удержание D7."""

from __future__ import annotations

import html
from datetime import date
from decimal import Decimal
from typing import Any

import streamlit as st

from analytics_dashboard.charts import (
    PLOT_CONFIG,
    bets_comparison_figure,
    bets_monthly_figure,
    funnel_daily_figure,
    payments_groups_figure,
    payments_monthly_figure,
    retention_daily_figure,
    retention_monthly_detail_figure,
    retention_overview_figure,
)
from analytics_dashboard.config import ClickHouseConfig
from analytics_dashboard.data_access import ClickHouseReader, load_consistent_snapshot
from analytics_dashboard.formatting import (
    bets_label,
    cohorts_label,
    format_avg,
    format_conversion,
    format_count,
    format_date,
    format_median,
    format_money_2,
    format_money_6,
    format_month_short,
    format_percent,
    format_period_months,
    format_usd_2,
    operations_label,
    players_label,
    plural_ru,
)
from analytics_dashboard.metrics import (
    CUT_COUNTRY,
    CUT_PROVIDER,
    PaymentMonthSummary,
    PaymentRecord,
    PaymentSummary,
    RetentionSummary,
    bet_group_options,
    bet_months,
    bet_records,
    bets_comparison,
    build_overview,
    conversion_daily_series,
    default_bet_group,
    filter_bets,
    filter_conversion,
    filter_payments,
    filter_retention,
    payment_group_options,
    payment_months,
    payment_records,
    payments_group_comparison,
    payments_monthly,
    retention_boundary,
    retention_daily_series,
    retention_monthly_series,
    summarize_bets,
    summarize_conversion,
    summarize_payments,
    summarize_retention,
)
from analytics_dashboard.models import (
    DataContractError,
    LoadOutcome,
    MartData,
)

REFRESH_WAITING_SECONDS = 4
REFRESH_READY_SECONDS = 12
SECTIONS = ["Обзор", "Платежи", "Ставки", "Воронка", "Удержание D7"]
PAYMENT_CUT_LABELS = {"Страна": CUT_COUNTRY, "Платёжный провайдер": CUT_PROVIDER}
BETS_CUT_LABELS = {"Страна": CUT_COUNTRY, "Игровой провайдер": CUT_PROVIDER}
FILTER_PREFIXES = ("payments_", "bets_", "funnel_", "retention_")
PERSISTED_STATE_KEY = "_persisted_view_state"

CSS = """
<style>
.block-container {
  padding-top: 0.75rem !important;
  padding-bottom: 1.2rem !important;
  max-width: 1440px;
}
div[class*="st-key-ig_panel"] {
  background-color: #FFFFFF !important;
  border-color: var(--ig-border) !important;
  border-radius: 14px !important;
  box-shadow: 0 3px 12px rgba(16, 35, 63, 0.04);
  padding: 12px 14px 4px 14px !important;
}
:root {
  --ig-navy: #0B2545;
  --ig-ink: #10233F;
  --ig-muted: #62748B;
  --ig-border: #DCE5F1;
  --ig-bg: #EEF3F9;
  --ig-white: #FFFFFF;
  --ig-blue: #2563EB;
  --ig-teal: #0D9488;
  --ig-purple: #7C3AED;
  --ig-d7: #9FD9D1;
}
.ig-topbar {
  display: flex; align-items: center; justify-content: space-between;
  gap: 18px; background: var(--ig-navy); color: #FFFFFF;
  padding: 12px 22px; border-radius: 14px; margin-bottom: 8px;
  box-shadow: 0 7px 22px rgba(11, 37, 69, 0.15);
}
.ig-brand { display: flex; align-items: center; gap: 11px; font-size: 1.25rem; font-weight: 750; letter-spacing: 0.2px; }
.ig-brand-bars { display: inline-flex; align-items: flex-end; gap: 3px; height: 22px; }
.ig-brand-bars span { width: 5px; border-radius: 2px; display: block; background: #5ED6CC; }
.ig-brand-bars span:nth-child(1) { height: 13px; background: #8CB4FF; }
.ig-brand-bars span:nth-child(2) { height: 22px; background: #5ED6CC; }
.ig-brand-bars span:nth-child(3) { height: 9px; background: #8CB4FF; }
.ig-top-status { display: flex; align-items: center; gap: 8px; font-size: 0.88rem; color: #DDE8F5; white-space: nowrap; }
.ig-status-dot { width: 8px; height: 8px; border-radius: 50%; background: #8CA2BC; display: inline-block; }
.ig-status-dot.ready { background: #4ADE80; }
.ig-status-dot.waiting, .ig-status-dot.updating { background: #FBBF24; }
.ig-status-dot.failed, .ig-status-dot.error { background: #F87171; }
.ig-page-title { color: var(--ig-ink); font-size: 1.65rem; font-weight: 760; line-height: 1.16; margin: 0 0 2px 0; }
.ig-page-sub { color: var(--ig-muted); font-size: 0.92rem; margin-bottom: 10px; }
.ig-boundary { text-align: right; color: var(--ig-muted); font-size: 0.86rem; padding-top: 8px; }
.ig-boundary strong { display: block; color: var(--ig-ink); font-size: 1.02rem; margin-top: 4px; }
.ig-card {
  background: var(--ig-white); border: 1px solid var(--ig-border); border-radius: 14px;
  padding: 14px 18px; min-height: 108px; box-shadow: 0 3px 12px rgba(16, 35, 63, 0.04);
  color: var(--ig-ink); height: 100%;
}
.ig-card-sm { min-height: 98px; padding: 14px 16px; }
.ig-card-label { color: var(--ig-muted); font-size: 0.88rem; font-weight: 600; display: flex; align-items: center; gap: 8px; }
.ig-card-icon { font-size: 1.05rem; color: var(--ig-blue); }
.ig-card-icon.teal { color: var(--ig-teal); }
.ig-card-icon.purple { color: var(--ig-purple); }
.ig-card-value { color: var(--ig-ink); font-size: 1.78rem; font-weight: 780; line-height: 1.18; margin-top: 6px; white-space: nowrap; }
.ig-card-sm .ig-card-value { font-size: 1.5rem; }
.ig-card-sub { color: var(--ig-muted); font-size: 0.83rem; margin-top: 4px; line-height: 1.25; }
.ig-panel-title { color: var(--ig-ink); font-size: 1.13rem; font-weight: 740; margin-bottom: 2px; }
.ig-panel-sub { color: var(--ig-muted); font-size: 0.84rem; margin-bottom: 4px; }
.ig-funnel-panel {
  background: var(--ig-white); border: 1px solid var(--ig-border); border-radius: 14px;
  padding: 15px 20px; min-height: 290px; color: var(--ig-ink);
  box-shadow: 0 3px 12px rgba(16, 35, 63, 0.04);
}
.ig-funnel-row { margin-top: 9px; }
.ig-funnel-head { display: flex; align-items: baseline; justify-content: space-between; gap: 12px; font-size: 0.87rem; }
.ig-funnel-head .ig-funnel-name { color: #2E4867; }
.ig-funnel-head b { font-size: 0.96rem; color: var(--ig-ink); }
.ig-funnel-head .ig-funnel-pct { color: var(--ig-blue); font-weight: 700; min-width: 84px; text-align: right; }
.ig-funnel-track { height: 9px; background: #E7EEF7; border-radius: 6px; margin-top: 6px; overflow: hidden; }
.ig-funnel-fill { height: 100%; border-radius: 6px; background: var(--ig-blue); }
.ig-funnel-fill.teal { background: var(--ig-teal); }
.ig-funnel-footer {
  display: flex; align-items: baseline; justify-content: space-between; gap: 12px;
  border-top: 1px solid var(--ig-border); margin-top: 14px; padding-top: 11px;
  color: var(--ig-muted); font-size: 0.87rem;
}
.ig-funnel-footer b { color: var(--ig-ink); font-size: 1.02rem; }
.ig-state-panel {
  background: var(--ig-white); border: 1px solid var(--ig-border); border-radius: 16px;
  padding: 34px 30px; max-width: 760px; margin: 30px auto 8px auto;
  box-shadow: 0 5px 20px rgba(16, 35, 63, 0.05); color: var(--ig-ink);
}
.ig-state-kicker { color: var(--ig-blue); font-size: 0.82rem; font-weight: 700; letter-spacing: 0.04em; text-transform: uppercase; margin-bottom: 8px; }
.ig-state-title { font-size: 1.6rem; font-weight: 760; margin-bottom: 8px; }
.ig-state-text { color: var(--ig-muted); font-size: 0.96rem; line-height: 1.45; }
.ig-empty-panel {
  background: #FFFFFF; border: 1px dashed #B8CAE0; border-radius: 14px;
  padding: 24px 26px; color: var(--ig-ink); margin: 8px 0 12px 0;
}
.ig-empty-title { font-size: 1.12rem; font-weight: 720; margin-bottom: 4px; }
.ig-empty-text { color: var(--ig-muted); font-size: 0.9rem; }
.ig-note { color: var(--ig-muted); font-size: 0.82rem; line-height: 1.35; }
.ig-warning-box {
  background: #FFF8E7; border: 1px solid #F3D08A; border-radius: 12px;
  padding: 12px 15px; color: #60430A; font-size: 0.9rem; margin: 6px 0 12px 0;
}
.ig-section-panel {
  background: var(--ig-white); border: 1px solid var(--ig-border); border-radius: 14px;
  padding: 12px 14px 2px 14px; margin-bottom: 12px;
}
.ig-footer-row { display: flex; justify-content: space-between; gap: 16px; color: var(--ig-muted); font-size: 0.79rem; margin-top: 2px; }
@media (max-width: 760px) {
  .ig-topbar { padding: 12px 14px; align-items: flex-start; flex-direction: column; gap: 8px; }
  .ig-top-status { white-space: normal; }
  .ig-page-title { font-size: 1.5rem; }
  .ig-card-value { font-size: 1.55rem; }
  .ig-card { min-height: 108px; padding: 13px 14px; }
  .ig-boundary { text-align: left; padding-top: 0; }
  .ig-footer-row { flex-direction: column; gap: 4px; }
}
</style>
"""


def _html(html_text: str) -> None:
    st.markdown(html_text, unsafe_allow_html=True)


def _safe_text(value: Any) -> str:
    return html.escape(str(value), quote=True)


def _status_meta(kind: str) -> tuple[str, str, str]:
    if kind == "ready":
        return "Данные опубликованы", "ready", "Показана одна подтверждённая публикация витрин."
    if kind == "waiting":
        return "Готовим первую загрузку", "waiting", "Первый расчёт ещё не завершён."
    if kind == "updating":
        return "Обновляем показатели", "updating", "Идёт обновление публикации."
    if kind == "failed":
        return "Проверка данных не пройдена", "failed", "Публикация не подтверждена."
    return "Не удалось получить данные", "error", "Согласованный снимок витрин недоступен."


def _render_topbar(kind: str) -> None:
    status_text, status_class, _ = _status_meta(kind)
    _html(
        f"""
        <div class="ig-topbar">
          <div class="ig-brand">
            <span class="ig-brand-bars"><span></span><span></span><span></span></span>
            <span>Аналитика игроков</span>
          </div>
          <div class="ig-top-status">
            <span class="ig-status-dot {status_class}"></span>
            <span>{_safe_text(status_text)}</span>
          </div>
        </div>
        """
    )


def _metric_card(
    title: str,
    value: str,
    subtitle: str,
    *,
    icon: str = "•",
    icon_class: str = "",
    small: bool = False,
) -> str:
    size_class = " ig-card-sm" if small else ""
    return (
        f'<div class="ig-card{size_class}">'
        f'<div class="ig-card-label"><span class="ig-card-icon {icon_class}">{_safe_text(icon)}</span>'
        f'<span>{_safe_text(title)}</span></div>'
        f'<div class="ig-card-value">{_safe_text(value)}</div>'
        f'<div class="ig-card-sub">{_safe_text(subtitle)}</div>'
        f"</div>"
    )


def _render_cards(cards: list[str]) -> None:
    columns = st.columns(len(cards), gap="medium")
    for column, card in zip(columns, cards):
        with column:
            _html(card)


def _render_empty_state(title: str, text: str, reset_key: str, reset_prefix: str) -> None:
    _html(
        f'<div class="ig-empty-panel"><div class="ig-empty-title">{_safe_text(title)}</div>'
        f'<div class="ig-empty-text">{_safe_text(text)}</div></div>'
    )
    if st.button("Сбросить фильтр", key=reset_key):
        _reset_prefix(reset_prefix)
        st.rerun()


def _copy_state_value(value: Any) -> Any:
    return list(value) if isinstance(value, list) else value


def _restore_persisted_state() -> None:
    saved = st.session_state.get(PERSISTED_STATE_KEY)
    if not isinstance(saved, dict):
        return
    for key, value in saved.items():
        if key not in st.session_state:
            st.session_state[key] = _copy_state_value(value)


def _snapshot_persisted_state() -> None:
    saved = st.session_state.get(PERSISTED_STATE_KEY)
    if not isinstance(saved, dict):
        saved = {}
    else:
        saved = dict(saved)
    for key, value in list(st.session_state.items()):
        if key == "nav_section" or (key.startswith(FILTER_PREFIXES) and not key.endswith("_reset")):
            saved[key] = _copy_state_value(value)
    st.session_state[PERSISTED_STATE_KEY] = saved


def _reset_prefix(prefix: str) -> None:
    for key in list(st.session_state.keys()):
        if key.startswith(prefix):
            del st.session_state[key]
    saved = st.session_state.get(PERSISTED_STATE_KEY)
    if isinstance(saved, dict):
        for key in list(saved.keys()):
            if key.startswith(prefix):
                saved.pop(key, None)


def _ensure_option(key: str, options: list[Any], default: Any) -> None:
    if key not in st.session_state or st.session_state[key] not in options:
        st.session_state[key] = default


def _ensure_token_list(key: str, valid_tokens: list[str]) -> list[str]:
    current = st.session_state.get(key)
    if not isinstance(current, list):
        current = []
    filtered = [token for token in current if token in valid_tokens]
    if filtered != current:
        st.session_state[key] = filtered
    return filtered


def _ensure_date(key: str, minimum: date, maximum: date, default: date) -> None:
    value = st.session_state.get(key)
    if not isinstance(value, date) or value < minimum or value > maximum:
        st.session_state[key] = default


def _tokens_for_options(options: list[tuple[Any, str]], prefix: str) -> tuple[list[str], dict[str, str], dict[str, Any]]:
    tokens: list[str] = []
    labels: dict[str, str] = {}
    token_to_key: dict[str, Any] = {}
    for key, label in options:
        token = f"{prefix}:{key!r}"
        tokens.append(token)
        labels[token] = label
        token_to_key[token] = key
    return tokens, labels, token_to_key


def _reset_button(key: str, prefix: str) -> None:
    if st.button("Сбросить фильтры", key=key, width="stretch"):
        _reset_prefix(prefix)
        st.rerun()


def _prepare_table(rows: list[dict[str, Any]], height: int = 320) -> None:
    st.dataframe(rows, hide_index=True, height=height, width="stretch")


def _chart(fig: Any) -> None:
    st.plotly_chart(fig, width="stretch", config=PLOT_CONFIG)


def _render_state_screen(outcome: LoadOutcome) -> None:
    kind = outcome.kind
    status_text, status_class, _ = _status_meta(kind)
    if kind == "waiting":
        title = "Готовим первую загрузку"
        text = (
            "Данные появятся автоматически после завершения первого запуска analytics_daily: "
            "загрузки RAW, расчёта витрин и проверки публикации."
        )
        kicker = "Ожидание публикации"
    elif kind == "updating":
        title = "Обновляем показатели"
        text = (
            "Витрины пересчитываются и проверяются. Прежние показатели скрыты до подтверждения "
            "новой публикации; экран обновится автоматически."
        )
        kicker = "Идёт обновление"
    elif kind == "failed":
        title = "Проверка данных не пройдена"
        text = (
            "Последняя попытка расчёта или проверки завершилась ошибкой, поэтому показатели закрыты. "
            "Проверьте запуск analytics_daily в Airflow и устраните причину; для открытия показателей "
            "нужен успешный повторный запуск DAG."
        )
        kicker = "Публикация не подтверждена"
    else:
        title = "Не удалось получить данные"
        text = (
            "Не удалось получить согласованный снимок витрин из ClickHouse. "
            "Повторите запрос или дождитесь автоматической проверки состояния."
        )
        kicker = "Временная недоступность"

    _html(
        f'<div class="ig-state-panel">'
        f'<div class="ig-state-kicker">{_safe_text(kicker)}</div>'
        f'<div class="ig-state-title">{_safe_text(title)}</div>'
        f'<div class="ig-state-text">{_safe_text(text)}</div>'
        f"</div>"
    )
    if kind == "error":
        if st.button("Повторить запрос", key="retry_request_button"):
            st.rerun()
    elif kind == "failed":
        if st.button("Проверить снова", key="retry_failed_button"):
            st.rerun()


def _render_funnel_panel(funnel: Any) -> None:
    total = funnel.registrations
    def width_share(value: int) -> str:
        if total <= 0:
            return "0%"
        width = Decimal(value) / Decimal(total) * Decimal(100)
        return f"{width.quantize(Decimal('0.01'))}%"

    step2_pct = format_percent(funnel.reg_to_dep)
    step3_pct = format_percent(funnel.dep_to_bet)
    end_pct = format_percent(funnel.end_to_end)
    rows = [
        ("Зарегистрировались", funnel.registrations, "100,00 %" if total > 0 else "—", "", width_share(funnel.registrations)),
        ("Внесли депозит", funnel.depositors, step2_pct, "", width_share(funnel.depositors)),
        (
            "Ставка в день депозита или позже",
            funnel.depositors_with_bet,
            step3_pct,
            " teal",
            width_share(funnel.depositors_with_bet),
        ),
    ]
    rows_html = "".join(
        f'<div class="ig-funnel-row"><div class="ig-funnel-head">'
        f'<span class="ig-funnel-name">{_safe_text(name)}</span>'
        f'<b>{_safe_text(format_count(count))}</b>'
        f'<span class="ig-funnel-pct">{_safe_text(percent)}</span></div>'
        f'<div class="ig-funnel-track"><div class="ig-funnel-fill{class_name}" style="width:{width};"></div></div></div>'
        for name, count, percent, class_name, width in rows
    )
    zero_note = ""
    if any(value is None for value in (funnel.reg_to_dep, funnel.dep_to_bet, funnel.end_to_end)):
        zero_note = (
            '<div class="ig-note" style="margin-top:8px;">'
            "«—» означает, что знаменатель равен нулю: например, в выборке нет депозиторов."
            "</div>"
        )
    _html(
        f"""
        <div class="ig-funnel-panel">
          <div class="ig-panel-title">Воронка игроков</div>
          <div class="ig-panel-sub">Конверсия относительно предыдущего шага</div>
          {rows_html}
          <div class="ig-funnel-footer">
            <span>От регистрации до ставки через депозит</span>
            <b>{_safe_text(end_pct)}</b>
          </div>
          {zero_note}
        </div>
        """
    )


def _render_overview(data: MartData, status_kind: str) -> None:
    overview = build_overview(data)
    ops_period, reg_period = (
        format_period_months(overview.operations_start, overview.operations_end),
        format_period_months(overview.registrations_start, overview.registrations_end),
    )
    boundary_text = format_date(overview.data_through)
    left, right = st.columns([3.15, 1.15], gap="medium")
    with left:
        _html(
            '<div class="ig-page-title">Обзор за весь период</div>'
            f'<div class="ig-page-sub">Операции за {_safe_text(ops_period)} · '
            f"Регистрации за {_safe_text(reg_period)}</div>"
        )
    with right:
        _html(
            '<div class="ig-boundary">Граница наблюдения D7'
            f"<strong>{_safe_text(boundary_text)}</strong></div>"
        )

    payment = overview.payments
    bet_avg_text = format_money_2(overview.bets.weighted_avg_usd) if overview.bets.weighted_avg_usd is not None else "—"
    d7_value = format_percent(overview.retention.share) if overview.retention.has_mature else "—"
    if overview.retention.has_mature:
        d7_sub = (
            f"{format_count(overview.retention.numerator)} из "
            f"{format_count(overview.retention.denominator)} игроков вернулись"
        )
    else:
        d7_sub = "Период наблюдения ещё не завершён"
    positive_bets = (
        f"{format_count(overview.bets.bet_count)} "
        f"{plural_ru(overview.bets.bet_count, 'положительная ставка', 'положительные ставки', 'положительных ставок')}"
    )
    cards = [
        _metric_card("Депозиты, USD", format_money_2(payment.deposit_sum_usd), operations_label(payment.deposit_count), icon="↙"),
        _metric_card("Выводы, USD", format_money_2(payment.withdrawal_sum_usd), operations_label(payment.withdrawal_count), icon="↗", icon_class="teal"),
        _metric_card("Средняя ставка, USD", bet_avg_text, positive_bets, icon="≋", icon_class="purple"),
        _metric_card("Удержание D7", d7_value, d7_sub, icon="↺", icon_class="teal"),
    ]
    _render_cards(cards)
    left, right = st.columns([1.55, 1.0], gap="medium")
    with left:
        with st.container(border=True, key="ig_panel_overview_payments"):
            _html(
                '<div class="ig-panel-title">Платежи по месяцам</div>'
                '<div class="ig-panel-sub">Сумма операций, тыс. USD</div>'
            )
            if overview.payment_months:
                _chart(payments_monthly_figure(overview.payment_months, "amount"))
                with st.expander("Таблица значений по месяцам", expanded=False):
                    _prepare_table(
                        [
                            {
                                "Месяц операции": format_month_short(row.month),
                                "Депозиты, USD": format_money_6(row.deposit_sum_usd),
                                "Депозиты, шт.": format_count(row.deposit_count),
                                "Выводы, USD": format_money_6(row.withdrawal_sum_usd),
                                "Выводы, шт.": format_count(row.withdrawal_count),
                            }
                            for row in overview.payment_months
                        ],
                        height=220,
                    )
            else:
                _html('<div class="ig-empty-text">За выбранный период данных нет</div>')
    with right:
        _render_funnel_panel(overview.funnel)
    with st.container(border=True, key="ig_panel_overview_d7"):
        _html(
            '<div class="ig-panel-title">Удержание D7 по месяцу регистрации</div>'
            '<div class="ig-panel-sub">Доля игроков, вернувшихся ровно на седьмой день</div>'
        )
        if overview.retention.has_mature and overview.retention_months:
            _chart(retention_overview_figure(overview.retention_months))
            with st.expander("Таблица значений по месяцам регистрации", expanded=False):
                _prepare_table(
                    [
                        {
                            "Месяц регистрации": format_month_short(row.month),
                            "Вернувшиеся": format_count(row.numerator),
                            "Регистрации": format_count(row.denominator),
                            "Доля D7": format_percent(row.share),
                        }
                        for row in overview.retention_months
                    ],
                    height=220,
                )
        else:
            _html(
                '<div class="ig-empty-text">Период наблюдения ещё не завершён — '
                "зрелых когорт для расчёта D7 пока нет.</div>"
            )
    _html(
        '<div class="ig-footer-row"><span>В расчёт D7 входят только когорты с полным периодом наблюдения.</span>'
        "<span>Последний месяц может быть представлен частично.</span></div>"
    )


def _payment_rows_table(records: list[PaymentRecord], cut: str) -> list[dict[str, Any]]:
    group_title = "Страна" if cut == CUT_COUNTRY else "Платёжный провайдер"
    return [
        {
            "Месяц операции": format_month_short(record.month),
            group_title: record.group_name,
            "Депозиты, шт.": format_count(record.deposit_count),
            "Депозиты, USD": format_money_6(record.deposit_sum_usd),
            "Выводы, шт.": format_count(record.withdrawal_count),
            "Выводы, USD": format_money_6(record.withdrawal_sum_usd),
        }
        for record in records
    ]


def _render_payments(data: MartData) -> None:
    _html(
        '<div class="ig-page-title">Платежи</div>'
        '<div class="ig-page-sub">Месяц операции и один активный разрез: страна или платёжный провайдер</div>'
    )
    months_all = sorted(
        {row.month for row in data.payments_by_country}
        | {row.month for row in data.payments_by_provider}
    )
    if not months_all:
        _render_empty_state(
            "За выбранный период данных нет",
            "В витринах платежей нет строк для отображения.",
            "payments_empty_reset",
            "payments_",
        )
        return

    _ensure_option("payments_cut", list(PAYMENT_CUT_LABELS.keys()), "Страна")
    _ensure_date("payments_start", months_all[0], months_all[-1], months_all[0])
    _ensure_date("payments_end", months_all[0], months_all[-1], months_all[-1])
    with st.container(border=True, key="ig_panel_payments_filters"):
        col_cut, col_start, col_end = st.columns([1.15, 1.0, 1.0], gap="medium")
        with col_cut:
            cut_label = st.segmented_control(
                "Разрез",
                options=list(PAYMENT_CUT_LABELS.keys()),
                key="payments_cut",
                selection_mode="single",
                required=True,
                wrap=True,
            )
        if cut_label not in PAYMENT_CUT_LABELS:
            cut_label = "Страна"
            st.session_state["payments_cut"] = cut_label
        cut = PAYMENT_CUT_LABELS[cut_label]
        with col_start:
            start_month = st.selectbox(
                "С месяца операции",
                options=months_all,
                key="payments_start",
                format_func=format_month_short,
            )
        with col_end:
            end_month = st.selectbox(
                "По месяц операции включительно",
                options=months_all,
                key="payments_end",
                format_func=format_month_short,
            )
        group_options = payment_group_options(data, cut)
        tokens, token_labels, token_to_key = _tokens_for_options(group_options, f"pay-{cut}")
        group_state_key = f"payments_groups_{cut}"
        _ensure_token_list(group_state_key, tokens)
        col_groups, col_reset = st.columns([4.0, 1.0], gap="medium", vertical_alignment="bottom")
        with col_groups:
            selected_tokens = st.multiselect(
                f"Группы: {cut_label.lower()} (пусто — все)",
                options=tokens,
                format_func=lambda token: token_labels.get(token, token),
                key=group_state_key,
                placeholder="Все группы",
            )
        with col_reset:
            _reset_button("payments_reset", "payments_")
    selected_keys = [token_to_key[token] for token in selected_tokens] if selected_tokens else None

    if start_month > end_month:
        _html(
            '<div class="ig-warning-box">Начало периода позже конца. '
            "Выберите корректный диапазон месяцев или сбросьте фильтры.</div>"
        )
        return

    records = payment_records(data, cut)
    filtered = filter_payments(records, start_month, end_month, selected_keys)
    if not filtered:
        _render_empty_state(
            "За выбранный период данных нет",
            "Для выбранных месяца и группы нет строк платежей. Измените фильтр или сбросьте его.",
            "payments_empty_reset",
            "payments_",
        )
        return

    summary = summarize_payments(filtered)
    _render_cards(
        [
            _metric_card(
                "Депозиты за период, USD",
                format_money_2(summary.deposit_sum_usd),
                operations_label(summary.deposit_count),
                icon="↙",
                small=True,
            ),
            _metric_card(
                "Выводы за период, USD",
                format_money_2(summary.withdrawal_sum_usd),
                operations_label(summary.withdrawal_count),
                icon="↗",
                icon_class="teal",
                small=True,
            ),
        ]
    )
    st.caption(
        "Итоги и графики построены по выбранным строкам одного разреза; нули в группах только с одним видом операций сохранены."
    )

    monthly = payments_monthly(filtered)
    groups = payments_group_comparison(filtered)
    top_groups = groups[:12]
    period_label = format_period_months(start_month, end_month)
    if selected_keys is None:
        groups_label = "все группы"
    elif len(selected_keys) == 1:
        groups_label = token_labels.get(selected_tokens[0], "1 группа")
    else:
        groups_label = f"выбрано групп: {len(selected_keys)}"

    st.write("")
    with st.container(border=True, key="ig_panel_payments_amounts"):
        _html(
            '<div class="ig-panel-title">Суммы депозитов и выводов по месяцам</div>'
            f'<div class="ig-panel-sub">Период: {_safe_text(period_label)} · {_safe_text(groups_label)} · '
            "USD; подсказка показывает точную сумму и число операций</div>"
        )
        _chart(payments_monthly_figure(monthly, "amount"))
    st.write("")
    left, right = st.columns([1.0, 1.25], gap="medium")
    with left:
        with st.container(border=True, key="ig_panel_payments_counts"):
            _html(
                '<div class="ig-panel-title">Количество операций по месяцам</div>'
                '<div class="ig-panel-sub">Депозиты и выводы отдельно</div>'
            )
            _chart(payments_monthly_figure(monthly, "count"))
    with right:
        with st.container(border=True, key="ig_panel_payments_groups"):
            _html(
                '<div class="ig-panel-title">Сравнение групп за выбранный период</div>'
                f'<div class="ig-panel-sub">Период: {_safe_text(period_label)} · суммы депозитов и выводов, тыс. USD</div>'
            )
            _chart(payments_groups_figure(top_groups, period_label))
            if len(groups) > len(top_groups):
                st.caption(
                    f"На графике показаны 12 групп с наибольшим оборотом из {len(groups)}; "
                    "полный список доступен в таблице ниже."
                )

    with st.expander("Итоги по группам за выбранный период", expanded=False):
        group_title = "Страна" if cut == CUT_COUNTRY else "Платёжный провайдер"
        group_rows = [
            {
                group_title: group.group_name,
                "Депозиты, шт.": format_count(group.deposit_count),
                "Депозиты, USD": format_money_6(group.deposit_sum_usd),
                "Выводы, шт.": format_count(group.withdrawal_count),
                "Выводы, USD": format_money_6(group.withdrawal_sum_usd),
            }
            for group in groups
        ]
        _prepare_table(group_rows)

    st.markdown('<div class="ig-panel-title" style="margin-top:12px;">Детальная таблица</div>', unsafe_allow_html=True)
    st.caption("Одна строка на месяц и группу; суммы в USD показаны с точностью до шести знаков.")
    _prepare_table(_payment_rows_table(filtered, cut))


def _bet_table_rows(records: list[Any]) -> list[dict[str, Any]]:
    return [
        {
            "Месяц ставки": format_month_short(record.month),
            "Группа": record.group_name,
            "Ставок": format_count(record.bet_count),
            "Сумма, USD": format_money_6(record.bet_sum_usd),
            "Средняя, USD": format_avg(record.bet_avg_usd),
            "Медиана, USD": format_median(record.bet_median_usd),
        }
        for record in records
    ]


def _render_bets(data: MartData) -> None:
    _html(
        '<div class="ig-page-title">Ставки</div>'
        '<div class="ig-page-sub">Денежная статистика положительных ставок по месяцам; нулевые ставки в неё не входят</div>'
    )
    months_all = sorted(
        {row.month for row in data.bets_by_country}
        | {row.month for row in data.bets_by_provider}
    )
    if not months_all:
        _render_empty_state(
            "За выбранный период данных нет",
            "В витринах ставок нет строк для отображения.",
            "bets_empty_reset",
            "bets_",
        )
        return

    _ensure_option("bets_cut", list(BETS_CUT_LABELS.keys()), "Страна")
    _ensure_date("bets_start", months_all[0], months_all[-1], months_all[0])
    _ensure_date("bets_end", months_all[0], months_all[-1], months_all[-1])
    with st.container(border=True, key="ig_panel_bets_filters"):
        col_cut, col_start, col_end = st.columns([1.15, 1.0, 1.0], gap="medium")
        with col_cut:
            cut_label = st.segmented_control(
                "Разрез",
                options=list(BETS_CUT_LABELS.keys()),
                key="bets_cut",
                selection_mode="single",
                required=True,
                wrap=True,
            )
        if cut_label not in BETS_CUT_LABELS:
            cut_label = "Страна"
            st.session_state["bets_cut"] = cut_label
        cut = BETS_CUT_LABELS[cut_label]
        with col_start:
            start_month = st.selectbox(
                "С месяца ставки",
                options=months_all,
                key="bets_start",
                format_func=format_month_short,
            )
        with col_end:
            end_month = st.selectbox(
                "По месяц ставки включительно",
                options=months_all,
                key="bets_end",
                format_func=format_month_short,
            )
        options = bet_group_options(data, cut)
        tokens, token_labels, token_to_key = _tokens_for_options(options, f"bet-{cut}")
        default_key = default_bet_group(data, cut)
        default_token = next(
            (token for token in tokens if token_to_key[token] == default_key),
            tokens[0] if tokens else None,
        )
        group_state_key = f"bets_group_{cut}"
        if default_token is not None:
            _ensure_option(group_state_key, tokens, default_token)
        col_group, col_reset = st.columns([4.0, 1.0], gap="medium", vertical_alignment="bottom")
        with col_group:
            selected_token = st.selectbox(
                f"Группа: {cut_label.lower()}",
                options=tokens,
                key=group_state_key,
                format_func=lambda token: token_labels.get(token, token),
            )
        with col_reset:
            _reset_button("bets_reset", "bets_")
    if not selected_token or selected_token not in token_to_key:
        _render_empty_state(
            "За выбранный период данных нет",
            "В выбранном разрезе нет доступных групп.",
            "bets_empty_reset",
            "bets_",
        )
        return
    group_key = token_to_key[selected_token]
    group_name = token_labels[selected_token]

    if start_month > end_month:
        _html(
            '<div class="ig-warning-box">Начало периода позже конца. '
            "Выберите корректный диапазон месяцев или сбросьте фильтры.</div>"
        )
        return

    records = bet_records(data, cut)
    filtered = filter_bets(records, start_month, end_month, group_key)
    if not filtered:
        _render_empty_state(
            "За выбранный период данных нет",
            "У выбранной группы нет ставок за указанные месяцы. Измените период или группу.",
            "bets_empty_reset",
            "bets_",
        )
        return

    summary = summarize_bets(filtered)
    weighted_avg_text = format_money_2(summary.weighted_avg_usd) if summary.weighted_avg_usd is not None else "—"
    _render_cards(
        [
            _metric_card("Взвешенная средняя за период, USD", weighted_avg_text, "Сумма / число ставок за период; медиана за период не усредняется", icon="≋", icon_class="purple", small=True),
            _metric_card("Сумма ставок за период, USD", format_money_2(summary.bet_sum_usd), bets_label(summary.bet_count), icon="↗", small=True),
        ]
    )

    st.write("")
    with st.container(border=True, key="ig_panel_bets_monthly"):
        _html(
            f'<div class="ig-panel-title">Ставки по месяцам · {_safe_text(group_name)}</div>'
            f'<div class="ig-panel-sub">Период: {_safe_text(format_period_months(start_month, end_month))} · '
            "средняя и медиана в USD; медиана относится только к паре «месяц + группа»</div>"
        )
        _chart(bets_monthly_figure(filtered, group_name))
    st.caption(
        "Средняя по нескольким месяцам считается как сумма bet_sum_usd, делённая на сумму bet_count. "
        "Медиана показана только по месяцам выбранной группы и не заменяется средней или медианой периода."
    )

    st.markdown('<div class="ig-panel-title" style="margin-top:12px;">Детальная таблица по месяцам</div>', unsafe_allow_html=True)
    st.caption("Точные значения: сумма — 6 знаков, средняя — до 12 знаков, медиана — до 7 знаков.")
    _prepare_table(_bet_table_rows(filtered))

    st.write("")
    _ensure_option("bets_compare_month", months_all, months_all[-1])
    compare_month = st.session_state["bets_compare_month"]
    with st.container(border=True, key="ig_panel_bets_comparison"):
        _html(
            '<div class="ig-panel-title">Сравнение групп за один месяц</div>'
            f'<div class="ig-panel-sub">Месяц: {_safe_text(format_month_short(compare_month))} · '
            "средняя и медиана в USD</div>"
        )
        compare_month = st.selectbox(
            "Месяц сравнения",
            options=months_all,
            key="bets_compare_month",
            format_func=format_month_short,
        )
        comparison = bets_comparison(records, compare_month)
        if not comparison:
            _html('<div class="ig-empty-text">За выбранный месяц данных нет.</div>')
        else:
            top_comparison = comparison[:12]
            _chart(bets_comparison_figure(top_comparison, format_month_short(compare_month)))
            if len(comparison) > len(top_comparison):
                st.caption(
                    f"Показаны 12 групп с наибольшим числом ставок из {len(comparison)}; "
                    "все значения доступны в таблице ниже."
                )
            with st.expander("Все группы за выбранный месяц", expanded=False):
                _prepare_table(_bet_table_rows(comparison))


def _render_funnel(data: MartData) -> None:
    _html(
        '<div class="ig-page-title">Воронка</div>'
        '<div class="ig-page-sub">День регистрации определяет состав когорты; последующие события учитываются за всё доступное время</div>'
    )
    rows = data.conversion_daily
    if not rows:
        _render_empty_state(
            "За выбранный период данных нет",
            "В витрине воронки нет строк для отображения.",
            "funnel_empty_reset",
            "funnel_",
        )
        return
    min_date = min(row.registration_date for row in rows)
    max_date = max(row.registration_date for row in rows)
    _ensure_date("funnel_start", min_date, max_date, min_date)
    _ensure_date("funnel_end", min_date, max_date, max_date)
    with st.container(border=True, key="ig_panel_funnel_filters"):
        col_start, col_end, col_reset = st.columns([1.0, 1.0, 0.8], gap="medium", vertical_alignment="bottom")
        with col_start:
            start_date = st.date_input(
                "С даты регистрации",
                key="funnel_start",
                min_value=min_date,
                max_value=max_date,
                format="DD.MM.YYYY",
            )
        with col_end:
            end_date = st.date_input(
                "По дату регистрации включительно",
                key="funnel_end",
                min_value=min_date,
                max_value=max_date,
                format="DD.MM.YYYY",
            )
        with col_reset:
            _reset_button("funnel_reset", "funnel_")
    if start_date > end_date:
        _html(
            '<div class="ig-warning-box">Начало периода позже конца. '
            "Выберите корректный диапазон дат или сбросьте фильтры.</div>"
        )
        return
    filtered = filter_conversion(rows, start_date, end_date)
    if not filtered:
        _render_empty_state(
            "За выбранный период данных нет",
            "За выбранный диапазон дат регистрации нет строк. Измените период или сбросьте фильтр.",
            "funnel_empty_reset",
            "funnel_",
        )
        return

    summary = summarize_conversion(filtered)
    _render_cards(
        [
            _metric_card("Зарегистрировались", format_count(summary.registrations), f"{cohorts_label(len(filtered))} в выборке", icon="1", small=True),
            _metric_card(
                "Внесли депозит",
                format_count(summary.depositors),
                f"Регистрация → депозит: {format_percent(summary.reg_to_dep)}",
                icon="2",
                icon_class="teal",
                small=True,
            ),
            _metric_card(
                "Ставка в день депозита или позже",
                format_count(summary.depositors_with_bet),
                f"Депозит → ставка: {format_percent(summary.dep_to_bet)}",
                icon="3",
                icon_class="teal",
                small=True,
            ),
            _metric_card(
                "Сквозная конверсия",
                format_percent(summary.end_to_end),
                "От регистрации до ставки через депозит",
                icon="↗",
                icon_class="purple",
                small=True,
            ),
        ]
    )
    if any(value is None for value in (summary.reg_to_dep, summary.dep_to_bet, summary.end_to_end)):
        st.caption("«—» означает, что знаменатель равен нулю: например, в выборке нет депозиторов.")
    else:
        st.caption(
            "Конверсия считается по суммарным числителям и знаменателям: "
            "sum(depositors)/sum(registrations), sum(depositors_with_bet)/sum(depositors), "
            "sum(depositors_with_bet)/sum(registrations)."
        )

    st.write("")
    with st.container(border=True, key="ig_panel_funnel_daily"):
        _html(
            '<div class="ig-panel-title">Динамика конверсий по дням регистрации</div>'
            f'<div class="ig-panel-sub">Период: {_safe_text(format_date(start_date))} – {_safe_text(format_date(end_date))} · '
            "пропуски не соединяются линией; ставка в день первого успешного депозита засчитывается</div>"
        )
        _chart(funnel_daily_figure(conversion_daily_series(filtered)))
    with st.expander("Таблица когорт по дням регистрации", expanded=True):
        table_rows = []
        for point in conversion_daily_series(filtered):
            table_rows.append(
                {
                    "Дата регистрации": format_date(point.registration_date),
                    "Регистрации": format_count(point.registrations),
                    "Депозиторы": format_count(point.depositors),
                    "Депозиторы со ставкой": format_count(point.depositors_with_bet),
                    "Регистрация → депозит": format_percent(point.reg_to_dep),
                    "Депозит → ставка": format_percent(point.dep_to_bet),
                    "Сквозная": format_percent(point.end_to_end),
                }
            )
        _prepare_table(table_rows)


def _render_retention(data: MartData) -> None:
    _html(
        '<div class="ig-page-title">Удержание D7</div>'
        '<div class="ig-page-sub">Доля игроков, вернувшихся ровно на седьмой день после регистрации</div>'
    )
    rows = data.retention_daily
    boundary = retention_boundary(rows)
    _html(f'<div class="ig-note">Граница наблюдения D7: <b>{_safe_text(format_date(boundary))}</b></div>')
    if not rows:
        _render_empty_state(
            "За выбранный период данных нет",
            "В витрине удержания нет строк для отображения.",
            "retention_empty_reset",
            "retention_",
        )
        return
    min_date = min(row.registration_date for row in rows)
    max_date = max(row.registration_date for row in rows)
    _ensure_date("retention_start", min_date, max_date, min_date)
    _ensure_date("retention_end", min_date, max_date, max_date)
    _ensure_option("retention_granularity", ["По дням", "По месяцам"], "По дням")
    with st.container(border=True, key="ig_panel_retention_filters"):
        col_start, col_end, col_gran, col_reset = st.columns(
            [1.0, 1.0, 1.05, 0.8], gap="medium", vertical_alignment="bottom"
        )
        with col_start:
            start_date = st.date_input(
                "С даты регистрации",
                key="retention_start",
                min_value=min_date,
                max_value=max_date,
                format="DD.MM.YYYY",
            )
        with col_end:
            end_date = st.date_input(
                "По дату регистрации включительно",
                key="retention_end",
                min_value=min_date,
                max_value=max_date,
                format="DD.MM.YYYY",
            )
        with col_gran:
            granularity = st.segmented_control(
                "Гранулярность графика",
                options=["По дням", "По месяцам"],
                key="retention_granularity",
                selection_mode="single",
                required=True,
                wrap=True,
            )
        if granularity not in ("По дням", "По месяцам"):
            granularity = "По дням"
            st.session_state["retention_granularity"] = granularity
        with col_reset:
            _reset_button("retention_reset", "retention_")
    if start_date > end_date:
        _html(
            '<div class="ig-warning-box">Начало периода позже конца. '
            "Выберите корректный диапазон дат или сбросьте фильтры.</div>"
        )
        return
    filtered = filter_retention(rows, start_date, end_date)
    if not filtered:
        _render_empty_state(
            "За выбранный период данных нет",
            "За выбранный диапазон дат регистрации нет строк. Измените период или сбросьте фильтр.",
            "retention_empty_reset",
            "retention_",
        )
        return

    summary = summarize_retention(filtered)
    if summary.has_mature:
        share_text = format_percent(summary.share)
        share_sub = (
            f"{format_count(summary.numerator)} из {format_count(summary.denominator)} игроков вернулись"
        )
    else:
        share_text = "—"
        share_sub = "Период наблюдения ещё не завершён"
    numerator_text = format_count(summary.numerator) if summary.has_mature else "—"
    numerator_sub = (
        "числитель по зрелым когортам" if summary.has_mature else "зрелых когорт пока нет"
    )
    _render_cards(
        [
            _metric_card("Удержание D7", share_text, share_sub, icon="↺", icon_class="teal", small=True),
            _metric_card("Вернувшиеся на D7", numerator_text, numerator_sub, icon="✓", small=True),
            _metric_card("Зрелые когорты", format_count(summary.mature_cohorts), f"из {format_count(summary.total_cohorts)} когорт в выборке", icon="▦", small=True),
        ]
    )
    if not summary.has_mature:
        _html(
            '<div class="ig-warning-box">Период наблюдения ещё не завершён: '
            "в выбранном диапазоне нет зрелых когорт D7. Незрелые строки остаются видимыми в таблице.</div>"
        )
    elif summary.immature_cohorts:
        st.caption(
            f"В выборке {format_count(summary.immature_cohorts)} незрелых когорт: они не входят в итог и на график, "
            "но остаются в таблице."
        )

    st.write("")
    with st.container(border=True, key="ig_panel_retention_chart"):
        title = (
            "Удержание D7 по дням регистрации" if granularity == "По дням" else "Удержание D7 по месяцам регистрации"
        )
        _html(
            f'<div class="ig-panel-title">{_safe_text(title)}</div>'
            f'<div class="ig-panel-sub">Период: {_safe_text(format_date(start_date))} – {_safe_text(format_date(end_date))} · '
            "активность: допустимый депозит, вывод или ставка ровно на D7; "
            "незрелые значения не соединяются и не показываются как нули</div>"
        )
        if summary.has_mature:
            if granularity == "По дням":
                _chart(retention_daily_figure(retention_daily_series(filtered)))
            else:
                _chart(retention_monthly_detail_figure(retention_monthly_series(filtered)))
        else:
            _html(
                '<div class="ig-empty-text">Период наблюдения ещё не завершён — '
                "построить график D7 по зрелым когортам пока нельзя.</div>"
            )

    st.markdown('<div class="ig-panel-title" style="margin-top:12px;">Таблица когорт</div>', unsafe_allow_html=True)
    st.caption(
        "Незрелые когорты отмечены «Нет»; их возвраты и доля неизвестны (—) до наступления D7. "
        "У зрелой когорты без возвратов отображаются 0 и 0,00 %."
    )
    table_rows = []
    for point in retention_daily_series(filtered):
        table_rows.append(
            {
                "Дата регистрации": format_date(point.registration_date),
                "Регистрации": format_count(point.registrations),
                "Зрелость": "Да" if point.is_mature else "Нет",
                "Вернувшиеся": format_count(point.retained_d7) if point.is_mature and point.retained_d7 is not None else "—",
                "Доля D7": format_percent(point.share) if point.is_mature else "—",
            }
        )
    _prepare_table(table_rows, height=360)


def _render_dashboard_fragment() -> None:
    _restore_persisted_state()
    _snapshot_persisted_state()
    config = ClickHouseConfig.from_env()
    outcome = load_consistent_snapshot(lambda: ClickHouseReader(config), max_attempts=2)
    desired_interval = REFRESH_READY_SECONDS if outcome.kind == "ready" else REFRESH_WAITING_SECONDS
    if st.session_state.get("refresh_interval") != desired_interval:
        st.session_state["refresh_interval"] = desired_interval
        st.rerun(scope="app")

    _render_topbar(outcome.kind)
    if outcome.kind != "ready" or outcome.data is None:
        _render_state_screen(outcome)
        return

    if "nav_section" not in st.session_state or st.session_state["nav_section"] not in SECTIONS:
        st.session_state["nav_section"] = "Обзор"
    section = st.segmented_control(
        "Разделы",
        options=SECTIONS,
        key="nav_section",
        label_visibility="collapsed",
        selection_mode="single",
        required=True,
        wrap=True,
    )
    if section not in SECTIONS:
        section = "Обзор"
        st.session_state["nav_section"] = section

    try:
        if section == "Обзор":
            _render_overview(outcome.data, outcome.kind)
        elif section == "Платежи":
            _render_payments(outcome.data)
        elif section == "Ставки":
            _render_bets(outcome.data)
        elif section == "Воронка":
            _render_funnel(outcome.data)
        else:
            _render_retention(outcome.data)
    except DataContractError:
        _render_topbar("error")
        _render_state_screen(LoadOutcome("error", safe_reason="invalid_data"))
    else:
        _snapshot_persisted_state()


st.set_page_config(
    page_title="Аналитика игроков · Аналитический дашборд",
    layout="wide",
    initial_sidebar_state="collapsed",
)
_html(CSS)
if "refresh_interval" not in st.session_state:
    st.session_state["refresh_interval"] = REFRESH_WAITING_SECONDS
_refresh_interval = st.session_state.get("refresh_interval", REFRESH_WAITING_SECONDS)


@st.fragment(run_every=_refresh_interval)
def _dashboard_fragment() -> None:
    try:
        _render_dashboard_fragment()
    except Exception:
        _render_topbar("error")
        _render_state_screen(LoadOutcome("error", safe_reason="unexpected"))


_dashboard_fragment()
