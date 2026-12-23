select 'dim_players' as source, 'row_count' as check_name, '' as key_value,
       toString((select count() from {{ ref('stg_registrations') }})) as expected,
       toString((select count() from {{ ref('dim_players') }})) as actual
where (select count() from {{ ref('stg_registrations') }})
      != (select count() from {{ ref('dim_players') }})

union all
select 'dim_players', 'missing_in_dim', toString(s.player_id), '', ''
from {{ ref('stg_registrations') }} as s
left anti join {{ ref('dim_players') }} as d
    on d.player_id = s.player_id

union all
select 'dim_players', 'extra_in_dim', toString(d.player_id), '', ''
from {{ ref('dim_players') }} as d
left anti join {{ ref('stg_registrations') }} as s
    on d.player_id = s.player_id

union all
select 'dim_players', 'field_mismatch', toString(s.player_id), '', ''
from {{ ref('stg_registrations') }} as s
inner join {{ ref('dim_players') }} as d
    on d.player_id = s.player_id
where not (
    s.registration_date <=> d.registration_date
    and s.registration_type_name <=> d.registration_type_name
    and s.country_code <=> d.country_code
    and s.is_cohort_eligible <=> d.is_cohort_eligible
    and s.cohort_exclusion_reason <=> d.cohort_exclusion_reason
)

union all
select 'dim_game_providers', 'row_count', '',
       toString((select count() from {{ ref('stg_games_providers') }})),
       toString((select count() from {{ ref('dim_game_providers') }}))
where (select count() from {{ ref('stg_games_providers') }})
      != (select count() from {{ ref('dim_game_providers') }})

union all
select 'dim_game_providers', 'missing_in_dim', toString(s.provider_id), '', ''
from {{ ref('stg_games_providers') }} as s
left anti join {{ ref('dim_game_providers') }} as d
    on d.provider_id = s.provider_id

union all
select 'dim_game_providers', 'extra_in_dim', toString(d.provider_id), '', ''
from {{ ref('dim_game_providers') }} as d
left anti join {{ ref('stg_games_providers') }} as s
    on d.provider_id = s.provider_id

union all
select 'dim_game_providers', 'field_mismatch', toString(s.provider_id), '', ''
from {{ ref('stg_games_providers') }} as s
inner join {{ ref('dim_game_providers') }} as d
    on d.provider_id = s.provider_id
where not (s.provider_name <=> d.provider_name)

union all
select 'dim_games', 'row_count', '',
       toString((select count() from {{ ref('stg_games') }})),
       toString((select count() from {{ ref('dim_games') }}))
where (select count() from {{ ref('stg_games') }})
      != (select count() from {{ ref('dim_games') }})

union all
select 'dim_games', 'missing_in_dim', toString(s.game_id), '', ''
from {{ ref('stg_games') }} as s
left anti join {{ ref('dim_games') }} as d
    on d.game_id = s.game_id

union all
select 'dim_games', 'extra_in_dim', toString(d.game_id), '', ''
from {{ ref('dim_games') }} as d
left anti join {{ ref('stg_games') }} as s
    on d.game_id = s.game_id

union all
select 'dim_games', 'field_mismatch', toString(s.game_id), '', ''
from {{ ref('stg_games') }} as s
inner join {{ ref('dim_games') }} as d
    on d.game_id = s.game_id
where not (
    s.game_name <=> d.game_name
    and s.provider_id <=> d.provider_id
)

union all
select 'dim_currency_rates', 'row_count', '',
       toString((select count() from {{ ref('stg_fx_rates_daily') }})),
       toString((select count() from {{ ref('dim_currency_rates') }}))
where (select count() from {{ ref('stg_fx_rates_daily') }})
      != (select count() from {{ ref('dim_currency_rates') }})

union all
select 'dim_currency_rates', 'missing_in_dim',
       concat(toString(s.currency_date), '|', s.currency_code), '', ''
from {{ ref('stg_fx_rates_daily') }} as s
left anti join {{ ref('dim_currency_rates') }} as d
    on d.currency_date = s.currency_date
   and d.currency_code = s.currency_code

union all
select 'dim_currency_rates', 'extra_in_dim',
       concat(toString(d.currency_date), '|', d.currency_code), '', ''
from {{ ref('dim_currency_rates') }} as d
left anti join {{ ref('stg_fx_rates_daily') }} as s
    on s.currency_date = d.currency_date
   and s.currency_code = d.currency_code

union all
select 'dim_currency_rates', 'field_mismatch',
       concat(toString(s.currency_date), '|', s.currency_code), '', ''
from {{ ref('stg_fx_rates_daily') }} as s
inner join {{ ref('dim_currency_rates') }} as d
    on d.currency_date = s.currency_date
   and d.currency_code = s.currency_code
where not (
    s.rate_to_usd <=> d.rate_to_usd
    and s.source_rate_date <=> d.source_rate_date
    and s.rate_age_days <=> d.rate_age_days
    and s.is_fallback <=> d.is_fallback
    and s.status <=> d.status
)

union all
select 'dim_payment_providers', 'original_row_count', '',
       toString((select count() from {{ ref('stg_payment_providers') }})),
       toString((select count() from {{ ref('dim_payment_providers') }} where is_unknown = 0))
where (select count() from {{ ref('stg_payment_providers') }})
      != (select count() from {{ ref('dim_payment_providers') }} where is_unknown = 0)

union all
select 'dim_payment_providers', 'missing_in_dim',
       concat('provider_id=', toString(s.provider_id)), '', ''
from {{ ref('stg_payment_providers') }} as s
left anti join {{ ref('dim_payment_providers') }} as d
    on d.is_unknown = 0
   and d.payment_provider_id = s.provider_id

union all
select 'dim_payment_providers', 'extra_in_dim',
       concat('key=', toString(d.payment_provider_key)), '', ''
from {{ ref('dim_payment_providers') }} as d
left anti join {{ ref('stg_payment_providers') }} as s
    on d.is_unknown = 0
   and d.payment_provider_id = s.provider_id
where d.is_unknown = 0

union all
select 'dim_payment_providers', 'field_mismatch',
       concat('provider_id=', toString(s.provider_id)), '', ''
from {{ ref('stg_payment_providers') }} as s
inner join {{ ref('dim_payment_providers') }} as d
    on d.is_unknown = 0
   and d.payment_provider_id = s.provider_id
where not (
    d.payment_provider_key <=> toInt64(assumeNotNull(s.provider_id))
    and d.provider_name <=> s.provider_name
)
