{% macro exact_median_decimal(values_array) -%}
    multiIf(
        length({{ values_array }}) % 2 = 1,
        cast(
            arrayElement({{ values_array }}, intDiv(length({{ values_array }}) + 1, 2))
            as Decimal(38, 7)
        ),
        cast(
            (
                cast(
                    arrayElement({{ values_array }}, intDiv(length({{ values_array }}), 2))
                    as Decimal(38, 7)
                )
                + cast(
                    arrayElement({{ values_array }}, intDiv(length({{ values_array }}), 2) + 1)
                    as Decimal(38, 7)
                )
            ) / 2
            as Decimal(38, 7)
        )
    )
{%- endmacro %}

{% macro ratio_decimal(numerator, denominator) -%}
    if(
        {{ denominator }} = 0,
        cast(null as Nullable(Decimal(38, 18))),
        cast(
            cast({{ numerator }} as Decimal(38, 18))
            / cast({{ denominator }} as Decimal(38, 0))
            as Nullable(Decimal(38, 18))
        )
    )
{%- endmacro %}
