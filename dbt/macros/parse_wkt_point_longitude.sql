{% macro parse_wkt_point_longitude(wkt_column) %}
    {#
        Extracts the longitude (first coordinate) from a WKT "Point(lon lat)" string, e.g.
        "Point(-82.534845 27.9798184)" -> -82.534845.

        WKT orders coordinates as X then Y, which for geographic points is longitude then
        latitude. Returns NULL if wkt_column is NULL or doesn't match the expected shape, since
        SUBSTRING on a non-matching pattern is NULL, not an error -- same idiom as
        extract_wikidata_id.

        Parameters:
            wkt_column: A SQL expression evaluating to the raw WKT point string, e.g.
                "coordinates".
    #}
    CAST(SUBSTRING({{ wkt_column }} FROM 'Point\(([-0-9.]+) ') AS NUMERIC(9, 6))
{% endmacro %}
