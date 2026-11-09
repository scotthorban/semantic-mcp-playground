"""Unit tests for data_ingestion.db.

truncate_and_load() is tested against a mocked SQLAlchemy Engine/Connection so no real Postgres
connection is needed: we assert the right statements and parameters are issued, in the right order.
"""

from unittest.mock import MagicMock

from data_ingestion.config import DbSettings
from data_ingestion.db import BRONZE_SCHEMA, bronze_table, create_db_engine, truncate_and_load


class TestBronzeTable:
    """Tests for bronze_table()."""

    def test_builds_expected_columns_and_schema(self) -> None:
        """The factory should produce a Table with the standard bronze column layout."""
        table = bronze_table(name="airport_raw")

        assert table.name == "airport_raw"
        assert table.schema == BRONZE_SCHEMA
        assert set(table.columns.keys()) == {"record_id", "payload", "data_source", "inserted_at"}
        assert table.columns["record_id"].primary_key is True
        assert table.columns["payload"].nullable is False
        assert table.columns["data_source"].nullable is False

    def test_different_tables_do_not_share_metadata_by_default(self) -> None:
        """Each call without an explicit MetaData should get its own, to avoid name clashes."""
        first = bronze_table(name="airport_raw")
        second = bronze_table(name="country_raw")

        assert first.metadata is not second.metadata


class TestCreateDbEngine:
    """Tests for create_db_engine()."""

    def test_uses_sqlalchemy_url_from_settings(self) -> None:
        """The engine's URL should be derived from the given DbSettings."""
        settings = DbSettings(host="db-host", port=5432, user="u", password="p", database="d")  # type: ignore[call-arg]  # noqa: S106

        engine = create_db_engine(settings=settings)

        assert str(engine.url) == "postgresql+psycopg://u:***@db-host:5432/d"


class TestTruncateAndLoad:
    """Tests for truncate_and_load()."""

    def _mock_engine_and_connection(self) -> tuple[MagicMock, MagicMock]:
        """Build a mock Engine whose .begin() context manager yields a mock Connection."""
        mock_connection = MagicMock(name="connection")
        mock_engine = MagicMock(name="engine")
        mock_engine.begin.return_value.__enter__.return_value = mock_connection
        return mock_engine, mock_connection

    def test_truncates_then_bulk_inserts_rows(self) -> None:
        """A TRUNCATE should be issued first, followed by a single bulk INSERT of all rows."""
        mock_engine, mock_connection = self._mock_engine_and_connection()
        table = bronze_table(name="continent_raw")
        rows = [{"continent": "Africa"}, {"continent": "Asia"}]

        inserted = truncate_and_load(engine=mock_engine, table=table, rows=rows, source="wikidata")

        assert inserted == 2
        assert mock_connection.execute.call_count == 2

        truncate_call, insert_call = mock_connection.execute.call_args_list
        assert "TRUNCATE TABLE brnz.continent_raw" in str(truncate_call.kwargs["statement"])

        insert_statement = insert_call.kwargs["statement"]
        insert_params = insert_call.kwargs["parameters"]
        assert insert_statement.table is table
        assert insert_params == [
            {"payload": {"continent": "Africa"}, "data_source": "wikidata"},
            {"payload": {"continent": "Asia"}, "data_source": "wikidata"},
        ]

    def test_empty_rows_still_truncates_but_skips_insert(self) -> None:
        """Even with no rows to load, the table should still be truncated (reflecting zero rows)."""
        mock_engine, mock_connection = self._mock_engine_and_connection()
        table = bronze_table(name="continent_raw")

        inserted = truncate_and_load(engine=mock_engine, table=table, rows=[], source="wikidata")

        assert inserted == 0
        assert mock_connection.execute.call_count == 1
        assert "TRUNCATE TABLE brnz.continent_raw" in str(mock_connection.execute.call_args.kwargs["statement"])

    def test_executes_within_a_single_transaction(self) -> None:
        """truncate_and_load should use engine.begin() so both statements commit atomically."""
        mock_engine, _mock_connection = self._mock_engine_and_connection()
        table = bronze_table(name="continent_raw")

        truncate_and_load(engine=mock_engine, table=table, rows=[{"continent": "Europe"}], source="wikidata")

        mock_engine.begin.assert_called_once()
