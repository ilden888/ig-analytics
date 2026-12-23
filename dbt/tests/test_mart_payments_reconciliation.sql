with flows as (
    select
        'deposit' as flow,
        toStartOfMonth(assumeNotNull(d.event_date)) as month,
        p.country_code as country_code,
        d.payment_provider_key as payment_provider_key,
        d.amount_usd as amount_usd
    from {{ ref('fct_deposits') }} as d
    left join {{ ref('dim_players') }} as p
        on p.player_id = d.player_id
    where d.is_successful_deposit = 1
      and d.event_date is not null

    union all

    select
        'withdrawal' as flow,
        toStartOfMonth(assumeNotNull(w.event_date)) as month,
        p.country_code as country_code,
        w.payment_provider_key as payment_provider_key,
        w.amount_usd as amount_usd
    from {{ ref('fct_withdrawals') }} as w
    left join {{ ref('dim_players') }} as p
        on p.player_id = w.player_id
    where w.is_valid_withdrawal = 1
      and w.event_date is not null
),
country_expected as (
    select
        month,
        country_code,
        toUInt64(countIf(flow = 'deposit')) as deposit_count,
        cast(coalesce(sumIf(amount_usd, flow = 'deposit'), 0) as Decimal(38, 6)) as deposit_sum_usd,
        toUInt64(countIf(flow = 'withdrawal')) as withdrawal_count,
        cast(coalesce(sumIf(amount_usd, flow = 'withdrawal'), 0) as Decimal(38, 6)) as withdrawal_sum_usd
    from flows
    group by month, country_code
),
provider_expected as (
    select
        f.month as month,
        f.payment_provider_key as payment_provider_key,
        pp.provider_name as payment_provider_name,
        toUInt64(countIf(f.flow = 'deposit')) as deposit_count,
        cast(coalesce(sumIf(f.amount_usd, f.flow = 'deposit'), 0) as Decimal(38, 6)) as deposit_sum_usd,
        toUInt64(countIf(f.flow = 'withdrawal')) as withdrawal_count,
        cast(coalesce(sumIf(f.amount_usd, f.flow = 'withdrawal'), 0) as Decimal(38, 6)) as withdrawal_sum_usd
    from flows as f
    left join {{ ref('dim_payment_providers') }} as pp
        on pp.payment_provider_key = f.payment_provider_key
    group by f.month, f.payment_provider_key, pp.provider_name
),
fact_months as (
    select
        month,
        toUInt64(countIf(flow = 'deposit')) as deposit_count,
        cast(coalesce(sumIf(amount_usd, flow = 'deposit'), 0) as Decimal(38, 6)) as deposit_sum_usd,
        toUInt64(countIf(flow = 'withdrawal')) as withdrawal_count,
        cast(coalesce(sumIf(amount_usd, flow = 'withdrawal'), 0) as Decimal(38, 6)) as withdrawal_sum_usd
    from flows
    group by month
),
country_months as (
    select
        month,
        toUInt64(sum(deposit_count)) as deposit_count,
        cast(sum(deposit_sum_usd) as Decimal(38, 6)) as deposit_sum_usd,
        toUInt64(sum(withdrawal_count)) as withdrawal_count,
        cast(sum(withdrawal_sum_usd) as Decimal(38, 6)) as withdrawal_sum_usd
    from {{ ref('mart_payments_by_country') }}
    group by month
),
provider_months as (
    select
        month,
        toUInt64(sum(deposit_count)) as deposit_count,
        cast(sum(deposit_sum_usd) as Decimal(38, 6)) as deposit_sum_usd,
        toUInt64(sum(withdrawal_count)) as withdrawal_count,
        cast(sum(withdrawal_sum_usd) as Decimal(38, 6)) as withdrawal_sum_usd
    from {{ ref('mart_payments_by_provider') }}
    group by month
),
all_months as (
    select distinct month
    from (
        select month from fact_months
        union all
        select month from country_months
        union all
        select month from provider_months
    )
)
select 'mart_payments_by_country' as source, 'duplicate_key' as check_name,
       concat(toString(month), '|', ifNull(country_code, '')) as key_value,
       '1' as expected, toString(count()) as actual
from {{ ref('mart_payments_by_country') }}
group by month, country_code
having count() > 1

union all

select 'mart_payments_by_provider', 'duplicate_key',
       concat(toString(month), '|', toString(payment_provider_key)), '1', toString(count())
from {{ ref('mart_payments_by_provider') }}
group by month, payment_provider_key
having count() > 1

union all

select 'mart_payments_by_country', 'missing_in_mart',
       concat(toString(e.month), '|', ifNull(e.country_code, '')), '', ''
from country_expected as e
left anti join {{ ref('mart_payments_by_country') }} as m
    on m.month = e.month
   and ifNull(m.country_code, '') = ifNull(e.country_code, '')

union all

select 'mart_payments_by_country', 'extra_in_mart',
       concat(toString(m.month), '|', ifNull(m.country_code, '')), '', ''
