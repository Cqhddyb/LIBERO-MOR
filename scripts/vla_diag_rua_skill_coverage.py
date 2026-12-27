"""Paired skill-coverage diagnostic. Recount already verified results, not raw policy claims.

Each registered route has exactly one row. A primary skill is not re-executed in
an augmented system that only supplies *missing* routes. This is not suitable
for replacements that can change the original route's commands or observations.
"""
from __future__ import annotations

if __package__:
    from .vla_diag_rua_completion import fraction
else:
    from vla_diag_rua_completion import fraction


def coverage(roster,rows):
    """rows: (stable route ID, primary|added|blocked, verified strict bool or None)."""
    roster = list(roster)
    if not roster or not all(type(k) is str and k.strip() for k in roster) or len(set(roster))!=len(roster):
        raise ValueError('expected nonempty unique route IDs')
    pending = set(roster)
    primary,added = [],[]
    for key,kind,outcome in rows:
        if key not in pending or kind not in ('primary','added','blocked'):
            raise ValueError('unexpected route or availability')
        pending.remove(key)
        if kind=='blocked':
            if outcome is not None:
                raise ValueError('unavailable motion has no physical result')
        else:
            if outcome is not None and type(outcome) is not bool:
                raise ValueError('only verified booleans or explicit unknowns')
            (primary if kind=='primary' else added).append(outcome)
    if pending:
        raise ValueError('represent missing results explicitly')

    def panel(eligible):
        verified = [r for r in eligible if r is not None]
        n = sum(verified)
        return dict(available=fraction(len(eligible),len(roster)),unavailable=len(roster)-len(eligible),
                    unverified=len(eligible)-len(verified),verified=len(verified),failed=len(verified)-n,
                    strict_among_verified=fraction(n,len(verified)),verified_coverage=fraction(n,len(roster)))

    return dict(registered=len(roster),primary=panel(primary),augmented=panel(primary+added),
                added=len(added),added_strict=fraction(sum(x is True for x in added),sum(x is not None for x in added)))
