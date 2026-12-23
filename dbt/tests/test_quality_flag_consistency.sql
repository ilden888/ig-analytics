select 'registrations' as source, ifNull(toString(player_id), row_hash) as row_key, 'cohort_flag_mismatch' as issue
from {{ ref('stg_registrations') }}
where (cohort_exclusion_reason is null and is_cohort_eligible != 1)
   or (cohort_exclusion_reason is not null and is_cohort_eligible != 0)
   or (is_cohort_eligible = 1 and (player_id is null or registration_date is null))
   or (cohort_exclusion_reason = 'missing_registration_date' and registration_date is not null)
   or (cohort_exclusion_reason = 'invalid_registration_date' and registration_date is not null)

union all

select 'deposits', ifNull(toString(id), row_hash), 'deposit_flag_mismatch'
from {{ ref('stg_deposits') }}
where (deposit_exclusion_reason is null and is_successful_deposit != 1)
   or (deposit_exclusion_reason is not null and is_successful_deposit != 0)
   or (is_successful_deposit = 1 and (id is null or player_id is null or deposit_date is null or currency_code is null or amount_cur is null or amount_cur <= 0))
   or (is_payment_provider_unknown = 1 and payment_provider_id is not null)
   or (is_payment_provider_unknown = 0 and is_successful_deposit = 1 and payment_provider_id is null)
   or (deposit_exclusion_reason = 'non_positive_deposit' and amount_cur > 0)
   or (amount_cur <= 0 and is_successful_deposit = 1)

union all

select 'withdrawals', ifNull(toString(id), row_hash), 'withdrawal_flag_mismatch'
from {{ ref('stg_withdrawals') }}
where (withdrawal_exclusion_reason is null and is_valid_withdrawal != 1)
   or (withdrawal_exclusion_reason is not null and is_valid_withdrawal != 0)
   or (is_valid_withdrawal = 1 and (id is null or player_id is null or withdrawal_date is null or currency_code is null or amount_cur is null or amount_cur <= 0))
   or (is_payment_provider_unknown = 1 and payment_provider_id is not null)
   or (is_payment_provider_unknown = 0 and is_valid_withdrawal = 1 and payment_provider_id is null)
   or (withdrawal_exclusion_reason = 'non_positive_withdrawal' and amount_cur > 0)

union all

select 'bets', ifNull(toString(id), row_hash), 'bet_flag_mismatch'
from {{ ref('stg_bets') }}
where (game_activity_exclusion_reason is null and is_game_activity != 1)
   or (game_activity_exclusion_reason is not null and is_game_activity != 0)
   or (is_game_activity = 1 and (id is null or player_id is null or game_date is null or game_id is null or currency_code is null or bet_amount_cur is null or bet_amount_cur < 0))
   or (bet_metric_exclusion_reason is null and is_bet_metric_eligible != 1)
   or (bet_metric_exclusion_reason is not null and is_bet_metric_eligible != 0)
   or (is_bet_metric_eligible = 1 and (is_game_activity != 1 or bet_amount_cur <= 0))
   or (bet_metric_exclusion_reason = 'zero_bet' and (is_game_activity != 1 or bet_amount_cur != 0))
   or (is_game_activity = 1 and bet_amount_cur = 0 and is_bet_metric_eligible != 0)
   or (is_game_activity = 1 and bet_amount_cur > 0 and is_bet_metric_eligible != 1)
   or (win_amount_validation_reason is null and (win_amount_cur is null or win_amount_cur < 0))
   or (win_amount_validation_reason = 'negative_win_amount_cur' and (win_amount_cur is null or win_amount_cur >= 0))
   or (win_amount_validation_reason in ('empty_win_amount_cur', 'invalid_win_amount_cur') and win_amount_cur is not null)
   or (win_amount_cur = 0 and win_amount_validation_reason is not null)

union all

select 'currency_rates', ifNull(concat(toString(currency_date), '|', currency_code), row_hash), 'rate_flag_mismatch'
from {{ ref('stg_currency_rates') }}
where (rate_exclusion_reason is null and is_valid_currency_rate != 1)
   or (rate_exclusion_reason is not null and is_valid_currency_rate != 0)
   or (is_valid_currency_rate = 1 and (currency_date is null or currency_code is null or cur_to_usd_rate is null or cur_to_usd_rate <= 0))
   or (rate_exclusion_reason = 'non_positive_currency_rate' and cur_to_usd_rate > 0)

union all

select 'games', ifNull(toString(game_id), row_hash), 'game_flag_mismatch'
from {{ ref('stg_games') }}
where (validation_reason is null and (game_id is null or game_name is null or provider_id is null))
   or (validation_reason is not null and game_id is not null and game_name is not null and provider_id is not null)

union all

select 'games_providers', ifNull(toString(provider_id), row_hash), 'game_provider_flag_mismatch'
from {{ ref('stg_games_providers') }}
where (validation_reason is null and (provider_id is null or provider_name is null))
   or (validation_reason is not null and provider_id is not null and provider_name is not null)

union all

select 'payment_providers', ifNull(toString(provider_id), row_hash), 'payment_provider_flag_mismatch'
from {{ ref('stg_payment_providers') }}
where (validation_reason is null and (provider_id is null or provider_name is null))
   or (validation_reason is not null and provider_id is not null and provider_name is not null)
