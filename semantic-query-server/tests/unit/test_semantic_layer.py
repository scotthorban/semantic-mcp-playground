"""Unit tests for semantic layer parsing and validation."""

from pathlib import Path
from textwrap import dedent

import pytest
import yaml
from hypothesis import given, settings, strategies as st
from pydantic import ValidationError

from semantic_query.semantic_layer import (
    ColumnDef,
    EntityDef,
    MeasureDef,
    RelationshipDef,
    SemanticLayer,
    format_semantic_layer,
    load_semantic_layer,
    serialize_semantic_layer,
    validate_relationships,
)


class TestColumnDef:
    """Test ColumnDef model."""

    def test_column_def_valid(self):
        """Test valid ColumnDef creation."""
        col = ColumnDef(
            name="continent_id",
            type="BIGINT",
            description="Unique identifier",
            nullable=False,
        )
        assert col.name == "continent_id"
        assert col.type == "BIGINT"
        assert col.description == "Unique identifier"
        assert not col.nullable

    def test_column_def_nullable_default(self):
        """Test ColumnDef nullable defaults to False."""
        col = ColumnDef(
            name="area_km2",
            type="NUMERIC",
            description="Area in square kilometers",
        )
        assert not col.nullable


class TestRelationshipDef:
    """Test RelationshipDef model."""

    def test_relationship_def_valid(self):
        """Test valid RelationshipDef creation."""
        rel = RelationshipDef(
            target_entity="continent",
            cardinality="many-to-one",
            join_columns={"country_id": "country_id"},
            description="Country belongs to continent",
        )
        assert rel.target_entity == "continent"
        assert rel.cardinality == "many-to-one"
        assert rel.join_columns == {"country_id": "country_id"}
        assert rel.description == "Country belongs to continent"

    def test_relationship_def_with_bridge(self):
        """Test RelationshipDef with via_bridge."""
        rel = RelationshipDef(
            target_entity="continent",
            cardinality="many-to-many",
            join_columns={"country_id": "country_id"},
            description="Country spans multiple continents",
            via_bridge="country_continent",
        )
        assert rel.via_bridge == "country_continent"

    def test_relationship_def_invalid_cardinality(self):
        """Test RelationshipDef rejects invalid cardinality."""
        with pytest.raises(ValidationError) as excinfo:
            RelationshipDef(
                target_entity="continent",
                cardinality="one-to-one",
                join_columns={"country_id": "country_id"},
                description="Invalid cardinality",
            )
        assert "Cardinality must be one of" in str(excinfo.value)


class TestMeasureDef:
    """Test MeasureDef model."""

    def test_measure_def_valid(self):
        """Test valid MeasureDef creation."""
        measure = MeasureDef(
            name="continent_count",
            formula="COUNT(*)",
            aggregation="count",
            description="Number of continents",
        )
        assert measure.name == "continent_count"
        assert measure.formula == "COUNT(*)"
        assert measure.aggregation == "count"
        assert measure.description == "Number of continents"


class TestEntityDef:
    """Test EntityDef model."""

    def test_entity_def_valid(self):
        """Test valid EntityDef creation."""
        entity = EntityDef(
            table_name="gold.continent",
            primary_key=["continent_id"],
            description="Geographic continents",
            columns=[
                ColumnDef(
                    name="continent_id",
                    type="BIGINT",
                    description="Unique identifier",
                    nullable=False,
                ),
                ColumnDef(
                    name="continent_name",
                    type="TEXT",
                    description="Name of continent",
                    nullable=False,
                ),
            ],
        )
        assert entity.table_name == "gold.continent"
        assert entity.primary_key == ["continent_id"]
        assert entity.description == "Geographic continents"
        assert len(entity.columns) == 2
        assert entity.relationships == []
        assert entity.measures == []

    def test_entity_def_with_relationships_and_measures(self):
        """Test EntityDef with relationships and measures."""
        entity = EntityDef(
            table_name="gold.country",
            primary_key=["country_id"],
            description="Countries",
            columns=[
                ColumnDef(
                    name="country_id",
                    type="BIGINT",
                    description="Unique identifier",
                    nullable=False,
                ),
            ],
            relationships=[
                RelationshipDef(
                    target_entity="continent",
                    cardinality="many-to-one",
                    join_columns={"continent_id": "continent_id"},
                    description="Country to continent",
                )
            ],
            measures=[
                MeasureDef(
                    name="country_count",
                    formula="COUNT(*)",
                    aggregation="count",
                    description="Number of countries",
                )
            ],
        )
        assert len(entity.relationships) == 1
        assert len(entity.measures) == 1

    def test_entity_def_invalid_table_name_no_schema(self):
        """Test EntityDef rejects table name without schema."""
        with pytest.raises(ValidationError) as excinfo:
            EntityDef(
                table_name="continent",
                primary_key=["continent_id"],
                description="Geographic continents",
                columns=[],
            )
        assert "must follow schema.table format" in str(excinfo.value)

    def test_entity_def_invalid_table_name_multiple_dots(self):
        """Test EntityDef rejects table name with multiple dots."""
        with pytest.raises(ValidationError) as excinfo:
            EntityDef(
                table_name="schema.sub.continent",
                primary_key=["continent_id"],
                description="Geographic continents",
                columns=[],
            )
        assert "must follow schema.table format" in str(excinfo.value)


