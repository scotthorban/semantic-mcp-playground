"""Pydantic models for the generic SPARQL 1.1 Query Results JSON Format.

This mirrors the W3C standard shape returned by any SPARQL endpoint (including Wikidata's), rather
than modelling any single query's variables. The same models are reused across the airports,
countries and continents queries, since each produces a response with the same envelope, just
different variable names.

See: https://www.w3.org/TR/sparql11-results-json/
"""

from pydantic import BaseModel, ConfigDict, Field


class SparqlBindingValue(BaseModel):
    """A single typed value within a SPARQL result binding.

    Attributes:
        type: The RDF term type of the value, e.g. "uri", "literal" or "bnode".
        value: The string representation of the value. Always a string, even for numeric literals.
        datatype: Optional URI of the literal's datatype, e.g. an XML Schema type.
        lang: Optional language tag for the literal (serialised as "xml:lang" in the SPARQL JSON format).
    """

    model_config = ConfigDict(populate_by_name=True)

    type: str
    value: str
    datatype: str | None = None
    lang: str | None = Field(default=None, alias="xml:lang")


class SparqlHead(BaseModel):
    """The `head` section of a SPARQL JSON response.

    Attributes:
        vars: The list of variable names selected by the query.
    """

    vars: list[str] = Field(default_factory=list)


class SparqlResults(BaseModel):
    """The `results` section of a SPARQL JSON response.

    Attributes:
        bindings: One dict per result row, mapping variable name to its bound value.
            A variable absent from a particular binding means it was unbound (e.g. from an
            unmatched OPTIONAL clause) for that row.
    """

    bindings: list[dict[str, SparqlBindingValue]] = Field(default_factory=list)


class SparqlResponse(BaseModel):
    """The full JSON response returned by a SPARQL endpoint for a SELECT query.

    Attributes:
        head: Metadata about the query, namely the selected variable names.
        results: The actual result rows.
    """

    head: SparqlHead
    results: SparqlResults


def flatten_bindings(bindings: list[dict[str, SparqlBindingValue]]) -> list[dict[str, str | None]]:
    """Flatten SPARQL result bindings into plain dicts suitable for storing as JSONB bronze rows.

    Each binding's typed `SparqlBindingValue` objects are reduced to their raw string `.value`,
    discarding the `type`/`datatype`/`lang` metadata. Variables absent from a binding (unbound
    OPTIONAL values) are represented as `None`.

    Parameters:
        bindings: The list of result bindings as returned in `SparqlResults.bindings`.

    Returns:
        One flat dict per binding, mapping each variable name present across all bindings to its
        string value (or `None` if that variable was unbound for that particular row).
    """
    all_vars: set[str] = set()
    for binding in bindings:
        all_vars.update(binding.keys())

    return [{var: binding[var].value if var in binding else None for var in all_vars} for binding in bindings]
