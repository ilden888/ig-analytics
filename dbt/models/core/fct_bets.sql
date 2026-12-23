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
    'game_id',
    'currency_code',
    'bet_amount_cur',
    'win_amount_cur',
    'rate_to_usd',
    'source_rate_date',
    'rate_status',
    'rate_age_days',
    'bet_amount_usd',
    'win_amount_usd',
    'is_game_activity',
    'game_activity_exclusion_reason',
    'is_bet_metric_eligible',
    'bet_metric_exclusion_reason',
    'win_amount_validation_reason',
    'batch_version',
    'batch_id',
    'row_hash'
] %}

with candidates as (
    select
        s.id,
        s.player_id,
        s.game_date as event_date,
        s.game_id,
        s.currency_code,
        s.bet_amount_cur,
        s.win_amount_cur,
        fx.rate_to_usd,
        fx.source_rate_date,
        fx.status as rate_status,
        fx.rate_age_days,
        {{ usd_amount('s.bet_amount_cur', 'fx.rate_to_usd') }} as bet_amount_usd,
        {{ usd_amount('s.win_amount_cur', 'fx.rate_to_usd') }} as win_amount_usd,
        s.is_game_activity,
        s.game_activity_exclusion_reason,
        s.is_bet_metric_eligible,
        s.bet_metric_exclusion_reason,
        s.win_amount_validation_reason,
        s.batch_version,
        s.batch_id,
        s.row_hash
    from {{ ref('stg_bets') }} as s
    left join {{ ref('dim_currency_rates') }} as fx
        on fx.currency_date = s.game_date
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
