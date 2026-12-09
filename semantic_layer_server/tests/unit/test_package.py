"""Basic package structure tests."""

import mcp


def test_package_imports():
    """Test that the mcp package can be imported."""
    assert mcp is not None
    assert hasattr(mcp, "__doc__")
