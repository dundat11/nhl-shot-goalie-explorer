from datetime import date

import pandas as pd
import pytest

import fetch_games
from fetch_games import extract_home_games, current_season_code, merge_games


def test_extract_home_games_filters_by_team_and_type():
    games = [
        {"id": 1, "gameDate": "2025-10-10", "season": 20252026, "gameType": 2,
         "homeTeam": {"abbrev": "BOS", "score": 3}, "awayTeam": {"abbrev": "NYR", "score": 2},
         "gameState": "OFF"},
        {"id": 2, "gameDate": "2025-10-11", "season": 20252026, "gameType": 2,
         "homeTeam": {"abbrev": "NYR", "score": 1}, "awayTeam": {"abbrev": "BOS", "score": 4},
         "gameState": "OFF"},
        {"id": 3, "gameDate": "2025-09-20", "season": 20252026, "gameType": 1,
         "homeTeam": {"abbrev": "BOS", "score": 0}, "awayTeam": {"abbrev": "NYR", "score": 0},
         "gameState": "OFF"},
    ]
    result = extract_home_games(games, "BOS")
    assert len(result) == 1
    assert result[0]["gameId"] == 1
    assert result[0]["awayTeam"] == "NYR"


def test_current_season_code_mid_season():
    assert current_season_code(date(2026, 11, 6)) == "20262027"


def test_current_season_code_before_july_rollover():
    assert current_season_code(date(2026, 3, 1)) == "20252026"


def test_current_season_code_on_july_rollover():
    assert current_season_code(date(2026, 7, 1)) == "20262027"


def test_merge_games_freezes_finished_seasons_and_replaces_the_active_one():
    existing = pd.DataFrame({
        "gameId": [1, 2, 3],
        "season": ["20242025", "20252026", "20252026"],
        "homeScore": [3, 2, 1],
    })
    fresh = pd.DataFrame({
        "gameId": [2, 3],
        "season": ["20252026", "20252026"],
        "homeScore": [5, 5],
    })
    merged = merge_games(existing, fresh, active_seasons=["20252026"])

    assert set(merged["gameId"]) == {1, 2, 3}
    # the 20242025 row (gameId 1) is untouched; the refreshed 20252026 rows (2, 3) win
    assert merged[merged["gameId"] == 1]["homeScore"].iloc[0] == 3
    assert merged[merged["gameId"] == 2]["homeScore"].iloc[0] == 5


def test_merge_games_with_empty_existing_returns_fresh():
    fresh = pd.DataFrame({"gameId": [1], "season": ["20262027"]})
    merged = merge_games(pd.DataFrame(), fresh, active_seasons=["20262027"])
    assert merged["gameId"].tolist() == [1]


def test_main_aborts_without_writing_when_a_team_schedule_is_empty(monkeypatch, tmp_path):
    # A team returning 0 home games (e.g. an empty-but-200 response) must be treated as a
    # failed fetch, not a real result — otherwise merge_games would wipe that team's existing
    # active-season rows with nothing to replace them.
    monkeypatch.setattr(fetch_games, "TEAMS_TO_FETCH", ["BOS"])
    monkeypatch.setattr(fetch_games, "SEASONS", ["20252026"])
    monkeypatch.setattr(fetch_games, "OUTPUT_PATH", tmp_path / "games.csv")
    monkeypatch.setattr(fetch_games, "fetch_schedule", lambda team, season: [])
    monkeypatch.setattr(fetch_games.time, "sleep", lambda seconds: None)

    with pytest.raises(SystemExit):
        fetch_games.main()

    assert not (tmp_path / "games.csv").exists()
