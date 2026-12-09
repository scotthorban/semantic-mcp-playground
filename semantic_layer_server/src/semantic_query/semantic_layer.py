"""Semantic layer parsing and validation.

This module provides Pydantic models for semantic layer definition and functions for
loading, validating, and formatting semantic layer YAML files.
"""

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field, field_validator


class ColumnDef(BaseModel):
    """Column definition in a semantic layer entity.

    Attributes:
        name: Column name (must match Postgres column name).
        type: PostgreSQL data type (e.g., TEXT, BIGINT, NUMERIC).
        description: Business-friendly description of the column's meaning.
        nullable: Whether the column can contain NULL values.
    """

    name: str
    type: str
    description: str
    nullable: bool = False


class RelationshipDef(BaseModel):
    """Relationship definition between entities.

    Attributes:
        target_entity: Name of the target entity.
        cardinality: Relationship cardinality (one-to-many, many-to-many, many-to-one).
        join_columns: Mapping of source column names to target column names.
        description: Business-friendly description of the relationship.
        via_bridge: Optional bridge table name for many-to-many relationships.
    """

    target_entity: str
    cardinality: str
    join_columns: dict[str, str]
    description: str
    via_bridge: str | None = None

    @field_validator("cardinality")
    @classmethod
    def validate_cardinality(cls, v: str) -> str:
        """Validate cardinality is one of the allowed values.

        Parameters:
            v: Cardinality string to validate.

        Returns:
            Validated cardinality string.

        Raises:
            ValueError: If cardinality is not one of the allowed values.
        """
        allowed = {"one-to-many", "many-to-many", "many-to-one"}
        if v not in allowed:
            msg = f"Cardinality must be one of {allowed}, got {v}"
            raise ValueError(msg)
        return v


class MeasureDef(BaseModel):
    """Measure definition for aggregations.

    Attributes:
        name: Measure name.
        formula: SQL expression for the measure (e.g., COUNT(*), SUM(area_km2)).
        aggregation: Aggregation type (sum, count, avg, etc.).
        description: Business-friendly description of the measure.
    """

    name: str
    formula: str
    aggregation: str
    description: str


class EntityDef(BaseModel):
    """Entity definition in a semantic layer.

    Attributes:
        table_name: Fully qualified table name (e.g., gold.continent).
        primary_key: List of column names forming the primary key.
        description: Business-friendly description of the entity.
        columns: List of column definitions.
        relationships: List of relationships to other entities.
        measures: List of available measures for aggregation.
    """

    table_name: str
    primary_key: list[str]
    description: str
    columns: list[ColumnDef]
    relationships: list[RelationshipDef] = Field(default_factory=list)
    measures: list[MeasureDef] = Field(default_factory=list)

    @field_validator("table_name")
    @classmethod
    def validate_table_name(cls, v: str) -> str:
        """Validate table name follows schema.table format.

        Parameters:
            v: Table name to validate.

        Returns:
            Validated table name.

        Raises:
            ValueError: If table name does not contain exactly one dot.
        """
        if v.count(".") != 1:
            msg = f"Table name must follow schema.table format, got {v}"
            raise ValueError(msg)
        return v


class SemanticLayer(BaseModel):
    """Complete semantic layer definition.

    Attributes:
        version: Semantic layer schema version.
        entities: Mapping of entity names to entity definitions.
    """

    version: str
    entities: dict[str, EntityDef]

    @field_validator("entities")
    @classmethod
    def validate_entities_not_empty(cls, v: dict[str, EntityDef]) -> dict[str, EntityDef]:
        """Validate entities dict is not empty.

        Parameters:
            v: Entities dictionary to validate.

        Returns:
            Validated entities dictionary.

        Raises:
            ValueError: If entities dict is empty.
        """
        if not v:
            msg = "Entities dictionary cannot be empty"
            raise ValueError(msg)
        return v


