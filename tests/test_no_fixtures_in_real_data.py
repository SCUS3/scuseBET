import glob
import os
import re

import pytest

from nbaprops.rules import ledger as L

REAL_LEDGER = os.path.join(L.REAL_HERE, "bp_ledger.csv")   # the real file (the conftest fixture redirects L.LEDGER)
FIXTURE = re.compile(r"^(?:[A-Z]|x|test|fixture)$")


def test_real_ledger_has_no_fixture_players():
    bad = [(r["date"], r["strategy"], r["player"]) for r in L._read(REAL_LEDGER) if FIXTURE.match(r["player"].strip())]
    assert bad == []


def test_real_notes_have_no_fixture_rows():
    bad = []
    for f in glob.glob(os.path.join(L.REAL_HERE, "bp_top10_*.md")):
        for ln in open(f):
            cells = [c.strip() for c in ln.split("|")]
            if len(cells) > 3 and cells[1].isdigit() and FIXTURE.match(cells[2]):
                bad.append((os.path.basename(f), ln.strip()[:60]))
    assert bad == []


def test_tests_cannot_write_the_real_ledger():
    """Second layer behind the conftest redirect: a write aimed at the real ledger itself is refused."""
    with pytest.raises(RuntimeError):
        L._write(REAL_LEDGER, L._read(REAL_LEDGER), L.LEDGER_FIELDS)
