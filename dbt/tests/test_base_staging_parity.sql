{% set ordinary_pairs = [
    ('current_registrations', 'stg_registrations', 'player_id'),
    ('current_deposits', 'stg_deposits', 'id'),
    ('current_withdrawals', 'stg_withdrawals', 'id'),
    ('current_bets', 'stg_bets', 'id'),
    ('current_games', 'stg_games', 'game_id'),
    ('current_games_providers', 'stg_games_providers', 'provider_id'),
    ('current_payment_providers', 'stg_payment_providers', 'provider_id')
] %}

with violations as (
{% for source_name, model_name, key in ordinary_pairs %}
    select
        '{{ source_name }}' as source,
        'row_count' as check_name,
        '' as key_value,
        toString((select count() from {{ source('raw', source_name) }})) as expected,
        toString((select count() from {{ ref(model_name) }})) as actual
    where (select count() from {{ source('raw', source_name) }})
          != (select count() from {{ ref(model_name) }})
    union all
    select
        '{{ source_name }}',
        'source_key_missing',
        toString(s.{{ key }}),
        '',
        ''
    from {{ source('raw', source_name) }} as s
    left anti join {{ ref(model_name) }} as m
        on s.{{ key }} = toString(m.{{ key }})
    union all
    select
        '{{ source_name }}',
        'stg_key_missing',
        toString(m.{{ key }}),
        '',
        ''
    from {{ ref(model_name) }} as m
    left anti join {{ source('raw', source_name) }} as s
        on toString(m.{{ key }}) = s.{{ key }}
    union all
{% endfor %}
    select
        'current_currency_rates',
        'row_count',
        '',
        toString((select count() from {{ source('raw', 'current_currency_rates') }})),
        toString((select count() from {{ ref('stg_currency_rates') }}))
    where (select count() from {{ source('raw', 'current_currency_rates') }})
          != (select count() from {{ ref('stg_currency_rates') }})
    union all
    select
        'current_currency_rates',
        'distinct_key_count',
        '',
        toString((select uniqExact(currency_date, currency) from {{ source('raw', 'current_currency_rates') }})),
        toString((select uniqExact(currency_date, currency_code) from {{ ref('stg_currency_rates') }}))
    where (select uniqExact(currency_date, currency) from {{ source('raw', 'current_currency_rates') }})
          != (select uniqExact(currency_date, currency_code) from {{ ref('stg_currency_rates') }})
    union all
    select
        'current_currency_rates',
        'source_key_missing',
        concat(s.currency_date, '|', s.currency_code),
        '',
        ''
    from (
        select distinct
            currency_date as currency_date,
            upper(trimBoth(currency)) as currency_code
        from {{ source('raw', 'current_currency_rates') }}
    ) as s
    left anti join (
        select distinct
            toString(currency_date) as currency_date,
            currency_code
        from {{ ref('stg_currency_rates') }}
        where currency_date is not null and currency_code is not null
    ) as m
        on s.currency_date = m.currency_date
       and s.currency_code = m.currency_code
    union all
    select
        'current_currency_rates',
        'stg_key_missing',
        concat(m.currency_date, '|', m.currency_code),
        '',
        ''
    from (
        select distinct
            toString(currency_date) as currency_date,
            currency_code
        from {{ ref('stg_currency_rates') }}
        where currency_date is not null and currency_code is not null
    ) as m
    left anti join (
        select distinct
            currency_date as currency_date,
            upper(trimBoth(currency)) as currency_code
        from {{ source('raw', 'current_currency_rates') }}
    ) as s
        on s.currency_date = m.currency_date
       and s.currency_code = m.currency_code
    union all
    select
        'current_currency_rates',
        'key_row_count',
        concat(s.currency_date, '|', s.currency_code),
        toString(s.cnt),
        toString(m.cnt)
    from (
        select
            currency_date as currency_date,
            upper(trimBoth(currency)) as currency_code,
            count() as cnt
        from {{ source('raw', 'current_currency_rates') }}
        group by currency_date, upper(trimBoth(currency))
    ) as s
    inner join (
        select
            rate_day as currency_date,
            currency_code,
            cnt
        from (
            select
                toString(currency_date) as rate_day,
                currency_code,
                count() as cnt
            from {{ ref('stg_currency_rates') }}
            where currency_date is not null and currency_code is not null
            group by rate_day, currency_code
        )
    ) as m
        on s.currency_date = m.currency_date
       and s.currency_code = m.currency_code
    where s.cnt != m.cnt
)
select * from violations
