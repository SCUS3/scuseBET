from nbaprops.output import status


def _r(start, end, ok, errors=()):
    return {"job": "prescan", "start": start, "end": end, "ok": ok, "bp": "", "unabated": 1,
            "odds_api": "", "rotowire": "", "errors": list(errors)}


def test_prescan_failures_not_in_bettingpros_column():
    rs = [_r("12:08 AM", "12:09 AM", True), _r("12:23 AM", "12:24 AM", True), _r("3:53 AM", "–", False)]
    (one,) = status._collapse(rs)
    assert one["bp"] == ""                      # prescans make no BettingPros requests
    assert one["ok"] is False and "1 not ok" in one["job"]
    assert one["end"] == "12:24 AM"             # last finished scan, not the open one
    assert any("3:53 AM" in e and "no done line" in e for e in one["errors"])


def test_prescan_all_ok():
    (one,) = status._collapse([_r("12:08 AM", "12:09 AM", True), _r("12:23 AM", "12:24 AM", True)])
    assert one["bp"] == "" and one["ok"] and one["job"] == "prescan x2" and one["errors"] == []
