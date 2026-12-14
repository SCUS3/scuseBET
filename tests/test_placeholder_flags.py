import os

from nbaprops.app import props as P

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _row(proj, line, side="under", odds=-210):
    return {"player": "Q", "market": "3PM", "line": line, "bp_proj": proj, "rec_side": side, "fd_odds_rec": odds,
            "nv_prob_rec": 0.66}


def test_whole_number_half_off_is_flagged():
    for proj, line, side in ((2.0, 2.5, "under"), (3.0, 2.5, "over"), (21.0, 20.5, "over")):
        r = P.score_row(_row(proj, line, side))
        assert r["placeholder"] is True, (proj, line)
    assert P.score_row(_row(1.6, 2.5))["placeholder"] is False          # a real fractional projection
    assert P.score_row(_row(1.0, 2.5))["placeholder"] is False          # whole number, but 1.5 off


def test_pregame_rescores_board_before_value_run():
    """12/14: the scrape wrote the board unscored and the value run read it before --from-csv, so no Proj* flags."""
    sh = open(os.path.join(HERE, "scripts", "pregame.sh")).read()
    for mode in ('"primary"', '"early"'):
        block = sh.split(f'if [ "$1" = {mode} ]' if mode == '"primary"' else f'elif [ "$1" = {mode} ]')[1]
        scrape, value = block.index("bp_scrape"), min(i for i in (block.find("board_call"), block.find("bp_value.py")) if i >= 0)
        assert scrape < block.index("rescore") < value, mode
