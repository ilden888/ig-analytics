with raw_input as (
    select
        trimBoth(game_id) as raw_game_id,
        trimBoth(game_name) as raw_game_name,
        trimBoth(provider_id) as raw_provider_id,
        batch_version,
        batch_id,
        row_hash,
        loaded_at
    from {{ source('raw', 'current_games') }}
),
parsed as (
    select
        {{ parse_uint32('raw_game_id') }} as game_id,
        nullIf(raw_game_name, '') as game_name,
        {{ parse_uint32('raw_provider_id') }} as provider_id,
        raw_game_id,
        raw_game_name,
        raw_provider_id,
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
            when raw_game_id = '' then 'empty_game_id'
            when game_id is null then 'invalid_game_id'
            when raw_game_name = '' then 'empty_game_name'
            when raw_provider_id = '' then 'empty_provider_id'
            when provider_id is null then 'invalid_provider_id'
            else null
        end as validation_reason
    from parsed
)
select
    game_id,
    game_name,
    provider_id,
    validation_reason,
    batch_version,
    batch_id,
    row_hash,
    loaded_at
from evaluated
