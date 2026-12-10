"""Entry point for running the semantic_layer_server as a module.

This module allows the server to be started using:
    python -m semantic_layer
or
    python -m semantic_layer.server

Both commands invoke the FastMCP server with startup validation and signal handlers.
"""

from semantic_layer.server import main

if __name__ == "__main__":
    main()
