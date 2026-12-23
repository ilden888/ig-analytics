{% set expected_models = [
    'stg_registrations',
    'stg_deposits',
    'stg_withdrawals',
    'stg_bets',
    'stg_currency_rates',
    'stg_games',
    'stg_games_providers',
    'stg_payment_providers',
    'stg_fx_rates_daily',
    'stg_quality_issues'
] %}
{% set expected_types = [
    ('stg_registrations', 'player_id', 'Nullable(UInt32)'),
    ('stg_registrations', 'registration_date', 'Nullable(Date)'),
    ('stg_registrations', 'registration_type_name', 'Nullable(String)'),
    ('stg_registrations', 'country_code', 'Nullable(String)'),
    ('stg_registrations', 'is_cohort_eligible', 'UInt8'),
    ('stg_registrations', 'cohort_exclusion_reason', 'Nullable(String)'),
    ('stg_deposits', 'id', 'Nullable(UInt32)'),
    ('stg_deposits', 'player_id', 'Nullable(UInt32)'),
    ('stg_deposits', 'deposit_date', 'Nullable(Date)'),
    ('stg_deposits', 'payment_provider_id', 'Nullable(UInt32)'),
    ('stg_deposits', 'is_payment_provider_unknown', 'UInt8'),
    ('stg_deposits', 'amount_cur', 'Nullable(Decimal(18, 2))'),
    ('stg_deposits', 'currency_code', 'Nullable(String)'),
    ('stg_deposits', 'is_successful_deposit', 'UInt8'),
    ('stg_deposits', 'deposit_exclusion_reason', 'Nullable(String)'),
    ('stg_withdrawals', 'id', 'Nullable(UInt32)'),
    ('stg_withdrawals', 'player_id', 'Nullable(UInt32)'),
    ('stg_withdrawals', 'withdrawal_date', 'Nullable(Date)'),
    ('stg_withdrawals', 'payment_provider_id', 'Nullable(UInt32)'),
    ('stg_withdrawals', 'is_payment_provider_unknown', 'UInt8'),
    ('stg_withdrawals', 'amount_cur', 'Nullable(Decimal(18, 2))'),
    ('stg_withdrawals', 'currency_code', 'Nullable(String)'),
    ('stg_withdrawals', 'is_valid_withdrawal', 'UInt8'),
    ('stg_withdrawals', 'withdrawal_exclusion_reason', 'Nullable(String)'),
    ('stg_bets', 'id', 'Nullable(UInt32)'),
    ('stg_bets', 'player_id', 'Nullable(UInt32)'),
    ('stg_bets', 'game_date', 'Nullable(Date)'),
    ('stg_bets', 'game_id', 'Nullable(UInt32)'),
    ('stg_bets', 'bet_amount_cur', 'Nullable(Decimal(18, 2))'),
    ('stg_bets', 'win_amount_cur', 'Nullable(Decimal(18, 2))'),
    ('stg_bets', 'currency_code', 'Nullable(String)'),
    ('stg_bets', 'is_game_activity', 'UInt8'),
    ('stg_bets', 'game_activity_exclusion_reason', 'Nullable(String)'),
    ('stg_bets', 'is_bet_metric_eligible', 'UInt8'),
    ('stg_bets', 'bet_metric_exclusion_reason', 'Nullable(String)'),
    ('stg_bets', 'win_amount_validation_reason', 'Nullable(String)'),
    ('stg_currency_rates', 'currency_date', 'Nullable(Date)'),
    ('stg_currency_rates', 'currency_code', 'Nullable(String)'),
    ('stg_currency_rates', 'cur_to_usd_rate', 'Nullable(Decimal(18, 4))'),
    ('stg_currency_rates', 'is_valid_currency_rate', 'UInt8'),
    ('stg_currency_rates', 'rate_exclusion_reason', 'Nullable(String)'),
    ('stg_games', 'game_id', 'Nullable(UInt32)'),
    ('stg_games', 'game_name', 'Nullable(String)'),
    ('stg_games', 'provider_id', 'Nullable(UInt32)'),
    ('stg_games', 'validation_reason', 'Nullable(String)'),
    ('stg_games_providers', 'provider_id', 'Nullable(UInt32)'),
    ('stg_games_providers', 'provider_name', 'Nullable(String)'),
    ('stg_games_providers', 'validation_reason', 'Nullable(String)'),
    ('stg_payment_providers', 'provider_id', 'Nullable(UInt32)'),
    ('stg_payment_providers', 'provider_name', 'Nullable(String)'),
    ('stg_payment_providers', 'validation_reason', 'Nullable(String)'),
    ('stg_fx_rates_daily', 'currency_date', 'Date'),
    ('stg_fx_rates_daily', 'currency_code', 'String'),
    ('stg_fx_rates_daily', 'rate_to_usd', 'Nullable(Decimal(18, 4))'),
    ('stg_fx_rates_daily', 'source_rate_date', 'Nullable(Date)'),
    ('stg_fx_rates_daily', 'rate_age_days', 'Nullable(UInt8)'),
    ('stg_fx_rates_daily', 'is_fallback', 'UInt8'),
    ('stg_fx_rates_daily', 'status', 'String'),
    ('stg_fx_rates_daily', 'source_rows', 'UInt64'),
    ('stg_fx_rates_daily', 'valid_positive_values', 'UInt64'),
    ('stg_quality_issues', 'source', 'String'),
    ('stg_quality_issues', 'row_key', 'String'),
    ('stg_quality_issues', 'reason_code', 'String'),
    ('stg_quality_issues', 'severity', 'String'),
    ('stg_quality_issues', 'action', 'String'),
    ('stg_quality_issues', 'detail', 'Nullable(String)')
] %}

with _model_refs as (
    {% for model in expected_models %}
    select 1 as marker from {{ ref(model) }} limit 0{% if not loop.last %} union all{% endif %}
    {% endfor %}
),
expected_objects as (
    {% for model in expected_models %}
    select '{{ model }}' as table_name{% if not loop.last %} union all{% endif %}
    {% endfor %}
),
actual_objects as (
    select name as table_name, engine
    from system.tables
    where database = '{{ target.schema }}'
      and name in (
          {% for model in expected_models %}'{{ model }}'{% if not loop.last %}, {% endif %}{% endfor %}
      )
),
expected_column_types as (
    {% for model, column, expected_type in expected_types %}
    select '{{ model }}' as table_name, '{{ column }}' as column_name, '{{ expected_type }}' as expected_type
    {% if not loop.last %}union all{% endif %}
    {% endfor %}
),
actual_column_types as (
    select table as table_name, name as column_name, type
    from system.columns
    where database = '{{ target.schema }}'
)

select 'missing_view' as issue, e.table_name as object_name, '' as detail
from expected_objects as e
left anti join actual_objects as a
    on e.table_name = a.table_name
union all
select 'wrong_engine', a.table_name, a.engine
from actual_objects as a
where a.engine != 'View'
union all
select 'wrong_column_type', concat(e.table_name, '.', e.column_name),
       concat('expected=', e.expected_type, ',actual=', coalesce(a.type, ''))
from expected_column_types as e
left join actual_column_types as a
    on a.table_name = e.table_name
   and a.column_name = e.column_name
where coalesce(a.type, '') != e.expected_type
