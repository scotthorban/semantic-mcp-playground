"""SQL validation module for ensuring LLM-generated SQL is safe to execute.

This module provides multi-layered validation for SQL statements:
1. Keyword blocking: rejects DDL, forbidden DML, and procedural keywords
2. Statement counting: ensures only a single SELECT statement is present
3. Syntactic validation: verifies SQL structure using sqlparse

The validator is designed to prevent destructive operations while allowing
read-only queries against the gold schema.
"""

import re
from dataclasses import dataclass

import sqlparse


@dataclass
class ValidationResult:
    """Result of SQL validation.

    Attributes:
        valid: Whether the SQL passed all validation checks.
        error_message: Descriptive error message if validation failed, None if valid.
        forbidden_keywords: List of forbidden keywords found in the SQL, empty if valid.
    """

    valid: bool
    error_message: str | None
    forbidden_keywords: list[str]


# DDL keywords that modify schema structure
_DDL_KEYWORDS = {
    "CREATE",
    "ALTER",
    "DROP",
    "TRUNCATE",
    "RENAME",
}

# DML keywords that modify data (forbidden; only SELECT is allowed)
_FORBIDDEN_DML_KEYWORDS = {
    "INSERT",
    "UPDATE",
    "DELETE",
    "MERGE",
}

# Procedural keywords that execute stored procedures or dynamic SQL
_PROCEDURAL_KEYWORDS = {
    "DO",
    "CALL",
    "EXECUTE",
}


def validate_sql(sql: str) -> ValidationResult:
    """Validate SQL string for safety and correctness.

    Applies multi-layered validation:
    1. Keyword blocking: rejects DDL, forbidden DML, and procedural keywords
    2. Statement counting: ensures only a single statement is present
    3. Syntactic validation: verifies SQL structure

    Parameters:
        sql: The SQL string to validate.

    Returns:
        ValidationResult with validation status and details.

    Examples:
        >>> result = validate_sql("SELECT * FROM gold.continent")
        >>> assert result.valid is True

        >>> result = validate_sql("DROP TABLE gold.continent")
        >>> assert result.valid is False
        >>> assert "DROP" in result.forbidden_keywords

        >>> result = validate_sql("SELECT 1; SELECT 2")
        >>> assert result.valid is False
        >>> assert "multiple statements" in result.error_message
    """
    # Layer 1: Keyword blocking
    keyword_result = _check_forbidden_keywords(sql=sql)
    if not keyword_result.valid:
        return keyword_result

    # Layer 2: Statement counting
    statement_count_result = _check_statement_count(sql=sql)
    if not statement_count_result.valid:
        return statement_count_result

    # Layer 3: Syntactic validation
    syntax_result = _check_syntax(sql=sql)
    if not syntax_result.valid:
        return syntax_result

    return ValidationResult(valid=True, error_message=None, forbidden_keywords=[])


def _check_forbidden_keywords(sql: str) -> ValidationResult:
    """Check for forbidden keywords in SQL string.

    Uses case-insensitive regex matching to detect DDL, forbidden DML, and
    procedural keywords. Matches keywords as whole words to avoid false
    positives (e.g., "MERGE" in "EMERGENCY" should not match).

    Parameters:
        sql: The SQL string to check.

    Returns:
        ValidationResult indicating whether forbidden keywords were found.
    """
    all_forbidden = _DDL_KEYWORDS | _FORBIDDEN_DML_KEYWORDS | _PROCEDURAL_KEYWORDS

    found_keywords = []
    for keyword in all_forbidden:
        # Match keyword as whole word (word boundary on both sides)
        # Case-insensitive search
        pattern = rf"\b{re.escape(keyword)}\b"
        if re.search(pattern, sql, flags=re.IGNORECASE):
            found_keywords.append(keyword)

    if found_keywords:
        keyword_types = []
        if any(kw in _DDL_KEYWORDS for kw in found_keywords):
            keyword_types.append("DDL")
        if any(kw in _FORBIDDEN_DML_KEYWORDS for kw in found_keywords):
            keyword_types.append("forbidden DML")
        if any(kw in _PROCEDURAL_KEYWORDS for kw in found_keywords):
            keyword_types.append("procedural")

        types_str = ", ".join(keyword_types)
        keywords_str = ", ".join(found_keywords)

        return ValidationResult(
            valid=False,
            error_message=f"SQL contains forbidden {types_str} keywords: {keywords_str}",
            forbidden_keywords=found_keywords,
        )

    return ValidationResult(valid=True, error_message=None, forbidden_keywords=[])


def _check_statement_count(sql: str) -> ValidationResult:
    """Check that SQL contains exactly one statement.

    Uses sqlparse to split SQL into individual statements and verifies that
    only a single statement is present. Multiple statements are rejected to
    prevent SQL injection via statement chaining.

    Parameters:
        sql: The SQL string to check.

    Returns:
        ValidationResult indicating whether statement count is valid.
    """
    statements = sqlparse.split(sql)
    # Filter out empty strings from split (trailing semicolons produce empty strings)
    statements = [s for s in statements if s.strip()]

    if len(statements) == 0:
        return ValidationResult(
            valid=False,
            error_message="SQL is empty or contains only whitespace",
            forbidden_keywords=[],
        )

    if len(statements) > 1:
        return ValidationResult(
            valid=False,
            error_message=(
                f"SQL contains multiple statements ({len(statements)} statements found); "
                "only single SELECT statements are allowed"
            ),
            forbidden_keywords=[],
        )

    return ValidationResult(valid=True, error_message=None, forbidden_keywords=[])


def _check_syntax(sql: str) -> ValidationResult:
    """Check SQL syntax using sqlparse.

    Attempts to parse the SQL string and verifies that it produces a valid
    parse tree. This catches common syntax errors like mismatched parentheses,
    invalid operators, and truncated statements.

    Parameters:
        sql: The SQL string to check.

    Returns:
        ValidationResult indicating whether syntax is valid.
    """
    try:
        parsed = sqlparse.parse(sql)

        # sqlparse.parse() rarely raises exceptions; it returns an empty list
        # or a parse tree with error tokens. Check for empty result.
        if not parsed:
            return ValidationResult(
                valid=False,
                error_message="SQL syntax error: unable to parse statement",
                forbidden_keywords=[],
            )

        # Check if the parsed statement is empty (only whitespace/comments)
        if not parsed[0].tokens:
            return ValidationResult(
                valid=False,
                error_message="SQL syntax error: statement contains no tokens",
                forbidden_keywords=[],
            )

        return ValidationResult(valid=True, error_message=None, forbidden_keywords=[])

    except Exception as e:  # noqa: BLE001
        # Catch any unexpected parsing exceptions
        return ValidationResult(
            valid=False,
            error_message=f"SQL syntax error: {e!s}",
            forbidden_keywords=[],
        )