class TestSemanticLayer:
    """Test SemanticLayer model."""

    def test_semantic_layer_valid(self):
        """Test valid SemanticLayer creation."""
        layer = SemanticLayer(
            version="1.0",
            entities={
                "continent": EntityDef(
                    table_name="gold.continent",
                    primary_key=["continent_id"],
                    description="Continents",
                    columns=[
                        ColumnDef(
                            name="continent_id",
                            type="BIGINT",
                            description="ID",
                            nullable=False,
                        )
                    ],
                )
            },
        )
        assert layer.version == "1.0"
        assert "continent" in layer.entities

    def test_semantic_layer_empty_entities(self):
        """Test SemanticLayer rejects empty entities dict."""
        with pytest.raises(ValidationError) as excinfo:
            SemanticLayer(version="1.0", entities={})
        assert "Entities dictionary cannot be empty" in str(excinfo.value)


class TestLoadSemanticLayer:
    """Test load_semantic_layer function."""

    def test_load_valid_yaml(self, tmp_path: Path):
        """Test loading valid semantic layer YAML."""
        yaml_content = dedent("""
            version: "1.0"
            entities:
              continent:
                table_name: "gold.continent"
                primary_key:
                  - "continent_id"
                description: "Geographic continents"
                columns:
                  - name: "continent_id"
                    type: "BIGINT"
                    description: "Unique identifier"
                    nullable: false
                  - name: "continent_name"
                    type: "TEXT"
                    description: "Name of continent"
                    nullable: false
        """)

        yaml_file = tmp_path / "semantic_layer.yaml"
        yaml_file.write_text(yaml_content, encoding="utf-8")

        layer = load_semantic_layer(path=yaml_file)

        assert layer.version == "1.0"
        assert "continent" in layer.entities
        assert layer.entities["continent"].table_name == "gold.continent"
        assert len(layer.entities["continent"].columns) == 2

    def test_load_missing_file(self, tmp_path: Path):
        """Test loading non-existent file raises FileNotFoundError."""
        missing_file = tmp_path / "nonexistent.yaml"

        with pytest.raises(FileNotFoundError) as excinfo:
            load_semantic_layer(path=missing_file)

        assert "Semantic layer file not found" in str(excinfo.value)

    def test_load_malformed_yaml(self, tmp_path: Path):
        """Test loading malformed YAML raises YAMLError."""
        yaml_content = dedent("""
            version: "1.0"
            entities:
              continent:
                table_name: "gold.continent"
                # Unclosed bracket
                primary_key: [
        """)

        yaml_file = tmp_path / "malformed.yaml"
        yaml_file.write_text(yaml_content, encoding="utf-8")

        with pytest.raises(yaml.YAMLError) as excinfo:
            load_semantic_layer(path=yaml_file)

        assert "Malformed YAML" in str(excinfo.value)

    def test_load_missing_required_fields(self, tmp_path: Path):
        """Test loading YAML with missing required fields raises ValidationError."""
        yaml_content = dedent("""
            version: "1.0"
            entities:
              continent:
                table_name: "gold.continent"
                # Missing primary_key
                description: "Geographic continents"
                columns: []
        """)

        yaml_file = tmp_path / "missing_field.yaml"
        yaml_file.write_text(yaml_content, encoding="utf-8")

        with pytest.raises(ValidationError) as excinfo:
            load_semantic_layer(path=yaml_file)

        assert "primary_key" in str(excinfo.value).lower()

    def test_load_empty_entities(self, tmp_path: Path):
        """Test loading YAML with empty entities dict raises ValidationError."""
        yaml_content = dedent("""
            version: "1.0"
            entities: {}
        """)

        yaml_file = tmp_path / "empty_entities.yaml"
        yaml_file.write_text(yaml_content, encoding="utf-8")

        with pytest.raises(ValidationError) as excinfo:
            load_semantic_layer(path=yaml_file)

        assert "Entities dictionary cannot be empty" in str(excinfo.value)


