"""
Fetch home game IDs for every current NHL team.
Outputs: data/processed/games.csv — cumulative across every season ever fetched. Only the
current season is re-fetched each run; any season that's already finished is frozen as-is on
disk, since a finished season's games never change and don't need to be re-checked. Nothing is
ever dropped — each July, the just-finished season freezes and a new one becomes active.
"""

import sys
import time
from datetime import date

import requests
import pandas as pd
from pathlib import Path
from team_scope import TEAMS_TO_FETCH
from nhl_api import fetch_with_retry

REQUEST_DELAY_SECONDS = 0.2
BASE_URL = "https://api-web.nhle.com/v1"
OUTPUT_PATH = Path(__file__).parent.parent / "data" / "processed" / "games.csv"


def current_season_code(today: date | None = None) -> str:
    """
    The current NHL season code, e.g. "20262027". The season year rolls over on July 1 — by
    then the prior season's regular season and playoffs are fully over, even though puck drop
    for the new season isn't until October.
    """
    today = today or date.today()
    start_year = today.year if today.month >= 7 else today.year - 1
    return f"{start_year}{start_year + 1}"


SEASONS = [current_season_code()]


def fetch_schedule(team_abbrev: str, season: str) -> list[dict]:
    url = f"{BASE_URL}/club-schedule-season/{team_abbrev}/{season}"
    response = fetch_with_retry(url, timeout=10)
    return response.json().get("games", [])


def merge_games(existing: pd.DataFrame, fresh: pd.DataFrame, active_seasons: list[str]) -> pd.DataFrame:
    """Replace only the active-season rows with freshly-fetched ones; permanently keep every
    other season's rows exactly as they were last written."""
    if existing.empty:
        return fresh
    frozen = existing[~existing["season"].astype(str).isin(active_seasons)]
    return pd.concat([frozen, fresh], ignore_index=True)


def extract_home_games(games: list[dict], team_abbrev: str) -> list[dict]:
    home_games = []
    for game in games:
        home_team = game.get("homeTeam", {}).get("abbrev", "")
        if home_team == team_abbrev and game.get("gameType") == 2:  # 2 = regular season
            home_games.append({
                "gameId": game["id"],
                "date": game["gameDate"],
                "season": game["season"],
                "homeTeam": home_team,
                "awayTeam": game.get("awayTeam", {}).get("abbrev", ""),
                "homeScore": game.get("homeTeam", {}).get("score"),
                "awayScore": game.get("awayTeam", {}).get("score"),
                "gameState": game.get("gameState", ""),
            })
    return home_games


def main():
    all_home_games = []
    failed = []

    for team_abbrev in TEAMS_TO_FETCH:
        for season in SEASONS:
            print(f"Fetching schedule for {team_abbrev} — season {season}...")
            try:
                games = fetch_schedule(team_abbrev, season)
                home_games = extract_home_games(games, team_abbrev)
                if not home_games:
                    # The full-season schedule always includes every home game, played or not —
                    # zero back means something's wrong with the response, not a bye week. Treat
                    # it as a failure instead of silently wiping this team's active-season rows.
                    print(f"  Warning: 0 home games returned for {team_abbrev} season {season} — "
                          f"treating as a failed fetch")
                    failed.append((team_abbrev, season))
                else:
                    print(f"  Found {len(home_games)} home regular season games")
                    all_home_games.extend(home_games)
            except requests.exceptions.RequestException as e:
                print(f"  Warning: could not fetch {team_abbrev} season {season}: {e}")
                failed.append((team_abbrev, season))
            time.sleep(REQUEST_DELAY_SECONDS)

    if failed:
        print(f"\n{len(failed)} team/season fetches failed after retries — "
              f"aborting without writing games.csv so it doesn't silently lose teams:")
        for team_abbrev, season in failed:
            print(f"  {team_abbrev} {season}")
        sys.exit(1)

    if not all_home_games:
        print("No games found. Check team abbreviations and season codes.")
        return

    fresh_df = pd.DataFrame(all_home_games)
    existing_df = pd.read_csv(OUTPUT_PATH) if OUTPUT_PATH.exists() else pd.DataFrame()
    df = merge_games(existing_df, fresh_df, SEASONS)

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUTPUT_PATH, index=False)
    print(f"\nSaved {len(df)} home games across {df['homeTeam'].nunique()} teams to {OUTPUT_PATH} "
          f"({len(fresh_df)} refreshed for active seasons {SEASONS}, "
          f"{len(df) - len(fresh_df)} carried forward from frozen seasons)")


if __name__ == "__main__":
    main()
