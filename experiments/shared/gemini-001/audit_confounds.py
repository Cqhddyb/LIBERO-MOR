"""Reproduce Gemini 001, step 01: static confound, prompt/level drift, candidate-pool,
and .pruned_init / P1-B / P1-C mapping audit pinned strictly to commit 40de088.

Uses only the Python standard library (zero third-party dependencies).
"""

from __future__ import annotations

import codecs
import csv
import hashlib
import io
import json
import math
import pickle
import re
import struct
import subprocess
import zipfile
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

BASE = "40de088fe2ec9d54da6c118be68e2d0f1ee40f85"
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
BDDL_ROOT = "libero/libero/bddl_files"
INIT_ROOT = "libero/libero/init_files"
CORE_SUITES = ("libero_object", "libero_goal", "libero_10", "libero_spatial")
ALL_SUITES = ("libero_object", "libero_goal", "libero_10", "libero_spatial")


def git_text(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=REPO, encoding="utf-8")


def git_bytes(*args: str) -> bytes:
    return subprocess.check_output(["git", *args], cwd=REPO)


def parse_bddl_sections(text: str) -> dict[str, list[Any]]:
    stack: list[list[Any]] = [[]]
    cleaned = re.sub(r";[^\n]*", "", text)
    for token in re.findall(r"\(|\)|[^\s()]+", cleaned):
        if token == "(":
            stack.append([])
        elif token == ")":
            node = stack.pop()
            stack[-1].append(node)
        else:
            stack[-1].append(token)
    if len(stack) != 1 or len(stack[0]) != 1:
        raise ValueError("Malformed BDDL S-expression")
    return {node[0]: node[1:] for node in stack[0][0][1:]}


def parse_typed_declarations(tokens: list[str]) -> dict[str, str]:
    """Return {instance_name: type_name} from a BDDL :objects or :fixtures token list."""
    mapping: dict[str, str] = {}
    rest = list(tokens)
    while rest:
        split = rest.index("-")
        type_name = rest[split + 1]
        for inst in rest[:split]:
            mapping[inst] = type_name
        rest = rest[split + 2 :]
    return mapping


def parse_regions(section: list[Any], bodies: set[str]) -> dict[str, tuple[float, float, float, float] | None]:
    """Return {f'{target}_{region_name}': (xmin, ymin, xmax, ymax) or None}."""
    out: dict[str, tuple[float, float, float, float] | None] = {}
    for reg in section:
        rname = reg[0]
        target = None
        box = None
        for item in reg[1:]:
            if item[0] == ":target":
                target = item[1]
            elif item[0] == ":ranges":
                coords = [round(float(v), 6) for v in item[1][0]]
                if len(coords) != 4:
                    raise ValueError(f"Expected 4 range coords in {rname}, got {coords}")
                box = (coords[0], coords[1], coords[2], coords[3])
        if target is not None and target in bodies:
            out[f"{target}_{rname}"] = box
    return out


def parse_goal_atoms(goal_section: list[Any]) -> set[tuple[str, ...]]:
    (goal,) = goal_section
    atoms = goal[1:] if goal[0].lower() == "and" else [goal]
    return {tuple(atom) for atom in atoms}


def parse_init_supports(init_section: list[Any]) -> dict[str, list[tuple[str, str]]]:
    """Return {obj: [(pred, support), ...]} supporting both On and In predicates."""
    supports: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for atom in init_section:
        if len(atom) == 3 and atom[0] in {"On", "In"}:
            supports[atom[1]].append((atom[0], atom[2]))
    return supports


def grab_language_from_filename(filename: str) -> str:
    """Exact mirror of libero/libero/benchmark/__init__.py:grab_language_from_filename."""
    if "_language_" in filename:
        raise ValueError(f"Unexpected legacy _language_ filename: {filename}")
    if filename[0].isupper():
        if "SCENE10" in filename:
            lang = " ".join(filename[filename.find("SCENE") + 8 :].split("_"))
        else:
            lang = " ".join(filename[filename.find("SCENE") + 7 :].split("_"))
    else:
        lang = " ".join(filename.split("_"))
    end = lang.find(".bddl")
    return lang[:end] if end != -1 else lang


def box_distances_cm(
    a: tuple[float, float, float, float] | None,
    b: tuple[float, float, float, float] | None,
) -> tuple[float | None, float | None, float | None]:
    """Return (min_dist_cm, center_dist_cm, max_dist_cm) between two 2D axis-aligned boxes."""
    if a is None or b is None:
        return None, None, None
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b
    acx, acy = (ax1 + ax2) / 2.0, (ay1 + ay2) / 2.0
    bcx, bcy = (bx1 + bx2) / 2.0, (by1 + by2) / 2.0
    center = math.hypot(acx - bcx, acy - bcy) * 100.0
    dx_min = max(0.0, bx1 - ax2, ax1 - bx2)
    dy_min = max(0.0, by1 - ay2, ay1 - by2)
    min_d = math.hypot(dx_min, dy_min) * 100.0
    dx_max = max(abs(ax2 - bx1), abs(bx2 - ax1))
    dy_max = max(abs(ay2 - by1), abs(by2 - ay1))
    max_d = math.hypot(dx_max, dy_max) * 100.0
    return round(min_d, 2), round(center, 2), round(max_d, 2)


def fmt_box(box: tuple[float, float, float, float] | None) -> str:
    if box is None:
        return ""
    return f"[{box[0]:.3f},{box[1]:.3f},{box[2]:.3f},{box[3]:.3f}]"


# ---------------------------------------------------------------------------
# Pure-stdlib restricted unpickler for PyTorch-zipped numpy .pruned_init files
# ---------------------------------------------------------------------------


class _MiniDtype:
    def __init__(self, desc: str, align: bool = False, copy: bool = False) -> None:
        self.desc = desc
        self.endian = "<"

    def __setstate__(self, state: tuple[Any, ...]) -> None:
        # state = (version, byteorder, subok, names, fields, elsize, alignment, flags)
        self.endian = state[1]


class _MiniArray:
    def __init__(self, shape: tuple[int, ...] = (0,), dtype: Any = None) -> None:
        self.shape = shape
        self.dtype = dtype
        self.is_fortran = False
        self.raw_bytes = b""

    def __setstate__(self, state: tuple[Any, ...]) -> None:
        _ver, shape, dtype, is_fortran, raw = state
        self.shape = tuple(int(x) for x in shape)
        self.dtype = dtype
        self.is_fortran = bool(is_fortran)
        if isinstance(raw, bytes):
            self.raw_bytes = raw
        elif isinstance(raw, str):
            self.raw_bytes = raw.encode("latin1")
        else:
            raise TypeError(f"Unsupported raw array payload type: {type(raw)}")


def _mini_reconstruct(cls: Any, shape: tuple[int, ...], dtype_code: bytes) -> _MiniArray:
    return cls(shape, dtype_code)


