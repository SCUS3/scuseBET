"""Test isolation (owner, 12/14): every data path points at a tmp copy, so no test can touch real files whatever it does.

At session start the repo's data (root .csv/.json/.md/.txt files, history/, status/, logs/) is copied to a tmp folder and
fingerprinted. An autouse fixture then rewrites every module-level string path under the repo root, in every loaded
nbaprops / bp_* module, to the same path in the copy. Names starting with REAL_ / _REAL_ are left alone: they are the
second-layer guards (ledger._write, learns.record) that refuse writes to the real files. tests/test_zz_real_data.py
checks the real data is byte-for-byte unchanged at the end of the run."""
import hashlib
import importlib
import os
import pkgutil
import shutil
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
DATA_DIRS = ("history", "status", "logs")
DATA_EXT = (".csv", ".json", ".md", ".txt", ".html")
CODE = {"README.md", "RECORDS.md", "CLAUDE.md"}


def data_files(root=ROOT):
    """Relative paths of every real data file (what the copy and the fingerprint cover)."""
    out = []
    for name in sorted(os.listdir(root)):
        p = os.path.join(root, name)
        if os.path.isfile(p) and name.endswith(DATA_EXT) and name not in CODE:
            out.append(name)
    for d in DATA_DIRS:
        for dp, _, fs in os.walk(os.path.join(root, d)):
            out += sorted(os.path.relpath(os.path.join(dp, f), root) for f in fs)
    return out


def fingerprint(root=ROOT):
    h = {}
    for rel in data_files(root):
        try:
            with open(os.path.join(root, rel), "rb") as f:
                h[rel] = hashlib.sha256(f.read()).hexdigest()
        except OSError:
            h[rel] = None
    return h


REAL_FINGERPRINT = fingerprint()


def _import_all():
    import nbaprops
    for m in pkgutil.walk_packages(nbaprops.__path__, "nbaprops."):
        try:
            importlib.import_module(m.name)
        except Exception:  # noqa: BLE001
            pass


@pytest.fixture(scope="session")
def data_copy(tmp_path_factory):
    d = tmp_path_factory.mktemp("data")
    for rel in data_files():
        dst = d / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        try:
            shutil.copy2(os.path.join(ROOT, rel), dst)
        except OSError:
            pass
    for sub in DATA_DIRS:
        (d / sub).mkdir(exist_ok=True)
    _import_all()
    return str(d)


def _redirect(val, real, tmp):
    if isinstance(val, str) and (val == real or val.startswith(real + os.sep)):
        return tmp + val[len(real):]
    return None


@pytest.fixture(autouse=True)
def isolate_data(monkeypatch, data_copy):
    real = os.path.abspath(ROOT)
    for name, mod in list(sys.modules.items()):
        if not mod or not (name.startswith("nbaprops") or name.startswith("bp_")):
            continue
        for attr, val in list(vars(mod).items()):
            if attr.startswith("__") or attr.startswith("REAL_") or attr.startswith("_REAL_"):
                continue
            new = _redirect(val, real, data_copy)
            if new is not None:
                monkeypatch.setattr(mod, attr, new)
    yield
