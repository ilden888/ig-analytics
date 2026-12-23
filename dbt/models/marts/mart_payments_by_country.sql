{{ config(order_by=["month", "ifNull(country_code, '')"]) }}

with flows as (
    select
        toStartOfMonth(assumeNotNull(d.event_date)) as month,
        p.country_code as country_code,
        'deposit' as flow,
        d.amount_usd as amount_usd
    from {{ ref('fct_deposits') }} as d
    left join {{ ref('dim_players') }} as p
        on p.player_id = d.player_id
    where d.is_successful_deposit = 1
      and d.event_date is not null

    union all

    select
        toStartOfMonth(assumeNotNull(w.event_date)) as month,
        p.country_code as country_code,
        'withdrawal' as flow,
        w.amount_usd as amount_usd
    from {{ ref('fct_withdrawals') }} as w
    left join {{ ref('dim_players') }} as p
        on p.player_id = w.player_id
    where w.is_valid_withdrawal = 1
      and w.event_date is not null
),
aggregated as (
    select
        month,
        country_code,
        toUInt64(countIf(flow = 'deposit')) as deposit_count,
        toUInt64(countIf(flow = 'withdrawal')) as withdrawal_count,
        cast(coalesce(sumIf(amount_usd, flow = 'deposit'), 0) as Decimal(38, 6)) as deposit_sum_usd,
        cast(coalesce(sumIf(amount_usd, flow = 'withdrawal'), 0) as Decimal(38, 6)) as withdrawal_sum_usd
    from flows
    group by month, country_code
)
select
    month,
    country_code,
    deposit_count,
    deposit_sum_usd,
    withdrawal_count,
    withdrawal_sum_usd
from aggregated
