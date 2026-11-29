"""/luck - how lucky each team's record is vs. its scoring.

Compares each team's actual win% to its "all-play" win% (how it would do if it
played every other team every week). A team winning more than its scoring
deserves is lucky; one losing despite strong scores is unlucky.
"""

from __future__ import annotations

from nextcord import Embed, Interaction, slash_command
from nextcord.ext.commands import Bot, Cog

from sleeper import SleeperError
from sleeper.analysis import all_play_records, load_season

from ._common import EMBED_COLOR, GUILD_IDS


class Luck(Cog):
    def __init__(self, bot: Bot) -> None:
        self.bot = bot

    @slash_command(
        name="luck",
        description="Luck analysis: actual record vs. all-play record",
        guild_ids=GUILD_IDS,
    )
    async def luck(self, inter: Interaction) -> None:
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

        all_play = all_play_records(season)

        # Luck score = actual win% - all-play win%. Positive = lucky.
        ranked = []
        for rid, team in teams.items():
            ap = all_play.get(rid)
            if ap is None:
                continue
            luck = team.win_pct - ap.win_pct
            ranked.append((luck, team, ap))
        ranked.sort(key=lambda x: x[0], reverse=True)

        rows = ["`Rec    Act%   AllPlay%  Luck   Team`"]
        for luck, team, ap in ranked:
            rows.append(
                "`{rec:<6} {act:<6} {ap:<9} {luck:<+6.0%}`{name}".format(
                    rec=team.record,
                    act=f"{team.win_pct:.0%}",
                    ap=f"{ap.win_pct:.0%}",
                    luck=luck,
                    name=_clip(team.name),
                )
            )

        embed = Embed(
            title="\U0001f340 Luck Analysis",
            description="\n".join(rows),
            color=EMBED_COLOR,
        )
        embed.set_footer(
            text=f"Through week {season.weeks[-1]} - positive luck = winning more than scoring deserves"
        )
        await inter.followup.send(embed=embed)


def _clip(name: str, width: int = 16) -> str:
    return name if len(name) <= width else name[: width - 1] + "\u2026"


def setup(bot: Bot) -> None:
    bot.add_cog(Luck(bot))
