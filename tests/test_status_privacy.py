"""The status file goes to a public repo: no dollar amounts, unit-size values or key-like strings, ever."""
import glob
import os
import re

from nbaprops.output import status as ST

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BAD = [re.compile(r"\$\s?\d"), re.compile(r"unit_usd"), re.compile(r"\b(sk|pk|rk)_(live|test)_\w{6,}"),
       re.compile(r"\b[A-Za-z0-9_\-]{32,}\b")]


def _check(text):
    for pat in BAD:
        assert not pat.search(text), pat.pattern


def test_scrub_removes_private_lines():
    t = ST.scrub("ok line\nboost cap $25 today\nunit_usd 10\nkey sk_live_abcdefghijk\nhash " + "a" * 40 + "\napi_key = x\nfine")
    _check(t)
    assert "ok line" in t and "fine" in t and t.count("private value") == 5


def test_written_status_files_are_clean():
    for f in glob.glob(os.path.join(HERE, "status", "**", "*.md"), recursive=True):
        _check(open(f).read())


def test_built_status_is_clean(monkeypatch):
    monkeypatch.setattr(ST, "tonight", lambda d: ([], [], ""))
    monkeypatch.setattr(ST, "decisions", lambda: ["- pay $50 for the sk_live_123456789 plan, unit_usd 20"])
    _check(ST.build("2026-12-14"))


def test_weights_line_flags_a_stale_snapshot():
    """12/20: the status kept reporting the 12/13 -> 12/14 weight change on 12/20 with no hint it was 6 days old."""
    from nbaprops.output import status as S
    assert S.weights_stale("2026-12-14", "2026-12-20").startswith("_Stale: the last weight snapshot is for 2026-12-14")
    assert S.weights_stale("2026-12-19", "2026-12-20") == ""
    assert S.weights_stale(None, "2026-12-20") == ""
