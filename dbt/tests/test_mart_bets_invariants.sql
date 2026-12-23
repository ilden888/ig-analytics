with enriched as (
    select
        toStartOfMonth(assumeNotNull(b.event_date)) as month,
        p.country_code as country_code,
        gp.provider_id as game_provider_id,
        gp.provider_name as game_provider_name,
        assumeNotNull(b.bet_amount_usd) as bet_amount_usd
    from {{ ref('fct_bets') }} as b
    left join {{ ref('dim_players') }} as p
        on p.player_id = b.player_id
    left join {{ ref('dim_games') }} as g
        on g.game_id = b.game_id
    left join {{ ref('dim_game_providers') }} as gp
        on gp.provider_id = g.provider_id
    where b.is_bet_metric_eligible = 1
      and b.event_date is not null
),
country_stats as (
    select
        month,
        country_code,
        toUInt64(count()) as bet_count,
        cast(sum(bet_amount_usd) as Decimal(38, 6)) as bet_sum_usd,
        cast(
            cast(sum(bet_amount_usd) as Decimal(38, 18)) / cast(count() as Decimal(38, 0))
            as Decimal(38, 18)
        ) as bet_avg_usd,
        arraySort(groupArray(bet_amount_usd)) as sorted_values,
        min(bet_amount_usd) as min_bet,
        max(bet_amount_usd) as max_bet
    from enriched
    group by month, country_code
),
country_expected as (
    select
        month,
        country_code,
        bet_count,
        bet_sum_usd,
        bet_avg_usd,
        multiIf(
            length(sorted_values) % 2 = 1,
            cast(arrayElement(sorted_values, intDiv(length(sorted_values) + 1, 2)) as Decimal(38, 7)),
            cast(
                (
                    cast(arrayElement(sorted_values, intDiv(length(sorted_values), 2)) as Decimal(38, 18))
                    + cast(arrayElement(sorted_values, intDiv(length(sorted_values), 2) + 1) as Decimal(38, 18))
                ) / 2
                as Decimal(38, 7)
            )
        ) as bet_median_usd,
        min_bet,
        max_bet
    from country_stats
),
provider_stats as (
    select
        month,
        game_provider_id,
        game_provider_name,
        toUInt64(count()) as bet_count,
        cast(sum(bet_amount_usd) as Decimal(38, 6)) as bet_sum_usd,
        cast(
            cast(sum(bet_amount_usd) as Decimal(38, 18)) / cast(count() as Decimal(38, 0))
            as Decimal(38, 18)
        ) as bet_avg_usd,
        arraySort(groupArray(bet_amount_usd)) as sorted_values,
        min(bet_amount_usd) as min_bet,
        max(bet_amount_usd) as max_bet
    from enriched
    group by month, game_provider_id, game_provider_name
),
provider_expected as (
    select
        month,
        game_provider_id,
        game_provider_name,
        bet_count,
        bet_sum_usd,
        bet_avg_usd,
        multiIf(
            length(sorted_values) % 2 = 1,
            cast(arrayElement(sorted_values, intDiv(length(sorted_values) + 1, 2)) as Decimal(38, 7)),
            cast(
                (
                    cast(arrayElement(sorted_values, intDiv(length(sorted_values), 2)) as Decimal(38, 18))
                    + cast(arrayElement(sorted_values, intDiv(length(sorted_values), 2) + 1) as Decimal(38, 18))
                ) / 2
                as Decimal(38, 7)
            )
        ) as bet_median_usd,
        min_bet,
        max_bet
    from provider_stats
),
fact_months as (
    select
        month,
        toUInt64(count()) as bet_count,
        cast(sum(bet_amount_usd) as Decimal(38, 6)) as bet_sum_usd
    from enriched
    group by month
),
country_months as (
    select month, toUInt64(sum(bet_count)) as bet_count, cast(sum(bet_sum_usd) as Decimal(38, 6)) as bet_sum_usd
    from {{ ref('mart_bets_by_country') }}
    group by month
),
provider_months as (
    select month, toUInt64(sum(bet_count)) as bet_count, cast(sum(bet_sum_usd) as Decimal(38, 6)) as bet_sum_usd
    from {{ ref('mart_bets_by_provider') }}
    group by month
),
all_months as (
    select distinct month
    from (
        select month from fact_months
        union all
        select month from country_months
        union all
        select month from provider_months
    )
),
violations as (
    select 'mart_bets_by_country' as source, 'duplicate_key' as check_name,
           concat(toString(month), '|', ifNull(country_code, '')) as key_value,
           '1' as expected, toString(count()) as actual
    from {{ ref('mart_bets_by_country') }}
    group by month, country_code
    having count() > 1

    union all

    select 'mart_bets_by_provider', 'duplicate_key',
           concat(toString(month), '|', toString(game_provider_id)), '1', toString(count())
    from {{ ref('mart_bets_by_provider') }}
    group by month, game_provider_id
    having count() > 1

    union all

    select 'mart_bets_by_country', 'missing_in_mart',
           concat(toString(e.month), '|', ifNull(e.country_code, '')), '', ''
    from country_expected as e
    left anti join {{ ref('mart_bets_by_country') }} as m
        on m.month = e.month
       and ifNull(m.country_code, '') = ifNull(e.country_code, '')

    union all

    select 'mart_bets_by_country', 'extra_in_mart',
           concat(toString(m.month), '|', ifNull(m.country_code, '')), '', ''
    from {{ ref('mart_bets_by_country') }} as m
    left anti join country_expected as e
        on e.month = m.month
       and ifNull(e.country_code, '') = ifNull(m.country_code, '')

    union all

    select 'mart_bets_by_country', 'metrics_mismatch',
           concat(toString(e.month), '|', ifNull(e.country_code, '')),
           concat(toString(e.bet_count), ',', toString(e.bet_sum_usd), ',', toString(e.bet_avg_usd), ',', toString(e.bet_median_usd)),
           concat(toString(m.bet_count), ',', toString(m.bet_sum_usd), ',', toString(m.bet_avg_usd), ',', toString(m.bet_median_usd))
    from country_expected as e
    inner join {{ ref('mart_bets_by_country') }} as m
        on m.month = e.month
       and ifNull(m.country_code, '') = ifNull(e.country_code, '')
    where not (
        m.bet_count = e.bet_count
        and m.bet_sum_usd <=> e.bet_sum_usd
        and m.bet_avg_usd <=> e.bet_avg_usd
        and m.bet_median_usd <=> e.bet_median_usd
    )

    union all

    select 'mart_bets_by_country', 'average_formula_or_bounds',
           concat(toString(m.month), '|', ifNull(m.country_code, '')),
           'sum/count within bounds',
           concat(toString(m.bet_avg_usd), ',', toString(m.bet_median_usd))
    from {{ ref('mart_bets_by_country') }} as m
    inner join country_expected as e
        on e.month = m.month
       and ifNull(e.country_code, '') = ifNull(m.country_code, '')
    where m.bet_count = 0
       or m.bet_sum_usd <= 0
       or m.bet_median_usd < e.min_bet
       or m.bet_median_usd > e.max_bet
       or abs(
           m.bet_avg_usd
           - cast(cast(m.bet_sum_usd as Decimal(38, 18)) / cast(m.bet_count as Decimal(38, 0)) as Decimal(38, 18))
       ) > toDecimal128(0.000000000000000001, 18)

    union all

    select 'mart_bets_by_provider', 'missing_in_mart',
           concat(toString(e.month), '|', toString(e.game_provider_id)), '', ''
    from provider_expected as e
    left anti join {{ ref('mart_bets_by_provider') }} as m
        on m.month = e.month
       and m.game_provider_id <=> e.game_provider_id

    union all

    select 'mart_bets_by_provider', 'extra_in_mart',
           concat(toString(m.month), '|', toString(m.game_provider_id)), '', ''
    from {{ ref('mart_bets_by_provider') }} as m
    left anti join provider_expected as e
        on e.month = m.month
       and e.game_provider_id <=> m.game_provider_id

    union all

    select 'mart_bets_by_provider', 'metrics_mismatch',
           concat(toString(e.month), '|', toString(e.game_provider_id)),
           concat(ifNull(e.game_provider_name, ''), ',', toString(e.bet_count), ',', toString(e.bet_sum_usd), ',', toString(e.bet_avg_usd), ',', toString(e.bet_median_usd)),
           concat(ifNull(m.game_provider_name, ''), ',', toString(m.bet_count), ',', toString(m.bet_sum_usd), ',', toString(m.bet_avg_usd), ',', toString(m.bet_median_usd))
    from provider_expected as e
    inner join {{ ref('mart_bets_by_provider') }} as m
        on m.month = e.month
       and m.game_provider_id <=> e.game_provider_id
    where not (
        m.game_provider_name <=> e.game_provider_name
        and m.bet_count = e.bet_count
        and m.bet_sum_usd <=> e.bet_sum_usd
        and m.bet_avg_usd <=> e.bet_avg_usd
        and m.bet_median_usd <=> e.bet_median_usd
    )

    union all

    select 'mart_bets_by_provider', 'average_formula_or_bounds',
           concat(toString(m.month), '|', toString(m.game_provider_id)),
           'sum/count within bounds',
           concat(toString(m.bet_avg_usd), ',', toString(m.bet_median_usd))
    from {{ ref('mart_bets_by_provider') }} as m
    inner join provider_expected as e
        on e.month = m.month
       and e.game_provider_id <=> m.game_provider_id
    where m.bet_count = 0
       or m.bet_sum_usd <= 0
       or m.bet_median_usd < e.min_bet
       or m.bet_median_usd > e.max_bet
       or abs(
           m.bet_avg_usd
           - cast(cast(m.bet_sum_usd as Decimal(38, 18)) / cast(m.bet_count as Decimal(38, 0)) as Decimal(38, 18))
       ) > toDecimal128(0.000000000000000001, 18)

    union all

    select 'bets', 'month_totals_mismatch', toString(a.month),
           concat('fact=', toString(coalesce(f.bet_count, 0)), ',', toString(coalesce(f.bet_sum_usd, toDecimal128(0, 6)))),
           concat(
               'country=', toString(coalesce(c.bet_count, 0)), ',', toString(coalesce(c.bet_sum_usd, toDecimal128(0, 6))),
               ';provider=', toString(coalesce(p.bet_count, 0)), ',', toString(coalesce(p.bet_sum_usd, toDecimal128(0, 6)))
           )
    from all_months as a
    left join fact_months as f on f.month = a.month
    left join country_months as c on c.month = a.month
    left join provider_months as p on p.month = a.month
    where not (
        coalesce(f.bet_count, 0) = coalesce(c.bet_count, 0)
        and coalesce(f.bet_count, 0) = coalesce(p.bet_count, 0)
        and coalesce(f.bet_sum_usd, toDecimal128(0, 6)) <=> coalesce(c.bet_sum_usd, toDecimal128(0, 6))
        and coalesce(f.bet_sum_usd, toDecimal128(0, 6)) <=> coalesce(p.bet_sum_usd, toDecimal128(0, 6))
    )
)
select * from violations
