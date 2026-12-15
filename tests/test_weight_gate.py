"""12/14 (owner): a weight moves off hand-set only when its 95% interval excludes zero on 3 nightly fits in a row; no
rescale; any error leaves the weights file unchanged. Sam score and live Sam score."""
import json

import pytest

from nbaprops.pricing import gate as G


def test_streak_needs_three_nights_and_same_night_rerun_does_not_count():
    st = None
    for night, ok in (("d1", True), ("d2", True)):
        st = G.streaks(st, night, {"a": ok, "b": False})
    assert st["streak"] == {"a": 2, "b": 0} and not G.moves(st)
    st = G.streaks(st, "d2", {"a": True, "b": False})               # re-run of the same night
    assert st["streak"]["a"] == 2
    st = G.streaks(st, "d3", {"a": True, "b": True})
    assert G.moves(st) == {"a"} and st["streak"]["b"] == 1
    st = G.streaks(st, "d4", {"a": False, "b": True})               # a miss resets the streak
    assert st["streak"]["a"] == 0 and not G.moves(st)


def test_excludes_zero_is_95():
    assert G.excludes_zero(0.5, 0.25) and not G.excludes_zero(0.5, 0.26) and not G.excludes_zero(None, 0.1)


def _live_rows(n=60):
    rows = []
    for i in range(n):
        hi = i % 2 == 0
        rows.append({"result": "W" if hi else "L", "profit_u": "1.0" if hi else "-1.0",
                     "live_parts": json.dumps({"proj": 0.9 if hi else 0.1, "edge": 0.5})})
    return rows


def test_live_weights_move_only_after_three_nights_no_rescale(monkeypatch, tmp_path):
    from nbaprops.rules import livepastes as LP
    monkeypatch.setattr(LP, "LIVE_W_PATH", str(tmp_path / "live.json"))
    monkeypatch.setattr(LP, "read", lambda *a, **k: _live_rows())
    for night in ("d1", "d2"):
        a = LP.adapt_live(night=night)
        assert a["moved"] == [] and a["weights"] == LP.C.LIVE_SAM_WEIGHTS if hasattr(LP, "C") else a["moved"] == []
    a = LP.adapt_live(night="d3")
    from nbaprops import config as C
    assert a["moved"] == ["proj"] and a["weights"]["proj"] > C.LIVE_SAM_WEIGHTS["proj"]
    assert all(a["weights"][p] == C.LIVE_SAM_WEIGHTS[p] for p in C.LIVE_SAM_WEIGHTS if p != "proj")   # no rescale


def test_live_adapt_error_leaves_file_unchanged(monkeypatch, tmp_path):
    from nbaprops.rules import livepastes as LP
    p = tmp_path / "live.json"
    p.write_text('{"weights": {}}')
    monkeypatch.setattr(LP, "LIVE_W_PATH", str(p))

    def boom(*a, **k):
        raise ValueError("bad ledger")
    monkeypatch.setattr(LP, "read", boom)
    with pytest.raises(LP.LiveAdaptError):
        LP.adapt_live(night="d1")
    assert p.read_text() == '{"weights": {}}'


def test_sam_adapt_streak_gate(monkeypatch, tmp_path):
    import random
    from nbaprops.pricing import samfit as SF
    from nbaprops.pricing import samscore as SS
    from nbaprops.rules import ledger as L
    monkeypatch.setattr(L, "HERE", str(tmp_path))
    random.seed(2)
    from nbaprops.rules import learns as _LR
    monkeypatch.setattr(_LR, "HIST", str(__import__("pathlib").Path(L.HERE) / "hist.json"))
    rows = []
    for _ in range(600):
        x = [random.random() for _ in SS.PARTS]
        z = 3.0 * (x[SS.PARTS.index("move")] - 0.5)
        rows.append({"x": x, "y": 1.0 if random.random() < 1 / (1 + 2.718 ** -z) else 0.0, "w": 1.0, "nv": 0.5,
                     "score": 50, "date": "2026-11-24"})
    monkeypatch.setattr(SF, "dataset", lambda **k: rows)
    monkeypatch.setattr(SS, "rescore_summary", lambda: {})
    for night in ("2026-12-14", "2026-12-15"):
        r = SF.adapt(write=True, date=night)
        assert r["moved"] == [] and r["gate"]["streak"]["move"] >= 1
    r = SF.adapt(write=True, date="2026-12-16")
    assert "move" in r["moved"] and r["gate"]["streak"]["move"] == 3
