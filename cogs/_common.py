"""Shared helpers for command cogs."""

from __future__ import annotations

import os

EMBED_COLOR = 0xEB3434

# nextcord's @slash_command needs guild_ids at decoration (import) time, so we
# read it here from the environment rather than from the bot instance. An empty
# value registers commands globally.
_gid = os.getenv("DISCORD_GUILD_ID")
GUILD_IDS: list[int] | None = [int(_gid)] if _gid else None


def code_row(*parts: str) -> str:
    """Join cells into a monospace table row for embed fields."""
    return "".join(parts)
