"""/h2h - all-time head-to-head history between two managers.

Covers every season of the league (the league grew from 8 to 10 teams), keyed
on Sleeper owner id so managers are tracked across seasons even when their
team name changes.

Scores come from the GraphQL matchup_legs_raw source, which reflects the picks
that actually count, so both the win/loss record and the point totals are
accurate.
"""

from __future__ import annotations

from nextcord import Embed, Interaction, slash_command, SlashOption
from nextcord.ext.commands import Bot, Cog

from sleeper import SleeperError
from sleeper.analysis import all_time_head_to_head

from ._common import EMBED_COLOR, GUILD_IDS


class H2H(Cog):
    def __init__(self, bot: Bot) -> None:
        self.bot = bot

    @slash_command(
        name="h2h",
        description="All-time head-to-head record between two managers",
        guild_ids=GUILD_IDS,
    )
    async def h2h(
        self,
        inter: Interaction,
        manager_a: str = SlashOption(
            name="manager_a", description="First team (name or part of it)", autocomplete=True
        ),
        manager_b: str = SlashOption(
            name="manager_b", description="Second team (name or part of it)", autocomplete=True
        ),
    ) -> None:
        await inter.response.defer()
        client = self.bot.sleeper
        try:
            managers = client.get_current_managers()  # owner_id -> current label
            aliases = client.get_manager_aliases()  # owner_id -> all names used
        except SleeperError as exc:
            await inter.followup.send(f"Could not reach Sleeper: {exc}")
            return

        owner_a = _match(aliases, manager_a)
        owner_b = _match(aliases, manager_b)
        if owner_a is None:
            await inter.followup.send(f"No team matched `{manager_a}`.")
            return
        if owner_b is None:
            await inter.followup.send(f"No team matched `{manager_b}`.")
            return
        if owner_a == owner_b:
            await inter.followup.send("Pick two different teams.")
            return

        name_a = _label(managers, aliases, owner_a)
        name_b = _label(managers, aliases, owner_b)

        try:
            h2h = all_time_head_to_head(client, owner_a, owner_b)
        except SleeperError as exc:
            await inter.followup.send(f"Could not reach Sleeper: {exc}")
            return

        if not h2h.meetings:
            embed = Embed(
                title=f"\u2694\ufe0f {name_a} vs {name_b}",
                description="These two have never played each other.",
                color=EMBED_COLOR,
            )
            await inter.followup.send(embed=embed)
            return

        # Headline: all-time series record.
        series = f"**All-time series:** {name_a} {h2h.a_wins} - {h2h.b_wins} {name_b}"
        if h2h.ties:
            series += f" ({h2h.ties} tie{'s' if h2h.ties != 1 else ''})"
        meetings_line = (
            f"{h2h.total_meetings} meeting{'s' if h2h.total_meetings != 1 else ''}"
        )
        points_line = (
            f"Total points: {h2h.a_total_points:.1f} vs "
            f"{h2h.b_total_points:.1f}"
        )

        # Per-meeting breakdown grouped by season.
        lines = ["`Season  Wk  {a:<8} {b:<8} `".format(a=_short(name_a), b=_short(name_b))]
        for m in h2h.meetings:
            mark = "W" if m.a_won else ("T" if m.tied else "L")
            lines.append(
                "`{season:<7} {wk:<3} {a:<8} {b:<8} {res}`".format(
                    season=m.season,
                    wk=m.week,
                    a=f"{m.a_points:.1f}",
                    b=f"{m.b_points:.1f}",
                    res=mark,
                )
            )

        embed = Embed(
            title=f"\u2694\ufe0f {name_a} vs {name_b}",
            description="\n".join([series, meetings_line, points_line, "", *lines]),
            color=EMBED_COLOR,
        )
        await inter.followup.send(embed=embed)

    @h2h.on_autocomplete("manager_a")
    async def autocomplete_manager_a(self, inter: Interaction, manager_a: str) -> None:
        await self._suggest(inter, manager_a)

    @h2h.on_autocomplete("manager_b")
    async def autocomplete_manager_b(self, inter: Interaction, manager_b: str) -> None:
        await self._suggest(inter, manager_b)

    async def _suggest(self, inter: Interaction, query: str) -> None:
        try:
            names = self.bot.sleeper.suggest_managers(query or "")
        except Exception:
            names = []
        await inter.response.send_autocomplete(names)


def _match(aliases: dict[str, set[str]], query: str) -> str | None:
    """Return the owner_id whose any alias matches query, or None.

    Aliases include the Sleeper display name and every past team name. Tries
    exact, then prefix, then substring (case-insensitive), each stage across
    all owners before loosening, so a precise match wins over a loose one.
    """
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


def _label(managers: dict[str, str], aliases: dict[str, set[str]], owner_id: str) -> str:
    """Best display label: current team name, else any known alias."""
    if owner_id in managers:
        return managers[owner_id]
    names = aliases.get(owner_id)
    return next(iter(names)) if names else owner_id


def _short(name: str, width: int = 8) -> str:
    return name if len(name) <= width else name[:width]


def setup(bot: Bot) -> None:
    bot.add_cog(H2H(bot))
