"""/power_ranking - composite strength ranking (schedule-independent).

Ranks teams by a composite rating: the sum of three standardized (z-score)
factors across the league - all-play win %, average weekly points, and
consistency (lower variance is better). Record and lineup efficiency are
excluded on purpose (schedule luck and manager decisions, not team strength).
Active season only.
"""

from __future__ import annotations

from nextcord import Embed, Interaction, slash_command
from nextcord.ext.commands import Bot, Cog

from sleeper import SleeperError
from sleeper.analysis import load_season, power_rating

from ._common import EMBED_COLOR, GUILD_IDS


class Power(Cog):
    def __init__(self, bot: Bot) -> None:
        self.bot = bot

    @slash_command(
        name="power_ranking",
        description="Composite strength ranking (all-play, scoring, consistency)",
        guild_ids=GUILD_IDS,
    )
    async def power_ranking(self, inter: Interaction) -> None:
        await inter.response.defer()
        client = self.bot.sleeper
        try:
            week = client.get_current_week()
            teams = {t.roster_id: t for t in client.get_teams()}
            season = load_season(client, week)
        except SleeperError as exc:
            await inter.followup.send(f"Could not reach Sleeper: {exc}")
            return

        if not season.weeks:
            await inter.followup.send("No scored weeks yet this season.")
            return

        ratings = power_rating(season)
        ordered = sorted(ratings.values(), key=lambda r: r.rating, reverse=True)

        # Header: Form = recent (last-3) all-play, Seas = season all-play.
        rows = ["`#   Rtg    Form  Seas  AvgFP`"]
        for i, r in enumerate(ordered, start=1):
            name = teams[r.roster_id].name if r.roster_id in teams else str(r.roster_id)
            rows.append(
                "`{rank:<3} {rtg:<+6.2f} {form:<5} {seas:<5} {avg:<6}`{name}".format(
                    rank=f"{i:02d}",
                    rtg=r.rating,
                    form=f"{r.recent_allplay:.0%}",
                    seas=f"{r.season_allplay:.0%}",
                    avg=f"{r.avg_fp:.1f}",
                    name=_clip(name),
                )
            )

        embed = Embed(
            title="\U0001f4ca Power Ranking",
            description="\n".join(rows),
            color=EMBED_COLOR,
        )
        embed.set_footer(
            text="Rtg: 45% recent form + 35% season all-play + 20% scoring. Record excluded."
        )
        await inter.followup.send(embed=embed)


def _clip(name: str, width: int = 18) -> str:
    return name if len(name) <= width else name[: width - 1] + "\u2026"


def setup(bot: Bot) -> None:
    bot.add_cog(Power(bot))
