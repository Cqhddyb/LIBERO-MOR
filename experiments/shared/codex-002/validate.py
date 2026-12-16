"""Exhaustive, deterministic checks for Codex 002. No model inference."""

from collections import Counter
from itertools import product
import json
from pathlib import Path

from scoring import CELLS, score_quartet, score_trace


def check_quartets():
    scores = Counter()
    patterns = Counter()
    for values in product(("A", "B", "other", "none"), repeat=4):
        row = score_quartet(dict(zip(CELLS, values)))
        assert row["choices"] == values
        assert row["other_grasp"] == values.count("other")
        assert row["no_grasp"] == values.count("none")
        assert row["selection_rate"] == sum(x == t for x, t in zip(values, "ABAB")) / 4
        assert row["all_correct"] == (values == tuple("ABAB"))
        scores[row["selection_rate"]] += 1
        patterns[row["pattern"]] += 1
    assert sum(scores.values()) == 256
    assert patterns["mixed"] == 248
    for missing in CELLS:
        try:
            score_quartet({k: "none" for k in CELLS if k != missing})
        except ValueError:
            continue
        raise AssertionError("A missing cell was counted")

    # Generate the choices from physical slot assignments, independently of the scorer.
    rules = {
        "requested_object": lambda layout, i: "AB"[i],
        "opposite_object": lambda layout, i: "BA"[i],
        "always_A": lambda layout, i: "A",
        "always_B": lambda layout, i: "B",
        "always_slot_1": lambda layout, i: layout[0],
        "always_slot_2": lambda layout, i: layout[1],
        "original_slot_for_request": lambda layout, i: layout[i],
        "opposite_original_slot_for_request": lambda layout, i: layout[1 - i],
    }
    examples = {}
    for name, rule in rules.items():
        values = [rule(layout, i) for layout in ("AB", "BA") for i in (0, 1)]
        result = score_quartet(dict(zip(CELLS, values)))
        assert result["pattern"] == name
        examples[name] = {"first_grasps": values, "rate": result["selection_rate"]}
    return {"n": sum(scores.values()), "selection_rate_histogram": dict(sorted(scores.items())),
            "pattern_counts": dict(patterns), "reference_behaviors": examples}


def check_traces():
    flip = {"old": "new", "new": "old", "none": "none", "simultaneous": "simultaneous"}
    counts = Counter()
    diffs = {"stop_on_new": Counter(), "stop_on_old": Counter()}
    for frames in product(tuple(product((False, True), repeat=2)), repeat=3):
        full = score_trace(frames, 3)
        reverse = score_trace([(o, n) for n, o in frames], 3)
        assert reverse["first"] == flip[full["first"]]
        assert (reverse["t_new"], reverse["t_old"]) == (full["t_old"], full["t_new"])
        assert full["complete"]
        counts[full["first"]] += 1
        for i, name in enumerate(diffs):
            end = next((t for t, step in enumerate(frames, 1) if step[i]), 3)
            cut = score_trace(frames[:end], 3)
            assert cut["first"] == full["first"]
            if end < 3:
                assert not cut["complete"] and cut["window_ever"] is None and cut["window_final"] is None
            diffs[name]["truncated"] += end < 3
            for key in ("ever", "final"):
                diffs[name][f"{key}_changed_if_prefix_used"] += cut[f"prefix_{key}"] != full[f"window_{key}"]
            diffs[name]["both_ever_missed"] += full["window_ever"] == "both" and cut["prefix_ever"] != "both"
    assert sum(counts.values()) == 64
    assert diffs["stop_on_new"] == diffs["stop_on_old"]
    assert score_trace([(False, False)], 3)["first"] == "censored"
    example = [(True, False), (False, True), (False, False)]
    full = score_trace(example, 3)
    assert (full["first"], full["window_ever"], full["window_final"]) == ("new", "both", "neither")
    return {"n": sum(counts.values()), "first_counts": counts, "prefix_bias": diffs,
            "example": {"frames_new_old": example, "full": full, "stop_on_new": score_trace(example[:1], 3)}}


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run without -O to enable consistency checks")
    report = {"source": "synthetic enumeration only", "quartets": check_quartets(), "traces": check_traces()}
    text = json.dumps(report, indent=2) + "\n"
    Path(__file__).with_name("summary.json").write_text(text, encoding="utf-8", newline="\n")
    print(text)