class TestValidateRelationships:
    """Test validate_relationships function."""

    def test_validate_valid_relationships(self):
        """Test validation passes for valid relationships."""
        layer = SemanticLayer(
            version="1.0",
            entities={
                "continent": EntityDef(
                    table_name="gold.continent",
                    primary_key=["continent_id"],
                    description="Continents",
                    columns=[
                        ColumnDef(
                            name="continent_id",
                            type="BIGINT",
                            description="ID",
                            nullable=False,
                        )
                    ],
                ),
                "country": EntityDef(
                    table_name="gold.country",
                    primary_key=["country_id"],
                    description="Countries",
                    columns=[
                        ColumnDef(
                            name="country_id",
                            type="BIGINT",
                            description="ID",
                            nullable=False,
                        ),
                        ColumnDef(
                            name="continent_id",
                            type="BIGINT",
                            description="Continent ID",
                            nullable=False,
                        ),
                    ],
                    relationships=[
                        RelationshipDef(
                            target_entity="continent",
                            cardinality="many-to-one",
                            join_columns={"continent_id": "continent_id"},
                            description="Country to continent",
                        )
                    ],
                ),
            },
        )

        # Should not raise
        validate_relationships(semantic_layer=layer)

    def test_validate_missing_source_column(self):
        """Test validation fails when source column does not exist."""
        layer = SemanticLayer(
            version="1.0",
            entities={
                "continent": EntityDef(
                    table_name="gold.continent",
                    primary_key=["continent_id"],
                    description="Continents",
                    columns=[
                        ColumnDef(
                            name="continent_id",
                            type="BIGINT",
                            description="ID",
                            nullable=False,
                        )
                    ],
                ),
                "country": EntityDef(
                    table_name="gold.country",
                    primary_key=["country_id"],
                    description="Countries",
                    columns=[
                        ColumnDef(
                            name="country_id",
                            type="BIGINT",
                            description="ID",
                            nullable=False,
                        )
                    ],
                    relationships=[
                        RelationshipDef(
                            target_entity="continent",
                            cardinality="many-to-one",
                            join_columns={"nonexistent_col": "continent_id"},
                            description="Country to continent",
                        )
                    ],
                ),
            },
        )

        with pytest.raises(ValueError, match=r"references non-existent source column") as excinfo:
            validate_relationships(semantic_layer=layer)

        assert "references non-existent source column 'nonexistent_col'" in str(excinfo.value)

    def test_validate_missing_target_entity(self):
        """Test validation fails when target entity does not exist."""
        layer = SemanticLayer(
            version="1.0",
            entities={
                "country": EntityDef(
                    table_name="gold.country",
                    primary_key=["country_id"],
                    description="Countries",
                    columns=[
                        ColumnDef(
                            name="country_id",
                            type="BIGINT",
                            description="ID",
                            nullable=False,
                        ),
                        ColumnDef(
                            name="continent_id",
                            type="BIGINT",
                            description="Continent ID",
                            nullable=False,
                        ),
                    ],
                    relationships=[
                        RelationshipDef(
                            target_entity="nonexistent_entity",
                            cardinality="many-to-one",
                            join_columns={"continent_id": "continent_id"},
                            description="Country to continent",
                        )
                    ],
                ),
            },
        )

        with pytest.raises(ValueError, match=r"references non-existent target entity") as excinfo:
            validate_relationships(semantic_layer=layer)

        assert "references non-existent target entity 'nonexistent_entity'" in str(excinfo.value)

    def test_validate_missing_target_column(self):
        """Test validation fails when target column does not exist."""
        layer = SemanticLayer(
            version="1.0",
            entities={
                "continent": EntityDef(
                    table_name="gold.continent",
                    primary_key=["continent_id"],
                    description="Continents",
                    columns=[
                        ColumnDef(
                            name="continent_id",
                            type="BIGINT",
                            description="ID",
                            nullable=False,
                        )
                    ],
                ),
                "country": EntityDef(
                    table_name="gold.country",
                    primary_key=["country_id"],
                    description="Countries",
                    columns=[
                        ColumnDef(
                            name="country_id",
                            type="BIGINT",
                            description="ID",
                            nullable=False,
                        ),
                        ColumnDef(
                            name="continent_id",
                            type="BIGINT",
                            description="Continent ID",
                            nullable=False,
                        ),
                    ],
                    relationships=[
                        RelationshipDef(
                            target_entity="continent",
                            cardinality="many-to-one",
                            join_columns={"continent_id": "nonexistent_col"},
                            description="Country to continent",
                        )
                    ],
                ),
            },
        )

        with pytest.raises(ValueError, match=r"references non-existent target column") as excinfo:
            validate_relationships(semantic_layer=layer)

        assert "references non-existent target column 'nonexistent_col'" in str(excinfo.value)

    def test_validate_entity_with_no_relationships(self):
        """Test validation passes for entity with no relationships."""
        layer = SemanticLayer(
            version="1.0",
            entities={
                "continent": EntityDef(
                    table_name="gold.continent",
                    primary_key=["continent_id"],
                    description="Continents",
                    columns=[
                        ColumnDef(
                            name="continent_id",
                            type="BIGINT",
                            description="ID",
                            nullable=False,
                        )
                    ],
                    relationships=[],
                ),
            },
        )

        # Should not raise
        validate_relationships(semantic_layer=layer)


