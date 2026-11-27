{% macro parse_wkt_point_latitude(wkt_column) %}
    {#
        Extracts the latitude (second coordinate) from a WKT "Point(lon lat)" string, e.g.
        "Point(-82.534845 27.9798184)" -> 27.9798184.

        See parse_wkt_point_longitude for the coordinate-ordering rationale and NULL handling.

        Parameters:
            wkt_column: A SQL expression evaluating to the raw WKT point string, e.g.
                "coordinates".
    #}
    CAST(SUBSTRING({{ wkt_column }} FROM ' ([-0-9.]+)\)') AS NUMERIC(9, 6))
{% endmacro %}
