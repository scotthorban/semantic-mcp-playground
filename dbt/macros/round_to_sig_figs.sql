{% macro round_to_sig_figs(value_column, sig_figs) %}
    {#
        Rounds a numeric value to N significant figures using logarithmic scaling. Used for
        readability of large numbers like population (e.g. 1,234,567,890 -> 1,235,000,000 for
        sig_figs=4).

        Edge cases (defensive):
        - NULL input -> NULL output (preserve nullability, crucial for Antarctica's null population)
        - 0 input -> 0 output (avoid LOG(0) which is undefined/NULL in Postgres)
        - Negative input -> computed as normal (rounds to N sig figs), which will fail downstream
          CHECK constraints with a clear error message if the column requires positive values

        Formula for positive values: ROUND(value, -FLOOR(LOG(ABS(value))) + (sig_figs - 1))
        This computes the exponent of the most significant digit, then rounds to that precision.

        Parameters:
            value_column: A SQL expression evaluating to the numeric value to round, e.g. "population"
            sig_figs: Number of significant figures to retain (integer literal, e.g. 4)
    #}
    CASE
        WHEN {{ value_column }} IS NULL THEN NULL
        WHEN {{ value_column }} = 0 THEN 0
        ELSE ROUND(
            {{ value_column }},
            (-FLOOR(LOG(ABS({{ value_column }}))) + ({{ sig_figs }} - 1))::INTEGER
        )
    END
{% endmacro %}
