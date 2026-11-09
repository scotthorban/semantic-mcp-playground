"""Unit tests for data_ingestion.models."""

from data_ingestion.models import SparqlResponse, flatten_bindings

# Modelled on the W3C SPARQL 1.1 Query Results JSON Format, with a mix of URI, literal-with-datatype,
# literal-with-lang and a missing OPTIONAL variable (continent) on the second binding.
SAMPLE_RESPONSE_JSON = {
    "head": {"vars": ["country", "countryLabel", "iso2", "continent"]},
    "results": {
        "bindings": [
            {
                "country": {"type": "uri", "value": "http://www.wikidata.org/entity/Q142"},
                "countryLabel": {"type": "literal", "value": "France", "xml:lang": "en"},
                "iso2": {"type": "literal", "value": "FR"},
                "continent": {"type": "literal", "value": "Europe", "xml:lang": "en"},
            },
            {
                "country": {"type": "uri", "value": "http://www.wikidata.org/entity/Q117"},
                "countryLabel": {"type": "literal", "value": "Kenya", "xml:lang": "en"},
                "iso2": {"type": "literal", "value": "KE"},
                # "continent" intentionally absent: OPTIONAL clause did not match for this row.
            },
        ],
    },
}


class TestSparqlResponse:
    """Tests for parsing the SPARQL JSON response envelope."""

    def test_parses_head_and_bindings(self) -> None:
        """The response should parse vars, URI values, and literal values with datatype/lang."""
        response = SparqlResponse.model_validate(obj=SAMPLE_RESPONSE_JSON)

        assert response.head.vars == ["country", "countryLabel", "iso2", "continent"]
        assert len(response.results.bindings) == 2

        first = response.results.bindings[0]
        assert first["country"].type == "uri"
        assert first["country"].value == "http://www.wikidata.org/entity/Q142"
        assert first["countryLabel"].value == "France"
        assert first["countryLabel"].lang == "en"

    def test_missing_optional_variable_is_absent_from_binding(self) -> None:
        """A variable from an unmatched OPTIONAL clause should simply be absent from that binding."""
        response = SparqlResponse.model_validate(obj=SAMPLE_RESPONSE_JSON)

        second = response.results.bindings[1]
        assert "continent" not in second
        assert "country" in second

    def test_empty_bindings_list(self) -> None:
        """A query with no matching rows should parse into an empty bindings list, not raise."""
        response = SparqlResponse.model_validate(obj={"head": {"vars": ["x"]}, "results": {"bindings": []}})

        assert response.results.bindings == []


class TestFlattenBindings:
    """Tests for flatten_bindings()."""

    def test_flattens_to_plain_string_values(self) -> None:
        """Each binding should be reduced to a flat dict of var -> raw string value."""
        response = SparqlResponse.model_validate(obj=SAMPLE_RESPONSE_JSON)

        rows = flatten_bindings(bindings=response.results.bindings)

        assert rows[0] == {
            "country": "http://www.wikidata.org/entity/Q142",
            "countryLabel": "France",
            "iso2": "FR",
            "continent": "Europe",
        }

    def test_missing_optional_variable_flattens_to_none(self) -> None:
        """A variable absent from a binding (unmatched OPTIONAL) should flatten to None."""
        response = SparqlResponse.model_validate(obj=SAMPLE_RESPONSE_JSON)

        rows = flatten_bindings(bindings=response.results.bindings)

        assert rows[1]["continent"] is None
        assert rows[1]["country"] == "http://www.wikidata.org/entity/Q117"

    def test_empty_bindings_flattens_to_empty_list(self) -> None:
        """An empty bindings list should flatten to an empty list of rows."""
        assert flatten_bindings(bindings=[]) == []
