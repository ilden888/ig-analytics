{% set explicit_data_through = var('data_through', none) %}
{% if explicit_data_through is not none %}
    {% if explicit_data_through is not string
          or explicit_data_through | length != 10
          or explicit_data_through[4] != '-'
          or explicit_data_through[7] != '-'
          or not explicit_data_through[0:4].isdigit()
          or not explicit_data_through[5:7].isdigit()
          or not explicit_data_through[8:10].isdigit() %}
        {{ exceptions.raise_compiler_error(
            "data_through must be an ISO date string in YYYY-MM-DD format"
        ) }}
    {% endif %}
    {% set parsed = modules.datetime.datetime.strptime(explicit_data_through, '%Y-%m-%d') %}
    {% if parsed.strftime('%Y-%m-%d') != explicit_data_through %}
        {{ exceptions.raise_compiler_error(
            "data_through is not a valid calendar date in YYYY-MM-DD format"
        ) }}
    {% endif %}
    {% set data_through_sql = "cast(toDate('" ~ explicit_data_through ~ "') as Nullable(Date))" %}
{% else %}
    {% set data_through_sql %}
        multiIf(
            (select countIf(event_date is not null) from {{ ref('fct_deposits') }}) = 0,
            cast(null as Nullable(Date)),
            (select countIf(event_date is not null) from {{ ref('fct_withdrawals') }}) = 0,
            cast(null as Nullable(Date)),
            (select countIf(event_date is not null) from {{ ref('fct_bets') }}) = 0,
            cast(null as Nullable(Date)),
            cast(
                least(
                    (select max(event_date) from {{ ref('fct_deposits') }} where event_date is not null),
                    (select max(event_date) from {{ ref('fct_withdrawals') }} where event_date is not null),
                    (select max(event_date) from {{ ref('fct_bets') }} where event_date is not null)
                )
                as Nullable(Date)
            )
        )
    {% endset %}
{% endif %}

{{ config(order_by=["registration_date"]) }}

with boundary as (
    select {{ data_through_sql }} as data_through
),
eligible as (
    select
        player_id,
        assumeNotNull(registration_date) as registration_date
    from {{ ref('dim_players') }}
    where is_cohort_eligible = 1
      and registration_date is not null
),
cohorts as (
    select
        e.registration_date,
        toUInt64(count()) as registrations,
        toUInt64(uniqExactIf(e.player_id, a.player_id is not null)) as retained_hits
    from eligible as e
    left join {{ ref('fct_player_activity') }} as a
        on a.player_id = e.player_id
       and a.activity_date = addDays(e.registration_date, 7)
    group by e.registration_date
),
evaluated as (
    select
        c.registration_date,
        c.registrations,
        c.retained_hits,
        b.data_through,
        toUInt8(
            ifNull(addDays(c.registration_date, 7) <= b.data_through, 0)
        ) as is_mature_d7
    from cohorts as c
    cross join boundary as b
)
select
    registration_date,
    registrations,
    data_through,
    is_mature_d7,
    multiIf(
        is_mature_d7 = 0,
        cast(null as Nullable(UInt64)),
        retained_hits
    ) as retained_d7,
    multiIf(
        is_mature_d7 = 0,
        cast(null as Nullable(Decimal(38, 18))),
        {{ ratio_decimal('retained_hits', 'registrations') }}
    ) as retention_d7
from evaluated
