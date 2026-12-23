with uncovered as (
    select
        'deposits' as source,
        ifNull(toString(d.id), d.row_hash) as row_key,
        toString(d.deposit_date) as event_date,
        ifNull(d.currency_code, '') as currency_code,
        coalesce(fx.status, '') as status
    from {{ ref('stg_deposits') }} as d
    left join {{ ref('stg_fx_rates_daily') }} as fx
        on fx.currency_date = d.deposit_date
       and fx.currency_code = d.currency_code
    where d.is_successful_deposit = 1
      and (
          coalesce(fx.status, '') not in ('usd', 'exact', 'fallback_missing', 'fallback_conflict')
          or coalesce(fx.rate_to_usd, toDecimal64(0, 4)) <= 0
      )

    union all

    select
        'withdrawals' as source,
        ifNull(toString(w.id), w.row_hash) as row_key,
        toString(w.withdrawal_date) as event_date,
        ifNull(w.currency_code, '') as currency_code,
        coalesce(fx.status, '') as status
    from {{ ref('stg_withdrawals') }} as w
    left join {{ ref('stg_fx_rates_daily') }} as fx
        on fx.currency_date = w.withdrawal_date
       and fx.currency_code = w.currency_code
    where w.is_valid_withdrawal = 1
      and (
          coalesce(fx.status, '') not in ('usd', 'exact', 'fallback_missing', 'fallback_conflict')
          or coalesce(fx.rate_to_usd, toDecimal64(0, 4)) <= 0
      )

    union all

    select
        'bets' as source,
        ifNull(toString(b.id), b.row_hash) as row_key,
        toString(b.game_date) as event_date,
        ifNull(b.currency_code, '') as currency_code,
        coalesce(fx.status, '') as status
    from {{ ref('stg_bets') }} as b
    left join {{ ref('stg_fx_rates_daily') }} as fx
        on fx.currency_date = b.game_date
       and fx.currency_code = b.currency_code
    where b.is_bet_metric_eligible = 1
      and (
          coalesce(fx.status, '') not in ('usd', 'exact', 'fallback_missing', 'fallback_conflict')
          or coalesce(fx.rate_to_usd, toDecimal64(0, 4)) <= 0
      )
),
join_counts as (
    select
        'deposits' as source,
        'join_row_count' as check_name,
        toString((select count() from {{ ref('stg_deposits') }})) as expected,
        toString((
            select count()
            from {{ ref('stg_deposits') }} as d
            left join {{ ref('stg_fx_rates_daily') }} as fx
                on fx.currency_date = d.deposit_date
               and fx.currency_code = d.currency_code
        )) as actual
    where (select count() from {{ ref('stg_deposits') }})
          != (
              select count()
              from {{ ref('stg_deposits') }} as d
              left join {{ ref('stg_fx_rates_daily') }} as fx
                  on fx.currency_date = d.deposit_date
                 and fx.currency_code = d.currency_code
          )

    union all

    select
        'withdrawals',
        'join_row_count',
        toString((select count() from {{ ref('stg_withdrawals') }})),
        toString((
            select count()
            from {{ ref('stg_withdrawals') }} as w
            left join {{ ref('stg_fx_rates_daily') }} as fx
                on fx.currency_date = w.withdrawal_date
               and fx.currency_code = w.currency_code
        ))
    where (select count() from {{ ref('stg_withdrawals') }})
          != (
              select count()
              from {{ ref('stg_withdrawals') }} as w
              left join {{ ref('stg_fx_rates_daily') }} as fx
                  on fx.currency_date = w.withdrawal_date
                 and fx.currency_code = w.currency_code
          )

    union all

    select
        'bets',
        'join_row_count',
        toString((select count() from {{ ref('stg_bets') }})),
        toString((
            select count()
            from {{ ref('stg_bets') }} as b
            left join {{ ref('stg_fx_rates_daily') }} as fx
                on fx.currency_date = b.game_date
               and fx.currency_code = b.currency_code
        ))
    where (select count() from {{ ref('stg_bets') }})
          != (
              select count()
              from {{ ref('stg_bets') }} as b
              left join {{ ref('stg_fx_rates_daily') }} as fx
                  on fx.currency_date = b.game_date
                 and fx.currency_code = b.currency_code
          )

    union all

    select
        'deposits',
        'matched_event_count',
        toString((select count() from {{ ref('stg_deposits') }})),
        toString((
            select count()
            from {{ ref('stg_deposits') }} as d
            inner join {{ ref('stg_fx_rates_daily') }} as fx
                on fx.currency_date = d.deposit_date
               and fx.currency_code = d.currency_code
        ))
    where (select count() from {{ ref('stg_deposits') }})
          != (
              select count()
              from {{ ref('stg_deposits') }} as d
              inner join {{ ref('stg_fx_rates_daily') }} as fx
                  on fx.currency_date = d.deposit_date
                 and fx.currency_code = d.currency_code
          )

    union all

    select
        'withdrawals',
        'matched_event_count',
        toString((select count() from {{ ref('stg_withdrawals') }})),
        toString((
            select count()
            from {{ ref('stg_withdrawals') }} as w
            inner join {{ ref('stg_fx_rates_daily') }} as fx
                on fx.currency_date = w.withdrawal_date
               and fx.currency_code = w.currency_code
        ))
    where (select count() from {{ ref('stg_withdrawals') }})
          != (
              select count()
              from {{ ref('stg_withdrawals') }} as w
              inner join {{ ref('stg_fx_rates_daily') }} as fx
                  on fx.currency_date = w.withdrawal_date
                 and fx.currency_code = w.currency_code
          )

    union all

    select
        'bets',
        'matched_event_count',
        toString((select count() from {{ ref('stg_bets') }})),
        toString((
            select count()
            from {{ ref('stg_bets') }} as b
            inner join {{ ref('stg_fx_rates_daily') }} as fx
                on fx.currency_date = b.game_date
               and fx.currency_code = b.currency_code
        ))
    where (select count() from {{ ref('stg_bets') }})
          != (
              select count()
              from {{ ref('stg_bets') }} as b
              inner join {{ ref('stg_fx_rates_daily') }} as fx
                  on fx.currency_date = b.game_date
                 and fx.currency_code = b.currency_code
          )
)
select
    source,
    'uncovered_monetary_operation' as check_name,
    row_key,
    concat('date=', event_date, ',currency=', currency_code, ',status=', status) as detail
from uncovered
union all
select source, check_name, '', concat('expected=', expected, ',actual=', actual)
from join_counts
