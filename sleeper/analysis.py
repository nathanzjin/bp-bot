"""Season-long analysis derived from weekly matchup data.

All of this is computed from weekly matchup data sourced via the client's
GraphQL matchup_legs_raw query, whose points reflect the picks that actually
count for this league's game-pick format.
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass, field

from .client import PlayerGame, SleeperClient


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


@dataclass
class SwapRecord:
    """A roster's record when replayed against another roster's schedule."""

    roster_id: int
    wins: int
    losses: int
    ties: int

    @property
    def record(self) -> str:
        if self.ties:
            return f"{self.wins}-{self.losses}-{self.ties}"
        return f"{self.wins}-{self.losses}"

    @property
    def win_pct(self) -> float:
        total = self.wins + self.losses + self.ties
        if total == 0:
            return 0.0
        return (self.wins + 0.5 * self.ties) / total


def schedule_swap(data: SeasonData, reference_roster: int) -> dict[int, SwapRecord]:
    """Record each roster would have, playing the reference roster's schedule.

    Every roster keeps its own weekly scores but faces, each week, the opponent
    the reference roster actually faced (and that opponent's actual score). When
    a roster would be scheduled against itself, it faces the reference roster
    instead (you cannot play yourself).
    """
    # The reference schedule: week -> (opponent_roster_id, opponent_points).
    schedule: dict[int, tuple[int | None, float]] = {}
    for res in data.results_for(reference_roster):
        schedule[res.week] = (res.opponent_roster_id, res.opponent_points or 0.0)

    # Each roster's own score per week.
    own_scores: dict[int, dict[int, float]] = {}
    for rid in data.rosters():
        own_scores[rid] = {r.week: r.points for r in data.results_for(rid)}
    ref_scores = own_scores.get(reference_roster, {})

    records: dict[int, SwapRecord] = {}
    for rid in data.rosters():
        wins = losses = ties = 0
        for week, (opp_rid, opp_pts) in schedule.items():
            my = own_scores[rid].get(week)
            if my is None:
                continue
            # Can't play yourself: face the reference roster that week instead.
            if opp_rid == rid:
                opp_pts = ref_scores.get(week, 0.0)
            if my > opp_pts:
                wins += 1
            elif my < opp_pts:
                losses += 1
            else:
                ties += 1
        records[rid] = SwapRecord(rid, wins, losses, ties)
    return records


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


# Power-ranking factor weights, in the spirit of a columnist's ranking:
# recent form leads, season-long quality is the baseline, scoring power rewards
# high ceilings. Consistency is shown as context but not scored (it was
# over-penalizing high-ceiling teams).
_W_RECENT = 0.45   # last-3-weeks all-play (form / "who's hot")
_W_SEASON = 0.35   # season-long all-play (body of work)
_W_SCORING = 0.20  # season average points (raw output / ceiling)
_RECENT_WINDOW = 3


@dataclass
class PowerRating:
    """A team's composite strength rating and its component inputs.

    rating is a weighted sum of z-scores (standardized across the league):
    recent form (last-3-weeks all-play), season all-play, and scoring power
    (season average points). Weights favour recent form, like a columnist's
    power ranking. Record, schedule, and lineup efficiency are excluded; stdev
    is reported for context only, not scored.
    """

    roster_id: int
    rating: float
    recent_allplay: float
    season_allplay: float
    avg_fp: float
    stdev: float


def _zscores(values: list[float]) -> list[float]:
    """Standardize to mean 0, stdev 1. All-equal input yields all zeros."""
    if len(values) < 2:
        return [0.0] * len(values)
    mean = statistics.mean(values)
    sd = statistics.pstdev(values)
    if sd == 0:
        return [0.0] * len(values)
    return [(v - mean) / sd for v in values]


def _allplay_over_weeks(data: SeasonData, weeks: set[int]) -> dict[int, float]:
    """All-play win % for each roster restricted to the given weeks."""
    wins: dict[int, float] = {rid: 0.0 for rid in data.rosters()}
    games: dict[int, int] = {rid: 0 for rid in data.rosters()}
    weekly: dict[int, list[tuple[int, float]]] = {}
    for rid, results in data.by_roster.items():
        for res in results:
            if res.week in weeks:
                weekly.setdefault(res.week, []).append((rid, res.points))
    for scores in weekly.values():
        for rid, pts in scores:
            for orid, opts in scores:
                if orid == rid:
                    continue
                games[rid] += 1
                if pts > opts:
                    wins[rid] += 1
                elif pts == opts:
                    wins[rid] += 0.5
    return {rid: (wins[rid] / games[rid] if games[rid] else 0.0) for rid in data.rosters()}


def power_rating(data: SeasonData) -> dict[int, PowerRating]:
    """Composite strength rating per roster (columnist-style weighted z-scores).

    Factors (each standardized across the league, then weighted):
      - recent form: all-play over the last few weeks (weight 0.45)
      - season all-play: full-season all-play (weight 0.35)
      - scoring power: season average points (weight 0.20)

    The recent window is the last `_RECENT_WINDOW` scored weeks, or all scored
    weeks if fewer have been played. Raises ValueError if no weeks are scored.
    """
    if not data.weeks:
        raise ValueError("no scored weeks")

    season_ap = all_play_records(data)
    recent_weeks = set(sorted(data.weeks)[-_RECENT_WINDOW:])
    recent_ap_map = _allplay_over_weeks(data, recent_weeks)

    rid_order: list[int] = []
    recent_vals: list[float] = []
    season_vals: list[float] = []
    avg_vals: list[float] = []
    stdev_vals: list[float] = []
    for rid in data.rosters():
        pts = [r.points for r in data.results_for(rid)]
        if not pts:
            continue
        rid_order.append(rid)
        recent_vals.append(recent_ap_map[rid])
        season_vals.append(season_ap[rid].win_pct)
        avg_vals.append(statistics.mean(pts))
        stdev_vals.append(statistics.pstdev(pts) if len(pts) > 1 else 0.0)

    z_recent = _zscores(recent_vals)
    z_season = _zscores(season_vals)
    z_scoring = _zscores(avg_vals)

    ratings: dict[int, PowerRating] = {}
    for i, rid in enumerate(rid_order):
        rating = (
            _W_RECENT * z_recent[i]
            + _W_SEASON * z_season[i]
            + _W_SCORING * z_scoring[i]
        )
        ratings[rid] = PowerRating(
            roster_id=rid,
            rating=rating,
            recent_allplay=recent_vals[i],
            season_allplay=season_vals[i],
            avg_fp=avg_vals[i],
            stdev=stdev_vals[i],
        )
    return ratings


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
    """Aggregated history between two owners across every league season."""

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


# ----- best/worst pick leaderboard (active season only) --------------------


@dataclass
class WeeklyPickCount:
    """One manager's best/worst pick counts in a single week."""

    roster_id: int
    week: int
    best: int
    worst: int
    eligible: int  # started players who had 2+ games that week


def pick_week_performances(client: SleeperClient, through_week: int) -> list[WeeklyPickCount]:
    """Per-(roster, week) best/worst pick counts across the active season.

    For each started player who played 2+ games that week (a real choice
    existed), the counted game is classified: "best" if it equals the player's
    highest game that week, "worst" if it equals the lowest. The counted game
    is the picked game if the player played it, otherwise the last game they
    played (Sleeper's injury-default fallback), matching Sleeper's own report.

    Returns one WeeklyPickCount per roster per scored week; the max best/worst
    in a week equals the number of eligible starters (up to ~9).
    """
    out: list[WeeklyPickCount] = []
    for week in range(1, through_week + 1):
        legs = client.get_matchups(week)
        if not legs or all((lg.get("points") or 0) == 0 for lg in legs):
            continue
        games_by_player = client.get_weekly_player_games(week)
        for leg in legs:
            rid = leg["roster_id"]
            sg = leg.get("starters_games") or {}
            best = worst = eligible = 0
            for pid in leg.get("starters") or []:
                played = [g for g in games_by_player.get(pid, []) if g.played]
                if len(played) < 2:
                    continue  # no choice to make
                counted = _counted_game(games_by_player.get(pid, []), sg.get(pid), played)
                if counted is None:
                    continue
                eligible += 1
                fps = [g.fantasy_points for g in played]
                got = counted.fantasy_points
                if got == max(fps):
                    best += 1
                elif got == min(fps):
                    worst += 1
            out.append(WeeklyPickCount(rid, week, best, worst, eligible))
    return out


def _counted_game(all_games: list[PlayerGame], picked_gid: str | None, played: list[PlayerGame]):
    """The game that counted: picked if played, else last played game."""
    if picked_gid:
        match = next((g for g in all_games if g.game_id == picked_gid), None)
        if match and match.played:
            return match
    return played[-1] if played else None


# ----- per-player picked-game analysis (active season only) ----------------


@dataclass
class PlayerWeek:
    """A player's contribution to a manager in one week."""

    week: int
    got: float          # fantasy points from the game that actually counted
    best: float         # best of the player's games that week
    games_played: int   # how many games the player played that week
    picked_best: bool   # whether the counted game was the player's best


@dataclass
class PlayerReport:
    """Result of /player analysis, including which safeguard case applies.

    status is one of:
      'started'      - started >=1 week; weeks is populated
      'benched'      - on the roster but never started
      'not_rostered' - never on this manager's roster this season
    """

    status: str
    weeks: list[PlayerWeek] = field(default_factory=list)
    rostered_by: list[str] = field(default_factory=list)  # labels, for the hint

    @property
    def total_got(self) -> float:
        return round(sum(w.got for w in self.weeks), 2)

    @property
    def total_best(self) -> float:
        return round(sum(w.best for w in self.weeks), 2)

    @property
    def weeks_started(self) -> int:
        return len(self.weeks)

    @property
    def capture_pct(self) -> float:
        if self.total_best <= 0:
            return 0.0
        return self.total_got / self.total_best


def _resolve_counted_game(
    games: list[PlayerGame], picked_game_id: str | None
) -> PlayerGame | None:
    """Pick the game that actually counted, per the league's rules.

    If the picked game was played, it counts. Otherwise (DNP/injury, or no pick
    recorded) Sleeper falls back to the player's last played game that week.
    """
    if not games:
        return None
    played = [g for g in games if g.played]
    if picked_game_id:
        match = next((g for g in games if g.game_id == picked_game_id), None)
        if match and match.played:
            return match
    return played[-1] if played else None


def player_report(
    client: SleeperClient,
    player_id: str,
    owner_id: str,
    through_week: int,
) -> PlayerReport:
    """Season-to-date picked-game analysis for one player and one manager.

    Only counts weeks the player both was on this manager's roster and was
    started. Classifies into started / benched / not_rostered for the caller
    to message appropriately.
    """
    teams = client.get_teams()
    owner_by_roster = {t.roster_id: t.owner_id for t in teams}
    roster_id = _roster_for_owner(owner_by_roster, owner_id)

    ever_rostered = False
    ever_started = False
    weeks: list[PlayerWeek] = []

    for week in range(1, through_week + 1):
        legs = client.get_matchups(week)
        if not legs or all((lg.get("points") or 0) == 0 for lg in legs):
            continue
        leg = next((lg for lg in legs if lg["roster_id"] == roster_id), None)
        if leg is None:
            continue

        on_roster = player_id in (leg.get("players") or [])
        started = player_id in (leg.get("starters") or [])
        if on_roster:
            ever_rostered = True
        if not started:
            continue
        ever_started = True

        games = client.get_weekly_player_games(week).get(player_id, [])
        picked_gid = (leg.get("starters_games") or {}).get(player_id)
        counted = _resolve_counted_game(games, picked_gid)
        got = counted.fantasy_points if counted else 0.0
        best = max((g.fantasy_points for g in games if g.played), default=0.0)
        weeks.append(
            PlayerWeek(
                week=week,
                got=got,
                best=best,
                games_played=sum(1 for g in games if g.played),
                picked_best=bool(counted) and abs(got - best) < 0.01,
            )
        )

    if ever_started:
        return PlayerReport(status="started", weeks=weeks)

    if ever_rostered:
        return PlayerReport(status="benched")

    # Never on this manager's roster: find who did roster the player (hint).
    rostered_by = _rostered_by_labels(client, player_id, through_week)
    return PlayerReport(status="not_rostered", rostered_by=rostered_by)


def _rostered_by_labels(client: SleeperClient, player_id: str, through_week: int) -> list[str]:
    """Team labels of any manager who rostered this player at any point."""
    teams = {t.roster_id: t.name for t in client.get_teams()}
    found: dict[int, bool] = {}
    for week in range(1, through_week + 1):
        legs = client.get_matchups(week)
        if not legs or all((lg.get("points") or 0) == 0 for lg in legs):
            continue
        for lg in legs:
            if player_id in (lg.get("players") or []):
                found[lg["roster_id"]] = True
        if found:
            break  # one scored week is enough to identify owners
    return [teams[rid] for rid in found if rid in teams]


# ----- season-wide player profile (active season only) ---------------------

# Box-score categories to average for the profile line.
_PROFILE_BOX = ("pts", "reb", "ast", "stl", "blk", "to", "min")


@dataclass
class PlayerProfile:
    """Season-to-date per-game fantasy production for one player."""

    games_played: int
    fp_avg: float
    fp_stdev: float
    fp_min: float
    fp_max: float
    fp_cv: float  # coefficient of variation (stdev / mean), a consistency gauge
    box_avgs: dict[str, float] = field(default_factory=dict)


def player_profile(client: SleeperClient, player_id: str, through_week: int) -> PlayerProfile | None:
    """Aggregate every game a player played this season into a profile.

    Returns None if the player has no played games this season. Uses population
    stdev (we have the whole season to date, not a sample).
    """
    fps: list[float] = []
    box: dict[str, list[float]] = {k: [] for k in _PROFILE_BOX}
    for week in range(1, through_week + 1):
        for game in client.get_weekly_player_games(week).get(player_id, []):
            if not game.played:
                continue
            fps.append(game.fantasy_points)
            for k in _PROFILE_BOX:
                box[k].append(game.stats.get(k) or 0)

    if not fps:
        return None

    avg = statistics.mean(fps)
    stdev = statistics.pstdev(fps) if len(fps) > 1 else 0.0
    return PlayerProfile(
        games_played=len(fps),
        fp_avg=round(avg, 1),
        fp_stdev=round(stdev, 1),
        fp_min=round(min(fps), 1),
        fp_max=round(max(fps), 1),
        fp_cv=round(stdev / avg, 3) if avg else 0.0,
        box_avgs={k: round(statistics.mean(v), 1) for k, v in box.items()},
    )
