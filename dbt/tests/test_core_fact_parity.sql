select 'fct_deposits' as source, 'row_count' as check_name, '' as key_value,
       toString((select count() from {{ ref('stg_deposits') }})) as expected,
       toString((select count() from {{ ref('fct_deposits') }})) as actual
where (select count() from {{ ref('stg_deposits') }})
      != (select count() from {{ ref('fct_deposits') }})

union all
select 'fct_deposits', 'missing_in_fact', toString(s.id), '', ''
from {{ ref('stg_deposits') }} as s
left anti join {{ ref('fct_deposits') }} as f
    on f.id = s.id

union all
select 'fct_deposits', 'extra_in_fact', toString(f.id), '', ''
from {{ ref('fct_deposits') }} as f
left anti join {{ ref('stg_deposits') }} as s
    on s.id = f.id

union all
select 'fct_deposits', 'field_mismatch', toString(s.id), '', ''
from {{ ref('stg_deposits') }} as s
inner join {{ ref('fct_deposits') }} as f
    on f.id = s.id
where not (
    s.player_id <=> f.player_id
    and s.deposit_date <=> f.event_date
    and s.payment_provider_id <=> f.payment_provider_id
    and s.is_payment_provider_unknown <=> f.is_payment_provider_unknown
    and s.currency_code <=> f.currency_code
    and s.amount_cur <=> f.amount_cur
    and s.is_successful_deposit <=> f.is_successful_deposit
    and s.deposit_exclusion_reason <=> f.deposit_exclusion_reason
    and s.batch_version <=> f.batch_version
    and s.batch_id <=> f.batch_id
    and s.row_hash <=> f.row_hash
)

union all
select 'fct_withdrawals', 'row_count', '',
       toString((select count() from {{ ref('stg_withdrawals') }})),
       toString((select count() from {{ ref('fct_withdrawals') }}))
where (select count() from {{ ref('stg_withdrawals') }})
      != (select count() from {{ ref('fct_withdrawals') }})

union all
select 'fct_withdrawals', 'missing_in_fact', toString(s.id), '', ''
from {{ ref('stg_withdrawals') }} as s
left anti join {{ ref('fct_withdrawals') }} as f
    on f.id = s.id

union all
select 'fct_withdrawals', 'extra_in_fact', toString(f.id), '', ''
from {{ ref('fct_withdrawals') }} as f
left anti join {{ ref('stg_withdrawals') }} as s
    on s.id = f.id

union all
select 'fct_withdrawals', 'field_mismatch', toString(s.id), '', ''
from {{ ref('stg_withdrawals') }} as s
inner join {{ ref('fct_withdrawals') }} as f
    on f.id = s.id
where not (
    s.player_id <=> f.player_id
    and s.withdrawal_date <=> f.event_date
    and s.payment_provider_id <=> f.payment_provider_id
    and s.is_payment_provider_unknown <=> f.is_payment_provider_unknown
    and s.currency_code <=> f.currency_code
    and s.amount_cur <=> f.amount_cur
    and s.is_valid_withdrawal <=> f.is_valid_withdrawal
    and s.withdrawal_exclusion_reason <=> f.withdrawal_exclusion_reason
    and s.batch_version <=> f.batch_version
    and s.batch_id <=> f.batch_id
    and s.row_hash <=> f.row_hash
)

union all
select 'fct_bets', 'row_count', '',
       toString((select count() from {{ ref('stg_bets') }})),
       toString((select count() from {{ ref('fct_bets') }}))
where (select count() from {{ ref('stg_bets') }})
      != (select count() from {{ ref('fct_bets') }})

union all
select 'fct_bets', 'missing_in_fact', toString(s.id), '', ''
from {{ ref('stg_bets') }} as s
left anti join {{ ref('fct_bets') }} as f
    on f.id = s.id

union all
select 'fct_bets', 'extra_in_fact', toString(f.id), '', ''
from {{ ref('fct_bets') }} as f
left anti join {{ ref('stg_bets') }} as s
    on s.id = f.id

union all
select 'fct_bets', 'field_mismatch', toString(s.id), '', ''
from {{ ref('stg_bets') }} as s
inner join {{ ref('fct_bets') }} as f
    on f.id = s.id
where not (
    s.player_id <=> f.player_id
    and s.game_date <=> f.event_date
    and s.game_id <=> f.game_id
    and s.currency_code <=> f.currency_code
    and s.bet_amount_cur <=> f.bet_amount_cur
    and s.win_amount_cur <=> f.win_amount_cur
    and s.is_game_activity <=> f.is_game_activity
    and s.game_activity_exclusion_reason <=> f.game_activity_exclusion_reason
    and s.is_bet_metric_eligible <=> f.is_bet_metric_eligible
    and s.bet_metric_exclusion_reason <=> f.bet_metric_exclusion_reason
    and s.win_amount_validation_reason <=> f.win_amount_validation_reason
    and s.batch_version <=> f.batch_version
    and s.batch_id <=> f.batch_id
    and s.row_hash <=> f.row_hash
)
