{% set expected_tables = [
    'mart_payments_by_country',
    'mart_payments_by_provider',
    'mart_bets_by_country',
    'mart_bets_by_provider',
    'mart_conversion_daily',
    'mart_retention_daily'
] %}
{% set mart_schema = ref('mart_payments_by_country').schema %}
{% set expected_types = [
    ('mart_payments_by_country', 'month', 'Date'),
    ('mart_payments_by_country', 'country_code', 'Nullable(String)'),
    ('mart_payments_by_country', 'deposit_count', 'UInt64'),
    ('mart_payments_by_country', 'deposit_sum_usd', 'Decimal(38, 6)'),
    ('mart_payments_by_country', 'withdrawal_count', 'UInt64'),
    ('mart_payments_by_country', 'withdrawal_sum_usd', 'Decimal(38, 6)'),
    ('mart_payments_by_provider', 'month', 'Date'),
    ('mart_payments_by_provider', 'payment_provider_key', 'Nullable(Int64)'),
    ('mart_payments_by_provider', 'payment_provider_name', 'Nullable(String)'),
    ('mart_payments_by_provider', 'deposit_count', 'UInt64'),
    ('mart_payments_by_provider', 'deposit_sum_usd', 'Decimal(38, 6)'),
    ('mart_payments_by_provider', 'withdrawal_count', 'UInt64'),
    ('mart_payments_by_provider', 'withdrawal_sum_usd', 'Decimal(38, 6)'),
    ('mart_bets_by_country', 'month', 'Date'),
    ('mart_bets_by_country', 'country_code', 'Nullable(String)'),
    ('mart_bets_by_country', 'bet_count', 'UInt64'),
    ('mart_bets_by_country', 'bet_sum_usd', 'Decimal(38, 6)'),
    ('mart_bets_by_country', 'bet_avg_usd', 'Decimal(38, 18)'),
    ('mart_bets_by_country', 'bet_median_usd', 'Decimal(38, 7)'),
    ('mart_bets_by_provider', 'month', 'Date'),
    ('mart_bets_by_provider', 'game_provider_id', 'Nullable(UInt32)'),
    ('mart_bets_by_provider', 'game_provider_name', 'Nullable(String)'),
    ('mart_bets_by_provider', 'bet_count', 'UInt64'),
    ('mart_bets_by_provider', 'bet_sum_usd', 'Decimal(38, 6)'),
    ('mart_bets_by_provider', 'bet_avg_usd', 'Decimal(38, 18)'),
    ('mart_bets_by_provider', 'bet_median_usd', 'Decimal(38, 7)'),
    ('mart_conversion_daily', 'registration_date', 'Date'),
    ('mart_conversion_daily', 'registrations', 'UInt64'),
    ('mart_conversion_daily', 'depositors', 'UInt64'),
    ('mart_conversion_daily', 'depositors_with_bet', 'UInt64'),
    ('mart_conversion_daily', 'cr_reg_to_dep', 'Nullable(Decimal(38, 18))'),
    ('mart_conversion_daily', 'cr_dep_to_bet', 'Nullable(Decimal(38, 18))'),
    ('mart_retention_daily', 'registration_date', 'Date'),
    ('mart_retention_daily', 'registrations', 'UInt64'),
    ('mart_retention_daily', 'data_through', 'Nullable(Date)'),
    ('mart_retention_daily', 'is_mature_d7', 'UInt8'),
    ('mart_retention_daily', 'retained_d7', 'Nullable(UInt64)'),
    ('mart_retention_daily', 'retention_d7', 'Nullable(Decimal(38, 18))')
] %}

with _model_refs as (
    {% for model in expected_tables %}
    select 1 as marker from {{ ref(model) }} limit 0{% if not loop.last %} union all{% endif %}
    {% endfor %}
),
expected_objects as (
    {% for name in expected_tables %}
    select '{{ name }}' as object_name{% if not loop.last %} union all{% endif %}
    {% endfor %}
),
actual_objects as (
    select name as object_name, engine
    from system.tables
    where database = '{{ mart_schema }}'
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
    where database = '{{ mart_schema }}'
)

select 'missing_table' as issue, e.object_name as object_name, '' as detail
from expected_objects as e
left anti join actual_objects as a
    on e.object_name = a.object_name
union all
select 'unexpected_object', a.object_name, a.engine
from actual_objects as a
left anti join expected_objects as e
    on e.object_name = a.object_name
union all
select 'wrong_engine', a.object_name, a.engine
from actual_objects as a
inner join expected_objects as e
    on e.object_name = a.object_name
where a.engine != 'MergeTree'
union all
select 'wrong_column_type', concat(e.table_name, '.', e.column_name),
       concat('expected=', e.expected_type, ',actual=', coalesce(a.type, ''))
from expected_column_types as e
left join actual_column_types as a
    on a.table_name = e.table_name
   and a.column_name = e.column_name
where coalesce(a.type, '') != e.expected_type
