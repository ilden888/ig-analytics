{{ config(order_by=["month", "ifNull(game_provider_id, 0)"]) }}

with grouped as (
    select
        toStartOfMonth(assumeNotNull(b.event_date)) as month,
        gp.provider_id as game_provider_id,
        gp.provider_name as game_provider_name,
        toUInt64(count()) as bet_count,
        cast(sum(assumeNotNull(b.bet_amount_usd)) as Decimal(38, 6)) as bet_sum_usd,
        arraySort(groupArray(assumeNotNull(b.bet_amount_usd))) as sorted_bets
    from {{ ref('fct_bets') }} as b
    left join {{ ref('dim_games') }} as g
        on g.game_id = b.game_id
    left join {{ ref('dim_game_providers') }} as gp
        on gp.provider_id = g.provider_id
    where b.is_bet_metric_eligible = 1
      and b.event_date is not null
    group by month, game_provider_id, game_provider_name
),
statistics as (
    select
        month,
        game_provider_id,
        game_provider_name,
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
    game_provider_id,
    game_provider_name,
    bet_count,
    bet_sum_usd,
    bet_avg_usd,
    bet_median_usd
from statistics
