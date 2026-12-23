select 'quality_issues' as source, 'duplicate_issue_key' as check_name,
       concat(source, '|', row_key, '|', reason_code) as key_value,
       '1' as expected, toString(count()) as actual
from {{ ref('stg_quality_issues') }}
group by source, row_key, reason_code
having count() > 1

union all

select 'registrations', 'missing_registration_date_count', '',
       toString((select count() from {{ ref('stg_registrations') }}
                 where cohort_exclusion_reason = 'missing_registration_date')),
       toString((select count() from {{ ref('stg_quality_issues') }}
                 where source = 'registrations' and reason_code = 'missing_registration_date'))
where (select count() from {{ ref('stg_registrations') }}
       where cohort_exclusion_reason = 'missing_registration_date')
      != (select count() from {{ ref('stg_quality_issues') }}
          where source = 'registrations' and reason_code = 'missing_registration_date')

union all

select 'deposits', 'non_positive_deposit_count', '',
       toString((select count() from {{ ref('stg_deposits') }}
                 where deposit_exclusion_reason = 'non_positive_deposit')),
       toString((select count() from {{ ref('stg_quality_issues') }}
                 where source = 'deposits' and reason_code = 'non_positive_deposit'))
where (select count() from {{ ref('stg_deposits') }}
       where deposit_exclusion_reason = 'non_positive_deposit')
      != (select count() from {{ ref('stg_quality_issues') }}
          where source = 'deposits' and reason_code = 'non_positive_deposit')

union all

select 'deposits', 'missing_payment_provider_count', '',
       toString((select count() from {{ ref('stg_deposits') }} where is_payment_provider_unknown = 1)),
       toString((select count() from {{ ref('stg_quality_issues') }}
                 where source = 'deposits' and reason_code = 'missing_payment_provider'))
where (select count() from {{ ref('stg_deposits') }} where is_payment_provider_unknown = 1)
      != (select count() from {{ ref('stg_quality_issues') }}
          where source = 'deposits' and reason_code = 'missing_payment_provider')

union all

select 'withdrawals', 'missing_payment_provider_count', '',
       toString((select count() from {{ ref('stg_withdrawals') }} where is_payment_provider_unknown = 1)),
       toString((select count() from {{ ref('stg_quality_issues') }}
                 where source = 'withdrawals' and reason_code = 'missing_payment_provider'))
where (select count() from {{ ref('stg_withdrawals') }} where is_payment_provider_unknown = 1)
      != (select count() from {{ ref('stg_quality_issues') }}
          where source = 'withdrawals' and reason_code = 'missing_payment_provider')

union all

select 'bets', 'zero_bet_count', '',
       toString((select count() from {{ ref('stg_bets') }}
                 where is_game_activity = 1 and is_bet_metric_eligible = 0)),
       toString((select count() from {{ ref('stg_quality_issues') }}
                 where source = 'bets' and reason_code = 'zero_bet'))
where (select count() from {{ ref('stg_bets') }}
       where is_game_activity = 1 and is_bet_metric_eligible = 0)
      != (select count() from {{ ref('stg_quality_issues') }}
          where source = 'bets' and reason_code = 'zero_bet')

union all

select 'currency_rates', 'conflict_pair_count', '',
       toString((select count() from (
           select currency_date, currency_code
           from {{ ref('stg_currency_rates') }}
           where is_valid_currency_rate = 1
           group by currency_date, currency_code
           having uniqExact(cur_to_usd_rate) > 1
       ))),
       toString((select count() from {{ ref('stg_quality_issues') }}
                 where source = 'currency_rates' and reason_code = 'conflicting_currency_rate'))
where (select count() from (
           select currency_date, currency_code
           from {{ ref('stg_currency_rates') }}
           where is_valid_currency_rate = 1
           group by currency_date, currency_code
           having uniqExact(cur_to_usd_rate) > 1
       ))
      != (select count() from {{ ref('stg_quality_issues') }}
          where source = 'currency_rates' and reason_code = 'conflicting_currency_rate')

union all

select 'currency_rates', 'invalid_rate_count', '',
       toString((select count() from {{ ref('stg_currency_rates') }}
                 where rate_exclusion_reason is not null)),
       toString((select count() from {{ ref('stg_quality_issues') }}
                 where source = 'currency_rates' and reason_code != 'conflicting_currency_rate'))
where (select count() from {{ ref('stg_currency_rates') }}
       where rate_exclusion_reason is not null)
      != (select count() from {{ ref('stg_quality_issues') }}
          where source = 'currency_rates' and reason_code != 'conflicting_currency_rate')
