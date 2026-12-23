{{ config(
    materialized='table',
    engine='MergeTree()',
    order_by=["ifNull(provider_id, 0)"]
) }}

select
    provider_id,
    provider_name
from {{ ref('stg_games_providers') }}
