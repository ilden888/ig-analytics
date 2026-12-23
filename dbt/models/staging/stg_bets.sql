with raw_input as (
    select
        trimBoth(id) as raw_id,
        trimBoth(player_id) as raw_player_id,
        trimBoth(game_date) as raw_game_date,
        trimBoth(game_id) as raw_game_id,
        trimBoth(bet_amount_cur) as raw_bet_amount_cur,
        trimBoth(win_amount_cur) as raw_win_amount_cur,
        trimBoth(currency) as raw_currency,
        batch_version,
        batch_id,
        row_hash,
        loaded_at
    from {{ source('raw', 'current_bets') }}
),
parsed as (
    select
        {{ parse_uint32('raw_id') }} as id,
        {{ parse_uint32('raw_player_id') }} as player_id,
        {{ parse_date('raw_game_date') }} as game_date,
        {{ parse_uint32('raw_game_id') }} as game_id,
        {{ parse_decimal('raw_bet_amount_cur', 18, 2) }} as bet_amount_cur,
        {{ parse_decimal('raw_win_amount_cur', 18, 2) }} as win_amount_cur,
        {{ normalized_currency('raw_currency') }} as currency_code,
        raw_id,
        raw_player_id,
        raw_game_date,
        raw_game_id,
        raw_bet_amount_cur,
        raw_win_amount_cur,
        raw_currency,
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
            when raw_id = '' then 'empty_id'
            when id is null then 'invalid_id'
            when raw_player_id = '' then 'empty_player_id'
            when player_id is null then 'invalid_player_id'
            when raw_game_date = '' then 'empty_game_date'
            when game_date is null then 'invalid_game_date'
            when raw_game_id = '' then 'empty_game_id'
            when game_id is null then 'invalid_game_id'
            when raw_currency = '' then 'empty_currency_code'
            when raw_bet_amount_cur = '' then 'empty_bet_amount_cur'
            when bet_amount_cur is null then 'invalid_bet_amount_cur'
            when bet_amount_cur < 0 then 'negative_bet'
            else null
        end as game_activity_exclusion_reason
    from parsed
),
with_flags as (
    select
        *,
        toUInt8(game_activity_exclusion_reason is null) as is_game_activity,
        case
            when game_activity_exclusion_reason is not null then game_activity_exclusion_reason
            when bet_amount_cur = 0 then 'zero_bet'
            else null
        end as bet_metric_exclusion_reason,
        case
            when raw_win_amount_cur = '' then 'empty_win_amount_cur'
            when win_amount_cur is null then 'invalid_win_amount_cur'
            when win_amount_cur < 0 then 'negative_win_amount_cur'
            else null
        end as win_amount_validation_reason
    from evaluated
)
select
    id,
    player_id,
    game_date,
    game_id,
    bet_amount_cur,
    win_amount_cur,
    currency_code,
    is_game_activity,
    game_activity_exclusion_reason,
    toUInt8(bet_metric_exclusion_reason is null) as is_bet_metric_eligible,
    bet_metric_exclusion_reason,
    win_amount_validation_reason,
    batch_version,
    batch_id,
    row_hash,
    loaded_at
from with_flags
