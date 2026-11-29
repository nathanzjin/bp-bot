"""Thin client over the public Sleeper API for one fantasy league.

Only read endpoints are used; none require authentication. The player map and
season state are cached because they are large and change rarely.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

import requests

BASE_URL = "https://api.sleeper.app/v1"
GRAPHQL_URL = "https://api.sleeper.app/graphql"
REQUEST_TIMEOUT = 20  # seconds

# Sleeper's public v1 /matchups endpoint returns raw NBA game points, which for
# this league's game-pick format do not match the picks that actually count
# (they overcount and can even flip a matchup's winner). The internal GraphQL
# `matchup_legs_raw` query returns the real picked-game scores; its weekly
# totals reconcile exactly with each roster's official season fpts. It is
# undocumented but works without authentication.
_MATCHUP_LEGS_QUERY = """
query ($lid: String!, $r: Int!) {
  matchup_legs_raw(league_id: $lid, round: $r) {
    roster_id
    matchup_id
    points
    starters
    players
    starters_games
  }
}
"""


class SleeperError(RuntimeError):
    """Raised when the Sleeper API returns an error or malformed data."""


@dataclass
class Team:
    """A league team, joining its roster with its owner's display info."""

    roster_id: int
    owner_id: str | None
    display_name: str
    team_name: str | None
    wins: int
    losses: int
    ties: int
    fpts: float
    fpts_against: float
    ppts: float  # potential points (max possible with optimal lineup)
    streak: str | None

    @property
    def name(self) -> str:
        """Human label: team name if set, otherwise the display name."""
        return self.team_name or self.display_name

    @property
    def record(self) -> str:
        if self.ties:
            return f"{self.wins}-{self.losses}-{self.ties}"
        return f"{self.wins}-{self.losses}"

    @property
    def games_played(self) -> int:
        return self.wins + self.losses + self.ties

    @property
    def win_pct(self) -> float:
        gp = self.games_played
        if gp == 0:
            return 0.0
        return (self.wins + 0.5 * self.ties) / gp


@dataclass
class _Cache:
    value: Any = None
    fetched_at: float = 0.0


