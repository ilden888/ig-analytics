select 'fct_deposits' as source, toString(f.id) as row_key, 'missing_provider_not_unknown_key' as issue,
       concat('key=', toString(f.payment_provider_key), ',provider_id=', toString(f.payment_provider_id)) as detail
from {{ ref('fct_deposits') }} as f
where f.is_payment_provider_unknown = 1
  and (f.payment_provider_key != -1 or f.payment_provider_id is not null or not (f.payment_provider_key <=> toInt64(-1)))

union all

select 'fct_deposits', toString(f.id), 'unknown_key_mismatch',
       concat('unknown=', toString(f.is_payment_provider_unknown), ',provider_id=', toString(f.payment_provider_id))
from {{ ref('fct_deposits') }} as f
where f.payment_provider_key = -1
  and (f.is_payment_provider_unknown != 1 or f.payment_provider_id is not null)

union all

select 'fct_deposits', toString(f.id), 'invalid_provider_key_null',
       concat('unknown=', toString(f.is_payment_provider_unknown), ',provider_id=', toString(f.payment_provider_id))
from {{ ref('fct_deposits') }} as f
where f.payment_provider_key is null
  and not (f.payment_provider_id is null and f.is_payment_provider_unknown = 0)

union all

select 'fct_deposits', toString(f.id), 'unknown_nonzero_provider_reference',
       concat('key=', toString(f.payment_provider_key))
from {{ ref('fct_deposits') }} as f
left anti join {{ ref('dim_payment_providers') }} as d
    on d.payment_provider_key = f.payment_provider_key
where f.payment_provider_key > 0

union all

select 'fct_deposits', toString(f.id), 'positive_key_without_source_id', ''
from {{ ref('fct_deposits') }} as f
where f.payment_provider_key > 0
  and f.payment_provider_id is null

union all

select 'fct_deposits', toString(f.id), 'invalid_negative_provider_key',
       concat('key=', toString(f.payment_provider_key))
from {{ ref('fct_deposits') }} as f
where f.payment_provider_key is not null and f.payment_provider_key < -1

union all

select 'fct_withdrawals', toString(f.id), 'missing_provider_not_unknown_key',
       concat('key=', toString(f.payment_provider_key), ',provider_id=', toString(f.payment_provider_id))
from {{ ref('fct_withdrawals') }} as f
where f.is_payment_provider_unknown = 1
  and (f.payment_provider_key != -1 or f.payment_provider_id is not null or not (f.payment_provider_key <=> toInt64(-1)))

union all

select 'fct_withdrawals', toString(f.id), 'unknown_key_mismatch',
       concat('unknown=', toString(f.is_payment_provider_unknown), ',provider_id=', toString(f.payment_provider_id))
from {{ ref('fct_withdrawals') }} as f
where f.payment_provider_key = -1
  and (f.is_payment_provider_unknown != 1 or f.payment_provider_id is not null)

union all

select 'fct_withdrawals', toString(f.id), 'invalid_provider_key_null',
       concat('unknown=', toString(f.is_payment_provider_unknown), ',provider_id=', toString(f.payment_provider_id))
from {{ ref('fct_withdrawals') }} as f
where f.payment_provider_key is null
  and not (f.payment_provider_id is null and f.is_payment_provider_unknown = 0)

union all

select 'fct_withdrawals', toString(f.id), 'unknown_nonzero_provider_reference',
       concat('key=', toString(f.payment_provider_key))
from {{ ref('fct_withdrawals') }} as f
left anti join {{ ref('dim_payment_providers') }} as d
    on d.payment_provider_key = f.payment_provider_key
where f.payment_provider_key > 0

union all

select 'fct_withdrawals', toString(f.id), 'positive_key_without_source_id', ''
from {{ ref('fct_withdrawals') }} as f
where f.payment_provider_key > 0
  and f.payment_provider_id is null

union all

select 'fct_withdrawals', toString(f.id), 'invalid_negative_provider_key',
       concat('key=', toString(f.payment_provider_key))
from {{ ref('fct_withdrawals') }} as f
where f.payment_provider_key is not null and f.payment_provider_key < -1
