{% macro generate_schema_name(custom_schema_name, node) -%}
    {#
        Overrides dbt's default schema-naming macro, which concatenates a model's custom schema
        onto the target's default schema (e.g. a model with schema='slvr_l2' would otherwise be
        written to "slvr_l1_slvr_l2", since profiles.yml's default target schema is slvr_l1) --
        that concatenated schema doesn't exist and Flyway never creates it. This override uses
        custom_schema_name exactly as given instead.

        Models that don't set a custom schema keep resolving to target.schema (slvr_l1, per
        profiles.yml) exactly as before -- this macro only changes behaviour for models that
        explicitly opt into a different schema via config(schema=...).
    #}
    {%- if custom_schema_name is none -%}
        {{ target.schema }}
    {%- else -%}
        {{ custom_schema_name | trim }}
    {%- endif -%}
{%- endmacro %}