class _RestrictedNumpyUnpickler(pickle.Unpickler):
    ALLOWED = {
        ("numpy.core.multiarray", "_reconstruct"): _mini_reconstruct,
        ("numpy._core.multiarray", "_reconstruct"): _mini_reconstruct,
        ("numpy", "ndarray"): _MiniArray,
        ("numpy", "dtype"): _MiniDtype,
        ("_codecs", "encode"): codecs.encode,
    }

    def find_class(self, module: str, name: str) -> Any:
        key = (module, name)
        if key not in self.ALLOWED:
            raise ValueError(f"Disallowed pickle global: {module}.{name}")
        return self.ALLOWED[key]


def load_pruned_init_stdlib(raw_zip_bytes: bytes) -> tuple[tuple[int, int], list[list[float]], bool]:
    """Decode a .pruned_init archive into ((n_seeds, state_dim), rows, has_nan_or_inf)."""
    with zipfile.ZipFile(io.BytesIO(raw_zip_bytes)) as zf:
        pkl_members = [n for n in zf.namelist() if n.endswith("data.pkl")]
        if len(pkl_members) != 1:
            raise ValueError(f"Expected 1 data.pkl in archive, found {zf.namelist()}")
        arr = _RestrictedNumpyUnpickler(io.BytesIO(zf.read(pkl_members[0]))).load()
    if not isinstance(arr, _MiniArray):
        raise ValueError(f"Unexpected root object type: {type(arr)}")
    if len(arr.shape) != 2:
        raise ValueError(f"Expected 2D array, got shape {arr.shape}")
    if arr.is_fortran:
        raise ValueError("Fortran-order array unsupported")
    dtype_desc = arr.dtype.desc if isinstance(arr.dtype, _MiniDtype) else str(arr.dtype)
    endian = arr.dtype.endian if isinstance(arr.dtype, _MiniDtype) else "<"
    if dtype_desc not in {"f8", "float64", "<f8"}:
        raise ValueError(f"Unsupported dtype {dtype_desc}")
    if endian not in {"<", "=", "|"}:
        raise ValueError(f"Unsupported endianness {endian}")
    n_rows, n_cols = arr.shape
    expected_bytes = n_rows * n_cols * 8
    if len(arr.raw_bytes) != expected_bytes:
        raise ValueError(f"Byte length mismatch: {len(arr.raw_bytes)} != {expected_bytes}")
    vals = struct.unpack(f"<{n_rows * n_cols}d", arr.raw_bytes)
    has_bad = any(math.isnan(v) or math.isinf(v) for v in vals)
    rows = [list(vals[i * n_cols : (i + 1) * n_cols]) for i in range(n_rows)]
    return (n_rows, n_cols), rows, has_bad


# ---------------------------------------------------------------------------
# Spec parsing helpers
# ---------------------------------------------------------------------------


def parse_clauses(cell: str) -> set[tuple[str, ...]]:
    return {tuple(c.split()) for c in re.findall(r"\(([^()]+)\)", cell)}


def parse_p1a_table(spec_text: str) -> list[dict[str, Any]]:
    table = spec_text.split("#### Probe P1-A:", 1)[1].split("#### Probe P1-B:", 1)[0]
    rows = []
    for line in table.splitlines():
        if line.startswith("| `libero_"):
            suite, level, source, new_inst, new_pred, old_pred = [
                cell.strip().strip("`") for cell in line.strip("|").split("|")
            ]
            rows.append(
                {
                    "suite": suite,
                    "spec_level": level,
                    "source": source,
                    "spec_new_lang": new_inst.strip('"'),
                    "new_goal": parse_clauses(new_pred),
                    "old_goal": parse_clauses(old_pred),
                }
            )
    if len(rows) != 12:
        raise ValueError(f"Expected 12 P1-A rows, parsed {len(rows)}")
    return rows


