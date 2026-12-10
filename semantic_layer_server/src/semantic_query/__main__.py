"""Entry point for running the semantic_layer_server as a module.

This module allows the server to be started using:
    python -m semantic_query
or
    python -m semantic_query.server

Both commands invoke the FastMCP server with startup validation and signal handlers.
"""

from semantic_query.server import main

if __name__ == "__main__":
    main()
