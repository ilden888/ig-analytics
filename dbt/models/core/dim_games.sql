{{ config(
    materialized='table',
    engine='MergeTree()',
    order_by=["ifNull(game_id, 0)"]
) }}

select
    game_id,
    game_name,
    provider_id
from {{ ref('stg_games') }}
