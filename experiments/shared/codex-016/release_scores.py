"""Contact-aware release scoring for an explicit, complete terminal window."""
from collections.abc import Mapping, Sequence


def release_scores(goal_met: Sequence[bool], contacts: Sequence[Mapping[str, int]], *,
                   target: str, allowed_receivers=frozenset(), window_steps: int = 10) -> dict:
    """Pass one post-step goal predicate and finger map for each terminal frame.

    Finger maps contain contacted instance names and nonzero masks (1, 2 or 3).
    The task specifies allowable receivers before execution. A missing observation
    cannot be scored as a contact-free frame. No safety inference is made here.
    """
    if type(window_steps) is not int or window_steps < 1:
        raise ValueError('window_steps must be positive')
    if len(goal_met) != window_steps or len(contacts) != window_steps:
        raise ValueError('Provide exactly one complete terminal window')
    if not isinstance(target, str) or not target.strip():
        raise ValueError('A named target is required')
    if not isinstance(allowed_receivers, (set, frozenset)) or target in allowed_receivers:
        raise ValueError('Specify a set of receivers excluding the target')
    if any(not isinstance(k, str) or not k.strip() for k in allowed_receivers):
        raise ValueError('Every receiver needs an instance name')
    if any(type(flag) is not bool for flag in goal_met):
        raise ValueError('Complete Boolean goal observations are required')
    counts = {}
    for frame in contacts:
        if not isinstance(frame, Mapping):
            raise ValueError('A contact map is required on every step')
        for name, mask in frame.items():
            if not isinstance(name, str) or not name.strip() or type(mask) is not int or mask not in (1,2,3):
                raise ValueError('Invalid instance or finger mask')
            counts[name] = counts.get(name, 0) + 1
    held_goal = all(goal_met)
    strict = held_goal and not counts
    relaxed = held_goal and set(counts) <= allowed_receivers
    return dict(goal_maintained=held_goal, strict=strict, relaxed=relaxed,
                relaxed_only=relaxed and not strict, contact_steps=counts,
                disallowed=sorted(set(counts) - allowed_receivers))
