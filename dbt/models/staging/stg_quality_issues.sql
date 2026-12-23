select
    source,
    assumeNotNull(row_key) as row_key,
    assumeNotNull(reason_code) as reason_code,
    severity,
    action,
    detail
from (
    select
        'registrations' as source,
        coalesce(toString(player_id), row_hash) as row_key,
        cohort_exclusion_reason as reason_code,
        multiIf(cohort_exclusion_reason = 'missing_registration_date', 'warning', 'error') as severity,
        multiIf(cohort_exclusion_reason = 'missing_registration_date', 'exclude_from_cohorts', 'fix_source') as action,
        cast(null as Nullable(String)) as detail
    from {{ ref('stg_registrations') }}
    where cohort_exclusion_reason is not null

    union all

    select
        'deposits' as source,
        coalesce(toString(id), row_hash) as row_key,
        deposit_exclusion_reason as reason_code,
        multiIf(deposit_exclusion_reason = 'non_positive_deposit', 'warning', 'error') as severity,
        multiIf(
            deposit_exclusion_reason = 'non_positive_deposit',
            'exclude_from_payment_metrics_and_activity',
            'fix_source'
        ) as action,
        multiIf(
            deposit_exclusion_reason = 'non_positive_deposit',
            concat('amount_cur=', toString(amount_cur)),
            cast(null as Nullable(String))
        ) as detail
    from {{ ref('stg_deposits') }}
    where deposit_exclusion_reason is not null

    union all

    select
        'deposits' as source,
        coalesce(toString(id), row_hash) as row_key,
        'missing_payment_provider' as reason_code,
        'warning' as severity,
        'map_to_unknown' as action,
        cast(null as Nullable(String)) as detail
    from {{ ref('stg_deposits') }}
    where is_payment_provider_unknown = 1

    union all

    select
        'withdrawals' as source,
        coalesce(toString(id), row_hash) as row_key,
        withdrawal_exclusion_reason as reason_code,
        multiIf(withdrawal_exclusion_reason = 'non_positive_withdrawal', 'warning', 'error') as severity,
        multiIf(
            withdrawal_exclusion_reason = 'non_positive_withdrawal',
            'exclude_from_payment_metrics_and_activity',
            'fix_source'
        ) as action,
        multiIf(
            withdrawal_exclusion_reason = 'non_positive_withdrawal',
            concat('amount_cur=', toString(amount_cur)),
            cast(null as Nullable(String))
        ) as detail
    from {{ ref('stg_withdrawals') }}
    where withdrawal_exclusion_reason is not null

    union all

    select
        'withdrawals' as source,
        coalesce(toString(id), row_hash) as row_key,
        'missing_payment_provider' as reason_code,
        'warning' as severity,
        'map_to_unknown' as action,
        cast(null as Nullable(String)) as detail
    from {{ ref('stg_withdrawals') }}
    where is_payment_provider_unknown = 1

    union all

    select
        'bets' as source,
        coalesce(toString(id), row_hash) as row_key,
        game_activity_exclusion_reason as reason_code,
        multiIf(game_activity_exclusion_reason = 'zero_bet', 'warning', 'error') as severity,
        multiIf(
            game_activity_exclusion_reason = 'zero_bet',
            'exclude_from_bet_amount_metrics_keep_activity',
            'fix_source'
        ) as action,
        cast(null as Nullable(String)) as detail
    from {{ ref('stg_bets') }}
    where game_activity_exclusion_reason is not null

    union all

    select
        'bets' as source,
        coalesce(toString(id), row_hash) as row_key,
        bet_metric_exclusion_reason as reason_code,
        'warning' as severity,
        'exclude_from_bet_amount_metrics_keep_activity' as action,
        concat('bet_amount_cur=', toString(bet_amount_cur)) as detail
    from {{ ref('stg_bets') }}
    where is_game_activity = 1
      and bet_metric_exclusion_reason is not null

    union all

    select
        'bets' as source,
        coalesce(toString(id), row_hash) as row_key,
        win_amount_validation_reason as reason_code,
        multiIf(win_amount_validation_reason = 'negative_win_amount_cur', 'warning', 'error') as severity,
        multiIf(win_amount_validation_reason = 'negative_win_amount_cur', 'review_win_amount', 'fix_source') as action,
        concat('win_amount_cur=', toString(win_amount_cur)) as detail
    from {{ ref('stg_bets') }}
    where win_amount_validation_reason is not null

    union all

    select
        'currency_rates' as source,
        if(
            currency_date is not null and currency_code is not null,
            concat(toString(currency_date), '|', currency_code),
            row_hash
        ) as row_key,
        rate_exclusion_reason as reason_code,
        'warning' as severity,
        'ignore_invalid_rate' as action,
        cast(null as Nullable(String)) as detail
    from {{ ref('stg_currency_rates') }}
    where rate_exclusion_reason is not null

    union all

    select
        'currency_rates' as source,
        concat(toString(currency_date), '|', currency_code) as row_key,
        'conflicting_currency_rate' as reason_code,
        'warning' as severity,
        'calendar_fallback' as action,
        arrayStringConcat(arraySort(groupArray(toString(cur_to_usd_rate))), ', ') as detail
    from {{ ref('stg_currency_rates') }}
    where is_valid_currency_rate = 1
    group by currency_date, currency_code
    having uniqExact(cur_to_usd_rate) > 1

    union all

    select
        'games' as source,
        coalesce(toString(game_id), row_hash) as row_key,
        validation_reason as reason_code,
        'error' as severity,
        'fix_source' as action,
        cast(null as Nullable(String)) as detail
    from {{ ref('stg_games') }}
    where validation_reason is not null

    union all

    select
        'games_providers' as source,
        coalesce(toString(provider_id), row_hash) as row_key,
        validation_reason as reason_code,
        'error' as severity,
        'fix_source' as action,
        cast(null as Nullable(String)) as detail
    from {{ ref('stg_games_providers') }}
    where validation_reason is not null

    union all

    select
        'payment_providers' as source,
        coalesce(toString(provider_id), row_hash) as row_key,
        validation_reason as reason_code,
        'error' as severity,
        'fix_source' as action,
        cast(null as Nullable(String)) as detail
    from {{ ref('stg_payment_providers') }}
    where validation_reason is not null
)
