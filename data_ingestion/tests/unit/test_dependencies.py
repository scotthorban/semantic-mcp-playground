"""Smoke tests that verify new third-party dependencies are importable and wired up correctly."""


def test_new_dependencies_are_importable() -> None:
    """New runtime dependencies required for the Wikidata fetchers should import without error."""
    import psycopg  # noqa: PLC0415
    import pydantic  # noqa: PLC0415
    import pydantic_settings  # noqa: PLC0415
    import requests  # noqa: PLC0415
    import sqlalchemy  # noqa: PLC0415
    import tenacity  # noqa: PLC0415

    assert isinstance(sqlalchemy.__version__, str)
    assert isinstance(psycopg.__version__, str)
    assert isinstance(pydantic.__version__, str)
    assert pydantic_settings.__name__ == "pydantic_settings"
    assert requests.__name__ == "requests"
    assert tenacity.__name__ == "tenacity"
