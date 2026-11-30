"""/player_efficiency - season picked-game tracking for one player and one manager.

For the active season, shows how many fantasy points a manager got from a
player (the game that actually counted each week) versus the most they could
have gotten (the player's best game that week).

Only the active season is supported: Sleeper does not serve historical NBA
per-game box scores, so this cannot be computed for past seasons.
"""

from __future__ import annotations

from nextcord import Embed, Interaction, slash_command, SlashOption
from nextcord.ext.commands import Bot, Cog

from sleeper import SleeperError
from sleeper.analysis import player_report

from ._common import EMBED_COLOR, GUILD_IDS


class PlayerEfficiency(Cog):
    def __init__(self, bot: Bot) -> None:
        self.bot = bot

    @slash_command(
        name="player_efficiency",
        description="Points a manager got from a player vs. the max possible (this season)",
        guild_ids=GUILD_IDS,
    )
    async def player_efficiency(
        self,
        inter: Interaction,
        player: str = SlashOption(
            name="player", description="Player name, e.g. Jokic", autocomplete=True
        ),
        manager: str = SlashOption(
            name="manager", description="Team name or Sleeper name", autocomplete=True
        ),
    ) -> None:
        await inter.response.defer()
        client = self.bot.sleeper
        try:
            match = client.find_player(player)
            aliases = client.get_manager_aliases()
            managers = client.get_current_managers()
            week = client.get_current_week()
        except SleeperError as exc:
            await inter.followup.send(f"Could not reach Sleeper: {exc}")
            return

        if match is None:
            await inter.followup.send(f"No player matched `{player}`. Check the spelling.")
            return
        player_id, player_name = match

        owner_id = _match_manager(aliases, manager)
        if owner_id is None:
            await inter.followup.send(f"No team matched `{manager}`.")
            return
        manager_label = managers.get(owner_id) or _first_alias(aliases, owner_id)

        try:
            report = player_report(client, player_id, owner_id, week)
        except SleeperError as exc:
            await inter.followup.send(f"Could not reach Sleeper: {exc}")
            return

        # Safeguard cases.
        if report.status == "not_rostered":
            msg = f"**{player_name}** was never on {manager_label}'s roster this season."
            if report.rostered_by:
                who = ", ".join(report.rostered_by)
                msg += f"\nRostered by: {who}."
            await inter.followup.send(msg)
            return

        if report.status == "benched":
            await inter.followup.send(
                f"{manager_label} had **{player_name}** rostered but never started him, "
                f"so he produced 0 counted points this season."
            )
            return

        # status == 'started'
        embed = Embed(
            title=f"\U0001f3c0 {player_name} \u2014 {manager_label}",
            color=EMBED_COLOR,
        )
        embed.add_field(name="Weeks started", value=str(report.weeks_started), inline=True)
        embed.add_field(name="Points from him", value=f"{report.total_got:.1f}", inline=True)
        embed.add_field(name="Max possible", value=f"{report.total_best:.1f}", inline=True)
        embed.add_field(name="Captured", value=f"{report.capture_pct:.0%}", inline=True)

        rows = ["`Wk   Got     Best    Gms`"]
        for w in report.weeks:
            star = "*" if w.picked_best else " "
            rows.append(
                "`{wk:<4} {got:<7} {best:<7} {g}{star}`".format(
                    wk=w.week,
                    got=f"{w.got:.1f}",
                    best=f"{w.best:.1f}",
                    g=w.games_played,
                    star=star,
                )
            )
        embed.add_field(name="By week", value="\n".join(rows), inline=False)
        embed.set_footer(text="* = the game that counted was his best that week")
        await inter.followup.send(embed=embed)

    @player_efficiency.on_autocomplete("player")
    async def autocomplete_player(self, inter: Interaction, player: str) -> None:
        try:
            names = self.bot.sleeper.suggest_players(player or "")
        except Exception:
            names = []
        await inter.response.send_autocomplete(names)

    @player_efficiency.on_autocomplete("manager")
    async def autocomplete_manager(self, inter: Interaction, manager: str) -> None:
        try:
            names = self.bot.sleeper.suggest_managers(manager or "")
        except Exception:
            names = []
        await inter.response.send_autocomplete(names)


def _match_manager(aliases: dict[str, set[str]], query: str) -> str | None:
    q = query.strip().lower()
    if not q:
        return None
    for pred in (
        lambda s: s == q,
        lambda s: s.startswith(q),
        lambda s: q in s,
    ):
        for owner_id, names in aliases.items():
            if any(pred(n.lower()) for n in names):
                return owner_id
    return None


def _first_alias(aliases: dict[str, set[str]], owner_id: str) -> str:
    names = aliases.get(owner_id)
    return next(iter(names)) if names else owner_id


def setup(bot: Bot) -> None:
    bot.add_cog(PlayerEfficiency(bot))
