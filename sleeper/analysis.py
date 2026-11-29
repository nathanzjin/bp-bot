"""Season-long analysis derived from weekly matchup data.

All of this is computed from the matchups endpoint, which is reliable for the
league's game-pick format because scoring is based on points actually
accumulated. None of it depends on which real NBA game a manager picked (the
API does not expose that).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .client import SleeperClient


@dataclass
class WeekResult:
    """One roster's outcome in one week's head-to-head matchup."""

    week: int
    roster_id: int
    points: float
    opponent_roster_id: int | None
    opponent_points: float | None

    @property
    def won(self) -> bool:
        return self.opponent_points is not None and self.points > self.opponent_points

    @property
    def lost(self) -> bool:
        return self.opponent_points is not None and self.points < self.opponent_points

    @property
    def tied(self) -> bool:
        return self.opponent_points is not None and self.points == self.opponent_points


@dataclass
class SeasonData:
    """All weekly results through a given week, grouped for easy analysis."""

    weeks: list[int]
    # roster_id -> list of WeekResult (one per completed week)
    by_roster: dict[int, list[WeekResult]] = field(default_factory=dict)

    def rosters(self) -> list[int]:
        return sorted(self.by_roster.keys())

    def results_for(self, roster_id: int) -> list[WeekResult]:
        return self.by_roster.get(roster_id, [])


def load_season(client: SleeperClient, through_week: int) -> SeasonData:
    """Pull every week up to (and including) through_week and pair rosters.

    A week is only included if its matchups have been scored (non-zero
    total points somewhere, which skips future/empty weeks gracefully).
    """
    data = SeasonData(weeks=[])
    for week in range(1, through_week + 1):
        entries = client.get_matchups(week)
        if not entries:
            continue

        # Skip weeks with no scoring yet (future weeks return zeroed entries).
        if all((e.get("points") or 0) == 0 for e in entries):
            continue

        # Group the two rosters sharing a matchup_id.
        by_matchup: dict[int, list[dict]] = {}
        for e in entries:
            mid = e.get("matchup_id")
            if mid is None:
                continue
            by_matchup.setdefault(mid, []).append(e)

        data.weeks.append(week)
        for pair in by_matchup.values():
            if len(pair) == 2:
                a, b = pair
                _add(data, week, a, b)
                _add(data, week, b, a)
            else:
                # Bye or malformed: record the score with no opponent.
                for solo in pair:
                    _add_solo(data, week, solo)
    return data


def _add(data: SeasonData, week: int, me: dict, opp: dict) -> None:
    data.by_roster.setdefault(me["roster_id"], []).append(
        WeekResult(
            week=week,
            roster_id=me["roster_id"],
            points=float(me.get("points") or 0),
            opponent_roster_id=opp["roster_id"],
            opponent_points=float(opp.get("points") or 0),
        )
    )


def _add_solo(data: SeasonData, week: int, me: dict) -> None:
    data.by_roster.setdefault(me["roster_id"], []).append(
        WeekResult(
            week=week,
            roster_id=me["roster_id"],
            points=float(me.get("points") or 0),
            opponent_roster_id=None,
            opponent_points=None,
        )
    )


@dataclass
class AllPlayRecord:
    """Record if each team had played every other team every week."""

    roster_id: int
    wins: int
    losses: int
    ties: int

    @property
    def total(self) -> int:
        return self.wins + self.losses + self.ties

    @property
    def win_pct(self) -> float:
        if self.total == 0:
            return 0.0
        return (self.wins + 0.5 * self.ties) / self.total


def all_play_records(data: SeasonData) -> dict[int, AllPlayRecord]:
    """For each week, score every roster against every other roster.

    This yields a schedule-independent record: how a team would have done
    against the whole league, not just its scheduled opponent. The gap
    between all-play win% and actual win% is the basis of luck analysis.
    """
    records: dict[int, AllPlayRecord] = {
        rid: AllPlayRecord(rid, 0, 0, 0) for rid in data.rosters()
    }

    # Gather each week's (roster_id, points) across the league.
    weekly_scores: dict[int, list[tuple[int, float]]] = {}
    for rid, results in data.by_roster.items():
        for res in results:
            weekly_scores.setdefault(res.week, []).append((rid, res.points))

    for scores in weekly_scores.values():
        for rid, pts in scores:
            for other_rid, other_pts in scores:
                if other_rid == rid:
                    continue
                if pts > other_pts:
                    records[rid].wins += 1
                elif pts < other_pts:
                    records[rid].losses += 1
                else:
                    records[rid].ties += 1
    return records


@dataclass
class HeadToHead:
    """Aggregated history between two specific rosters."""

    roster_a: int
    roster_b: int
    a_wins: int = 0
    b_wins: int = 0
    ties: int = 0
    a_total_points: float = 0.0
    b_total_points: float = 0.0
    meetings: list[tuple[int, float, float]] = field(default_factory=list)  # (week, a_pts, b_pts)


def head_to_head(data: SeasonData, roster_a: int, roster_b: int) -> HeadToHead:
    """Every scheduled meeting between two rosters this season."""
    h2h = HeadToHead(roster_a, roster_b)
    for res in data.results_for(roster_a):
        if res.opponent_roster_id != roster_b:
            continue
        a_pts = res.points
        b_pts = res.opponent_points or 0.0
        h2h.meetings.append((res.week, a_pts, b_pts))
        h2h.a_total_points += a_pts
        h2h.b_total_points += b_pts
        if a_pts > b_pts:
            h2h.a_wins += 1
        elif a_pts < b_pts:
            h2h.b_wins += 1
        else:
            h2h.ties += 1
    h2h.meetings.sort()
    return h2h


@dataclass
class AllTimeMeeting:
    """A single head-to-head meeting, labelled by season and week."""

    season: str
    week: int
    a_points: float
    b_points: float

    @property
    def a_won(self) -> bool:
        return self.a_points > self.b_points

    @property
    def tied(self) -> bool:
        return self.a_points == self.b_points


@dataclass
class AllTimeH2H:
    """Aggregated history between two owners across every league season.

    Win/loss is the trustworthy figure (it is what the league records). Points
    are kept for context but can be distorted by the game-pick format's
    injury-default behaviour, so they are reported as secondary.
    """

    owner_a: str
    owner_b: str
    a_wins: int = 0
    b_wins: int = 0
    ties: int = 0
    a_total_points: float = 0.0
    b_total_points: float = 0.0
    meetings: list[AllTimeMeeting] = field(default_factory=list)

    @property
    def total_meetings(self) -> int:
        return len(self.meetings)


def all_time_head_to_head(
    client: SleeperClient, owner_a: str, owner_b: str, max_week: int = 25
) -> AllTimeH2H:
    """Walk every season of the league and tally meetings between two owners.

    Owners are identified by Sleeper user id (owner_id), which is stable even
    as roster ids and team names change season to season and as the league
    grew from 8 to 10 teams.
    """
    result = AllTimeH2H(owner_a, owner_b)

    for league in client.get_season_chain():
        league_id = league["league_id"]
        season = league.get("season", "?")
        owner_by_roster = client.get_roster_owner_map(league_id)

        # Find this season's roster ids for the two owners (if both played).
        roster_a = _roster_for_owner(owner_by_roster, owner_a)
        roster_b = _roster_for_owner(owner_by_roster, owner_b)
        if roster_a is None or roster_b is None:
            continue  # at least one of them was not in this season

        empty_streak = 0
        for week in range(1, max_week + 1):
            entries = client.get_matchups_for_league(league_id, week)
            scored = bool(entries) and any((e.get("points") or 0) != 0 for e in entries)
            if not scored:
                # Stop scanning a season after several consecutive unscored
                # weeks (we've run past the end of that season's data).
                empty_streak += 1
                if empty_streak >= 3:
                    break
                continue
            empty_streak = 0

            by_matchup: dict[int, dict[int, dict]] = {}
            for e in entries:
                mid = e.get("matchup_id")
                if mid is None:
                    continue
                by_matchup.setdefault(mid, {})[e["roster_id"]] = e

            for pair in by_matchup.values():
                if roster_a in pair and roster_b in pair:
                    a_pts = float(pair[roster_a].get("points") or 0)
                    b_pts = float(pair[roster_b].get("points") or 0)
                    result.meetings.append(
                        AllTimeMeeting(season, week, a_pts, b_pts)
                    )
                    result.a_total_points += a_pts
                    result.b_total_points += b_pts
                    if a_pts > b_pts:
                        result.a_wins += 1
                    elif a_pts < b_pts:
                        result.b_wins += 1
                    else:
                        result.ties += 1

    result.meetings.sort(key=lambda m: (m.season, m.week))
    return result


def _roster_for_owner(owner_by_roster: dict[int, str], owner_id: str) -> int | None:
    for rid, oid in owner_by_roster.items():
        if oid == owner_id:
            return rid
    return None
