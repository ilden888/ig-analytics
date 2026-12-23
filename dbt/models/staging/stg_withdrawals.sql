with raw_input as (
    select
        trimBoth(id) as raw_id,
        trimBoth(player_id) as raw_player_id,
        trimBoth(withdrawal_date) as raw_withdrawal_date,
        trimBoth(payment_provider_id) as raw_payment_provider_id,
        trimBoth(amount_cur) as raw_amount_cur,
        trimBoth(currency_code) as raw_currency_code,
        batch_version,
        batch_id,
        row_hash,
        loaded_at
    from {{ source('raw', 'current_withdrawals') }}
),
parsed as (
    select
        {{ parse_uint32('raw_id') }} as id,
        {{ parse_uint32('raw_player_id') }} as player_id,
        {{ parse_date('raw_withdrawal_date') }} as withdrawal_date,
        {{ parse_uint32('raw_payment_provider_id') }} as payment_provider_id,
        toUInt8(raw_payment_provider_id = '') as is_payment_provider_unknown,
        {{ parse_decimal('raw_amount_cur', 18, 2) }} as amount_cur,
        {{ normalized_currency('raw_currency_code') }} as currency_code,
        raw_id,
        raw_player_id,
        raw_withdrawal_date,
        raw_payment_provider_id,
        raw_amount_cur,
        raw_currency_code,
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
            when raw_withdrawal_date = '' then 'empty_withdrawal_date'
            when withdrawal_date is null then 'invalid_withdrawal_date'
            when raw_currency_code = '' then 'empty_currency_code'
            when raw_payment_provider_id != '' and payment_provider_id is null then 'invalid_payment_provider_id'
            when raw_amount_cur = '' then 'empty_amount_cur'
            when amount_cur is null then 'invalid_amount_cur'
            when amount_cur <= 0 then 'non_positive_withdrawal'
            else null
        end as withdrawal_exclusion_reason
    from parsed
)
select
    id,
    player_id,
    withdrawal_date,
    payment_provider_id,
    is_payment_provider_unknown,
    amount_cur,
    currency_code,
    toUInt8(withdrawal_exclusion_reason is null) as is_valid_withdrawal,
    withdrawal_exclusion_reason,
    batch_version,
    batch_id,
    row_hash,
    loaded_at
from evaluated
