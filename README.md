# BP-BOT

A Discord bot for a [Sleeper](https://sleeper.com) fantasy basketball league.
It reads the league's data from the public Sleeper API and reports standings
and season-long analysis.

## Commands

| Command | What it does |
|---------|--------------|
| `/standings` | League standings sorted by record, then points for. |
| `/power_ranking` | Composite strength ranking (schedule-independent). Blends standardized z-scores of recent form (last-3-weeks all-play, 45%), season-long all-play (35%), and scoring power (season average points, 20%), in the spirit of a columnist's power ranking. Record, schedule, and lineup efficiency are excluded. Active season only. |
| `/luck` | Each team's actual record vs. its "all-play" record (how it would do if it played every team every week). Positive luck = winning more than its scoring deserves. |
| `/efficiency` | Lineup-efficiency leaderboard (Sleeper's "manager rating"): points scored vs. the max possible from the optimal lineup. Measures lineup decisions, not game-picking. |
| `/h2h <manager_a> <manager_b>` | All-time head-to-head record between two managers, across every season of the league. Managers match by current team name, any past team name, or Sleeper display name (partial names work). |
| `/player_efficiency <player> <manager>` | For the active season, how many points a manager got from a player (the game that counted each week) vs. the max possible (the player's best game that week), with a per-week breakdown. Flags players a manager never rostered or never started. Current season only, since Sleeper serves no historical NBA game stats. |
| `/player_profile <player>` | Profile info (team, position, age, etc.) plus season fantasy production: games played, points per game, range, and consistency (standard deviation / coefficient of variation), with box-score averages. Active season only. |
| `/schedule_swap <manager>` | How every team's record would look if they had played the chosen manager's schedule this season (each team keeps its own weekly scores, but faces that manager's opponents). Shows schedule luck. Active season only. |
| `/picks` | Single-week game-pick leaderboard: the top 3 manager-weeks with the most "worst" picks (counted game was a started player's lowest that week) and the most "best" picks (their highest), among players who played 2+ games. Ties broken by earliest week. Active season only. This is the bot's own metric and differs from Sleeper's in-app report (the API can't tell an actively-picked game from an app auto-default, which Sleeper appears to exclude). |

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
  power.py          /power_ranking (composite form-weighted strength rating)
  luck.py           /luck
  efficiency.py     /efficiency
  h2h.py            /h2h (all-time, across seasons)
  player_efficiency.py  /player_efficiency (picked-game tracking, active season)
  player_profile.py     /player_profile (player info + season fantasy stats)
  schedule_swap.py      /schedule_swap (replay the field on one manager's schedule)
  picks.py              /picks (single-week best/worst game-pick leaderboard)
  _common.py        Shared embed colour and guild-id config.
```

## Data notes and limitations

The league uses an older "pick the games" format, which is a league format you can no longer start in Sleeper. If your league does not use this format, this repo will not be of use to you.
