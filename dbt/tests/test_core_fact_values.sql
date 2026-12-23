with deposit_checks as (
    select 'fct_deposits' as source, toString(f.id) as row_key, 'rate_calendar_missing' as issue,
           concat('date=', toString(f.event_date), ',currency=', ifNull(f.currency_code, '')) as detail
    from {{ ref('fct_deposits') }} as f
    left anti join {{ ref('dim_currency_rates') }} as fx
        on fx.currency_date = f.event_date
       and fx.currency_code = f.currency_code
    where f.event_date is not null and f.currency_code is not null

    union all

    select 'fct_deposits', toString(f.id), 'rate_fields_mismatch', ''
    from {{ ref('fct_deposits') }} as f
    inner join {{ ref('dim_currency_rates') }} as fx
        on fx.currency_date = f.event_date
       and fx.currency_code = f.currency_code
    where not (
        f.rate_to_usd <=> fx.rate_to_usd
        and f.source_rate_date <=> fx.source_rate_date
        and f.rate_status <=> fx.status
        and f.rate_age_days <=> fx.rate_age_days
    )

    union all

    select 'fct_deposits', toString(f.id), 'amount_usd_mismatch', ''
    from {{ ref('fct_deposits') }} as f
    where not (
        f.amount_usd <=>
        cast(
            cast(f.amount_cur as Nullable(Decimal(38, 2)))
            * cast(f.rate_to_usd as Nullable(Decimal(38, 4)))
            as Nullable(Decimal(38, 6))
        )
    )

    union all

    select 'fct_deposits', toString(f.id), 'monetary_rate_unusable',
           concat('status=', ifNull(f.rate_status, ''))
    from {{ ref('fct_deposits') }} as f
    where f.is_successful_deposit = 1
      and (
          f.rate_to_usd is null
          or f.rate_to_usd <= 0
          or f.amount_usd is null
          or ifNull(f.rate_status, '') = 'unresolved'
          or ifNull(f.rate_status, '') = ''
      )

    union all

    select 'fct_deposits', toString(f.id), 'fake_usd_for_missing_rate', ''
    from {{ ref('fct_deposits') }} as f
    where (f.rate_to_usd is null or ifNull(f.rate_status, '') = 'unresolved')
      and (f.amount_usd is not null or f.source_rate_date is not null or f.rate_age_days is not null)
)
select * from deposit_checks

union all

select 'fct_withdrawals' as source, toString(f.id) as row_key, 'rate_calendar_missing' as issue,
       concat('date=', toString(f.event_date), ',currency=', ifNull(f.currency_code, '')) as detail
from {{ ref('fct_withdrawals') }} as f
left anti join {{ ref('dim_currency_rates') }} as fx
    on fx.currency_date = f.event_date
   and fx.currency_code = f.currency_code
where f.event_date is not null and f.currency_code is not null

union all

select 'fct_withdrawals', toString(f.id), 'rate_fields_mismatch', ''
from {{ ref('fct_withdrawals') }} as f
inner join {{ ref('dim_currency_rates') }} as fx
    on fx.currency_date = f.event_date
   and fx.currency_code = f.currency_code
where not (
    f.rate_to_usd <=> fx.rate_to_usd
    and f.source_rate_date <=> fx.source_rate_date
    and f.rate_status <=> fx.status
    and f.rate_age_days <=> fx.rate_age_days
)

union all

select 'fct_withdrawals', toString(f.id), 'amount_usd_mismatch', ''
from {{ ref('fct_withdrawals') }} as f
where not (
    f.amount_usd <=>
    cast(
        cast(f.amount_cur as Nullable(Decimal(38, 2)))
        * cast(f.rate_to_usd as Nullable(Decimal(38, 4)))
        as Nullable(Decimal(38, 6))
    )
)

union all

select 'fct_withdrawals', toString(f.id), 'monetary_rate_unusable',
       concat('status=', ifNull(f.rate_status, ''))
from {{ ref('fct_withdrawals') }} as f
where f.is_valid_withdrawal = 1
  and (
      f.rate_to_usd is null
      or f.rate_to_usd <= 0
      or f.amount_usd is null
      or ifNull(f.rate_status, '') = 'unresolved'
      or ifNull(f.rate_status, '') = ''
  )

union all

select 'fct_withdrawals', toString(f.id), 'fake_usd_for_missing_rate', ''
from {{ ref('fct_withdrawals') }} as f
where (f.rate_to_usd is null or ifNull(f.rate_status, '') = 'unresolved')
  and (f.amount_usd is not null or f.source_rate_date is not null or f.rate_age_days is not null)

union all

select 'fct_bets', toString(f.id), 'rate_calendar_missing',
       concat('date=', toString(f.event_date), ',currency=', ifNull(f.currency_code, ''))
from {{ ref('fct_bets') }} as f
left anti join {{ ref('dim_currency_rates') }} as fx
    on fx.currency_date = f.event_date
   and fx.currency_code = f.currency_code
where f.event_date is not null and f.currency_code is not null

union all

select 'fct_bets', toString(f.id), 'rate_fields_mismatch', ''
from {{ ref('fct_bets') }} as f
inner join {{ ref('dim_currency_rates') }} as fx
    on fx.currency_date = f.event_date
   and fx.currency_code = f.currency_code
where not (
    f.rate_to_usd <=> fx.rate_to_usd
    and f.source_rate_date <=> fx.source_rate_date
    and f.rate_status <=> fx.status
    and f.rate_age_days <=> fx.rate_age_days
)

union all

select 'fct_bets', toString(f.id), 'amount_usd_mismatch', ''
from {{ ref('fct_bets') }} as f
where not (
    f.bet_amount_usd <=>
    cast(
        cast(f.bet_amount_cur as Nullable(Decimal(38, 2)))
        * cast(f.rate_to_usd as Nullable(Decimal(38, 4)))
        as Nullable(Decimal(38, 6))
    )
    and f.win_amount_usd <=>
    cast(
        cast(f.win_amount_cur as Nullable(Decimal(38, 2)))
        * cast(f.rate_to_usd as Nullable(Decimal(38, 4)))
        as Nullable(Decimal(38, 6))
    )
)

union all

select 'fct_bets', toString(f.id), 'monetary_rate_unusable',
       concat('status=', ifNull(f.rate_status, ''))
from {{ ref('fct_bets') }} as f
where f.is_bet_metric_eligible = 1
  and (
      f.rate_to_usd is null
      or f.rate_to_usd <= 0
      or f.bet_amount_usd is null
      or ifNull(f.rate_status, '') = 'unresolved'
      or ifNull(f.rate_status, '') = ''
  )

union all

select 'fct_bets', toString(f.id), 'fake_usd_for_missing_rate', ''
from {{ ref('fct_bets') }} as f
where (f.rate_to_usd is null or ifNull(f.rate_status, '') = 'unresolved')
  and (
      f.bet_amount_usd is not null
      or f.win_amount_usd is not null
      or f.source_rate_date is not null
      or f.rate_age_days is not null
  )
