{% macro usd_amount(amount_expr, rate_expr) -%}
    cast(
        cast({{ amount_expr }} as Nullable(Decimal(38, 2)))
        * cast({{ rate_expr }} as Nullable(Decimal(38, 4)))
        as Nullable(Decimal(38, 6))
    )
{%- endmacro %}

{% macro provider_key_sql(provider_id_expr, unknown_flag_expr) -%}
    case
        when {{ unknown_flag_expr }} = 1 then toInt64(-1)
        when {{ provider_id_expr }} is not null then toInt64({{ provider_id_expr }})
        else cast(null as Nullable(Int64))
    end
{%- endmacro %}
