select 'unknown_row_count' as issue, 'payment_provider_key=-1' as key_value,
       concat('expected=1,actual=', toString(count())) as detail
from {{ ref('dim_payment_providers') }}
having countIf(is_unknown = 1) != 1
   or countIf(payment_provider_key = -1) != 1

union all

select 'unknown_row_attributes', concat('key=', toString(payment_provider_key)),
       concat('is_unknown=', toString(is_unknown), ',provider_id=', toString(payment_provider_id), ',name=', provider_name)
from {{ ref('dim_payment_providers') }}
where is_unknown = 1
  and (
      payment_provider_key != -1
      or payment_provider_id is not null
      or provider_name != 'Unknown'
  )

union all

select 'unknown_key_collision', concat('key=', toString(payment_provider_key)),
       concat('is_unknown=', toString(is_unknown), ',provider_id=', toString(payment_provider_id))
from {{ ref('dim_payment_providers') }}
where (is_unknown = 0 and payment_provider_key <= 0)
   or (is_unknown = 1 and payment_provider_key > 0)
   or (is_unknown = 1 and payment_provider_id is not null)

union all

select 'total_row_count', '',
       concat(
           'expected=', toString((select count() from {{ ref('stg_payment_providers') }}) + 1),
           ',actual=', toString((select count() from {{ ref('dim_payment_providers') }}))
       )
where (select count() from {{ ref('dim_payment_providers') }})
      != (select count() from {{ ref('stg_payment_providers') }}) + 1
