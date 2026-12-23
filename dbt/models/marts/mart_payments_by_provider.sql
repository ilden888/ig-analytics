{{ config(order_by=["month", "ifNull(payment_provider_key, 0)"]) }}

with flows as (
    select
        toStartOfMonth(assumeNotNull(d.event_date)) as month,
        d.payment_provider_key as payment_provider_key,
        pp.provider_name as payment_provider_name,
        'deposit' as flow,
        d.amount_usd as amount_usd
    from {{ ref('fct_deposits') }} as d
    left join {{ ref('dim_payment_providers') }} as pp
        on pp.payment_provider_key = d.payment_provider_key
    where d.is_successful_deposit = 1
      and d.event_date is not null

    union all

    select
        toStartOfMonth(assumeNotNull(w.event_date)) as month,
        w.payment_provider_key as payment_provider_key,
        pp.provider_name as payment_provider_name,
        'withdrawal' as flow,
        w.amount_usd as amount_usd
    from {{ ref('fct_withdrawals') }} as w
    left join {{ ref('dim_payment_providers') }} as pp
        on pp.payment_provider_key = w.payment_provider_key
    where w.is_valid_withdrawal = 1
      and w.event_date is not null
),
aggregated as (
    select
        month,
        payment_provider_key,
        payment_provider_name,
        toUInt64(countIf(flow = 'deposit')) as deposit_count,
        toUInt64(countIf(flow = 'withdrawal')) as withdrawal_count,
        cast(coalesce(sumIf(amount_usd, flow = 'deposit'), 0) as Decimal(38, 6)) as deposit_sum_usd,
        cast(coalesce(sumIf(amount_usd, flow = 'withdrawal'), 0) as Decimal(38, 6)) as withdrawal_sum_usd
    from flows
    group by month, payment_provider_key, payment_provider_name
)
select
    month,
    payment_provider_key,
    payment_provider_name,
    deposit_count,
    deposit_sum_usd,
    withdrawal_count,
    withdrawal_sum_usd
from aggregated
