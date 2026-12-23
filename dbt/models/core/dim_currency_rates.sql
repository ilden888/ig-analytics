{{ config(
    materialized='table',
    engine='MergeTree()',
    order_by=["currency_date", "currency_code"]
) }}

select
    currency_date,
    currency_code,
    rate_to_usd,
    source_rate_date,
    rate_age_days,
    is_fallback,
    status
from {{ ref('stg_fx_rates_daily') }}
