"""Campaign Studio MCP server (stdio transport).

stdout carries the MCP protocol, so nothing here may print to it.
All logging goes to stderr.
"""

import logging
import sys

from mcp.server.fastmcp import FastMCP

logger = logging.getLogger("campaign_studio")

mcp = FastMCP("campaign-studio")


def configure_logging() -> None:
    """Send log messages to stderr, keeping stdout free for the protocol."""
    logging.basicConfig(
        stream=sys.stderr,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        force=True,
    )


def main() -> None:
    """Start the server and block until the client disconnects."""
    configure_logging()
    logger.info("Starting Campaign Studio MCP server")
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
