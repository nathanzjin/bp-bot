"""Shared helpers for command cogs."""

from __future__ import annotations

import os

EMBED_COLOR = 0xEB3434

# nextcord's @slash_command needs guild_ids at decoration (import) time, so we
# read it here from the environment rather than from the bot instance.
# DISCORD_GUILD_ID may be a single id or a comma-separated list (e.g. a test
# server and the league server). Empty registers commands globally.
def _parse_guild_ids(raw: str | None) -> list[int] | None:
    if not raw:
        return None
    ids = [int(part) for part in raw.split(",") if part.strip()]
    return ids or None


GUILD_IDS: list[int] | None = _parse_guild_ids(os.getenv("DISCORD_GUILD_ID"))


def code_row(*parts: str) -> str:
    """Join cells into a monospace table row for embed fields."""
    return "".join(parts)
