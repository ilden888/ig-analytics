{{ config(order_by=["registration_date"]) }}

with eligible as (
    select
        player_id,
        assumeNotNull(registration_date) as registration_date
    from {{ ref('dim_players') }}
    where is_cohort_eligible = 1
      and registration_date is not null
),
first_deposits as (
    select
        a.player_id,
        min(a.activity_date) as first_deposit_date
    from {{ ref('fct_player_activity') }} as a
    inner join eligible as e
        on e.player_id = a.player_id
    where a.has_deposit = 1
      and a.activity_date >= e.registration_date
    group by a.player_id
),
last_bets as (
    select
        a.player_id,
        max(a.activity_date) as last_bet_date
    from {{ ref('fct_player_activity') }} as a
    where a.has_bet = 1
    group by a.player_id
),
player_state as (
    select
        e.player_id,
        e.registration_date,
        fd.first_deposit_date,
        lb.last_bet_date,
        toUInt8(fd.first_deposit_date is not null) as is_depositor,
        toUInt8(ifNull(lb.last_bet_date >= fd.first_deposit_date, 0)) as is_depositor_with_bet
    from eligible as e
    left join first_deposits as fd
        on fd.player_id = e.player_id
    left join last_bets as lb
        on lb.player_id = e.player_id
),
cohorts as (
    select
        registration_date,
        toUInt64(count()) as registrations,
        toUInt64(sum(is_depositor)) as depositors,
        toUInt64(sum(is_depositor_with_bet)) as depositors_with_bet
    from player_state
    group by registration_date
),
rates as (
    select
        registration_date,
        registrations,
        depositors,
        depositors_with_bet,
        {{ ratio_decimal('depositors', 'registrations') }} as cr_reg_to_dep,
        {{ ratio_decimal('depositors_with_bet', 'depositors') }} as cr_dep_to_bet
    from cohorts
)
select
    registration_date,
    registrations,
    depositors,
    depositors_with_bet,
    cr_reg_to_dep,
    cr_dep_to_bet
from rates
