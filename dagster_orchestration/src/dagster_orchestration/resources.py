"""Dagster resources for database connections.

This module provides Dagster ConfigurableResource classes for SQLAlchemy
database engine creation with connection pooling.
"""

from dagster import ConfigurableResource
from sqlalchemy import Engine, create_engine


class DatabaseResource(ConfigurableResource):
    """SQLAlchemy database engine resource.

    Provides a database connection with connection pooling configured for
    production use. Pool settings match semantic_layer_server pattern.

    Attributes:
        host: Database hostname
        port: Database port
        user: Database user (service role)
        password: Database password
        database: Database name
    """

    host: str
    port: int
    user: str
    password: str
    database: str

    def create_engine(self) -> Engine:
        """Create SQLAlchemy engine with connection pooling.

        Connection pool configuration:
        - pool_size=5: maintain 5 open connections
        - max_overflow=10: allow up to 15 total connections under load
        - pool_pre_ping=True: validate connections before use
        - pool_recycle=3600: recycle connections after 1 hour

        Returns:
            Configured SQLAlchemy Engine instance
        """
        connection_string = f"postgresql://{self.user}:{self.password}@{self.host}:{self.port}/{self.database}"
        return create_engine(
            connection_string,
            pool_size=5,
            max_overflow=10,
            pool_pre_ping=True,
            pool_recycle=3600,
        )
