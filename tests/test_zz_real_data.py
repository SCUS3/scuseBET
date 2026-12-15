"""Runs last (file order): the real data folder is byte-for-byte what it was when the test session started."""
from tests import conftest as CF


def test_real_data_unchanged_by_the_test_run():
    now = CF.fingerprint()
    changed = sorted(k for k in set(now) | set(CF.REAL_FINGERPRINT) if now.get(k) != CF.REAL_FINGERPRINT.get(k))
    assert not changed, f"tests changed real data files: {changed[:20]}"


def test_paths_point_at_the_copy():
    from nbaprops.rules import ledger as L
    assert not L.LEDGER.startswith(CF.ROOT + "/bp_") and L.REAL_HERE == CF.ROOT
