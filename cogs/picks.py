"""/picks - best/worst single-week game-pick leaderboard (active season).

In this league you pick which of a player's games counts each week. For a
started player who played 2+ games, picking their highest game is a "best pick"
and their lowest is a "worst pick". This ranks the top 3 single-week showings
across the season: the manager-weeks with the most worst picks and the most
best picks. Ties are broken by the earliest week.
"""

from __future__ import annotations

from nextcord import Embed, Interaction, slash_command
from nextcord.ext.commands import Bot, Cog

from sleeper import SleeperError
from sleeper.analysis import pick_week_performances

from ._common import EMBED_COLOR, GUILD_IDS


class Picks(Cog):
    def __init__(self, bot: Bot) -> None:
        self.bot = bot

    @slash_command(
        name="picks",
        description="Worst/best single-week game-pick showings (top 3 each, this season)",
        guild_ids=GUILD_IDS,
    )
    async def picks(self, inter: Interaction) -> None:
        await inter.response.defer()
        client = self.bot.sleeper
        try:
            week = client.get_current_week()
            teams = {t.roster_id: t for t in client.get_teams()}
            perfs = pick_week_performances(client, week)
        except SleeperError as exc:
            await inter.followup.send(f"Could not reach Sleeper: {exc}")
            return

        if not perfs or all(p.best == 0 and p.worst == 0 for p in perfs):
            await inter.followup.send("No multi-game picks to grade yet this season.")
            return

        # Top 3 by count, ties broken by earliest week (so sort key: -count, week).
        worst = sorted(perfs, key=lambda p: (-p.worst, p.week))[:3]
        best = sorted(perfs, key=lambda p: (-p.best, p.week))[:3]

        embed = Embed(title="\U0001f3af Weekly Game-Pick Leaderboard", color=EMBED_COLOR)
        embed.add_field(
            name="\U0001f4c9 Most worst picks in a week",
            value=self._lines(worst, teams, "worst"),
            inline=False,
        )
        embed.add_field(
            name="\U0001f4c8 Most best picks in a week",
            value=self._lines(best, teams, "best"),
            inline=False,
        )
        embed.set_footer(
            text="A pick is worst/best when the counted game was the player's lowest/highest "
            "that week (players with 2+ games only). Ties broken by earliest week."
        )
        await inter.followup.send(embed=embed)

    def _lines(self, perfs, teams, kind) -> str:
        rows = []
        for p in perfs:
            count = p.worst if kind == "worst" else p.best
            name = teams[p.roster_id].name if p.roster_id in teams else str(p.roster_id)
            rows.append(f"`{count}/{p.eligible}` **{name}** - week {p.week}")
        return "\n".join(rows) if rows else "None"


def setup(bot: Bot) -> None:
    bot.add_cog(Picks(bot))
