{{ config(
    materialized='table',
    engine='MergeTree()',
    order_by=["player_id", "activity_date"]
) }}

with events as (
    select
        player_id,
        event_date as activity_date,
        1 as deposit_events,
        0 as withdrawal_events,
        0 as bet_events
    from {{ ref('fct_deposits') }}
    where is_successful_deposit = 1
      and player_id is not null
      and event_date is not null

    union all

    select
        player_id,
        event_date as activity_date,
        0 as deposit_events,
        1 as withdrawal_events,
        0 as bet_events
    from {{ ref('fct_withdrawals') }}
    where is_valid_withdrawal = 1
      and player_id is not null
      and event_date is not null

    union all

    select
        player_id,
        event_date as activity_date,
        0 as deposit_events,
        0 as withdrawal_events,
        1 as bet_events
    from {{ ref('fct_bets') }}
    where is_game_activity = 1
      and player_id is not null
      and event_date is not null
),
aggregated as (
    select
        assumeNotNull(player_id) as player_id,
        assumeNotNull(activity_date) as activity_date,
        toUInt64(sum(deposit_events)) as deposit_events,
        toUInt64(sum(withdrawal_events)) as withdrawal_events,
        toUInt64(sum(bet_events)) as bet_events
    from events
    group by player_id, activity_date
)
select
    player_id,
    activity_date,
    deposit_events,
    withdrawal_events,
    bet_events,
    toUInt8(deposit_events > 0) as has_deposit,
    toUInt8(withdrawal_events > 0) as has_withdrawal,
    toUInt8(bet_events > 0) as has_bet
from aggregated