from {{ ref('mart_payments_by_country') }} as m
left anti join country_expected as e
    on e.month = m.month
   and ifNull(e.country_code, '') = ifNull(m.country_code, '')

union all

select 'mart_payments_by_country', 'metrics_mismatch',
       concat(toString(e.month), '|', ifNull(e.country_code, '')),
       concat(toString(e.deposit_count), ',', toString(e.deposit_sum_usd), ',', toString(e.withdrawal_count), ',', toString(e.withdrawal_sum_usd)),
       concat(toString(m.deposit_count), ',', toString(m.deposit_sum_usd), ',', toString(m.withdrawal_count), ',', toString(m.withdrawal_sum_usd))
from country_expected as e
inner join {{ ref('mart_payments_by_country') }} as m
    on m.month = e.month
   and ifNull(m.country_code, '') = ifNull(e.country_code, '')
where not (
    m.deposit_count = e.deposit_count
    and m.deposit_sum_usd <=> e.deposit_sum_usd
    and m.withdrawal_count = e.withdrawal_count
    and m.withdrawal_sum_usd <=> e.withdrawal_sum_usd
)

union all

select 'mart_payments_by_provider', 'missing_in_mart',
       concat(toString(e.month), '|', toString(e.payment_provider_key)), '', ''
from provider_expected as e
left anti join {{ ref('mart_payments_by_provider') }} as m
    on m.month = e.month
   and m.payment_provider_key <=> e.payment_provider_key

union all

select 'mart_payments_by_provider', 'extra_in_mart',
       concat(toString(m.month), '|', toString(m.payment_provider_key)), '', ''
from {{ ref('mart_payments_by_provider') }} as m
left anti join provider_expected as e
    on e.month = m.month
   and e.payment_provider_key <=> m.payment_provider_key

union all

select 'mart_payments_by_provider', 'metrics_mismatch',
       concat(toString(e.month), '|', toString(e.payment_provider_key)),
       concat(e.payment_provider_name, ',', toString(e.deposit_count), ',', toString(e.deposit_sum_usd), ',', toString(e.withdrawal_count), ',', toString(e.withdrawal_sum_usd)),
       concat(m.payment_provider_name, ',', toString(m.deposit_count), ',', toString(m.deposit_sum_usd), ',', toString(m.withdrawal_count), ',', toString(m.withdrawal_sum_usd))
from provider_expected as e
inner join {{ ref('mart_payments_by_provider') }} as m
    on m.month = e.month
   and m.payment_provider_key <=> e.payment_provider_key
where not (
    m.payment_provider_name <=> e.payment_provider_name
    and m.deposit_count = e.deposit_count
    and m.deposit_sum_usd <=> e.deposit_sum_usd
    and m.withdrawal_count = e.withdrawal_count
    and m.withdrawal_sum_usd <=> e.withdrawal_sum_usd
)

union all

select 'payments', 'month_totals_mismatch', toString(a.month),
       concat(
           'fact=', toString(coalesce(f.deposit_count, 0)), ',', toString(coalesce(f.deposit_sum_usd, toDecimal128(0, 6))), ',',
           toString(coalesce(f.withdrawal_count, 0)), ',', toString(coalesce(f.withdrawal_sum_usd, toDecimal128(0, 6)))
       ),
       concat(
           'country=', toString(coalesce(c.deposit_count, 0)), ',', toString(coalesce(c.deposit_sum_usd, toDecimal128(0, 6))), ',',
           toString(coalesce(c.withdrawal_count, 0)), ',', toString(coalesce(c.withdrawal_sum_usd, toDecimal128(0, 6))),
           ';provider=', toString(coalesce(p.deposit_count, 0)), ',', toString(coalesce(p.deposit_sum_usd, toDecimal128(0, 6))), ',',
           toString(coalesce(p.withdrawal_count, 0)), ',', toString(coalesce(p.withdrawal_sum_usd, toDecimal128(0, 6)))
       )
from all_months as a
left join fact_months as f on f.month = a.month
left join country_months as c on c.month = a.month
left join provider_months as p on p.month = a.month
where not (
    coalesce(f.deposit_count, 0) = coalesce(c.deposit_count, 0)
    and coalesce(f.deposit_count, 0) = coalesce(p.deposit_count, 0)
    and coalesce(f.deposit_sum_usd, toDecimal128(0, 6)) <=> coalesce(c.deposit_sum_usd, toDecimal128(0, 6))
    and coalesce(f.deposit_sum_usd, toDecimal128(0, 6)) <=> coalesce(p.deposit_sum_usd, toDecimal128(0, 6))
    and coalesce(f.withdrawal_count, 0) = coalesce(c.withdrawal_count, 0)
    and coalesce(f.withdrawal_count, 0) = coalesce(p.withdrawal_count, 0)
    and coalesce(f.withdrawal_sum_usd, toDecimal128(0, 6)) <=> coalesce(c.withdrawal_sum_usd, toDecimal128(0, 6))
    and coalesce(f.withdrawal_sum_usd, toDecimal128(0, 6)) <=> coalesce(p.withdrawal_sum_usd, toDecimal128(0, 6))
)