class TestFormatSemanticLayer:
    """Test format_semantic_layer function."""

    def test_format_simple_entity(self):
        """Test formatting simple entity without relationships or measures."""
        layer = SemanticLayer(
            version="1.0",
            entities={
                "continent": EntityDef(
                    table_name="gold.continent",
                    primary_key=["continent_id"],
                    description="Geographic continents",
                    columns=[
                        ColumnDef(
                            name="continent_id",
                            type="BIGINT",
                            description="Unique identifier",
                            nullable=False,
                        ),
                        ColumnDef(
                            name="continent_name",
                            type="TEXT",
                            description="Name of continent",
                            nullable=False,
                        ),
                        ColumnDef(
                            name="area_km2",
                            type="NUMERIC",
                            description="Area in square kilometers",
                            nullable=True,
                        ),
                    ],
                )
            },
        )

        result = format_semantic_layer(semantic_layer=layer)

        assert "# Semantic Layer (version 1.0)" in result
        assert "## Entity: continent" in result
        assert "Table: gold.continent" in result
        assert "Description: Geographic continents" in result
        assert "Primary Key: continent_id" in result
        assert "### Columns" in result
        assert "continent_id (BIGINT, NOT NULL): Unique identifier" in result
        assert "continent_name (TEXT, NOT NULL): Name of continent" in result
        assert "area_km2 (NUMERIC, NULL): Area in square kilometers" in result

    def test_format_entity_with_relationships(self):
        """Test formatting entity with relationships."""
        layer = SemanticLayer(
            version="1.0",
            entities={
                "country": EntityDef(
                    table_name="gold.country",
                    primary_key=["country_id"],
                    description="Countries",
                    columns=[
                        ColumnDef(
                            name="country_id",
                            type="BIGINT",
                            description="Unique identifier",
                            nullable=False,
                        )
                    ],
                    relationships=[
                        RelationshipDef(
                            target_entity="continent",
                            cardinality="many-to-one",
                            join_columns={"continent_id": "continent_id"},
                            description="Country belongs to continent",
                        )
                    ],
                )
            },
        )

        result = format_semantic_layer(semantic_layer=layer)

        assert "### Relationships" in result
        assert "many-to-one to continent: continent_id -> continent_id" in result
        assert "Country belongs to continent" in result

    def test_format_entity_with_measures(self):
        """Test formatting entity with measures."""
        layer = SemanticLayer(
            version="1.0",
            entities={
                "continent": EntityDef(
                    table_name="gold.continent",
                    primary_key=["continent_id"],
                    description="Continents",
                    columns=[
                        ColumnDef(
                            name="continent_id",
                            type="BIGINT",
                            description="Unique identifier",
                            nullable=False,
                        )
                    ],
                    measures=[
                        MeasureDef(
                            name="continent_count",
                            formula="COUNT(*)",
                            aggregation="count",
                            description="Number of continents",
                        ),
                        MeasureDef(
                            name="total_area",
                            formula="SUM(area_km2)",
                            aggregation="sum",
                            description="Total area",
                        ),
                    ],
                )
            },
        )

        result = format_semantic_layer(semantic_layer=layer)

        assert "### Measures" in result
        assert "continent_count (count): COUNT(*) — Number of continents" in result
        assert "total_area (sum): SUM(area_km2) — Total area" in result


