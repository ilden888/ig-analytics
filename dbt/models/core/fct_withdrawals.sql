{{ config(
    materialized='incremental',
    incremental_strategy='legacy',
    unique_key='id',
    engine='MergeTree()',
    order_by=["ifNull(event_date, toDate('1970-01-01'))", "ifNull(player_id, 0)", "ifNull(id, 0)"],
    on_schema_change='fail'
) }}

{% set comparable_columns = [
    'player_id',
    'event_date',
    'payment_provider_id',
    'payment_provider_key',
    'is_payment_provider_unknown',
    'currency_code',
    'amount_cur',
    'rate_to_usd',
    'source_rate_date',
    'rate_status',
    'rate_age_days',
    'amount_usd',
    'is_valid_withdrawal',
    'withdrawal_exclusion_reason',
    'batch_version',
    'batch_id',
    'row_hash'
] %}

with candidates as (
    select
        s.id,
        s.player_id,
        s.withdrawal_date as event_date,
        s.payment_provider_id,
        {{ provider_key_sql('s.payment_provider_id', 's.is_payment_provider_unknown') }} as payment_provider_key,
        s.is_payment_provider_unknown,
        s.currency_code,
        s.amount_cur,
        fx.rate_to_usd,
        fx.source_rate_date,
        fx.status as rate_status,
        fx.rate_age_days,
        {{ usd_amount('s.amount_cur', 'fx.rate_to_usd') }} as amount_usd,
        s.is_valid_withdrawal,
        s.withdrawal_exclusion_reason,
        s.batch_version,
        s.batch_id,
        s.row_hash
    from {{ ref('stg_withdrawals') }} as s
    left join {{ ref('dim_currency_rates') }} as fx
        on fx.currency_date = s.withdrawal_date
       and fx.currency_code = s.currency_code
)
{% if is_incremental() %}
, existing as (
    select * from {{ this }}
)
select c.*
from candidates as c
left join existing as e
    on c.id = e.id
where e.id is null
   or not (
       {% for column in comparable_columns %}
       c.{{ column }} <=> e.{{ column }}{% if not loop.last %} and{% endif %}
       {% endfor %}
   )
{% else %}
select * from candidates
{% endif %}