class SleeperClient:
    """Fetches and lightly caches data for a single Sleeper league."""

    def __init__(self, league_id: str, sport: str = "nba", cache_ttl: int = 300):
        if not league_id:
            raise ValueError("league_id is required")
        self.league_id = league_id
        self.sport = sport
        self.cache_ttl = cache_ttl
        self._session = requests.Session()
        self._players_cache: _Cache = _Cache()
        self._state_cache: _Cache = _Cache()
        self._season_chain_cache: _Cache = _Cache()
        # (league_id, week) -> matchup entries. Past seasons never change, so
        # they are cached for the whole process; the current season's weeks are
        # re-fetched after cache_ttl via _matchup_fetched_at.
        self._matchup_cache: dict[tuple[str, int], list[dict]] = {}
        self._matchup_fetched_at: dict[tuple[str, int], float] = {}
        self._owner_map_cache: dict[str, dict[int, str]] = {}

    # ---- low-level ------------------------------------------------------

    def _get(self, path: str) -> Any:
        url = f"{BASE_URL}/{path}"
        try:
            resp = self._session.get(url, timeout=REQUEST_TIMEOUT)
        except requests.RequestException as exc:
            raise SleeperError(f"Request to Sleeper failed: {exc}") from exc
        if resp.status_code != 200:
            raise SleeperError(f"Sleeper returned HTTP {resp.status_code} for {path}")
        try:
            return resp.json()
        except ValueError as exc:
            raise SleeperError(f"Sleeper returned non-JSON for {path}") from exc

    def _graphql(self, query: str, variables: dict) -> Any:
        try:
            resp = self._session.post(
                GRAPHQL_URL,
                json={"query": query, "variables": variables},
                timeout=REQUEST_TIMEOUT,
            )
        except requests.RequestException as exc:
            raise SleeperError(f"Request to Sleeper failed: {exc}") from exc
        if resp.status_code != 200:
            raise SleeperError(f"Sleeper GraphQL returned HTTP {resp.status_code}")
        try:
            body = resp.json()
        except ValueError as exc:
            raise SleeperError("Sleeper GraphQL returned non-JSON") from exc
        if body.get("errors"):
            msgs = "; ".join(e.get("message", "") for e in body["errors"])
            raise SleeperError(f"Sleeper GraphQL error: {msgs}")
        return body.get("data", {})

    # ---- cached, rarely-changing data ----------------------------------

    def get_current_week(self) -> int:
        """Current scoring week for the sport, from the season state."""
        now = time.time()
        if self._state_cache.value and now - self._state_cache.fetched_at < self.cache_ttl:
            state = self._state_cache.value
        else:
            state = self._get(f"state/{self.sport}")
            self._state_cache = _Cache(state, now)
        return int(state.get("week") or state.get("display_week") or 1)

    def get_players(self) -> dict[str, dict]:
        """Map of player_id -> player info (full_name, position, team)."""
        now = time.time()
        if self._players_cache.value and now - self._players_cache.fetched_at < 86400:
            return self._players_cache.value
        players = self._get(f"players/{self.sport}")
        self._players_cache = _Cache(players, now)
        return players

    def player_name(self, player_id: str) -> str:
        info = self.get_players().get(player_id)
        if not info:
            return player_id
        return info.get("full_name") or player_id

    # ---- league data ----------------------------------------------------

    def get_league(self) -> dict:
        return self._get(f"league/{self.league_id}")

    def get_teams(self) -> list[Team]:
        """Join rosters with users into Team objects."""
        rosters = self._get(f"league/{self.league_id}/rosters")
        users = self._get(f"league/{self.league_id}/users")
        users_by_id = {u["user_id"]: u for u in users}

        teams: list[Team] = []
        for r in rosters:
            owner_id = r.get("owner_id")
            user = users_by_id.get(owner_id, {})
            meta = user.get("metadata") or {}
            settings = r.get("settings") or {}
            r_meta = r.get("metadata") or {}
            teams.append(
                Team(
                    roster_id=r["roster_id"],
                    owner_id=owner_id,
                    display_name=user.get("display_name", f"Roster {r['roster_id']}"),
                    team_name=meta.get("team_name"),
                    wins=settings.get("wins", 0),
                    losses=settings.get("losses", 0),
                    ties=settings.get("ties", 0),
                    fpts=_decimal(settings, "fpts"),
                    fpts_against=_decimal(settings, "fpts_against"),
                    ppts=_decimal(settings, "ppts"),
                    streak=r_meta.get("streak"),
                )
            )
        return teams

    def get_matchups(self, week: int) -> list[dict]:
        """Raw matchup entries for a week (one per roster) in the current league."""
        return self.get_matchups_for_league(self.league_id, week)

    def get_matchups_for_league(self, league_id: str, week: int) -> list[dict]:
        """Real picked-game matchup entries for a week of any league, cached.

        Uses the GraphQL `matchup_legs_raw` query, whose points reflect the
        picks that actually count (unlike the v1 /matchups endpoint). Each
        entry has at least roster_id, matchup_id and points.

        Past seasons are immutable so their weeks stay cached for the whole
        process. The current league's weeks refresh after cache_ttl.
        """
        key = (league_id, week)
        is_current = league_id == self.league_id
        now = time.time()
        if key in self._matchup_cache:
            if not is_current or now - self._matchup_fetched_at[key] < self.cache_ttl:
                return self._matchup_cache[key]
        data = self._graphql(_MATCHUP_LEGS_QUERY, {"lid": league_id, "r": week})
        entries = data.get("matchup_legs_raw") or []
        self._matchup_cache[key] = entries
        self._matchup_fetched_at[key] = now
        return entries

    # ---- multi-season history ------------------------------------------

    def get_season_chain(self) -> list[dict]:
        """Every season of this league, oldest first.

        Follows `previous_league_id` from the current league back to the
        first season. Each entry is the raw league object.
        """
        now = time.time()
        if self._season_chain_cache.value and now - self._season_chain_cache.fetched_at < 86400:
            return self._season_chain_cache.value
        chain: list[dict] = []
        current_id: str | None = self.league_id
        seen: set[str] = set()
        while current_id and current_id != "0" and current_id not in seen:
            seen.add(current_id)
            league = self._get(f"league/{current_id}")
            chain.append(league)
            current_id = league.get("previous_league_id")
        chain.reverse()
        self._season_chain_cache = _Cache(chain, now)
        return chain

    def get_roster_owner_map(self, league_id: str) -> dict[int, str]:
        """roster_id -> owner_id (user id) for a given season's league."""
        if league_id in self._owner_map_cache and league_id != self.league_id:
            return self._owner_map_cache[league_id]
        rosters = self._get(f"league/{league_id}/rosters")
        mapping = {r["roster_id"]: r.get("owner_id") for r in rosters}
        self._owner_map_cache[league_id] = mapping
        return mapping

    def get_current_managers(self) -> dict[str, str]:
        """owner_id -> display label, using the current season's team names.

        owner_id is stable across seasons, so it is the right key for
        all-time history even as team names and roster ids change.
        """
        managers: dict[str, str] = {}
        for t in self.get_teams():
            if t.owner_id:
                managers[t.owner_id] = t.name
        return managers

    def get_manager_aliases(self) -> dict[str, set[str]]:
        """owner_id -> every name that owner has used across all seasons.

        Includes each season's Sleeper display name and team name, so a search
        can match a manager by their current name or any past team name. Sleeper
        does not expose Discord usernames, so those are not included here.
        """
        aliases: dict[str, set[str]] = {}
        for league in self.get_season_chain():
            users = self._get(f"league/{league['league_id']}/users")
            for u in users:
                oid = u.get("user_id")
                if not oid:
                    continue
                bucket = aliases.setdefault(oid, set())
                if u.get("display_name"):
                    bucket.add(u["display_name"])
                team_name = (u.get("metadata") or {}).get("team_name")
                if team_name:
                    bucket.add(team_name)
        return aliases


def _decimal(settings: dict, key: str) -> float:
    """Combine Sleeper's split integer/decimal point fields into a float."""
    whole = settings.get(key, 0) or 0
    frac = settings.get(f"{key}_decimal", 0) or 0
    return float(whole) + float(frac) / 100.0