class TestSerializeSemanticLayer:
    """Test serialize_semantic_layer function."""

    def test_serialize_simple_entity(self):
        """Test serializing simple entity to YAML."""
        layer = SemanticLayer(
            version="1.0",
            entities={
                "continent": EntityDef(
                    table_name="gold.continent",
                    primary_key=["continent_id"],
                    description="Geographic continents",
                    columns=[
                        ColumnDef(
                            name="continent_id",
                            type="BIGINT",
                            description="Unique identifier",
                            nullable=False,
                        )
                    ],
                )
            },
        )

        result = serialize_semantic_layer(semantic_layer=layer)

        # Parse the YAML to verify structure
        parsed = yaml.safe_load(result)
        assert parsed["version"] == "1.0"
        assert "continent" in parsed["entities"]
        assert parsed["entities"]["continent"]["table_name"] == "gold.continent"

    def test_serialize_round_trip(self):
        """Test round-trip serialization preserves structure."""
        original = SemanticLayer(
            version="1.0",
            entities={
                "continent": EntityDef(
                    table_name="gold.continent",
                    primary_key=["continent_id"],
                    description="Geographic continents",
                    columns=[
                        ColumnDef(
                            name="continent_id",
                            type="BIGINT",
                            description="Unique identifier",
                            nullable=False,
                        ),
                        ColumnDef(
                            name="area_km2",
                            type="NUMERIC",
                            description="Area in square kilometers",
                            nullable=True,
                        ),
                    ],
                    relationships=[
                        RelationshipDef(
                            target_entity="country",
                            cardinality="one-to-many",
                            join_columns={"continent_id": "continent_id"},
                            description="Continent has many countries",
                        )
                    ],
                    measures=[
                        MeasureDef(
                            name="continent_count",
                            formula="COUNT(*)",
                            aggregation="count",
                            description="Number of continents",
                        )
                    ],
                )
            },
        )

        # Serialize to YAML
        yaml_str = serialize_semantic_layer(semantic_layer=original)

        # Parse back from YAML
        parsed_data = yaml.safe_load(yaml_str)
        deserialized = SemanticLayer(**parsed_data)

        # Verify equivalence
        assert deserialized.version == original.version
        assert deserialized.entities.keys() == original.entities.keys()

        orig_entity = original.entities["continent"]
        deser_entity = deserialized.entities["continent"]

        assert deser_entity.table_name == orig_entity.table_name
        assert deser_entity.primary_key == orig_entity.primary_key
        assert deser_entity.description == orig_entity.description
        assert len(deser_entity.columns) == len(orig_entity.columns)
        assert len(deser_entity.relationships) == len(orig_entity.relationships)
        assert len(deser_entity.measures) == len(orig_entity.measures)


