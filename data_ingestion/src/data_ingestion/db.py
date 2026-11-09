"""SQLAlchemy Core helpers for writing to the bronze-layer `payload`/`data_source`/`inserted_at` tables.

No ORM is used: the bronze tables are structurally identical (a JSONB payload column plus a
data source label and timestamp), so a single `Table` factory and a single truncate-and-load
function are reused across all three datasets rather than hand-rolling per-table classes.
"""

from collections.abc import Sequence
from typing import Any

from sqlalchemy import TIMESTAMP, BigInteger, Column, Engine, MetaData, Table, Text, create_engine, func, text
from sqlalchemy.dialects.postgresql import JSONB

from data_ingestion.config import DbSettings

BRONZE_SCHEMA = "brnz"


def create_db_engine(settings: DbSettings | None = None) -> Engine:
    """Create a SQLAlchemy Engine from DbSettings.

    Parameters:
        settings: Database connection settings. Defaults to `DbSettings()` (env-driven) if omitted.

    Returns:
        A SQLAlchemy Engine configured to connect to the target Postgres database, whether local
        or externally hosted.
    """
    settings = settings or DbSettings()
    return create_engine(url=settings.sqlalchemy_url)


def bronze_table(name: str, schema: str = BRONZE_SCHEMA, metadata: MetaData | None = None) -> Table:
    """Build the SQLAlchemy Core Table definition shared by every bronze `*_raw` table.

    Every bronze table (`airport_raw`, `country_raw`, `continent_raw`, ...) follows the same
    column layout: an identity primary key, a JSONB payload, a data source label, and an insert
    timestamp. This factory avoids redeclaring that layout once per dataset.

    Parameters:
        name: Table name, e.g. "airport_raw".
        schema: Postgres schema the table lives in. Defaults to "brnz".
        metadata: MetaData to bind the table to. Defaults to a fresh MetaData() if omitted.

    Returns:
        A Table object matching the bronze table's actual DDL, suitable for use in Core insert
        statements.
    """
    metadata = metadata if metadata is not None else MetaData()
    return Table(
        name,
        metadata,
        Column(name="record_id", type_=BigInteger, primary_key=True),
        Column(name="payload", type_=JSONB, nullable=False),
        Column(name="data_source", type_=Text, nullable=False),
        Column(name="inserted_at", type_=TIMESTAMP(timezone=True), nullable=False, server_default=func.now()),
        schema=schema,
    )


def truncate_and_load(engine: Engine, table: Table, rows: Sequence[dict[str, Any]], source: str) -> int:
    """Truncate a bronze table and bulk-insert fresh rows, in a single transaction.

    Parameters:
        engine: SQLAlchemy Engine to execute against.
        table: The bronze Table to truncate and load, as built by `bronze_table()`.
        rows: The flattened entity dicts to store, one per bronze row. Each is wrapped as the
            `payload` of its own row.
        source: Value to store in the `data_source` column for every inserted row (e.g. "wikidata").

    Returns:
        The number of rows inserted.
    """
    qualified_name = f"{table.schema}.{table.name}" if table.schema else table.name

    with engine.begin() as connection:
        connection.execute(statement=text(text=f"TRUNCATE TABLE {qualified_name}"))

        if not rows:
            return 0

        connection.execute(
            statement=table.insert(),
            parameters=[{"payload": row, "data_source": source} for row in rows],
        )

    return len(rows)
