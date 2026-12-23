{{ config(
    materialized='table',
    engine='MergeTree()',
    order_by=["payment_provider_key"]
) }}

select
    toInt64(assumeNotNull(provider_id)) as payment_provider_key,
    provider_id as payment_provider_id,
    assumeNotNull(provider_name) as provider_name,
    toUInt8(0) as is_unknown
from {{ ref('stg_payment_providers') }}

union all

select
    toInt64(-1) as payment_provider_key,
    cast(null as Nullable(UInt32)) as payment_provider_id,
    'Unknown' as provider_name,
    toUInt8(1) as is_unknown
