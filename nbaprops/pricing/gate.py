"""Weight gate shared by the Sam score and the live Sam score (owner, 12/14): a part moves off its hand-set weight only
when its 95% interval excludes zero on STREAK_NIGHTS nightly fits in a row. The streak per part is kept in the weights
file; re-running the same night's fit doesn't count twice."""
from __future__ import annotations

Z95 = 1.96
STREAK_NIGHTS = 3


def excludes_zero(c, se, z=Z95) -> bool:
    return c is not None and se is not None and (c - z * se > 0 or c + z * se < 0)


def streaks(prev: dict | None, night: str, sig: dict) -> dict:
    """prev = the stored gate state ({'night', 'streak', 'before'}); sig = {part: excludes zero tonight}.
    -> new state. The same night re-run starts again from the streaks before that night."""
    prev = prev or {}
    base = prev.get("before", {}) if prev.get("night") == night else prev.get("streak", {})
    streak = {p: (int(base.get(p, 0)) + 1 if ok else 0) for p, ok in sig.items()}
    return {"night": night, "streak": streak, "before": dict(base)}


def moves(state: dict) -> set:
    return {p for p, n in state["streak"].items() if n >= STREAK_NIGHTS}
