# BP-BOT

A Discord bot for a [Sleeper](https://sleeper.com) fantasy basketball league.
It reads the league's data from the public Sleeper API and reports standings
and season-long analysis.

## Commands

| Command | What it does |
|---------|--------------|
| `/standings` | League standings sorted by record, then points for. |
| `/power` | Power rankings by total points scored (with per-game average). |
| `/luck` | Each team's actual record vs. its "all-play" record (how it would do if it played every team every week). Positive luck = winning more than its scoring deserves. |
| `/efficiency` | Lineup-efficiency leaderboard (Sleeper's "manager rating"): points scored vs. the max possible from the optimal lineup. Measures lineup decisions, not game-picking. |
| `/h2h <manager_a> <manager_b>` | All-time head-to-head record between two managers, across every season of the league. Managers match by current team name, any past team name, or Sleeper display name (partial names work). |
| `/player_efficiency <player> <manager>` | For the active season, how many points a manager got from a player (the game that counted each week) vs. the max possible (the player's best game that week), with a per-week breakdown. Flags players a manager never rostered or never started. Current season only, since Sleeper serves no historical NBA game stats. |
| `/player_profile <player>` | Profile info (team, position, age, etc.) plus season fantasy production: games played, points per game, range, and consistency (standard deviation / coefficient of variation), with box-score averages. Active season only. |

## Setup

1. Create and activate a virtual environment, then install dependencies:

   ```powershell
   py -3.11 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

2. Copy `.env.example` to `.env` and fill it in:

   - `DISCORD_TOKEN` - bot token from the [Discord Developer Portal](https://discord.com/developers/applications).
   - `SLEEPER_LEAGUE_ID` - the league ID from the Sleeper URL (`sleeper.com/leagues/<ID>/...`).
   - `DISCORD_GUILD_ID` - optional. Set it to your server's ID for instant slash-command registration while developing. Leave blank to register globally (can take up to an hour to appear).

3. Run the bot:

   ```powershell
   python bot.py
   ```

## Project layout

```
bot.py              Entry point: loads config, builds the Sleeper client, loads cogs.
sleeper/
  client.py         Sleeper API client (teams, matchups, players), with caching.
  analysis.py       Season analysis: weekly results, all-play records, head-to-head.
cogs/
  standings.py      /standings
  power.py          /power
  luck.py           /luck
  efficiency.py     /efficiency
  h2h.py            /h2h (all-time, across seasons)
  player_efficiency.py  /player_efficiency (picked-game tracking, active season)
  player_profile.py     /player_profile (player info + season fantasy stats)
  _common.py        Shared embed colour and guild-id config.
```

## Data notes and limitations

The league uses an older "pick the games" format. A few things about the
Sleeper API matter for what this bot can and cannot do:

- **Reliable:** weekly matchup scoring (`points`, `starters_points`,
  `players_points`), records, points for/against, and potential points. All
  analysis here is built only on these, so it is accurate regardless of the
  game-pick mechanic.
- **Not available:** the API does not expose *which real NBA game* a manager
  picked for a player. So "who picked the best game" style features are not
  possible from the public API.
- **Ambiguous zeros:** when a player is injured, the app may default to their
  last game and the recorded fantasy points can be `0`. A genuine 0 and an
  injury-defaulted 0 look identical through the API, so any per-player "points
  left on the bench" analysis would be noisy and is intentionally avoided.

## Security

Never commit `.env`; it holds the bot token. If a token is ever exposed,
regenerate it in the Discord Developer Portal.
