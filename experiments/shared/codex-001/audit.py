"""Reproduce Codex 001, step 01, using the original P1-A table and BDDL blobs."""

import csv
from pathlib import Path
import re
import subprocess

BASE = "40de088fe2ec9d54da6c118be68e2d0f1ee40f85"
HERE = Path(__file__).resolve().parent
BDDL = "libero/libero/bddl_files"


def git(*args):
    return subprocess.check_output(["git", *args], cwd=HERE.parents[2], encoding="utf-8")


def pairs():
    spec = git("show", f"{BASE}:BENCHMARK_V2_1_CAPABILITY_SPEC.md")
    table = spec.split("#### Probe P1-A:", 1)[1].split("#### Probe P1-B:", 1)[0]
    for line in table.splitlines():
        if line.startswith("| `libero_"):
            suite, level, source, _, new, old = [
                cell.strip().strip("`") for cell in line.strip("|").split("|")
            ]
            yield suite, level, source, clauses(old), clauses(new)


def clauses(cell):
    return {tuple(clause.split()) for clause in re.findall(r"\(([^()]+)\)", cell)}


def sections(text):
    # Read the nested lists without importing the simulator or executing BDDL.
    stack = [[]]
    for token in re.findall(r"\(|\)|[^\s()]+", re.sub(r";[^\n]*", "", text)):
        if token == "(":
            stack.append([])
        elif token == ")":
            node = stack.pop()
            stack[-1].append(node)
        else:
            stack[-1].append(token)
    if len(stack) != 1 or len(stack[0]) != 1:
        raise ValueError("Malformed BDDL")
    return {node[0]: node[1:] for node in stack[0][0][1:]}


def declared(tokens):
    # A type may cover several instances, e.g. plate_1 plate_2 - plate.
    names = set()
    while tokens:
        split = tokens.index("-")
        names.update(tokens[:split])
        tokens = tokens[split + 2:]
    return names


def audit(files, suite, level, source, old, new):
    row = dict(suite=suite, level=level, source=source, status="review", bddl="",
               old_matches="", shared="", old_only="", new_only="", supports="", reason="")
    prefix = f"{BDDL}/{suite}/" + source.split("...")[0]
    matches = [p for p in files if p.startswith(prefix) and p.endswith(".bddl")]
    if len(matches) != 1:
        row["reason"] = f"source matches: {len(matches)}"
        return row
    row["bddl"] = matches[0]
    scene = sections(git("show", f"{BASE}:{matches[0]}"))
    goal, = scene[":goal"]
    atoms = goal[1:] if goal[0].lower() == "and" else [goal]
    row["old_matches"] = {tuple(atom) for atom in atoms} == old
    objects = declared(scene[":objects"])
    bodies = objects | declared(scene[":fixtures"])
    regions = {f"{item[1]}_{name}" for name, *data in scene[":regions"]
               for item in data if item[0] == ":target" and item[1] in bodies}
    for key, group in [("shared", old & new), ("old_only", old - new), ("new_only", new - old)]:
        row[key] = " & ".join(" ".join(atom) for atom in sorted(group))
    moved = sorted({a[1] for a in old ^ new if a[0] in {"In", "On"}})
    supports = {obj: [a[2] for a in scene[":init"] if a[:2] == ["On", obj]] for obj in moved}
    row["supports"] = " | ".join(f"{k}={'/'.join(v)}" for k, v in supports.items())
    missing = {arg for atom in old | new for arg in atom[1:]} - bodies - regions
    if not row["old_matches"]:
        row["reason"] = "source goal mismatch"
    elif missing:
        row["reason"] = "undeclared: " + ", ".join(sorted(missing))
    elif len(old - new) != 1 or len(new - old) != 1:
        row.update(status="separate", reason="multiple changed placements")
    else:
        a, = old - new
        b, = new - old
        if not (len(a) == len(b) == 3 and a[0] == b[0] in {"In", "On"} and a[2] == b[2]):
            row["reason"] = "relation or destination changed"
        elif len(moved) != 2 or not objects.issuperset(moved):
            row["reason"] = "need two distinct declared objects"
        elif any(len(v) != 1 or v[0] not in bodies | regions for v in supports.values()):
            row["reason"] = "unresolved initial support"
        elif supports[a[1]] == supports[b[1]]:
            row["reason"] = "same initial support"
        else:
            row.update(status="candidate", reason="same destination, distinct objects and supports")
    return row


def main():
    files = git("ls-tree", "-r", "--name-only", BASE, BDDL).splitlines()
    rows = [audit(files, *pair) for pair in pairs()]
    if len(rows) != 12 or len({(r["suite"], r["source"]) for r in rows}) != 12:
        raise ValueError("Expected 12 distinct P1-A source rows")
    with (HERE / "pairs.csv").open("w", encoding="utf-8", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    for status in ("candidate", "separate", "review"):
        print(status, sum(r["status"] == status for r in rows), "/", len(rows))


if __name__ == "__main__":
    main()
