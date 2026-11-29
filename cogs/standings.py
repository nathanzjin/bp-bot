"""/standings - fantasy league standings sorted by record."""

from __future__ import annotations

from nextcord import Embed, Interaction, slash_command
from nextcord.ext.commands import Bot, Cog

from sleeper import SleeperError

from ._common import EMBED_COLOR, GUILD_IDS


class Standings(Cog):
    def __init__(self, bot: Bot) -> None:
        self.bot = bot

    @slash_command(
        name="standings",
        description="Current fantasy league standings",
        guild_ids=GUILD_IDS,
    )
    async def standings(self, inter: Interaction) -> None:
        await inter.response.defer()
        try:
            teams = self.bot.sleeper.get_teams()
            league = self.bot.sleeper.get_league()
        except SleeperError as exc:
            await inter.followup.send(f"Could not reach Sleeper: {exc}")
            return

        # Sort by win%, then points for as the tiebreaker.
        teams.sort(key=lambda t: (t.win_pct, t.fpts), reverse=True)

        rows = ["`#   Record    PF       Team`"]
        for i, t in enumerate(teams, start=1):
            rows.append(
                "`{rank:<3} {rec:<9} {pf:<8} `{name}".format(
                    rank=f"{i:02d}",
                    rec=t.record,
                    pf=f"{t.fpts:.1f}",
                    name=_clip(t.name),
                )
            )

        embed = Embed(
            title=f"\U0001f3c0 {league.get('name', 'League')} - Standings",
            description="\n".join(rows),
            color=EMBED_COLOR,
        )
        embed.set_footer(text="Sorted by record, then points for")
        await inter.followup.send(embed=embed)


def _clip(name: str, width: int = 20) -> str:
    return name if len(name) <= width else name[: width - 1] + "\u2026"


def setup(bot: Bot) -> None:
    bot.add_cog(Standings(bot))