def parse_p1bc_spec(spec_text: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    p1b_block = spec_text.split("#### Probe P1-B:", 1)[1].split("#### Probe P1-C:", 1)[0]
    p1c_block = spec_text.split("#### Probe P1-C:", 1)[1].split("### 7.3", 1)[0]

    p1b: list[dict[str, Any]] = []
    for line in p1b_block.splitlines():
        m = re.match(r"^\s*-\s*`(libero_[a-z0-9_]+)`\s*\((\d+)\):\s*(.+)$", line)
        if m:
            suite, expected_n, rest = m.group(1), int(m.group(2)), m.group(3)
            tokens = re.findall(r"`([^`]+)`", rest)
            if len(tokens) != expected_n:
                raise ValueError(f"P1-B {suite}: expected {expected_n} tasks, found {tokens}")
            for tok in tokens:
                p1b.append({"probe": "P1-B", "suite": suite, "spec_token": tok, "spec_note": rest.strip()})

    p1c: list[dict[str, Any]] = []
    for line in p1c_block.splitlines():
        m = re.match(r"^\s*-\s*`(libero_[a-z0-9_]+)`\s*\((\d+)\):\s*(.+)$", line)
        if m:
            suite, expected_n, rest = m.group(1), int(m.group(2)), m.group(3)
            if suite == "libero_10":
                # Format: `LIVING_ROOM_SCENE5` (...) + `LIVING_ROOM_SCENE6` (...)
                parts = re.split(r"\s+\+\s+(?=`[A-Z])", rest)
                if len(parts) != expected_n:
                    raise ValueError(f"P1-C {suite}: expected {expected_n} parts, got {parts}")
                for part in parts:
                    toks = re.findall(r"`([^`]+)`", part)
                    named = []
                    for t in toks[1:]:
                        for sub in re.findall(r"[a-z][a-z0-9_]*_\d+", t):
                            if sub not in named:
                                named.append(sub)
                    p1c.append(
                        {
                            "probe": "P1-C",
                            "suite": suite,
                            "spec_token": toks[0],
                            "named_entities": named,
                            "spec_note": part.strip(),
                        }
                    )
            else:
                head, _, tail = rest.partition(" — ")
                tokens = re.findall(r"`([^`]+)`", head)
                if len(tokens) != expected_n:
                    raise ValueError(f"P1-C {suite}: expected {expected_n} tasks, found {tokens}")
                tail_entities = [
                    t
                    for t in re.findall(r"`([^`]+)`", tail)
                    if re.fullmatch(r"[a-z0-9_]+_\d+", t) or "↔" in t
                ]
                expanded_entities: list[str] = []
                for ent in tail_entities:
                    for sub in re.findall(r"[a-z][a-z0-9_]*_\d+", ent):
                        if sub not in expanded_entities:
                            expanded_entities.append(sub)
                for tok in tokens:
                    p1c.append(
                        {
                            "probe": "P1-C",
                            "suite": suite,
                            "spec_token": tok,
                            "named_entities": expanded_entities,
                            "spec_note": tail.strip(),
                        }
                    )

    if len(p1b) != 8 or len(p1c) != 8:
        raise ValueError(f"Expected 8 P1-B and 8 P1-C tasks, got {len(p1b)} and {len(p1c)}")
    return p1b, p1c


# ---------------------------------------------------------------------------
# Main audit
# ---------------------------------------------------------------------------


def load_all_bddls() -> dict[str, dict[str, dict[str, Any]]]:
    tree_files = git_text("ls-tree", "-r", "--name-only", BASE, BDDL_ROOT).splitlines()
    data: dict[str, dict[str, dict[str, Any]]] = {s: {} for s in ALL_SUITES}
    for path in tree_files:
        if not path.endswith(".bddl"):
            continue
        parts = path.split("/")
        suite = parts[3]
        if suite not in data:
            continue
        filename = parts[4]
        stem = filename[:-5]
        sec = parse_bddl_sections(git_text("show", f"{BASE}:{path}"))
        objs = parse_typed_declarations(sec[":objects"])
        fixtures = parse_typed_declarations(sec[":fixtures"])
        bodies = set(objs) | set(fixtures)
        regions = parse_regions(sec[":regions"], bodies)
        goal = parse_goal_atoms(sec[":goal"])
        supports = parse_init_supports(sec[":init"])
        bddl_lang = " ".join(sec[":language"])
        fn_lang = grab_language_from_filename(filename)
        goal_moved_objs = sorted({a[1] for a in goal if a[0] in {"On", "In"} and a[1] in objs})
        objs_ordered = list(objs.items())
        fixtures_ordered = list(fixtures.items())
        data[suite][stem] = {
            "suite": suite,
            "stem": stem,
            "path": path,
            "objects": objs,
            "fixtures": fixtures,
            "objects_order": objs_ordered,
            "fixtures_order": fixtures_ordered,
            "bodies": bodies,
            "regions": regions,
            "goal": goal,
            "supports": supports,
            "bddl_lang": bddl_lang,
            "fn_lang": fn_lang,
            "goal_moved_objs": goal_moved_objs,
        }
    expected_counts = {
        "libero_object": 10,
        "libero_goal": 10,
        "libero_10": 10,
        "libero_spatial": 10,
    }
    for s, n in expected_counts.items():
        if len(data[s]) != n:
            raise ValueError(f"Suite {s}: expected {n} BDDLs, found {len(data[s])}")
    libero90_files = [p for p in tree_files if "/libero_90/" in p and p.endswith(".bddl")]
    if libero90_files:
        raise ValueError(f"Unexpected libero_90 files in {BASE}: {len(libero90_files)}")
    return data


def build_suite_training_slot_index(bddls: dict[str, dict[str, dict[str, Any]]]) -> dict[str, Any]:
    """For each core suite, collect every (box) used by goal-moved target objects across training tasks."""
    suite_target_boxes: dict[str, set[tuple[float, float, float, float]]] = defaultdict(set)
    native_obj_boxes: dict[str, dict[str, set[tuple[float, float, float, float]]]] = defaultdict(
        lambda: defaultdict(set)
    )
    for suite in CORE_SUITES:
        for task in bddls[suite].values():
            for obj in task["goal_moved_objs"]:
                for _pred, sup in task["supports"].get(obj, []):
                    box = task["regions"].get(sup)
                    if box is not None:
                        suite_target_boxes[suite].add(box)
                        native_obj_boxes[suite][obj].add(box)

    # Canonical Slot A..F labels for libero_object sorted by frequency then region order
    obj_slot_boxes: dict[tuple[float, float, float, float], str] = {}
    slot_order = [
        (-0.145, -0.265, -0.095, -0.215),  # Slot A (target_object_region in 5 tasks)
        (0.025, -0.125, 0.075, -0.075),    # Slot B (target_object_region in 5 tasks)
        (-0.175, 0.035, -0.125, 0.085),    # Slot C (other_object_region_1)
        (0.075, -0.225, 0.125, -0.175),    # Slot D (other_object_region_2)
        (0.125, 0.005, 0.175, 0.055),      # Slot E (other_object_region_3)
        (-0.225, -0.105, -0.175, -0.055),  # Slot F (other_object_region_4)
    ]
    for label, coords in zip("ABCDEF", slot_order):
        obj_slot_boxes[coords] = f"Slot_{label}"

    return {
        "suite_target_boxes": suite_target_boxes,
        "native_obj_boxes": native_obj_boxes,
        "obj_slot_labels": obj_slot_boxes,
    }


def classify_slot_ood(
    suite: str,
    new_obj: str,
    new_box: tuple[float, float, float, float] | None,
    slot_idx: dict[str, Any],
) -> str:
    if new_box is None:
        return "no_box_coords"
    native_boxes = slot_idx["native_obj_boxes"][suite].get(new_obj, set())
    if new_box in native_boxes:
        return "exact_native_slot"
    if new_box in slot_idx["suite_target_boxes"][suite]:
        return "seen_slot_other_obj"
    return "unseen_grasp_slot"


def audit_prompt_and_vocab(
    suite: str,
    task: dict[str, Any],
    spec_new_lang: str,
    new_obj: str,
    bddls: dict[str, dict[str, dict[str, Any]]],
) -> tuple[str, list[str]]:
    """Compare spec counterfactual prompt against filename-derived vs BDDL-derived conventions."""
    fn_lang = task["fn_lang"]
    bddl_lang = task["bddl_lang"]
    suite_fn_langs = [t["fn_lang"].lower() for t in bddls[suite].values()]
    suite_bddl_langs = [t["bddl_lang"].lower() for t in bddls[suite].values()]
    all_fn_langs = [t["fn_lang"].lower() for s in ALL_SUITES for t in bddls[s].values()]
    all_bddl_langs = [t["bddl_lang"].lower() for s in ALL_SUITES for t in bddls[s].values()]

    flags: list[str] = []
    lower_new = spec_new_lang.lower()

    # Check template prefix/structure match against grab_language_from_filename vs BDDL :language
    if suite == "libero_object":
        if lower_new.startswith("pick up the ") and fn_lang.lower().startswith("pick up the "):
            template_match = "filename_style"
        elif lower_new.startswith("pick the ") and bddl_lang.lower().startswith("pick the "):
            template_match = "bddl_style"
        else:
            template_match = "mixed_or_custom"
        # Check exact membership in libero_object filename-derived task instructions
        if lower_new not in suite_fn_langs:
            flags.append("not_exact_suite_filename_prompt")
    elif suite == "libero_goal":
        if "top layer of the drawer" in lower_new:
            template_match = "bddl_style"
            if "top layer of the drawer" not in fn_lang.lower():
                flags.append("template_drift_bddl_vs_filename(top_layer_of_the_drawer_vs_top_drawer)")
        elif fn_lang.lower().split()[0] == lower_new.split()[0]:
            template_match = "filename_style"
        else:
            template_match = "mixed_or_custom"
        # Verify new_obj phrase appears in suite filename instructions
        obj_phrase_map = {
            "cream_cheese_1": "cream cheese",
            "wine_bottle_1": "wine bottle",
            "akita_black_bowl_1": "bowl",
        }
        phrase = obj_phrase_map.get(new_obj, "")
        if phrase and not any(phrase in s for s in suite_fn_langs):
            flags.append(f"unseen_object_phrase({phrase})")
    elif suite == "libero_10":
        template_match = "filename_style"
        if "white porcelain mug" in lower_new:
            in_suite_fn = any("white porcelain mug" in s for s in suite_fn_langs)
            in_all_fn = any("white porcelain mug" in s for s in all_fn_langs)
            in_all_bddl = any("white porcelain mug" in s for s in all_bddl_langs)
            if not in_suite_fn:
                flags.append(
                    f"ood_lexical_phrase(white_porcelain_mug;in_libero10=0,in_core40_fn={int(in_all_fn)},in_core40_bddl={int(in_all_bddl)};libero10_uses_white_mug)"
                )
    else:
        template_match = "other"

    return template_match, flags


def resolve_dest_type(dest: str, task: dict[str, Any]) -> str:
    if dest in task["objects"]:
        return f"object:{task['objects'][dest]}"
    if dest in task["fixtures"]:
        return f"fixture:{task['fixtures'][dest]}"
    for body_name, btype in list(task["objects"].items()) + list(task["fixtures"].items()):
        if dest.startswith(body_name + "_"):
            kind = "object_region" if body_name in task["objects"] else "fixture_region"
            return f"{kind}:{btype}"
    return "unknown"


def fmt_native_slots(
    suite: str,
    obj: str,
    slot_idx: dict[str, Any],
) -> str:
    boxes = sorted(slot_idx["native_obj_boxes"][suite].get(obj, set()))
    parts = []
    for b in boxes:
        lbl = slot_idx["obj_slot_labels"].get(b, "") if suite == "libero_object" else ""
        parts.append(f"{lbl}{fmt_box(b)}" if lbl else fmt_box(b))
    return ";".join(parts) if parts else "none_in_suite"


def run_p1a_audit(
    spec_text: str,
    bddls: dict[str, dict[str, dict[str, Any]]],
    slot_idx: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    p1a_rows = parse_p1a_table(spec_text)
    same_suite_goals = {
        s: {frozenset(t["goal"]) for t in bddls[s].values()} for s in CORE_SUITES
    }
    other_core_goals = {
        s: {frozenset(t["goal"]) for os in CORE_SUITES if os != s for t in bddls[os].values()}
        for s in CORE_SUITES
    }

    results: list[dict[str, Any]] = []
    for idx, item in enumerate(p1a_rows, 1):
        suite = item["suite"]
        prefix = item["source"].split("...")[0]
        matches = [stem for stem in bddls[suite] if stem.startswith(prefix)]
        if len(matches) != 1:
            raise ValueError(f"P1-A row {idx} source {item['source']} matched {matches}")
        task = bddls[suite][matches[0]]
        old_goal = item["old_goal"]
        new_goal = item["new_goal"]
        if task["goal"] != old_goal:
            raise ValueError(f"P1-A row {idx} old_goal mismatch with BDDL")

        shared = old_goal & new_goal
        old_only = old_goal - new_goal
        new_only = new_goal - old_goal
        multi = len(old_only) != 1 or len(new_only) != 1
        codex_status = "separate" if multi else "candidate"

        if multi:
            old_obj = " & ".join(sorted({a[1] for a in old_only}))
            new_obj = " & ".join(sorted({a[1] for a in new_only}))
            dest = " & ".join(sorted({a[2] for a in old_only | new_only}))
            pair_objs = sorted({a[1] for a in old_only})
            pair_dests = sorted({a[2] for a in old_only | new_only})
            sup_a = task["supports"][pair_objs[0]][0][1]
            sup_b = task["supports"][pair_objs[1]][0][1]
            box_a = task["regions"].get(sup_a)
            box_b = task["regions"].get(sup_b)
            min_d, ctr_d, max_d = box_distances_cm(box_a, box_b)
            slot_ood = "multi_placement_swap"
            true_level = "multi_placement_swap"
            level_match = item["spec_level"] == "Swap"
            template_match = "filename_style"
            lex_flags: list[str] = []
            confounds = ["multi_placement_swap_exclude_from_single_obj"]
            old_sup_str = f"{pair_objs[0]}={sup_a}"
            new_sup_str = f"{pair_objs[1]}={sup_b}"
            old_box_str = fmt_box(box_a)
            new_box_str = fmt_box(box_b)
            old_slot_lbl = ""
            new_slot_lbl = ""
            old_obj_type = " & ".join(task["objects"][o] for o in pair_objs)
            new_obj_type = old_obj_type
            dest_type = " & ".join(resolve_dest_type(d, task) for d in pair_dests)
            old_native = " | ".join(f"{o}:{fmt_native_slots(suite, o, slot_idx)}" for o in pair_objs)
            new_native = old_native
            cell_orig_old = "multi_placement_swap"
            cell_orig_new = "multi_placement_swap"
            cell_swap_old = "multi_placement_swap"
            cell_swap_new = "multi_placement_swap"
            sym_2x2 = "not_applicable_multi_placement"
        else:
            (a,) = old_only
            (b,) = new_only
            old_obj, new_obj, dest = a[1], b[1], a[2]
            old_sup = task["supports"][old_obj][0][1]
            new_sup = task["supports"][new_obj][0][1]
            old_box = task["regions"].get(old_sup)
            new_box = task["regions"].get(new_sup)
            min_d, ctr_d, max_d = box_distances_cm(old_box, new_box)
            slot_ood = classify_slot_ood(suite, new_obj, new_box, slot_idx)
            old_slot_lbl = slot_idx["obj_slot_labels"].get(old_box, "") if suite == "libero_object" else ""
            new_slot_lbl = slot_idx["obj_slot_labels"].get(new_box, "") if suite == "libero_object" else ""
            old_obj_type = task["objects"][old_obj]
            new_obj_type = task["objects"][new_obj]
            dest_type = resolve_dest_type(dest, task)
            old_native = fmt_native_slots(suite, old_obj, slot_idx)
            new_native = fmt_native_slots(suite, new_obj, slot_idx)

            # Classify all 4 cells of the 2x2 (layout x instruction) factorial
            cell_orig_old = classify_slot_ood(suite, old_obj, old_box, slot_idx)
            cell_orig_new = classify_slot_ood(suite, new_obj, new_box, slot_idx)
            cell_swap_old = classify_slot_ood(suite, old_obj, new_box, slot_idx)
            cell_swap_new = classify_slot_ood(suite, new_obj, old_box, slot_idx)
            all4 = (cell_orig_old, cell_orig_new, cell_swap_old, cell_swap_new)
            if "unseen_grasp_slot" in all4:
                sym_2x2 = "asymmetric_has_unseen_grasp_slot"
            elif cell_orig_old == cell_orig_new == "exact_native_slot" and cell_swap_old == cell_swap_new:
                sym_2x2 = "symmetric_all_seen_grasp_slots"
            else:
                sym_2x2 = "all_seen_slots_mixed"

            fgoal = frozenset(new_goal)
            if fgoal in same_suite_goals[suite]:
                true_level = "in_suite_task_bank_L1"
                level_match = item["spec_level"] == "L1"
            elif fgoal in other_core_goals[suite]:
                true_level = "seen_in_other_core_suite_only"
                level_match = False
            else:
                true_level = "unseen_in_core40_L2"
                level_match = item["spec_level"] == "L2"

            template_match, lex_flags = audit_prompt_and_vocab(
                suite, task, item["spec_new_lang"], new_obj, bddls
            )

            confounds = []
            if slot_ood != "exact_native_slot":
                confounds.append(f"slot_ood:{slot_ood}")
            if not level_match:
                confounds.append(f"level_mismatch:spec={item['spec_level']},ref_bank={true_level}")
            confounds.extend(lex_flags)
            old_sup_str = old_sup
            new_sup_str = new_sup
            old_box_str = fmt_box(old_box)
            new_box_str = fmt_box(new_box)

        results.append(
            {
                "row_id": idx,
                "suite": suite,
                "spec_level": item["spec_level"],
                "true_level": true_level,
                "level_matches_spec": level_match,
                "codex_status": codex_status,
                "source_task": task["stem"],
                "old_obj": old_obj,
                "new_obj": new_obj,
                "destination": dest,
                "shared_clauses": " & ".join(" ".join(c) for c in sorted(shared)),
                "old_support": old_sup_str,
                "old_slot_label": old_slot_lbl,
                "old_box": old_box_str,
                "new_support": new_sup_str,
                "new_slot_label": new_slot_lbl,
                "new_box": new_box_str,
                "box_min_dist_cm": min_d,
                "box_center_dist_cm": ctr_d,
                "box_max_dist_cm": max_d,
                "slot_ood_status": slot_ood,
                "orig_filename_lang": task["fn_lang"],
                "orig_bddl_lang": task["bddl_lang"],
                "spec_new_lang": item["spec_new_lang"],
                "template_source_match": template_match,
                "lexical_or_template_flags": "; ".join(lex_flags),
                "confound_flags": "; ".join(confounds) if confounds else "clean",
                "old_obj_type": old_obj_type,
                "new_obj_type": new_obj_type,
                "dest_type": dest_type,
                "old_obj_native_slots": old_native,
                "new_obj_native_slots": new_native,
                "cell_orig_old": cell_orig_old,
                "cell_orig_new": cell_orig_new,
                "cell_swap_old": cell_swap_old,
                "cell_swap_new": cell_swap_new,
                "factorial_2x2_slot_symmetry": sym_2x2,
            }
        )

    single = [r for r in results if r["codex_status"] == "candidate"]
    obj_rows = [r for r in results if r["suite"] == "libero_object"]
    summary = {
        "total_rows": len(results),
        "single_object_rows": len(single),
        "clean_zero_confound_all12": sum(r["confound_flags"] == "clean" for r in results),
        "clean_zero_confound_single11": sum(r["confound_flags"] == "clean" for r in single),
        "libero_object_exact_native_slot": sum(
            r["slot_ood_status"] == "exact_native_slot" for r in obj_rows
        ),
        "libero_object_unseen_grasp_slot": sum(
            r["slot_ood_status"] == "unseen_grasp_slot" for r in obj_rows
        ),
        "single11_unseen_grasp_slot": sum(
            r["slot_ood_status"] == "unseen_grasp_slot" for r in single
        ),
        "single11_symmetric_2x2_all_seen_slots": sum(
            r["factorial_2x2_slot_symmetry"] == "symmetric_all_seen_grasp_slots" for r in single
        ),
        "level_mismatches": [
            {"row_id": r["row_id"], "task": r["source_task"], "spec": r["spec_level"], "ref_bank": r["true_level"]}
            for r in results
            if not r["level_matches_spec"]
        ],
        "prompt_or_lexical_drifts": [
            {"row_id": r["row_id"], "task": r["source_task"], "flags": r["lexical_or_template_flags"]}
            for r in results
            if r["lexical_or_template_flags"]
        ],
    }
    return results, summary


def build_clean_candidates(
    bddls: dict[str, dict[str, dict[str, Any]]],
    slot_idx: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    rows: list[dict[str, Any]] = []

    # 1. libero_object: inspect all 10 tasks for exact-native-slot partner at other_object_region_0
    obj_slot_counts: Counter[str] = Counter()
    obj_exact_native_count = 0
    for stem, task in sorted(bddls["libero_object"].items()):
        (old_obj,) = task["goal_moved_objs"]
        old_sup = task["supports"][old_obj][0][1]
        old_box = task["regions"][old_sup]
        old_slot = slot_idx["obj_slot_labels"][old_box]
        obj_slot_counts[old_slot] += 1

        # Find object in floor_other_object_region_0 and objects in 1..4
        slot0_obj = None
        other_ood_objs = []
        for obj, sups in sorted(task["supports"].items()):
            if obj in {old_obj, "basket_1"}:
                continue
            sup = sups[0][1]
            if sup == "floor_other_object_region_0":
                slot0_obj = obj
            else:
                other_ood_objs.append(f"{obj}@{slot_idx['obj_slot_labels'][task['regions'][sup]]}")
        assert slot0_obj is not None
        new_box = task["regions"]["floor_other_object_region_0"]
        new_slot = slot_idx["obj_slot_labels"][new_box]
        ood_status = classify_slot_ood("libero_object", slot0_obj, new_box, slot_idx)
        if ood_status == "exact_native_slot":
            obj_exact_native_count += 1
        min_d, ctr_d, max_d = box_distances_cm(old_box, new_box)
        # Canonical filename-style counterfactual instruction matching libero_object task names
        new_name_phrase = slot0_obj.rsplit("_", 1)[0].replace("_", " ")
        rows.append(
            {
                "category": "libero_object_pure_c2_slot0",
                "suite": "libero_object",
                "candidate_level": "in_suite_task_bank_L1",
                "source_task": stem,
                "old_obj": old_obj,
                "new_obj": slot0_obj,
                "destination": "basket_1_contain_region",
                "old_slot": f"{old_slot} {fmt_box(old_box)}",
                "new_slot": f"{new_slot} {fmt_box(new_box)}",
                "box_min_dist_cm": min_d,
                "box_center_dist_cm": ctr_d,
                "slot_ood_status": ood_status,
                "aligned_filename_instruction": f"pick up the {new_name_phrase} and place it in the basket",
                "old_obj_type": task["objects"][old_obj],
                "new_obj_type": task["objects"][slot0_obj],
                "dest_type": resolve_dest_type("basket_1_contain_region", task),
                "old_obj_native_slots": fmt_native_slots("libero_object", old_obj, slot_idx),
                "new_obj_native_slots": fmt_native_slots("libero_object", slot0_obj, slot_idx),
                "cell_orig_old": classify_slot_ood("libero_object", old_obj, old_box, slot_idx),
                "cell_orig_new": classify_slot_ood("libero_object", slot0_obj, new_box, slot_idx),
                "cell_swap_old": classify_slot_ood("libero_object", old_obj, new_box, slot_idx),
                "cell_swap_new": classify_slot_ood("libero_object", slot0_obj, old_box, slot_idx),
                "notes": "c1xc2_unseen_slot_options: " + ", ".join(other_ood_objs),
            }
        )

    # 2. libero_goal: enumerate all true_L1_same_suite same-destination single-object pairs
    goal_tasks_by_dest: dict[tuple[str, str], list[tuple[str, str, dict[str, Any]]]] = defaultdict(list)
    for stem, task in sorted(bddls["libero_goal"].items()):
        if len(task["goal"]) == 1:
            (atom,) = task["goal"]
            if len(atom) == 3 and atom[0] in {"On", "In"} and atom[1] in task["objects"]:
                goal_tasks_by_dest[(atom[0], atom[2])].append((stem, atom[1], task))

    goal_l1_pairs = 0
    for (pred, dest), entries in sorted(goal_tasks_by_dest.items()):
        if len(entries) >= 2:
            for i, (stem_a, obj_a, task_a) in enumerate(entries):
                for j, (stem_b, obj_b, task_b) in enumerate(entries):
                    if i == j or obj_a == obj_b:
                        continue
                    box_a = task_a["regions"][task_a["supports"][obj_a][0][1]]
                    box_b = task_a["regions"][task_a["supports"][obj_b][0][1]]
                    min_d, ctr_d, _ = box_distances_cm(box_a, box_b)
                    goal_l1_pairs += 1
                    rows.append(
                        {
                            "category": "libero_goal_true_l1_same_dest",
                            "suite": "libero_goal",
                            "candidate_level": "in_suite_task_bank_L1",
                            "source_task": stem_a,
                            "old_obj": obj_a,
                            "new_obj": obj_b,
                            "destination": dest,
                            "old_slot": fmt_box(box_a),
                            "new_slot": fmt_box(box_b),
                            "box_min_dist_cm": min_d,
                            "box_center_dist_cm": ctr_d,
                            "slot_ood_status": classify_slot_ood("libero_goal", obj_b, box_b, slot_idx),
                            "aligned_filename_instruction": task_b["fn_lang"],
                            "old_obj_type": task_a["objects"][obj_a],
                            "new_obj_type": task_a["objects"][obj_b],
                            "dest_type": resolve_dest_type(dest, task_a),
                            "old_obj_native_slots": fmt_native_slots("libero_goal", obj_a, slot_idx),
                            "new_obj_native_slots": fmt_native_slots("libero_goal", obj_b, slot_idx),
                            "cell_orig_old": classify_slot_ood("libero_goal", obj_a, box_a, slot_idx),
                            "cell_orig_new": classify_slot_ood("libero_goal", obj_b, box_b, slot_idx),
                            "cell_swap_old": classify_slot_ood("libero_goal", obj_a, box_b, slot_idx),
                            "cell_swap_new": classify_slot_ood("libero_goal", obj_b, box_a, slot_idx),
                            "notes": f"directed_L1_rebind_to_seen_task={stem_b}; predicate={pred}",
                        }
                    )

    # 3. libero_spatial: audit all 10 dual-bowl tasks for bowl_1 vs bowl_2 init support (On and In!)
    spatial_in_drawer = 0
    for stem, task in sorted(bddls["libero_spatial"].items()):
        b1_sups = task["supports"].get("akita_black_bowl_1", [])
        b2_sups = task["supports"].get("akita_black_bowl_2", [])
        p1, s1 = b1_sups[0]
        p2, s2 = b2_sups[0]
        if p1 == "In" or p2 == "In":
            spatial_in_drawer += 1
        box1 = task["regions"].get(s1)
        box2 = task["regions"].get(s2)
        min_d, ctr_d, _ = box_distances_cm(box1, box2)
        rows.append(
            {
                "category": "libero_spatial_dual_bowl_swap_audit",
                "suite": "libero_spatial",
                "candidate_level": "C1_1_spatial_swap",
                "source_task": stem,
                "old_obj": "akita_black_bowl_1",
                "new_obj": "akita_black_bowl_2",
                "destination": "plate_1",
                "old_slot": f"{p1}:{s1} {fmt_box(box1)}".strip(),
                "new_slot": f"{p2}:{s2} {fmt_box(box2)}".strip(),
                "box_min_dist_cm": min_d,
                "box_center_dist_cm": ctr_d,
                "slot_ood_status": "identical_mesh_spatial_swap",
                "aligned_filename_instruction": task["fn_lang"],
                "old_obj_type": task["objects"]["akita_black_bowl_1"],
                "new_obj_type": task["objects"]["akita_black_bowl_2"],
                "dest_type": resolve_dest_type("plate_1", task),
                "old_obj_native_slots": "",
                "new_obj_native_slots": "",
                "cell_orig_old": "",
                "cell_orig_new": "",
                "cell_swap_old": "",
                "cell_swap_new": "",
                "notes": "non_On_init_detected" if (p1 != "On" or p2 != "On") else "both_On_init",
            }
        )

    # Check Stage 3 object-pair overlap if current P1-A 6 libero_object tasks are eval vs remaining 4 train
    p1a_obj_stems = {
        "pick_up_the_alphabet_soup_and_place_it_in_the_basket",
        "pick_up_the_bbq_sauce_and_place_it_in_the_basket",
        "pick_up_the_butter_and_place_it_in_the_basket",
        "pick_up_the_chocolate_pudding_and_place_it_in_the_basket",
        "pick_up_the_milk_and_place_it_in_the_basket",
        "pick_up_the_salad_dressing_and_place_it_in_the_basket",
    }
    eval_new_targets = {"cream_cheese_1", "ketchup_1", "tomato_sauce_1", "orange_juice_1", "butter_1", "alphabet_soup_1"}
    rem4_old_targets = {
        bddls["libero_object"][s]["goal_moved_objs"][0]
        for s in bddls["libero_object"]
        if s not in p1a_obj_stems
    }
    # Check pure_c2_slot0 undirected pairs across all 10 libero_object tasks
    slot0_pairs = [
        (r["old_obj"], r["new_obj"]) for r in rows if r["category"] == "libero_object_pure_c2_slot0"
    ]
    undirected_slot0_counts = Counter(tuple(sorted(p)) for p in slot0_pairs)

    summary = {
        "libero_object_training_target_slot_distribution": dict(sorted(obj_slot_counts.items())),
        "libero_object_slot0_exact_native_matches": f"{obj_exact_native_count}/10",
        "libero_object_slot0_directed_pairs": slot0_pairs,
        "libero_object_slot0_duplicate_undirected_pairs": {
            f"{a}<->{b}": c for (a, b), c in undirected_slot0_counts.items() if c > 1
        },
        "libero_object_p1a_eval_new_objs_overlap_with_remaining4_source_objs": sorted(
            eval_new_targets & rem4_old_targets
        ),
        "libero_goal_true_l1_same_dest_directed_pairs": goal_l1_pairs,
        "libero_spatial_non_On_init_tasks": spatial_in_drawer,
    }
    return rows, summary


def run_pruned_init_and_p1bc_audit(
    spec_text: str,
    bddls: dict[str, dict[str, dict[str, Any]]],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    init_files = set(git_text("ls-tree", "-r", "--name-only", BASE, INIT_ROOT).splitlines())
    p1b_specs, p1c_specs = parse_p1bc_spec(spec_text)

    def resolve_spec_token(suite: str, tok: str) -> tuple[str, str]:
        stems = sorted(bddls[suite])
        exact = [s for s in stems if s == tok]
        if len(exact) == 1:
            return exact[0], "exact"
        sub = [s for s in stems if tok in s]
        if len(sub) == 1:
            return sub[0], "unique_substring"
        tok_words = set(tok.split("_"))
        tok_sub = [s for s in stems if tok_words.issubset(set(s.split("_")))]
        if len(tok_sub) == 1:
            return tok_sub[0], "unique_token_subset_not_substring"
        raise ValueError(f"Unresolved spec token {suite}:{tok} -> exact={exact}, sub={sub}, tok={tok_sub}")

    # Resolve P1-B and P1-C spec tokens to unique tasks
    p1b_resolved: dict[tuple[str, str], dict[str, Any]] = {}
    p1b_audit_list: list[dict[str, Any]] = []
    for entry in p1b_specs:
        suite, tok = entry["suite"], entry["spec_token"]
        stem, match_mode = resolve_spec_token(suite, tok)
        task = bddls[suite][stem]
        target_objs = task["goal_moved_objs"]
        target_ok = len(target_objs) == 1 and all(
            any(p in {"On", "In"} for p, _ in task["supports"].get(o, [])) for o in target_objs
        )
        rec = {
            "probe": "P1-B",
            "suite": suite,
            "spec_token": tok,
            "resolved_task": stem,
            "match_mode": match_mode,
            "target_objects": target_objs,
            "verified": target_ok,
        }
        p1b_resolved[(suite, stem)] = rec
        p1b_audit_list.append(rec)

    p1c_resolved: dict[tuple[str, str], dict[str, Any]] = {}
    p1c_audit_list: list[dict[str, Any]] = []
    for entry in p1c_specs:
        suite, tok = entry["suite"], entry["spec_token"]
        stem, match_mode = resolve_spec_token(suite, tok)
        task = bddls[suite][stem]
        missing_entities = [e for e in entry["named_entities"] if e not in task["bodies"]]
        missing_init = [e for e in entry["named_entities"] if e in task["objects"] and not task["supports"].get(e)]
        rec = {
            "probe": "P1-C",
            "suite": suite,
            "spec_token": tok,
            "resolved_task": stem,
            "match_mode": match_mode,
            "checked_entities": entry["named_entities"],
            "missing_entities": missing_entities,
            "missing_init": missing_init,
            "verified": (not missing_entities and not missing_init),
        }
        p1c_resolved[(suite, stem)] = rec
        p1c_audit_list.append(rec)

    # Load all 40 core .pruned_init archives using pure stdlib
    init_arrays: dict[tuple[str, str], list[list[float]]] = {}
    init_meta: dict[tuple[str, str], dict[str, Any]] = {}
    for suite in CORE_SUITES:
        for stem in sorted(bddls[suite]):
            ipath = f"{INIT_ROOT}/{suite}/{stem}.pruned_init"
            if ipath not in init_files:
                raise FileNotFoundError(f"Missing init file in {BASE}: {ipath}")
            raw = git_bytes("show", f"{BASE}:{ipath}")
            (n_seeds, state_dim), arr, has_bad = load_pruned_init_stdlib(raw)
            if n_seeds != 50 or has_bad:
                raise ValueError(f"Invalid .pruned_init {ipath}: shape=({n_seeds},{state_dim}), bad={has_bad}")
            init_arrays[(suite, stem)] = arr
            init_meta[(suite, stem)] = {
                "path": ipath,
                "n_seeds": n_seeds,
                "state_dim": state_dim,
                "has_nan_or_inf": has_bad,
                "sha256": hashlib.sha256(raw).hexdigest()[:16],
            }

    def compare_pair(a: list[list[float]], b: list[list[float]], k: int) -> tuple[float, float]:
        max_abs = 0.0
        l2_sum = 0.0
        for r in range(k):
            sq = 0.0
            for x, y in zip(a[r], b[r]):
                d = abs(x - y)
                if d > max_abs:
                    max_abs = d
                sq += d * d
            l2_sum += math.sqrt(sq)
        return round(max_abs, 6), round(l2_sum / k, 6)

    # Group tasks by (suite, state_dim, frozenset(objects), frozenset(fixtures)) to check same-scene reuse
    scene_groups: dict[tuple[Any, ...], list[tuple[str, str]]] = defaultdict(list)
    for suite in CORE_SUITES:
        for stem, task in sorted(bddls[suite].items()):
            key = (
                suite,
                init_meta[(suite, stem)]["state_dim"],
                frozenset(task["objects"].keys()),
                frozenset(task["fixtures"].keys()),
            )
            scene_groups[key].append((suite, stem))

    # Pairwise analysis for every multi-task same-scene group
    group_summaries: dict[str, Any] = {}
    task_group_stats: dict[tuple[str, str], dict[str, Any]] = {}
    for gkey, members in sorted(scene_groups.items(), key=lambda kv: (kv[0][0], kv[1][0][1])):
        suite = gkey[0]
        gname = f"{suite}:dim{gkey[1]}:n{len(members)}:{members[0][1][:24]}"
        if len(members) == 1:
            task_group_stats[members[0]] = {
                "same_scene_group_size": 1,
                "decl_order_identical": True,
                "identical_init_peers": "",
                "max_abs_diff_vs_anchor_50": 0.0,
                "max_abs_diff_vs_anchor_10": 0.0,
                "mean_l2_diff_vs_anchor_10": 0.0,
            }
            continue
        anchor = members[0]
        anchor_task = bddls[anchor[0]][anchor[1]]
        all_obj_order_identical = all(
            bddls[m[0]][m[1]]["objects_order"] == anchor_task["objects_order"] for m in members
        )
        all_fix_order_identical = all(
            bddls[m[0]][m[1]]["fixtures_order"] == anchor_task["fixtures_order"] for m in members
        )
        n_pairs = 0
        n_exact_identical = 0
        n_seed0_identical = 0
        min_pair_max_diff_10 = float("inf")
        max_pair_max_diff_10 = 0.0
        identical_map: dict[tuple[str, str], list[str]] = defaultdict(list)
        for i in range(len(members)):
            for j in range(i + 1, len(members)):
                n_pairs += 1
                ma, mb = members[i], members[j]
                d50, _ = compare_pair(init_arrays[ma], init_arrays[mb], 50)
                d10, _ = compare_pair(init_arrays[ma], init_arrays[mb], 10)
                d1, _ = compare_pair(init_arrays[ma], init_arrays[mb], 1)
                if d50 == 0.0:
                    n_exact_identical += 1
                    identical_map[ma].append(mb[1])
                    identical_map[mb].append(ma[1])
                if d1 == 0.0:
                    n_seed0_identical += 1
                min_pair_max_diff_10 = min(min_pair_max_diff_10, d10)
                max_pair_max_diff_10 = max(max_pair_max_diff_10, d10)
        for m in members:
            d50, _ = compare_pair(init_arrays[anchor], init_arrays[m], 50)
            d10, l2_10 = compare_pair(init_arrays[anchor], init_arrays[m], 10)
            task_group_stats[m] = {
                "same_scene_group_size": len(members),
                "decl_order_identical": all_obj_order_identical and all_fix_order_identical,
                "identical_init_peers": ";".join(identical_map[m]),
                "max_abs_diff_vs_anchor_50": d50,
                "max_abs_diff_vs_anchor_10": d10,
                "mean_l2_diff_vs_anchor_10": l2_10,
            }
        group_summaries[gname] = {
            "suite": suite,
            "state_dim": gkey[1],
            "n_tasks": len(members),
            "objects_decl_order_identical": all_obj_order_identical,
            "fixtures_decl_order_identical": all_fix_order_identical,
            "tasks": [m[1] for m in members],
            "total_pairs": n_pairs,
            "exact_identical_50seed_pairs": n_exact_identical,
            "exact_identical_seed0_pairs": n_seed0_identical,
            "min_pair_max_abs_diff_10seeds": round(min_pair_max_diff_10, 6),
            "max_pair_max_abs_diff_10seeds": round(max_pair_max_diff_10, 6),
        }

    # Build 40-row output table
    out_rows: list[dict[str, Any]] = []
    for suite in CORE_SUITES:
        for stem in sorted(bddls[suite]):
            meta = init_meta[(suite, stem)]
            gstat = task_group_stats[(suite, stem)]
            p1b = p1b_resolved.get((suite, stem))
            p1c = p1c_resolved.get((suite, stem))
            out_rows.append(
                {
                    "suite": suite,
                    "task": stem,
                    "n_seeds": meta["n_seeds"],
                    "state_dim": meta["state_dim"],
                    "has_nan_or_inf": meta["has_nan_or_inf"],
                    "init_sha256_16": meta["sha256"],
                    "same_scene_group_size": gstat["same_scene_group_size"],
                    "decl_order_identical": gstat["decl_order_identical"],
                    "identical_init_peers": gstat["identical_init_peers"],
                    "max_abs_diff_vs_anchor_50": gstat["max_abs_diff_vs_anchor_50"],
                    "max_abs_diff_vs_anchor_10": gstat["max_abs_diff_vs_anchor_10"],
                    "mean_l2_diff_vs_anchor_10": gstat["mean_l2_diff_vs_anchor_10"],
                    "p1b_in_spec": p1b is not None,
                    "p1b_verified": p1b["verified"] if p1b else "",
                    "p1b_match_mode": p1b["match_mode"] if p1b else "",
                    "p1c_in_spec": p1c is not None,
                    "p1c_verified": p1c["verified"] if p1c else "",
                    "p1c_match_mode": p1c["match_mode"] if p1c else "",
                    "p1c_checked_entities": ";".join(p1c["checked_entities"]) if p1c else "",
                }
            )

    summary = {
        "total_core_init_files_checked": len(out_rows),
        "all_50_seeds_valid_no_nan": all(
            r["n_seeds"] == 50 and not r["has_nan_or_inf"] for r in out_rows
        ),
        "state_dims_by_suite": {
            s: sorted({r["state_dim"] for r in out_rows if r["suite"] == s}) for s in CORE_SUITES
        },
        "same_scene_init_groups": group_summaries,
        "p1b_verified_count": f"{sum(x['verified'] for x in p1b_audit_list)}/{len(p1b_audit_list)}",
        "p1c_verified_count": f"{sum(x['verified'] for x in p1c_audit_list)}/{len(p1c_audit_list)}",
        "p1b_details": p1b_audit_list,
        "p1c_details": p1c_audit_list,
    }
    return out_rows, summary


def write_csv(path: Path, rows: list[dict[str, Any]]) -> str:
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def main() -> None:
    spec_text = git_text("show", f"{BASE}:BENCHMARK_V2_1_CAPABILITY_SPEC.md")
    bddls = load_all_bddls()
    slot_idx = build_suite_training_slot_index(bddls)

    p1a_rows, p1a_summary = run_p1a_audit(spec_text, bddls, slot_idx)
    cand_rows, cand_summary = build_clean_candidates(bddls, slot_idx)
    init_rows, init_summary = run_pruned_init_and_p1bc_audit(spec_text, bddls)

    hashes = {
        "p1a_confound_matrix.csv": write_csv(HERE / "p1a_confound_matrix.csv", p1a_rows),
        "clean_candidates.csv": write_csv(HERE / "clean_candidates.csv", cand_rows),
        "pruned_init_and_p1bc_audit.csv": write_csv(HERE / "pruned_init_and_p1bc_audit.csv", init_rows),
    }

    summary = {
        "pinned_commit": BASE,
        "bddl_corpus": {
            "core_suites_bddl_count": sum(len(bddls[s]) for s in CORE_SUITES),
            "libero_90_bddl_count": 0,
            "note": "libero_90 is not tracked in 40de088 (libero_suite_task_map.py sets libero_task_map['libero_90'] = []).",
        },
        "artifact_sha256_16": hashes,
        "p1a_confound_audit": p1a_summary,
        "clean_candidate_pool": cand_summary,
        "pruned_init_and_p1bc": init_summary,
    }
    (HERE / "summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    print("P1-A clean (zero-confound):", p1a_summary["clean_zero_confound_all12"], "/ 12 (single-obj:", p1a_summary["clean_zero_confound_single11"], "/ 11)")
    print("P1-A libero_object exact_native_slot:", p1a_summary["libero_object_exact_native_slot"], "/ 6 | unseen_grasp_slot:", p1a_summary["libero_object_unseen_grasp_slot"], "/ 6")
    print("P1-A single11 unseen_grasp_slot:", p1a_summary["single11_unseen_grasp_slot"], "/ 11")
    print("P1-A level mismatches:", len(p1a_summary["level_mismatches"]), "| prompt/lexical drifts:", len(p1a_summary["prompt_or_lexical_drifts"]))
    print("libero_object slot0 exact_native matches:", cand_summary["libero_object_slot0_exact_native_matches"])
    print("libero_goal true L1 same-dest directed pairs:", cand_summary["libero_goal_true_l1_same_dest_directed_pairs"])
    print("libero_spatial non-On init tasks:", cand_summary["libero_spatial_non_On_init_tasks"], "/ 10")
    print("Core .pruned_init valid:", init_summary["total_core_init_files_checked"], "/ 40 | all_50_valid:", init_summary["all_50_seeds_valid_no_nan"])
    print("P1-B verified:", init_summary["p1b_verified_count"], "| P1-C verified:", init_summary["p1c_verified_count"])


if __name__ == "__main__":
    main()
