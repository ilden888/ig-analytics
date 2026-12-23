with valid_source_rates as (
    select
        assumeNotNull(currency_date) as rate_date,
        assumeNotNull(currency_code) as rate_currency,
        cur_to_usd_rate,
        is_valid_currency_rate
    from {{ ref('stg_currency_rates') }}
    where currency_date is not null
      and currency_code is not null
),
source_day_stats as (
    select
        rate_date as currency_date,
        rate_currency as currency_code,
        count() as source_rows,
        uniqExactIf(cur_to_usd_rate, is_valid_currency_rate = 1) as valid_positive_values,
        maxIf(cur_to_usd_rate, is_valid_currency_rate = 1) as sole_valid_rate
    from valid_source_rates
    group by rate_date, rate_currency
),
exact_days as (
    select
        currency_date,
        currency_code,
        sole_valid_rate as exact_rate
    from source_day_stats
    where valid_positive_values = 1
),
bounds as (
    select
        min(day) as min_date,
        max(day) as max_date,
        count() > 0 as has_dates
    from (
        select currency_date as day
        from {{ ref('stg_currency_rates') }}
        where currency_date is not null
        union all
        select deposit_date as day
        from {{ ref('stg_deposits') }}
        where deposit_date is not null
        union all
        select withdrawal_date as day
        from {{ ref('stg_withdrawals') }}
        where withdrawal_date is not null
        union all
        select game_date as day
        from {{ ref('stg_bets') }}
        where game_date is not null
    )
),
currencies as (
    select code as currency_code
    from (
        select assumeNotNull(currency_code) as code
        from {{ ref('stg_currency_rates') }}
        where currency_code is not null
        union all
        select assumeNotNull(currency_code) as code
        from {{ ref('stg_deposits') }}
        where currency_code is not null
        union all
        select assumeNotNull(currency_code) as code
        from {{ ref('stg_withdrawals') }}
        where currency_code is not null
        union all
        select assumeNotNull(currency_code) as code
        from {{ ref('stg_bets') }}
        where currency_code is not null
    )
    group by code
),
calendar as (
    select
        toDate(assumeNotNull(addDays(b.min_date, toInt32(day_offset)))) as currency_date,
        c.currency_code
    from bounds as b
    cross join currencies as c
    array join range(0, toUInt32(dateDiff('day', b.min_date, b.max_date) + 1)) as day_offset
    where b.has_dates = 1
),
enriched as (
    select
        cal.currency_date as currency_date,
        cal.currency_code as currency_code,
        coalesce(stats.source_rows, 0) as source_rows,
        coalesce(stats.valid_positive_values, 0) as valid_positive_values,
        if(
            coalesce(stats.valid_positive_values, 0) = 1,
            stats.sole_valid_rate,
            cast(null as Nullable(Decimal(18, 4)))
        ) as current_rate,
        if(
            l1.currency_code = cal.currency_code
            and l1.currency_date = addDays(cal.currency_date, -1),
            l1.exact_rate,
            cast(null as Nullable(Decimal(18, 4)))
        ) as lag1_rate,
        if(
            l1.currency_code = cal.currency_code
            and l1.currency_date = addDays(cal.currency_date, -1),
            l1.currency_date,
            cast(null as Nullable(Date))
        ) as lag1_date,
        if(
            l2.currency_code = cal.currency_code
            and l2.currency_date = addDays(cal.currency_date, -2),
            l2.exact_rate,
            cast(null as Nullable(Decimal(18, 4)))
        ) as lag2_rate,
        if(
            l2.currency_code = cal.currency_code
            and l2.currency_date = addDays(cal.currency_date, -2),
            l2.currency_date,
            cast(null as Nullable(Date))
        ) as lag2_date,
        if(
            l3.currency_code = cal.currency_code
            and l3.currency_date = addDays(cal.currency_date, -3),
            l3.exact_rate,
            cast(null as Nullable(Decimal(18, 4)))
        ) as lag3_rate,
        if(
            l3.currency_code = cal.currency_code
            and l3.currency_date = addDays(cal.currency_date, -3),
            l3.currency_date,
            cast(null as Nullable(Date))
        ) as lag3_date
    from calendar as cal
    left join source_day_stats as stats
        on stats.currency_code = cal.currency_code
       and stats.currency_date = cal.currency_date
    left join exact_days as l1
        on l1.currency_code = cal.currency_code
       and l1.currency_date = addDays(cal.currency_date, -1)
    left join exact_days as l2
        on l2.currency_code = cal.currency_code
       and l2.currency_date = addDays(cal.currency_date, -2)
    left join exact_days as l3
        on l3.currency_code = cal.currency_code
       and l3.currency_date = addDays(cal.currency_date, -3)
)
select
    currency_date,
    currency_code,
    multiIf(
        currency_code = 'USD',
        cast(toDecimal64(1, 4) as Nullable(Decimal(18, 4))),
        valid_positive_values = 1,
        current_rate,
        lag1_rate is not null,
        lag1_rate,
        lag2_rate is not null,
        lag2_rate,
        lag3_rate is not null,
        lag3_rate,
        cast(null as Nullable(Decimal(18, 4)))
    ) as rate_to_usd,
    multiIf(
        currency_code = 'USD' or valid_positive_values = 1,
        toNullable(currency_date),
        lag1_rate is not null,
        toNullable(lag1_date),
        lag2_rate is not null,
        toNullable(lag2_date),
        lag3_rate is not null,
        toNullable(lag3_date),
        cast(null as Nullable(Date))
    ) as source_rate_date,
    multiIf(
        currency_code = 'USD' or valid_positive_values = 1,
        toNullable(toUInt8(0)),
        lag1_rate is not null,
        toNullable(toUInt8(1)),
        lag2_rate is not null,
        toNullable(toUInt8(2)),
        lag3_rate is not null,
        toNullable(toUInt8(3)),
        cast(null as Nullable(UInt8))
    ) as rate_age_days,
    toUInt8(
        currency_code != 'USD'
        and valid_positive_values != 1
        and (lag1_rate is not null or lag2_rate is not null or lag3_rate is not null)
    ) as is_fallback,
    multiIf(
        currency_code = 'USD',
        'usd',
        valid_positive_values = 1,
        'exact',
        lag1_rate is not null or lag2_rate is not null or lag3_rate is not null,
        if(valid_positive_values > 1, 'fallback_conflict', 'fallback_missing'),
        'unresolved'
    ) as status,
    source_rows,
    valid_positive_values
from enriched
