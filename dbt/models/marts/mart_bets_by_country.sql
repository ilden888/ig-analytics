{{ config(order_by=["month", "ifNull(country_code, '')"]) }}

with grouped as (
    select
        toStartOfMonth(assumeNotNull(b.event_date)) as month,
        p.country_code as country_code,
        toUInt64(count()) as bet_count,
        cast(sum(assumeNotNull(b.bet_amount_usd)) as Decimal(38, 6)) as bet_sum_usd,
        arraySort(groupArray(assumeNotNull(b.bet_amount_usd))) as sorted_bets
    from {{ ref('fct_bets') }} as b
    left join {{ ref('dim_players') }} as p
        on p.player_id = b.player_id
    where b.is_bet_metric_eligible = 1
      and b.event_date is not null
    group by month, country_code
),
statistics as (
    select
        month,
        country_code,
        bet_count,
        bet_sum_usd,
        cast(
            cast(bet_sum_usd as Decimal(38, 18))
            / cast(bet_count as Decimal(38, 0))
            as Decimal(38, 18)
        ) as bet_avg_usd,
        {{ exact_median_decimal('sorted_bets') }} as bet_median_usd
    from grouped
)
select
    month,
    country_code,
    bet_count,
    bet_sum_usd,
    bet_avg_usd,
    bet_median_usd
from statistics
