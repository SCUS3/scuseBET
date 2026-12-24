import json
import os

from nbaprops import config as C
from nbaprops.pricing import oppdef as OD


def _box(root, date, games, players):
    d = os.path.join(root, "history", date)
    os.makedirs(d, exist_ok=True)
    json.dump({"games": games, "players": players, "unfinished": []}, open(os.path.join(d, f"boxscore_{date}.json"), "w"))


def test_ratio_uses_only_earlier_games_and_maps_sides(tmp_path):
    OD._GAMES.clear()
    for i in range(6):
        date = f"2026-12-{10 + i:02d}"
        # AAA allows 120 PTS a game; BBB allows 100 (league average 110)
        _box(tmp_path, date, {"AAA-BBB": "BBB @ AAA"},
             {"a": {"team": "AAA", "played": True, "PTS": 100, "REB": 40, "AST": 20, "3PM": 10, "game": "AAA-BBB"},
              "b": {"team": "BBB", "played": True, "PTS": 120, "REB": 40, "AST": 20, "3PM": 10, "game": "AAA-BBB"}})
    _box(tmp_path, "2026-12-20", {"AAA-BBB": "BBB @ AAA"},      # after the slate: must not count
         {"a": {"team": "AAA", "played": True, "PTS": 0, "REB": 0, "AST": 0, "3PM": 0, "game": "AAA-BBB"},
          "b": {"team": "BBB", "played": True, "PTS": 300, "REB": 0, "AST": 0, "3PM": 0, "game": "AAA-BBB"}})
    r = OD.ratios("2026-12-17", "AAA", here=str(tmp_path))
    assert round(r["PTS"], 3) == round(120 / 110, 3) and r["REB"] == 1.0
    assert OD.part("over", 1.10) == 1.0 and OD.part("under", 1.10) == 0.0 and OD.part("over", 1.0) == 0.5
    assert OD.ratios("2026-12-12", "AAA", here=str(tmp_path)) is None          # under MIN_GAMES before that date
    OD._GAMES.clear()


def test_oppdef_starts_at_zero_weight():
    assert C.SAM_WEIGHTS["oppdef"] == 0 and C.SAM_NEUTRAL["oppdef"] == 0.5
