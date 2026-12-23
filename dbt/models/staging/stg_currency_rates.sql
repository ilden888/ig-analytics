with raw_input as (
    select
        trimBoth(currency_date) as raw_currency_date,
        trimBoth(currency) as raw_currency,
        trimBoth(cur_to_usd_rate) as raw_cur_to_usd_rate,
        batch_version,
        batch_id,
        row_hash,
        loaded_at
    from {{ source('raw', 'current_currency_rates') }}
),
parsed as (
    select
        {{ parse_date('raw_currency_date') }} as currency_date,
        {{ normalized_currency('raw_currency') }} as currency_code,
        {{ parse_decimal('raw_cur_to_usd_rate', 18, 4) }} as cur_to_usd_rate,
        raw_currency_date,
        raw_currency,
        raw_cur_to_usd_rate,
        batch_version,
        batch_id,
        row_hash,
        loaded_at
    from raw_input
),
evaluated as (
    select
        *,
        case
            when raw_currency_date = '' then 'empty_currency_date'
            when currency_date is null then 'invalid_currency_date'
            when raw_currency = '' then 'empty_currency_code'
            when raw_cur_to_usd_rate = '' then 'empty_cur_to_usd_rate'
            when cur_to_usd_rate is null then 'invalid_cur_to_usd_rate'
            when cur_to_usd_rate <= 0 then 'non_positive_currency_rate'
            else null
        end as rate_exclusion_reason
    from parsed
)
select
    currency_date,
    currency_code,
    cur_to_usd_rate,
    toUInt8(rate_exclusion_reason is null) as is_valid_currency_rate,
    rate_exclusion_reason,
    batch_version,
    batch_id,
    row_hash,
    loaded_at
from evaluated