class TestPropertyRoundTrip:
    """Property-based tests for YAML round-trip preservation."""

    def test_round_trip_preservation_property(self):
        """Property: Serialize → Parse → Serialize produces equivalent models.

        This property-based test validates that any valid SemanticLayer model can be
        serialized to YAML, parsed back, serialized again, and the resulting models
        will be structurally equivalent.
        """
        # Strategy for generating ColumnDef
        column_def_strategy = st.builds(
            ColumnDef,
            name=st.text(min_size=1, max_size=50, alphabet=st.characters(min_codepoint=97, max_codepoint=122)),
            type=st.sampled_from(["TEXT", "BIGINT", "NUMERIC", "TIMESTAMPTZ", "BOOLEAN"]),
            description=st.text(min_size=1, max_size=100),
            nullable=st.booleans(),
        )

        # Strategy for generating MeasureDef
        measure_def_strategy = st.builds(
            MeasureDef,
            name=st.text(min_size=1, max_size=50, alphabet=st.characters(min_codepoint=97, max_codepoint=122)),
            formula=st.sampled_from(["COUNT(*)", "SUM(area_km2)", "AVG(population)"]),
            aggregation=st.sampled_from(["count", "sum", "avg"]),
            description=st.text(min_size=1, max_size=100),
        )

        # Strategy for generating RelationshipDef
        relationship_def_strategy = st.builds(
            RelationshipDef,
            target_entity=st.text(min_size=1, max_size=50, alphabet=st.characters(min_codepoint=97, max_codepoint=122)),
            cardinality=st.sampled_from(["one-to-many", "many-to-many", "many-to-one"]),
            join_columns=st.dictionaries(
                keys=st.text(min_size=1, max_size=30, alphabet=st.characters(min_codepoint=97, max_codepoint=122)),
                values=st.text(min_size=1, max_size=30, alphabet=st.characters(min_codepoint=97, max_codepoint=122)),
                min_size=1,
                max_size=3,
            ),
            description=st.text(min_size=1, max_size=100),
            via_bridge=st.one_of(
                st.none(),
                st.text(min_size=1, max_size=50, alphabet=st.characters(min_codepoint=97, max_codepoint=122)),
            ),
        )

        # Strategy for generating EntityDef with valid table names
        entity_def_strategy = st.builds(
            EntityDef,
            table_name=st.text(
                min_size=1, max_size=30, alphabet=st.characters(min_codepoint=97, max_codepoint=122)
            ).map(lambda name: f"gold.{name}"),
            primary_key=st.lists(
                st.text(min_size=1, max_size=30, alphabet=st.characters(min_codepoint=97, max_codepoint=122)),
                min_size=1,
                max_size=2,
            ),
            description=st.text(min_size=1, max_size=200),
            columns=st.lists(column_def_strategy, min_size=1, max_size=5),
            relationships=st.lists(relationship_def_strategy, min_size=0, max_size=3),
            measures=st.lists(measure_def_strategy, min_size=0, max_size=3),
        )

        # Strategy for generating SemanticLayer
        semantic_layer_strategy = st.builds(
            SemanticLayer,
            version=st.text(min_size=1, max_size=10),
            entities=st.dictionaries(
                keys=st.text(min_size=1, max_size=50, alphabet=st.characters(min_codepoint=97, max_codepoint=122)),
                values=entity_def_strategy,
                min_size=1,
                max_size=4,
            ),
        )

        @given(semantic_layer=semantic_layer_strategy)
        @settings(max_examples=100, deadline=None)
        def property_test(semantic_layer: SemanticLayer) -> None:
            # First serialization
            yaml_str_1 = serialize_semantic_layer(semantic_layer=semantic_layer)

            # Parse back
            parsed_data_1 = yaml.safe_load(yaml_str_1)
            deserialized_1 = SemanticLayer(**parsed_data_1)

            # Second serialization
            yaml_str_2 = serialize_semantic_layer(semantic_layer=deserialized_1)

            # Parse again
            parsed_data_2 = yaml.safe_load(yaml_str_2)
            deserialized_2 = SemanticLayer(**parsed_data_2)

            # Verify structural equivalence
            assert deserialized_1.version == deserialized_2.version
            assert deserialized_1.entities.keys() == deserialized_2.entities.keys()

            for entity_name in deserialized_1.entities:
                entity_1 = deserialized_1.entities[entity_name]
                entity_2 = deserialized_2.entities[entity_name]

                assert entity_1.table_name == entity_2.table_name
                assert entity_1.primary_key == entity_2.primary_key
                assert entity_1.description == entity_2.description
                assert len(entity_1.columns) == len(entity_2.columns)
                assert len(entity_1.relationships) == len(entity_2.relationships)
                assert len(entity_1.measures) == len(entity_2.measures)

        # Run the property test
        property_test()


