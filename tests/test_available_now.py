import datetime as dt

from nbaprops.rules import tonight as T

NOW = dt.datetime(2026, 12, 25, 18, 0, tzinfo=dt.UTC)


def _x(**k):
    base = {"player": "A", "market": "AST", "side": "over", "line": 4.5, "stake": 0.5, "tip": "2026-12-25T22:00:00Z",
            "price": 150.0, "price_now": 150.0, "fair_entry": 0.42, "fair_now": 0.42, "line_now": 4.5,
            "price_at": "2026-12-25T17:30:00Z"}
    return dict(base, **k)


def test_available_now_keeps_fresh_open_plus_ev_only(monkeypatch):
    from nbaprops.rules import tipoff as TO
    monkeypatch.setattr(TO, "is_open", lambda tip, names=None, now=None: tip > "2026-12-25T18:00:00Z")
    items = [_x(player="ok"),
             _x(player="started", tip="2026-12-25T17:00:00Z"),
             _x(player="stale", price_at="2026-12-25T16:30:00Z"),
             _x(player="minus", price_now=110.0),                  # 0.42 x 2.10 - 1 < 0
             _x(player="moved", line_now=5.5),
             _x(player="paper", stake=0),
             _x(player="live", tip="2026-12-25T17:00:00Z", live=True)]
    got = [x["player"] for x in T.available_now(items, now=NOW)]
    assert set(got) == {"ok", "live"}
    assert round(T.available_now([_x()], now=NOW)[0]["ev_live"], 3) == round(0.42 * 2.5 - 1, 3)
