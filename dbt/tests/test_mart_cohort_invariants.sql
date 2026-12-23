with eligible as (
    select
        player_id,
        assumeNotNull(registration_date) as registration_date
    from {{ ref('dim_players') }}
    where is_cohort_eligible = 1
      and registration_date is not null
),
eligible_cohorts as (
    select registration_date, toUInt64(count()) as registrations
    from eligible
    group by registration_date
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
    select a.player_id, max(a.activity_date) as last_bet_date
    from {{ ref('fct_player_activity') }} as a
    where a.has_bet = 1
    group by a.player_id
),
funnel_players as (
    select
        e.player_id,
        e.registration_date,
        toUInt8(fd.first_deposit_date is not null) as is_depositor,
        toUInt8(ifNull(lb.last_bet_date >= fd.first_deposit_date, 0)) as is_depositor_with_bet
    from eligible as e
    left join first_deposits as fd on fd.player_id = e.player_id
    left join last_bets as lb on lb.player_id = e.player_id
),
funnel_expected as (
    select
        registration_date,
        toUInt64(count()) as registrations,
        toUInt64(sum(is_depositor)) as depositors,
        toUInt64(sum(is_depositor_with_bet)) as depositors_with_bet
    from funnel_players
    group by registration_date
),
retention_expected as (
    select
        e.registration_date,
        toUInt64(count()) as registrations,
        toUInt64(countIf(a.player_id is not null)) as retained_hits
    from eligible as e
    left join {{ ref('fct_player_activity') }} as a
        on a.player_id = e.player_id
       and a.activity_date = addDays(e.registration_date, 7)
    group by e.registration_date
),
boundary as (
    select any(data_through) as data_through
    from {{ ref('mart_retention_daily') }}
),
violations as (
    select 'mart_conversion_daily' as source, 'duplicate_key' as check_name,
           toString(registration_date) as key_value, '1' as expected, toString(count()) as actual
    from {{ ref('mart_conversion_daily') }}
    group by registration_date
    having count() > 1

    union all

    select 'mart_retention_daily', 'duplicate_key',
           toString(registration_date), '1', toString(count())
    from {{ ref('mart_retention_daily') }}
    group by registration_date
    having count() > 1

    union all

    select 'mart_conversion_daily', 'missing_in_mart', toString(e.registration_date), '', ''
    from eligible_cohorts as e
    left anti join {{ ref('mart_conversion_daily') }} as m
        on m.registration_date = e.registration_date

    union all

    select 'mart_conversion_daily', 'extra_in_mart', toString(m.registration_date), '', ''
    from {{ ref('mart_conversion_daily') }} as m
    left anti join eligible_cohorts as e
        on e.registration_date = m.registration_date

    union all

    select 'mart_conversion_daily', 'counts_mismatch',
           toString(e.registration_date),
           concat(toString(e.registrations), ',', toString(e.depositors), ',', toString(e.depositors_with_bet)),
           concat(toString(m.registrations), ',', toString(m.depositors), ',', toString(m.depositors_with_bet))
    from funnel_expected as e
    inner join {{ ref('mart_conversion_daily') }} as m
        on m.registration_date = e.registration_date
    where m.registrations != e.registrations
       or m.depositors != e.depositors
       or m.depositors_with_bet != e.depositors_with_bet

    union all

    select 'mart_conversion_daily', 'funnel_invariants',
           toString(m.registration_date),
           '0<=bet<=dep<=reg; ratios 0..1; zero denominator => NULL',
           concat(toString(m.registrations), ',', toString(m.depositors), ',', toString(m.depositors_with_bet), ',', toString(m.cr_reg_to_dep), ',', toString(m.cr_dep_to_bet))
    from {{ ref('mart_conversion_daily') }} as m
    where m.registrations = 0
       or m.registrations < m.depositors
       or m.depositors < m.depositors_with_bet
       or m.cr_reg_to_dep is null
       or m.cr_reg_to_dep < 0
       or m.cr_reg_to_dep > 1
       or abs(
           m.cr_reg_to_dep
           - cast(cast(m.depositors as Decimal(38, 18)) / cast(m.registrations as Decimal(38, 0)) as Decimal(38, 18))
       ) > toDecimal128(0.000000000000000001, 18)
       or (m.depositors = 0 and m.cr_dep_to_bet is not null)
       or (m.depositors > 0 and (
           m.cr_dep_to_bet is null
           or m.cr_dep_to_bet < 0
           or m.cr_dep_to_bet > 1
           or abs(
               m.cr_dep_to_bet
               - cast(cast(m.depositors_with_bet as Decimal(38, 18)) / cast(m.depositors as Decimal(38, 0)) as Decimal(38, 18))
           ) > toDecimal128(0.000000000000000001, 18)
       ))

    union all

    select 'mart_retention_daily', 'missing_in_mart', toString(e.registration_date), '', ''
    from eligible_cohorts as e
    left anti join {{ ref('mart_retention_daily') }} as m
        on m.registration_date = e.registration_date

    union all

    select 'mart_retention_daily', 'extra_in_mart', toString(m.registration_date), '', ''
    from {{ ref('mart_retention_daily') }} as m
    left anti join eligible_cohorts as e
        on e.registration_date = m.registration_date

    union all

    select 'mart_retention_daily', 'registrations_mismatch',
           toString(e.registration_date), toString(e.registrations), toString(m.registrations)
    from retention_expected as e
    inner join {{ ref('mart_retention_daily') }} as m
        on m.registration_date = e.registration_date
    where m.registrations != e.registrations

    union all

    select 'mart_retention_daily', 'data_through_inconsistent',
           toString(m.registration_date), toString(b.data_through), toString(m.data_through)
    from {{ ref('mart_retention_daily') }} as m
    cross join boundary as b
    where not (m.data_through <=> b.data_through)

    union all

    select 'mart_retention_daily', 'maturity_inconsistent',
           toString(m.registration_date),
           'is_mature must equal reg+7 <= data_through',
           concat(toString(m.data_through), ',', toString(m.is_mature_d7))
    from {{ ref('mart_retention_daily') }} as m
    where m.is_mature_d7 != toUInt8(ifNull(addDays(m.registration_date, 7) <= m.data_through, 0))
       or (m.is_mature_d7 = 0 and (m.retained_d7 is not null or m.retention_d7 is not null))
       or (m.is_mature_d7 = 1 and (
           m.retained_d7 is null
           or m.retention_d7 is null
           or m.retained_d7 > m.registrations
           or m.retention_d7 < 0
           or m.retention_d7 > 1
           or m.registrations = 0
           or abs(
               m.retention_d7
               - cast(cast(m.retained_d7 as Decimal(38, 18)) / cast(m.registrations as Decimal(38, 0)) as Decimal(38, 18))
           ) > toDecimal128(0.000000000000000001, 18)
       ))

    union all

    select 'mart_retention_daily', 'retained_d7_mismatch',
           toString(e.registration_date),
           toString(e.retained_hits),
           toString(if(m.is_mature_d7 = 1, m.retained_d7, NULL))
    from retention_expected as e
    inner join {{ ref('mart_retention_daily') }} as m
        on m.registration_date = e.registration_date
    where not (
        if(m.is_mature_d7 = 1, m.retained_d7, cast(null as Nullable(UInt64)))
        <=> if(m.is_mature_d7 = 1, e.retained_hits, cast(null as Nullable(UInt64)))
    )
)
select * from violations
