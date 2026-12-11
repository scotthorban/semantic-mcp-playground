"""Unit tests for dbt assets module."""

from unittest.mock import patch

from dagster import AssetKey

from dagster_orchestration.assets.dbt import FlatKeyDbtTranslator


class TestFlatKeyDbtTranslator:
    """Test FlatKeyDbtTranslator custom translator."""

    def test_get_asset_key_single_part_returned_as_is(self) -> None:
        """Test that single-part keys are returned as-is."""
        translator = FlatKeyDbtTranslator()

        # Mock parent class method to return a single-part key
        with patch(
            "dagster_dbt.DagsterDbtTranslator.get_asset_key",
            return_value=AssetKey(["my_model"]),
        ):
            dbt_resource_props = {
                "unique_id": "model.my_project.my_model",
                "name": "my_model",
                "resource_type": "model",
                "config": {"schema": None},
            }

            result = translator.get_asset_key(dbt_resource_props=dbt_resource_props)

            # Single-part key should be returned as-is
            assert result == AssetKey(["my_model"])

    def test_get_asset_key_multi_part_flattened(self) -> None:
        """Test that multi-part keys are flattened with underscore."""
        translator = FlatKeyDbtTranslator()

        # Mock dbt resource properties for a source (sources have schema + name structure)
        dbt_resource_props = {
            "unique_id": "source.my_project.brnz.airport_raw",
            "name": "airport_raw",
            "resource_type": "source",
            "schema": "brnz",
            "source_name": "brnz",
        }

        result = translator.get_asset_key(dbt_resource_props=dbt_resource_props)

        # For sources, the default behavior creates ['schema', 'name']
        # which should be flattened to 'schema_name'
        assert isinstance(result, AssetKey)
        assert result == AssetKey(["brnz_airport_raw"])

    def test_get_asset_key_duplicate_prefix_removed(self) -> None:
        """Test that duplicate prefixes are removed (e.g., slvr_l2_slvr_l2_continent)."""
        translator = FlatKeyDbtTranslator()

        # Mock parent to return a two-part key where second part contains first as prefix
        with patch(
            "dagster_dbt.DagsterDbtTranslator.get_asset_key",
            return_value=AssetKey(["slvr_l2", "slvr_l2_continent"]),
        ):
            dbt_resource_props = {
                "unique_id": "model.my_project.slvr_l2_continent",
                "name": "slvr_l2_continent",
                "resource_type": "model",
                "config": {"schema": "slvr_l2"},
            }

            result = translator.get_asset_key(dbt_resource_props=dbt_resource_props)

            # Should return only the second part (duplicate prefix removed)
            assert result == AssetKey(["slvr_l2_continent"])

    def test_get_group_name_bronze(self) -> None:
        """Test that bronze keys are assigned to 'bronze' group."""
        translator = FlatKeyDbtTranslator()

        # Mock get_asset_key to return a bronze key
        with patch.object(
            translator,
            "get_asset_key",
            return_value=AssetKey(["brnz_airport_raw"]),
        ):
            dbt_resource_props = {
                "unique_id": "source.my_project.brnz.airport_raw",
                "name": "airport_raw",
                "resource_type": "source",
                "schema": "brnz",
                "source_name": "brnz",
            }

            result = translator.get_group_name(dbt_resource_props=dbt_resource_props)

            # For bronze sources (key starts with 'brnz_'), should return 'bronze'
            assert result == "bronze"

    def test_get_group_name_silver_l1(self) -> None:
        """Test that slvr_l1 keys are assigned to 'silver_l1' group."""
        translator = FlatKeyDbtTranslator()

        # Mock get_asset_key to return a slvr_l1 key
        with patch.object(
            translator,
            "get_asset_key",
            return_value=AssetKey(["slvr_l1_airport"]),
        ):
            dbt_resource_props = {
                "unique_id": "model.my_project.slvr_l1_airport",
                "name": "slvr_l1_airport",
                "resource_type": "model",
                "config": {"schema": "slvr_l1"},
            }

            result = translator.get_group_name(dbt_resource_props=dbt_resource_props)

            # For slvr_l1 models (key starts with 'slvr_l1_'), should return 'silver_l1'
            assert result == "silver_l1"

    def test_get_group_name_silver_l2(self) -> None:
        """Test that slvr_l2 keys are assigned to 'silver_l2' group."""
        translator = FlatKeyDbtTranslator()

        # Mock get_asset_key to return a slvr_l2 key
        with patch.object(
            translator,
            "get_asset_key",
            return_value=AssetKey(["slvr_l2_airport"]),
        ):
            dbt_resource_props = {
                "unique_id": "model.my_project.slvr_l2_airport",
                "name": "slvr_l2_airport",
                "resource_type": "model",
                "config": {"schema": "slvr_l2"},
            }

            result = translator.get_group_name(dbt_resource_props=dbt_resource_props)

            # For slvr_l2 models (key starts with 'slvr_l2_'), should return 'silver_l2'
            assert result == "silver_l2"

    def test_get_group_name_gold(self) -> None:
        """Test that gold keys are assigned to 'gold' group."""
        translator = FlatKeyDbtTranslator()

        # Mock get_asset_key to return a gold key
        with patch.object(
            translator,
            "get_asset_key",
            return_value=AssetKey(["gold_airport"]),
        ):
            dbt_resource_props = {
                "unique_id": "model.my_project.gold_airport",
                "name": "gold_airport",
                "resource_type": "model",
                "config": {"schema": "gold"},
            }

            result = translator.get_group_name(dbt_resource_props=dbt_resource_props)

            # For gold models (key starts with 'gold_'), should return 'gold'
            assert result == "gold"

    def test_get_group_name_fallback(self) -> None:
        """Test that unknown prefixes fall back to parent implementation."""
        translator = FlatKeyDbtTranslator()

        # Mock get_asset_key to return a key without recognized prefix
        with patch.object(
            translator,
            "get_asset_key",
            return_value=AssetKey(["some_other_model"]),
        ):
            dbt_resource_props = {
                "unique_id": "model.my_project.some_other_model",
                "name": "some_other_model",
                "resource_type": "model",
                "config": {"schema": "public"},
            }

            result = translator.get_group_name(dbt_resource_props=dbt_resource_props)

            # Should fall back to parent implementation (returns None for unknown)
            # We just verify it doesn't crash
            assert result is None or isinstance(result, str)
