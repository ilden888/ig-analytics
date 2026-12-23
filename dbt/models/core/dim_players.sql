{{ config(
    materialized='table',
    engine='MergeTree()',
    order_by=["ifNull(player_id, 0)"]
) }}

select
    player_id,
    registration_date,
    registration_type_name,
    country_code,
    is_cohort_eligible,
    cohort_exclusion_reason
from {{ ref('stg_registrations') }}
