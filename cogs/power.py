"""/power - power rankings based on total points scored, not just record."""

from __future__ import annotations

from nextcord import Embed, Interaction, slash_command
from nextcord.ext.commands import Bot, Cog

from sleeper import SleeperError

from ._common import EMBED_COLOR, GUILD_IDS


class Power(Cog):
    def __init__(self, bot: Bot) -> None:
        self.bot = bot

    @slash_command(
        name="power",
        description="Power rankings by total points scored",
        guild_ids=GUILD_IDS,
    )
    async def power(self, inter: Interaction) -> None:
        await inter.response.defer()
        try:
            teams = self.bot.sleeper.get_teams()
        except SleeperError as exc:
            await inter.followup.send(f"Could not reach Sleeper: {exc}")
            return

        # Rank by total points for; show record and per-game average as context.
        teams.sort(key=lambda t: t.fpts, reverse=True)

        rows = ["`#   PF       PPG     Rec     Team`"]
        for i, t in enumerate(teams, start=1):
            gp = t.games_played or 1
            rows.append(
                "`{rank:<3} {pf:<8} {ppg:<7} {rec:<7} `{name}".format(
                    rank=f"{i:02d}",
                    pf=f"{t.fpts:.1f}",
                    ppg=f"{t.fpts / gp:.1f}",
                    rec=t.record,
                    name=_clip(t.name),
                )
            )

        embed = Embed(
            title="\U0001f4ca Power Rankings",
            description="\n".join(rows),
            color=EMBED_COLOR,
        )
        embed.set_footer(text="Ranked by total points scored (PF)")
        await inter.followup.send(embed=embed)


def _clip(name: str, width: int = 18) -> str:
    return name if len(name) <= width else name[: width - 1] + "\u2026"


def setup(bot: Bot) -> None:
    bot.add_cog(Power(bot))
