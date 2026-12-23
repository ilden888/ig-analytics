select 'duplicate_pair' as check_name,
       concat(toString(currency_date), '|', currency_code) as pair_key,
       cast(null as Nullable(String)) as detail
from {{ ref('stg_fx_rates_daily') }}
group by currency_date, currency_code
having count() > 1

union all

select 'invalid_status', concat(toString(currency_date), '|', currency_code), status
from {{ ref('stg_fx_rates_daily') }}
where status not in ('usd', 'exact', 'fallback_missing', 'fallback_conflict', 'unresolved')

union all

select 'non_positive_rate', concat(toString(currency_date), '|', currency_code), toString(rate_to_usd)
from {{ ref('stg_fx_rates_daily') }}
where rate_to_usd is not null and rate_to_usd <= 0

union all

select 'unresolved_inconsistent', concat(toString(currency_date), '|', currency_code), status
from {{ ref('stg_fx_rates_daily') }}
where (status = 'unresolved' and (rate_to_usd is not null or source_rate_date is not null or rate_age_days is not null or is_fallback != 0))
   or (status != 'unresolved' and (rate_to_usd is null or source_rate_date is null or rate_age_days is null))

union all

select 'future_or_age_mismatch', concat(toString(currency_date), '|', currency_code),
       concat('source=', toString(source_rate_date), ',age=', toString(rate_age_days))
from {{ ref('stg_fx_rates_daily') }}
where source_rate_date is not null
  and (
      source_rate_date > currency_date
      or rate_age_days is null
      or rate_age_days != dateDiff('day', source_rate_date, currency_date)
      or rate_age_days < 0
      or rate_age_days > 3
  )

union all

select 'fallback_or_status_mismatch', concat(toString(currency_date), '|', currency_code), status
from {{ ref('stg_fx_rates_daily') }}
where is_fallback != if(status in ('fallback_missing', 'fallback_conflict'), 1, 0)
   or (status in ('exact', 'usd') and (rate_age_days != 0 or is_fallback != 0))
   or (status in ('fallback_missing', 'fallback_conflict') and (rate_age_days < 1 or rate_age_days > 3 or is_fallback != 1))
   or (currency_code = 'USD' and (status != 'usd' or rate_to_usd != toDecimal64(1, 4) or source_rate_date != currency_date or rate_age_days != 0 or is_fallback != 0))
   or (currency_code != 'USD' and status = 'usd')
   or (status = 'exact' and valid_positive_values != 1)
   or (status = 'fallback_conflict' and valid_positive_values <= 1)
   or (status = 'fallback_missing' and valid_positive_values != 0)
   or (status = 'unresolved' and valid_positive_values = 1)
   or valid_positive_values > source_rows

union all

select 'fallback_source_not_unambiguous', concat(toString(fx.currency_date), '|', fx.currency_code),
       concat('source_rate_date=', toString(fx.source_rate_date))
from {{ ref('stg_fx_rates_daily') }} as fx
left anti join (
    select currency_date, currency_code
    from {{ ref('stg_currency_rates') }}
    where is_valid_currency_rate = 1
    group by currency_date, currency_code
    having uniqExact(cur_to_usd_rate) = 1
) as ex
    on ex.currency_date = fx.source_rate_date
   and ex.currency_code = fx.currency_code
where fx.is_fallback = 1

union all

select 'resolved_rate_not_in_source', concat(toString(fx.currency_date), '|', fx.currency_code),
       concat('rate=', toString(fx.rate_to_usd), ',source=', toString(fx.source_rate_date))
from {{ ref('stg_fx_rates_daily') }} as fx
left anti join (
    select distinct
        assumeNotNull(currency_date) as currency_date,
        assumeNotNull(currency_code) as currency_code,
        cur_to_usd_rate
    from {{ ref('stg_currency_rates') }}
    where is_valid_currency_rate = 1
) as src
    on src.currency_date = fx.source_rate_date
   and src.currency_code = fx.currency_code
   and src.cur_to_usd_rate = fx.rate_to_usd
where fx.currency_code != 'USD'
  and fx.rate_to_usd is not null
