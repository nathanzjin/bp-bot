"""/efficiency - lineup efficiency leaderboard (points scored vs. potential).

This is Sleeper's "manager rating": how much of your possible points you
actually captured with your starting lineup. efficiency = fpts / ppts.

Note: this measures lineup/bench decisions, not game-picking (the API does not
expose which NBA game a player was locked into). The injury-default quirk can
also inflate a team's potential points, so treat a single week with caution;
the season total smooths that out.
"""

from __future__ import annotations

from nextcord import Embed, Interaction, slash_command
from nextcord.ext.commands import Bot, Cog

from sleeper import SleeperError

from ._common import EMBED_COLOR, GUILD_IDS


class Efficiency(Cog):
    def __init__(self, bot: Bot) -> None:
        self.bot = bot

    @slash_command(
        name="efficiency",
        description="Lineup efficiency: points scored vs. potential (manager rating)",
        guild_ids=GUILD_IDS,
    )
    async def efficiency(self, inter: Interaction) -> None:
        await inter.response.defer()
        try:
            teams = self.bot.sleeper.get_teams()
        except SleeperError as exc:
            await inter.followup.send(f"Could not reach Sleeper: {exc}")
            return

        # efficiency = fpts / ppts; skip teams with no potential points yet.
        ranked = []
        for t in teams:
            if t.ppts <= 0:
                continue
            eff = t.fpts / t.ppts
            ranked.append((eff, t))
        ranked.sort(key=lambda x: x[0], reverse=True)

        if not ranked:
            await inter.followup.send("No scoring data yet this season.")
            return

        rows = ["`#   Eff    Scored   Max      Team`"]
        for i, (eff, t) in enumerate(ranked, start=1):
            rows.append(
                "`{rank:<3} {eff:<6.1%} {sc:<8} {mx:<8} `{name}".format(
                    rank=f"{i:02d}",
                    eff=eff,
                    sc=f"{t.fpts:.0f}",
                    mx=f"{t.ppts:.0f}",
                    name=_clip(t.name),
                )
            )

        embed = Embed(
            title="\U0001f3af Lineup Efficiency",
            description="\n".join(rows),
            color=EMBED_COLOR,
        )
        embed.set_footer(
            text="Eff = points scored / max possible. Lineup decisions only, not game-picking."
        )
        await inter.followup.send(embed=embed)


def _clip(name: str, width: int = 18) -> str:
    return name if len(name) <= width else name[: width - 1] + "\u2026"


def setup(bot: Bot) -> None:
    bot.add_cog(Efficiency(bot))
