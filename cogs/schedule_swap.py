"""/schedule_swap - how every team would do on one manager's schedule.

Replays the active season giving every team its own weekly scores but the
opponents the chosen manager actually faced. Reveals how much a manager's
record is driven by schedule luck versus their own scoring.
"""

from __future__ import annotations

from nextcord import Embed, Interaction, slash_command, SlashOption
from nextcord.ext.commands import Bot, Cog

from sleeper import SleeperError
from sleeper.analysis import load_season, schedule_swap

from ._common import EMBED_COLOR, GUILD_IDS


class ScheduleSwap(Cog):
    def __init__(self, bot: Bot) -> None:
        self.bot = bot

    @slash_command(
        name="schedule_swap",
        description="How every team would do on a chosen manager's schedule (this season)",
        guild_ids=GUILD_IDS,
    )
    async def schedule_swap(
        self,
        inter: Interaction,
        manager: str = SlashOption(
            name="manager", description="Whose schedule to apply", autocomplete=True
        ),
    ) -> None:
        await inter.response.defer()
        client = self.bot.sleeper
        try:
            aliases = client.get_manager_aliases()
            managers = client.get_current_managers()  # owner_id -> current label
            week = client.get_current_week()
            teams = client.get_teams()
        except SleeperError as exc:
            await inter.followup.send(f"Could not reach Sleeper: {exc}")
            return

        owner_id = _match(aliases, manager)
        if owner_id is None:
            await inter.followup.send(f"No team matched `{manager}`.")
            return

        # Map owner -> current-season roster id and label.
        team_by_owner = {t.owner_id: t for t in teams}
        ref_team = team_by_owner.get(owner_id)
        if ref_team is None:
            await inter.followup.send(
                f"{managers.get(owner_id, manager)} is not in the active season."
            )
            return

        try:
            season = load_season(client, week)
        except SleeperError as exc:
            await inter.followup.send(f"Could not reach Sleeper: {exc}")
            return
        if not season.weeks:
            await inter.followup.send("No scored weeks yet this season.")
            return

        swapped = schedule_swap(season, ref_team.roster_id)

        # Sort by swapped win%, then fewer losses.
        ordered = sorted(
            teams,
            key=lambda t: (
                swapped[t.roster_id].win_pct if t.roster_id in swapped else -1,
                -(swapped[t.roster_id].losses if t.roster_id in swapped else 99),
            ),
            reverse=True,
        )

        rows = ["`Swapped  Actual   Team`"]
        for t in ordered:
            sw = swapped.get(t.roster_id)
            if sw is None:
                continue
            marker = " *" if t.roster_id == ref_team.roster_id else ""
            rows.append(
                "`{swap:<8} {act:<8} `{name}{marker}".format(
                    swap=sw.record,
                    act=t.record,
                    name=_clip(t.name),
                    marker=marker,
                )
            )

        embed = Embed(
            title=f"\U0001f504 If every team played {ref_team.name}'s schedule",
            description="\n".join(rows),
            color=EMBED_COLOR,
        )
        embed.set_footer(text="* = schedule owner. Each team keeps its own weekly scores.")
        await inter.followup.send(embed=embed)

    @schedule_swap.on_autocomplete("manager")
    async def autocomplete_manager(self, inter: Interaction, manager: str) -> None:
        try:
            names = self.bot.sleeper.suggest_managers(manager or "")
        except Exception:
            names = []
        await inter.response.send_autocomplete(names)


def _match(aliases: dict[str, set[str]], query: str) -> str | None:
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


def _clip(name: str, width: int = 22) -> str:
    return name if len(name) <= width else name[: width - 1] + "\u2026"


def setup(bot: Bot) -> None:
    bot.add_cog(ScheduleSwap(bot))
