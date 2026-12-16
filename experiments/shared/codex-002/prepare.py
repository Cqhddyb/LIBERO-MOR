"""Build the pre-physics pilot list and validate grouping on synthetic inputs."""

from collections import Counter
import csv
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import subprocess

from scoring import CELLS, score_batch, score_trace

HERE = Path(__file__).resolve().parent
REF = "7da7269f6cf2f5c94de0407943ecb4a7e84fc13d"


def blob(path):
    return subprocess.check_output(["git", "show", f"{REF}:{path}"], cwd=HERE.parents[2])


def inputs(name):
    text = blob(f"experiments/shared/gemini-001/{name}.csv").decode("utf-8-sig")
    return [r for r in csv.DictReader(text.splitlines()) if r["suite"] == "libero_object"]


def write_csv(name, rows):
    with (HERE / name).open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def prepare():
    candidates = [r for r in inputs("clean_candidates") if r["category"] == "libero_object_pure_c2_slot0"]
    joint = [r for r in inputs("p1a_confound_matrix") if r["slot_ood_status"] == "unseen_grasp_slot"]
    states = {r["task"]: r for r in inputs("pruned_init_and_p1bc_audit")}
    native = {r["old_obj"]: r for r in candidates}
    assert len(candidates) == len(native) == len(states) == 10 and len(joint) == 4
    assert len({frozenset((r["old_obj"], r["new_obj"])) for r in candidates}) == 10
    rows = []
    for r in candidates:
        task, a, b = r["source_task"], r["old_obj"], r["new_obj"]
        dest = r["destination"]
        bddl = blob(f"libero/libero/bddl_files/libero_object/{task}.bddl").decode()
        init = blob(f"libero/libero/init_files/libero_object/{task}.pruned_init")
        archive = sha256(init).hexdigest()
        assert archive[:16] == states[task]["init_sha256_16"] and int(states[task]["n_seeds"]) == 50
        assert f"(On {a} floor_target_object_region)" in bddl and f"(On {b} floor_other_object_region_0)" in bddl
        assert f"(In {a} {dest})" in bddl and dest == native[b]["destination"]
        assert r["new_slot"] == native[b]["old_slot"] and r["new_slot"] != r["old_slot"]
        assert r["aligned_filename_instruction"] == native[b]["source_task"].replace("_", " ")
        assert r["cell_orig_old"] == r["cell_orig_new"] == "exact_native_slot"
        assert r["cell_swap_old"] == r["cell_swap_new"] == "seen_slot_other_obj"
        for index, cell in product(range(10), CELLS):
            swapped = cell.startswith("swapped")
            wants_b = cell.endswith("_B")
            target = b if wants_b else a
            # Layout slot numbers are relative to the original source task, not global XY labels.
            slot = r["new_slot"] if wants_b != swapped else r["old_slot"]
            rows.append(dict(source_task=task, init_index=index, cell=cell, A=a, B=b,
                             instruction=native[target]["source_task"].replace("_", " "),
                             target=target, goal=f"(In {target} {dest})", target_slot=slot.split()[0],
                             exposure="seen_slot_other_obj" if swapped else "exact_native_slot",
                             init_archive_sha256=archive, physics="pending"))
    assert len(rows) == 400
    return rows, joint


def check_batches(rows):
    # These strings only model equality, never represent an actual simulator hash.
    def records(pair):
        for row in rows:
            i, cell = row["init_index"], row["cell"]
            source = f"synthetic-{row['source_task']}-{i}"
            yield dict(row, policy="mock", branch="normal", repeat=0, source_hash=source,
                       layout_hash=source + cell.split("_")[0], first_grasp=pair[i % 2][CELLS.index(cell)])

    batch = list(records(("AAAA", "BBBB")))
    alt = list(records(("AABB", "BBAA")))
    assert Counter((r["cell"], r["first_grasp"]) for r in batch) == Counter((r["cell"], r["first_grasp"]) for r in alt)
    paired = score_batch(batch)
    assert paired == score_batch(batch[::-1]) and len(paired) == 100
    patterns = [Counter(r["pattern"] for r in scores.values()) for scores in (paired, score_batch(alt))]
    assert patterns == [{"always_A": 50, "always_B": 50}, {"always_slot_1": 50, "always_slot_2": 50}]
    changes = [dict(source_hash="wrong"), dict(layout_hash="wrong"), dict(init_index=1)]
    invalid = [batch[1:], batch + batch[:1]] + [[dict(batch[0], **c), *batch[1:]] for c in changes]
    for records_bad in invalid:
        try:
            score_batch(records_bad)
        except ValueError:
            continue
        raise AssertionError("Invalid batch accepted")
    return dict(synthetic_quartets=len(paired), equal_marginal_batches=patterns, rejected_bad_batches=len(invalid))


def check_windows():
    groups = {"monotone": Counter(), "reversal": Counter()}
    names = {(0, 0): "neither", (1, 0): "new_only", (0, 1): "old_only", (1, 1): "both"}
    for frames in product(tuple(product((False, True), repeat=2)), repeat=3):
        new, old = tuple(zip(*frames))
        monotone = all(tuple(sorted(x)) == x for x in (new, old))
        group = groups["monotone" if monotone else "reversal"]
        score = score_trace(frames, 3)
        assert score["window_final"] == names[frames[-1]]
        assert score["window_ever"] == names[(any(new), any(old))]
        first = next((x for x in frames if any(x)), (False, False))
        assert score["first"] == {(0, 0): "none", (1, 0): "new", (0, 1): "old", (1, 1): "simultaneous"}[first]
        group["n"] += 1
        group["ever_differs_from_final"] += score["window_ever"] != score["window_final"]
        group["new_first_but_not_at_end"] += score["first"] == "new" and not new[-1]
    assert sum(v["n"] for v in groups.values()) == 64
    return groups


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions by running without -O")
    rows, joint = prepare()
    summary = dict(source_commit=REF, pending_rows=len(rows), separate_joint_pairs=len(joint),
                   grouping_checks=check_batches(rows), synthetic_windows=check_windows())
    write_csv("pending_quartets.csv", rows)
    write_csv("joint_pairs.csv", joint)
    text = json.dumps(summary, indent=2) + "\n"
    (HERE / "preparation.json").write_text(text, encoding="utf-8", newline="\n")
    print(text)