def load_semantic_layer(path: Path) -> SemanticLayer:
    """Load and parse semantic layer YAML file.

    Parameters:
        path: Path to semantic layer YAML file.

    Returns:
        Parsed and validated SemanticLayer model.

    Raises:
        FileNotFoundError: If the YAML file does not exist.
        yaml.YAMLError: If the YAML is malformed.
        pydantic.ValidationError: If the YAML structure is invalid.
    """
    if not path.exists():
        msg = f"Semantic layer file not found: {path}"
        raise FileNotFoundError(msg)

    with path.open(mode="r", encoding="utf-8") as f:
        try:
            data = yaml.safe_load(stream=f)
        except yaml.YAMLError as e:
            msg = f"Malformed YAML in {path}: {e}"
            raise yaml.YAMLError(msg) from e

    return SemanticLayer(**data)


def validate_relationships(semantic_layer: SemanticLayer) -> None:
    """Validate that all relationship foreign key columns exist in both source and target entities.

    Parameters:
        semantic_layer: Semantic layer to validate.

    Raises:
        ValueError: If a foreign key column does not exist in source or target entity.
    """
    for entity_name, entity in semantic_layer.entities.items():
        # Build set of column names for fast lookup
        source_columns = {col.name for col in entity.columns}

        for rel in entity.relationships:
            # Check source columns exist
            for source_col in rel.join_columns:
                if source_col not in source_columns:
                    msg = f"Relationship in entity '{entity_name}' references non-existent source column '{source_col}'"
                    raise ValueError(msg)

            # Check target entity exists
            if rel.target_entity not in semantic_layer.entities:
                msg = (
                    f"Relationship in entity '{entity_name}' references non-existent "
                    f"target entity '{rel.target_entity}'"
                )
                raise ValueError(msg)

            # Check target columns exist
            target_entity = semantic_layer.entities[rel.target_entity]
            target_columns = {col.name for col in target_entity.columns}

            for target_col in rel.join_columns.values():
                if target_col not in target_columns:
                    msg = (
                        f"Relationship in entity '{entity_name}' to '{rel.target_entity}' "
                        f"references non-existent target column '{target_col}'"
                    )
                    raise ValueError(msg)


def format_semantic_layer(semantic_layer: SemanticLayer) -> str:
    """Format semantic layer for LLM context (pretty-printed, human-readable).

    Parameters:
        semantic_layer: Semantic layer to format.

    Returns:
        Human-readable string representation of the semantic layer.
    """
    lines = [f"# Semantic Layer (version {semantic_layer.version})", ""]

    for entity_name, entity in semantic_layer.entities.items():
        lines.append(f"## Entity: {entity_name}")
        lines.append(f"Table: {entity.table_name}")
        lines.append(f"Description: {entity.description}")
        lines.append(f"Primary Key: {', '.join(entity.primary_key)}")
        lines.append("")

        # Columns
        lines.append("### Columns")
        for col in entity.columns:
            nullable_str = "NULL" if col.nullable else "NOT NULL"
            lines.append(f"- {col.name} ({col.type}, {nullable_str}): {col.description}")
        lines.append("")

        # Relationships
        if entity.relationships:
            lines.append("### Relationships")
            for rel in entity.relationships:
                join_desc = ", ".join(f"{src} -> {tgt}" for src, tgt in rel.join_columns.items())
                via_str = f" (via {rel.via_bridge})" if rel.via_bridge else ""
                lines.append(f"- {rel.cardinality} to {rel.target_entity}{via_str}: {join_desc} — {rel.description}")
            lines.append("")

        # Measures
        if entity.measures:
            lines.append("### Measures")
            lines.extend(
                [
                    f"- {measure.name} ({measure.aggregation}): {measure.formula} — {measure.description}"
                    for measure in entity.measures
                ]
            )
            lines.append("")

    return "\n".join(lines)


def serialize_semantic_layer(semantic_layer: SemanticLayer) -> str:
    """Serialize semantic layer to YAML string for round-trip persistence.

    Parameters:
        semantic_layer: Semantic layer to serialize.

    Returns:
        YAML string representation.
    """
    # Convert Pydantic model to dict, excluding None values
    data: dict[str, Any] = semantic_layer.model_dump(mode="python", exclude_none=True)

    return yaml.dump(data=data, sort_keys=False, default_flow_style=False, allow_unicode=True)
