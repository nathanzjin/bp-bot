"""/player_profile - basic info and season fantasy production for a player.

Shows profile details (team, position, age, etc.) plus per-game fantasy points
(average, spread, and consistency) across the player's games this season.
Active season only, since Sleeper serves no historical NBA game stats.
"""

from __future__ import annotations

from nextcord import Embed, Interaction, slash_command, SlashOption
from nextcord.ext.commands import Bot, Cog

from sleeper import SleeperError
from sleeper.analysis import player_profile

from ._common import EMBED_COLOR, GUILD_IDS


class PlayerProfile(Cog):
    def __init__(self, bot: Bot) -> None:
        self.bot = bot

    @slash_command(
        name="player_profile",
        description="Profile info and season fantasy production for a player",
        guild_ids=GUILD_IDS,
    )
    async def player_profile(
        self,
        inter: Interaction,
        player: str = SlashOption(
            name="player", description="Player name, e.g. Jokic", autocomplete=True
        ),
    ) -> None:
        await inter.response.defer()
        client = self.bot.sleeper
        try:
            match = client.find_player(player)
            week = client.get_current_week()
        except SleeperError as exc:
            await inter.followup.send(f"Could not reach Sleeper: {exc}")
            return

        if match is None:
            await inter.followup.send(f"No player matched `{player}`. Check the spelling.")
            return
        player_id, name = match
        info = client.player_info(player_id)

        try:
            profile = player_profile(client, player_id, week)
        except SleeperError as exc:
            await inter.followup.send(f"Could not reach Sleeper: {exc}")
            return

        embed = Embed(title=f"\U0001f3c0 {name}", color=EMBED_COLOR)

        # Profile line.
        team = info.get("team") or "FA"
        pos = "/".join(info.get("fantasy_positions") or ([info["position"]] if info.get("position") else []))
        bits = [f"**{team}**"]
        if pos:
            bits.append(pos)
        if info.get("number") is not None:
            bits.append(f"#{info['number']}")
        embed.add_field(name="Team / Pos", value="  ".join(bits), inline=True)

        details = []
        if info.get("age") is not None:
            details.append(f"Age {info['age']}")
        h = _height(info.get("height"))
        if h:
            details.append(h)
        if info.get("weight"):
            details.append(f"{info['weight']} lb")
        if info.get("years_exp") is not None:
            details.append(f"{info['years_exp']} yr exp")
        if details:
            embed.add_field(name="Details", value="  ".join(details), inline=True)

        status = info.get("injury_status") or info.get("status")
        if status and status != "ACT":
            embed.add_field(name="Status", value=str(status), inline=True)

        # Fantasy production.
        if profile is None:
            embed.add_field(
                name="Fantasy (this season)",
                value="No games played yet this season.",
                inline=False,
            )
            await inter.followup.send(embed=embed)
            return

        fantasy = (
            f"`Games   {profile.games_played}`\n"
            f"`FP/game {profile.fp_avg}`\n"
            f"`Range   {profile.fp_min} - {profile.fp_max}`\n"
            f"`Std dev {profile.fp_stdev}  ({profile.fp_cv:.0%} CV)`"
        )
        embed.add_field(name="Fantasy / game (this season)", value=fantasy, inline=False)

        b = profile.box_avgs
        statline = (
            f"`{b['pts']} pts  {b['reb']} reb  {b['ast']} ast`\n"
            f"`{b['stl']} stl  {b['blk']} blk  {b['to']} to  {b['min']} min`"
        )
        embed.add_field(name="Box average", value=statline, inline=False)
        embed.set_footer(text="CV = consistency (lower is steadier)")
        await inter.followup.send(embed=embed)

    @player_profile.on_autocomplete("player")
    async def autocomplete_player(self, inter: Interaction, player: str) -> None:
        try:
            names = self.bot.sleeper.suggest_players(player or "")
        except Exception:
            names = []
        await inter.response.send_autocomplete(names)


def _height(raw) -> str | None:
    """Sleeper stores height in inches as a string; show it as ft-in."""
    try:
        inches = int(raw)
    except (TypeError, ValueError):
        return None
    return f"{inches // 12}'{inches % 12}\""


def setup(bot: Bot) -> None:
    bot.add_cog(PlayerProfile(bot))
