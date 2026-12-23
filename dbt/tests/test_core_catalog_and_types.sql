{% set expected_views = [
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
{% set expected_tables = [
    'dim_players',
    'dim_game_providers',
    'dim_games',
    'dim_payment_providers',
    'dim_currency_rates',
    'fct_deposits',
    'fct_withdrawals',
    'fct_bets',
    'fct_player_activity'
] %}
{% set expected_types = [
    ('dim_players', 'player_id', 'Nullable(UInt32)'),
    ('dim_players', 'registration_date', 'Nullable(Date)'),
    ('dim_players', 'country_code', 'Nullable(String)'),
    ('dim_players', 'is_cohort_eligible', 'UInt8'),
    ('dim_game_providers', 'provider_id', 'Nullable(UInt32)'),
    ('dim_game_providers', 'provider_name', 'Nullable(String)'),
    ('dim_games', 'game_id', 'Nullable(UInt32)'),
    ('dim_games', 'provider_id', 'Nullable(UInt32)'),
    ('dim_payment_providers', 'payment_provider_key', 'Int64'),
    ('dim_payment_providers', 'payment_provider_id', 'Nullable(UInt32)'),
    ('dim_payment_providers', 'provider_name', 'String'),
    ('dim_payment_providers', 'is_unknown', 'UInt8'),
    ('dim_currency_rates', 'currency_date', 'Date'),
    ('dim_currency_rates', 'currency_code', 'String'),
    ('dim_currency_rates', 'rate_to_usd', 'Nullable(Decimal(18, 4))'),
    ('dim_currency_rates', 'source_rate_date', 'Nullable(Date)'),
    ('dim_currency_rates', 'rate_age_days', 'Nullable(UInt8)'),
    ('dim_currency_rates', 'is_fallback', 'UInt8'),
    ('dim_currency_rates', 'status', 'String'),
    ('fct_deposits', 'id', 'Nullable(UInt32)'),
    ('fct_deposits', 'player_id', 'Nullable(UInt32)'),
    ('fct_deposits', 'event_date', 'Nullable(Date)'),
    ('fct_deposits', 'payment_provider_key', 'Nullable(Int64)'),
    ('fct_deposits', 'amount_cur', 'Nullable(Decimal(18, 2))'),
    ('fct_deposits', 'rate_to_usd', 'Nullable(Decimal(18, 4))'),
    ('fct_deposits', 'source_rate_date', 'Nullable(Date)'),
    ('fct_deposits', 'rate_status', 'Nullable(String)'),
    ('fct_deposits', 'amount_usd', 'Nullable(Decimal(38, 6))'),
    ('fct_deposits', 'is_successful_deposit', 'UInt8'),
    ('fct_deposits', 'batch_version', 'UInt64'),
    ('fct_deposits', 'batch_id', 'String'),
    ('fct_deposits', 'row_hash', 'String'),
    ('fct_withdrawals', 'id', 'Nullable(UInt32)'),
    ('fct_withdrawals', 'player_id', 'Nullable(UInt32)'),
    ('fct_withdrawals', 'event_date', 'Nullable(Date)'),
    ('fct_withdrawals', 'payment_provider_key', 'Nullable(Int64)'),
    ('fct_withdrawals', 'amount_cur', 'Nullable(Decimal(18, 2))'),
    ('fct_withdrawals', 'rate_to_usd', 'Nullable(Decimal(18, 4))'),
    ('fct_withdrawals', 'source_rate_date', 'Nullable(Date)'),
    ('fct_withdrawals', 'rate_status', 'Nullable(String)'),
    ('fct_withdrawals', 'amount_usd', 'Nullable(Decimal(38, 6))'),
    ('fct_withdrawals', 'is_valid_withdrawal', 'UInt8'),
    ('fct_withdrawals', 'batch_version', 'UInt64'),
    ('fct_withdrawals', 'batch_id', 'String'),
    ('fct_withdrawals', 'row_hash', 'String'),
    ('fct_bets', 'id', 'Nullable(UInt32)'),
    ('fct_bets', 'player_id', 'Nullable(UInt32)'),
    ('fct_bets', 'event_date', 'Nullable(Date)'),
    ('fct_bets', 'game_id', 'Nullable(UInt32)'),
    ('fct_bets', 'bet_amount_cur', 'Nullable(Decimal(18, 2))'),
    ('fct_bets', 'win_amount_cur', 'Nullable(Decimal(18, 2))'),
    ('fct_bets', 'rate_to_usd', 'Nullable(Decimal(18, 4))'),
    ('fct_bets', 'source_rate_date', 'Nullable(Date)'),
    ('fct_bets', 'rate_status', 'Nullable(String)'),
    ('fct_bets', 'bet_amount_usd', 'Nullable(Decimal(38, 6))'),
    ('fct_bets', 'win_amount_usd', 'Nullable(Decimal(38, 6))'),
    ('fct_bets', 'is_game_activity', 'UInt8'),
    ('fct_bets', 'is_bet_metric_eligible', 'UInt8'),
    ('fct_bets', 'batch_version', 'UInt64'),
    ('fct_bets', 'batch_id', 'String'),
    ('fct_bets', 'row_hash', 'String'),
    ('fct_player_activity', 'player_id', 'UInt32'),
    ('fct_player_activity', 'activity_date', 'Date'),
    ('fct_player_activity', 'deposit_events', 'UInt64'),
    ('fct_player_activity', 'withdrawal_events', 'UInt64'),
    ('fct_player_activity', 'bet_events', 'UInt64'),
    ('fct_player_activity', 'has_deposit', 'UInt8'),
    ('fct_player_activity', 'has_withdrawal', 'UInt8'),
    ('fct_player_activity', 'has_bet', 'UInt8')
] %}

with _model_refs as (
    {% for model in expected_views %}
    select 1 as marker from {{ ref(model) }} limit 0
    union all
    {% endfor %}
    {% for model in expected_tables %}
    select 1 as marker from {{ ref(model) }} limit 0{% if not loop.last %} union all{% endif %}
    {% endfor %}
),
expected_objects as (
    {% for name in expected_views %}
    select '{{ name }}' as object_name, 'View' as expected_engine
    union all
    {% endfor %}
    {% for name in expected_tables %}
    select '{{ name }}' as object_name, 'MergeTree' as expected_engine{% if not loop.last %} union all{% endif %}
    {% endfor %}
),
actual_objects as (
    select name as object_name, engine
    from system.tables
    where database = '{{ target.schema }}'
      and name in (
          {% for name in expected_views %}'{{ name }}', {% endfor %}
          {% for name in expected_tables %}'{{ name }}'{% if not loop.last %}, {% endif %}{% endfor %}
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

select 'missing_object' as issue, e.object_name as object_name, '' as detail
from expected_objects as e
left anti join actual_objects as a
    on e.object_name = a.object_name
union all
select 'wrong_engine', a.object_name, concat('expected=', e.expected_engine, ',actual=', a.engine)
from expected_objects as e
inner join actual_objects as a
    on e.object_name = a.object_name
where a.engine != e.expected_engine
union all
select 'wrong_column_type', concat(e.table_name, '.', e.column_name),
       concat('expected=', e.expected_type, ',actual=', coalesce(a.type, ''))
from expected_column_types as e
left join actual_column_types as a
    on a.table_name = e.table_name
   and a.column_name = e.column_name
where coalesce(a.type, '') != e.expected_type
