with raw_input as (
    select
        trimBoth(player_id) as raw_player_id,
        trimBoth(registration_date) as raw_registration_date,
        trimBoth(registration_type_name) as raw_registration_type_name,
        trimBoth(country_code) as raw_country_code,
        batch_version,
        batch_id,
        row_hash,
        loaded_at
    from {{ source('raw', 'current_registrations') }}
),
parsed as (
    select
        {{ parse_uint32('raw_player_id') }} as player_id,
        {{ parse_date('raw_registration_date') }} as registration_date,
        nullIf(raw_registration_type_name, '') as registration_type_name,
        nullIf(upper(raw_country_code), '') as country_code,
        raw_player_id,
        raw_registration_date,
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
            when raw_player_id = '' then 'empty_player_id'
            when player_id is null then 'invalid_player_id'
            when raw_registration_date = '' then 'missing_registration_date'
            when registration_date is null then 'invalid_registration_date'
            else null
        end as cohort_exclusion_reason
    from parsed
)
select
    player_id,
    registration_date,
    registration_type_name,
    country_code,
    toUInt8(cohort_exclusion_reason is null) as is_cohort_eligible,
    cohort_exclusion_reason,
    batch_version,
    batch_id,
    row_hash,
    loaded_at
from evaluated
