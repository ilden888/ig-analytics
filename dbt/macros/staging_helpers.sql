{% macro parse_uint32(expr) -%}
    if(
        match(trimBoth({{ expr }}), '^[0-9]+$'),
        accurateCastOrNull(trimBoth({{ expr }}), 'UInt32'),
        NULL
    )
{%- endmacro %}

{% macro parse_date(expr) -%}
    if(
        match(trimBoth({{ expr }}), '^[0-9]{4}-[0-9]{2}-[0-9]{2}$')
        AND formatDateTime(accurateCastOrNull(trimBoth({{ expr }}), 'Date'), '%Y-%m-%d') = trimBoth({{ expr }}),
        accurateCastOrNull(trimBoth({{ expr }}), 'Date'),
        NULL
    )
{%- endmacro %}

{% macro parse_decimal(expr, precision=18, scale=2) -%}
    if(
        match(trimBoth({{ expr }}), '^-?[0-9]+([.][0-9]{1,{{ scale }}})?$'),
        accurateCastOrNull(trimBoth({{ expr }}), 'Decimal({{ precision }}, {{ scale }})'),
        NULL
    )
{%- endmacro %}

{% macro normalized_currency(expr) -%}
    nullIf(upper(trimBoth({{ expr }})), '')
{%- endmacro %}

{% macro nullable_trimmed(expr) -%}
    nullIf(trimBoth({{ expr }}), '')
{%- endmacro %}
