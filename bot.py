"""BP-BOT: a Discord bot for a Sleeper fantasy basketball league.

Loads config from .env, builds a shared Sleeper client, and registers every
cog in the cogs/ directory.
"""

import os

import nextcord
from dotenv import load_dotenv
from nextcord.ext.commands import Bot

from sleeper import SleeperClient

load_dotenv()

BOT_TOKEN = os.getenv("DISCORD_TOKEN")
LEAGUE_ID = os.getenv("SLEEPER_LEAGUE_ID")
# DISCORD_GUILD_ID may be a single id or a comma-separated list of servers
# (e.g. a test server and the league server). Empty = register globally.
GUILD_IDS = [int(p) for p in (os.getenv("DISCORD_GUILD_ID") or "").split(",") if p.strip()]

if not BOT_TOKEN:
    raise SystemExit("DISCORD_TOKEN is not set. Copy .env.example to .env and fill it in.")
if not LEAGUE_ID:
    raise SystemExit("SLEEPER_LEAGUE_ID is not set. Copy .env.example to .env and fill it in.")

intents = nextcord.Intents.default()
bot = Bot(intents=intents)

# Shared, cached Sleeper client used by all cogs.
bot.sleeper = SleeperClient(league_id=LEAGUE_ID)
# Guild IDs for fast, per-server slash command registration (empty = global).
bot.guild_ids = GUILD_IDS


@bot.event
async def on_ready():
    print(f"Logged in as {bot.user} (id: {bot.user.id})")
    print(f"Serving Sleeper league {LEAGUE_ID}")
    # Push slash commands to Discord. Guild-scoped commands (when DISCORD_GUILD_ID
    # is set) appear instantly; global commands can take up to an hour.
    try:
        if bot.guild_ids:
            for gid in bot.guild_ids:
                await bot.sync_application_commands(guild_id=gid)
            print(f"Slash commands synced to guilds: {bot.guild_ids}")
        else:
            await bot.sync_application_commands()
            print("Slash commands synced globally")
    except Exception as exc:  # noqa: BLE001 - log and keep running
        print(f"Command sync failed: {exc}")
    print("------------------------")


def _load_cogs() -> None:
    cogs_dir = os.path.join(os.path.dirname(__file__), "cogs")
    for filename in os.listdir(cogs_dir):
        if filename.endswith(".py") and not filename.startswith("_"):
            bot.load_extension(f"cogs.{filename[:-3]}")


_load_cogs()
bot.run(BOT_TOKEN)
