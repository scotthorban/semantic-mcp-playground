{% macro extract_wikidata_id(uri_column) %}
    {#
        Extracts the numeric QID portion out of a Wikidata entity URI, e.g.
        "http://www.wikidata.org/entity/Q148" -> 148 (BIGINT).

        Assumes the URI always ends in a "Q" followed by digits, which holds for the entity types
        this project fetches (airports, countries, continents). If that assumption is ever
        violated, this returns NULL rather than raising, since SUBSTRING on a non-matching pattern
        is NULL, not an error.

        Parameters:
            uri_column: A SQL expression (already quoted/referenced as needed) evaluating to the
                full Wikidata entity URI string, e.g. "payload->>'continent'".
    #}
    CAST(SUBSTRING({{ uri_column }} FROM 'Q([0-9]+)$') AS BIGINT)
{% endmacro %}