class TestSemanticLayerYAMLIntegration:
    """Integration tests for semantic_layer.yaml file."""

    def test_load_semantic_layer_yaml_file(self):
        """Test loading the actual semantic_layer.yaml file succeeds."""
        # Determine path relative to the semantic-query-server directory
        # Test files are in semantic-query-server/tests/unit/
        # semantic_layer.yaml is in semantic-query-server/
        project_root = Path(__file__).parent.parent.parent
        yaml_path = project_root / "semantic_layer.yaml"

        layer = load_semantic_layer(path=yaml_path)

        assert layer is not None
        assert layer.version == "1.0"
        assert len(layer.entities) > 0

    def test_semantic_layer_yaml_all_entities_parse(self):
        """Test all entities in semantic_layer.yaml parse correctly."""
        project_root = Path(__file__).parent.parent.parent
        yaml_path = project_root / "semantic_layer.yaml"

        layer = load_semantic_layer(path=yaml_path)

        # Verify expected entities are present
        expected_entities = {"continent", "country", "country_continent", "airport"}
        assert set(layer.entities.keys()) == expected_entities

        # Verify each entity has required attributes
        for entity in layer.entities.values():
            assert entity.table_name.startswith("gold.")
            assert len(entity.primary_key) > 0
            assert len(entity.description) > 0
            assert len(entity.columns) > 0

    def test_semantic_layer_yaml_relationships_validate(self):
        """Test all relationships in semantic_layer.yaml validate (foreign key columns exist)."""
        project_root = Path(__file__).parent.parent.parent
        yaml_path = project_root / "semantic_layer.yaml"

        layer = load_semantic_layer(path=yaml_path)

        # Should not raise ValueError
        validate_relationships(semantic_layer=layer)

    def test_semantic_layer_yaml_round_trip_serialization(self):
        """Test round-trip serialization of semantic_layer.yaml produces valid YAML."""
        project_root = Path(__file__).parent.parent.parent
        yaml_path = project_root / "semantic_layer.yaml"

        # Load original
        original_layer = load_semantic_layer(path=yaml_path)

        # Serialize to YAML string
        serialized_yaml = serialize_semantic_layer(semantic_layer=original_layer)

        # Parse back from YAML string
        parsed_data = yaml.safe_load(serialized_yaml)
        deserialized_layer = SemanticLayer(**parsed_data)

        # Verify equivalence
        assert deserialized_layer.version == original_layer.version
        assert deserialized_layer.entities.keys() == original_layer.entities.keys()

        # Verify each entity preserved
        for entity_name in original_layer.entities:
            orig_entity = original_layer.entities[entity_name]
            deser_entity = deserialized_layer.entities[entity_name]

            assert deser_entity.table_name == orig_entity.table_name
            assert deser_entity.primary_key == orig_entity.primary_key
            assert deser_entity.description == orig_entity.description
            assert len(deser_entity.columns) == len(orig_entity.columns)
            assert len(deser_entity.relationships) == len(orig_entity.relationships)
            assert len(deser_entity.measures) == len(orig_entity.measures)

    def test_semantic_layer_yaml_entity_details(self):
        """Test specific entity details in semantic_layer.yaml."""
        project_root = Path(__file__).parent.parent.parent
        yaml_path = project_root / "semantic_layer.yaml"

        layer = load_semantic_layer(path=yaml_path)

        # Test continent entity
        continent = layer.entities["continent"]
        assert continent.table_name == "gold.continent"
        assert continent.primary_key == ["continent_id"]
        continent_col_names = {col.name for col in continent.columns}
        assert "continent_id" in continent_col_names
        assert "continent_name" in continent_col_names
        assert "area_km2" in continent_col_names
        assert "population" in continent_col_names
        assert len(continent.measures) > 0

        # Test country entity
        country = layer.entities["country"]
        assert country.table_name == "gold.country"
        assert country.primary_key == ["country_id"]
        country_col_names = {col.name for col in country.columns}
        assert "country_id" in country_col_names
        assert "country_name" in country_col_names
        assert "iso2" in country_col_names
        assert len(country.relationships) > 0

        # Test country_continent bridge entity
        country_continent = layer.entities["country_continent"]
        assert country_continent.table_name == "gold.country_continent"
        assert set(country_continent.primary_key) == {"country_id", "continent_id"}
        cc_col_names = {col.name for col in country_continent.columns}
        assert "country_id" in cc_col_names
        assert "continent_id" in cc_col_names

        # Test airport entity
        airport = layer.entities["airport"]
        assert airport.table_name == "gold.airport"
        assert airport.primary_key == ["airport_id"]
        airport_col_names = {col.name for col in airport.columns}
        assert "airport_id" in airport_col_names
        assert "airport_name" in airport_col_names
        assert "iata_code" in airport_col_names
        assert "longitude" in airport_col_names
        assert "latitude" in airport_col_names
        assert "country_id" in airport_col_names
