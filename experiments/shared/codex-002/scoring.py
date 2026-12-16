"""Behavioral summaries for a matched quartet and a paired goal trace."""

from collections.abc import Mapping, Sequence

# Map condition IDs to first grasp identities, never to hidden model states.
CELLS = ("original_A", "original_B", "swapped_A", "swapped_B")
TARGETS = ("A", "B", "A", "B")
PATTERNS = {
    "ABAB": "requested_object",
    "BABA": "opposite_object",
    "AAAA": "always_A",
    "BBBB": "always_B",
    "AABB": "always_slot_1",
    "BBAA": "always_slot_2",
    "ABBA": "original_slot_for_request",
    "BAAB": "opposite_original_slot_for_request",
}


def score_quartet(first_grasps: Mapping[str, str]) -> dict:
    """Call for a single task pair, matched seed, policy and execution condition."""
    if set(first_grasps) != set(CELLS):
        raise ValueError("Provide one observation per cell. A missing run is not 'none'.")
    choices = tuple(first_grasps[cell] for cell in CELLS)
    if not all(x in ("A", "B", "other", "none") for x in choices):
        raise ValueError("Unknown grasp identity")
    correct = tuple(x == target for x, target in zip(choices, TARGETS))
    count = sum(correct)
    return {
        "choices": choices,
        "correct": correct,
        "selection_rate": count / 4,
        "all_correct": count == 4,
        "no_grasp": choices.count("none"),
        "other_grasp": choices.count("other"),
        "pattern": PATTERNS.get("".join(choices), "mixed"),
    }


def _state(new: bool, old: bool) -> str:
    return (("neither", "old_only"), ("new_only", "both"))[new][old]


def score_trace(frames: Sequence[tuple[bool, bool]], horizon: int) -> dict:
    """Both predicates measured on each post-action frame, numbered from 1.

    Input is a contiguous prefix. For early stops, None in a time field means
    unobserved through the last supplied frame. No terminal state is imputed.
    """
    if type(horizon) is not int or not 1 <= len(frames) <= horizon:
        raise ValueError("Expected a nonempty prefix of a positive integer horizon")
    times = [None, None]
    for t, frame in enumerate(frames, 1):
        if len(frame) != 2 or any(type(v) is not bool for v in frame):
            raise ValueError("Each frame requires two Boolean outcomes (new, old)")
        for i, flag in enumerate(frame):
            if flag and times[i] is None:
                times[i] = t
    new, old = times
    complete = len(frames) == horizon
    if new == old:
        first = "simultaneous" if new is not None else ("none" if complete else "censored")
    elif old is None or (new is not None and new < old):
        first = "new"
    else:
        first = "old"
    final = _state(*frames[-1])
    ever = _state(new is not None, old is not None)
    return {
        "observed_steps": len(frames), "horizon": horizon, "complete": complete,
        "first": first, "t_new": new, "t_old": old,
        "prefix_final": final, "prefix_ever": ever,
        "window_final": final if complete else None,
        "window_ever": ever if complete else None,
    }


def score_batch(records: Sequence[Mapping]) -> dict:
    """Pair before pooling. Each observed group must have exactly one run per cell.

    Source hashes refer to the actual initial state, not to the 50-state archive.
    Layout hashes cover the physical state after placement and exclude language.
    The caller should also verify expected groups against the run manifest.
    """
    groups = {}
    fields = ("policy", "branch", "repeat", "source_task", "A", "B", "init_index")
    for row in records:
        key = tuple(row[field] for field in fields)
        group = groups.setdefault(key, {})
        cell = row["cell"]
        if cell in group:
            raise ValueError(f"Duplicate cell {cell} in {key}")
        group[cell] = row
    if not groups:
        raise ValueError("No observed groups")
    results = {}
    for key, group in groups.items():
        if set(group) != set(CELLS):
            raise ValueError(f"Incomplete quartet {key}")
        sources = {r["source_hash"] for r in group.values()}
        if len(sources) != 1 or not all(sources):
            raise ValueError(f"Unmatched source state {key}")
        a, b, c, d = (group[cell]["layout_hash"] for cell in CELLS)
        if not a or not c or a != b or c != d or a == c:
            raise ValueError(f"Unmatched layouts {key}")
        results[key] = score_quartet({k: r["first_grasp"] for k, r in group.items()})
    return results
