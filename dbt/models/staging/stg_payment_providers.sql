with raw_input as (
    select
        trimBoth(provider_id) as raw_provider_id,
        trimBoth(provider_name) as raw_provider_name,
        batch_version,
        batch_id,
        row_hash,
        loaded_at
    from {{ source('raw', 'current_payment_providers') }}
),
parsed as (
    select
        {{ parse_uint32('raw_provider_id') }} as provider_id,
        nullIf(raw_provider_name, '') as provider_name,
        raw_provider_id,
        raw_provider_name,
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
            when raw_provider_id = '' then 'empty_provider_id'
            when provider_id is null then 'invalid_provider_id'
            when raw_provider_name = '' then 'empty_provider_name'
            else null
        end as validation_reason
    from parsed
)
select
    provider_id,
    provider_name,
    validation_reason,
    batch_version,
    batch_id,
    row_hash,
    loaded_at
from evaluated
