with flows as (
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
    from flows
    group by player_id, activity_date
),
expected as (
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
)
select 'fct_player_activity' as source, 'expected_mismatch' as check_name,
       concat(
           coalesce(toString(e.player_id), toString(a.player_id)), '|',
           coalesce(toString(e.activity_date), toString(a.activity_date))
       ) as key_value,
       concat(
           'expected=', toString(e.deposit_events), ',', toString(e.withdrawal_events), ',', toString(e.bet_events),
           ',', toString(e.has_deposit), ',', toString(e.has_withdrawal), ',', toString(e.has_bet),
           ';actual=', toString(a.deposit_events), ',', toString(a.withdrawal_events), ',', toString(a.bet_events),
           ',', toString(a.has_deposit), ',', toString(a.has_withdrawal), ',', toString(a.has_bet)
       ) as detail
from expected as e
full outer join {{ ref('fct_player_activity') }} as a
    on a.player_id = e.player_id
   and a.activity_date = e.activity_date
where e.player_id is null
   or a.player_id is null
   or e.activity_date is null
   or a.activity_date is null
   or coalesce(e.deposit_events, 0) != coalesce(a.deposit_events, 0)
   or coalesce(e.withdrawal_events, 0) != coalesce(a.withdrawal_events, 0)
   or coalesce(e.bet_events, 0) != coalesce(a.bet_events, 0)
   or coalesce(e.has_deposit, 0) != coalesce(a.has_deposit, 0)
   or coalesce(e.has_withdrawal, 0) != coalesce(a.has_withdrawal, 0)
   or coalesce(e.has_bet, 0) != coalesce(a.has_bet, 0)

union all

select 'fct_player_activity', 'duplicate_pair', concat(toString(player_id), '|', toString(activity_date)), ''
from {{ ref('fct_player_activity') }}
group by player_id, activity_date
having count() > 1

union all

select 'fct_player_activity', 'empty_day_or_flag_mismatch',
       concat(toString(player_id), '|', toString(activity_date)),
       concat('dep=', toString(deposit_events), ',wd=', toString(withdrawal_events), ',bet=', toString(bet_events))
from {{ ref('fct_player_activity') }}
where deposit_events + withdrawal_events + bet_events = 0
   or has_deposit != toUInt8(deposit_events > 0)
   or has_withdrawal != toUInt8(withdrawal_events > 0)
   or has_bet != toUInt8(bet_events > 0)
