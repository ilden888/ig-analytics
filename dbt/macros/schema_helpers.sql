{% macro derive_mart_schema_name() -%}
    {%- set base = target.schema -%}
    {%- if base == 'core' -%}
        {{ return('mart') }}
    {%- elif base.startswith('test_') or base.startswith('demo_') -%}
        {%- if base.endswith('_core') -%}
            {{ return(base[:-5] ~ '_mart') }}
        {%- else -%}
            {{ return(base ~ '_mart') }}
        {%- endif -%}
    {%- else -%}
        {{ exceptions.raise_compiler_error("Cannot derive isolated mart schema from DBT_TARGET_SCHEMA=" ~ base) }}
    {%- endif -%}
{%- endmacro %}

{% macro generate_schema_name(custom_schema_name, node) -%}
    {%- if custom_schema_name is none or custom_schema_name == '' -%}
        {{ target.schema }}
    {%- elif custom_schema_name == 'mart' -%}
        {{ derive_mart_schema_name() }}
    {%- elif custom_schema_name == 'dbt_test__audit' -%}
        {{ target.schema }}
    {%- else -%}
        {{ exceptions.raise_compiler_error("Unsupported custom schema: " ~ custom_schema_name) }}
    {%- endif -%}
{%- endmacro %}
