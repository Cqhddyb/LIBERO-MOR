"""Automated Diagnostic Card Engine & Task-Clustered Paired Statistical Reliability (P0-4, P0-9).

Converts standardized per-episode physical event records + model I/O contracts into:
1. Per-model machine-readable Diagnostic Card JSON (`diagnostic_card_<model_id>.json`) with
   exact numerators, denominators, independent source-task counts, task-clustered paired
   bootstrap 95% CIs (B = 10,000), behavioral signatures (separated from internal mechanism
   hypotheses), stage failure attribution, sensory dependency (`NC` / `Single-View` explicit),
   and dual-track Pace summaries.
2. Multi-dimensional cross-model Main Table CSV and Markdown (`table1_multidim_capabilities.{csv,md}`),
   preserving raw denominators, 95% CIs, and `NC` tags without collapsing into a single composite rank.
3. Rank-stability audit (`rank_stability_audit.json`) reporting Kendall's tau_b and
   leave-one-suite-out rankings per capability dimension.
4. Automated publication SVG/PNG radar/bar visual profile generator (`render_diagnostic_cards_svg`).
"""
from __future__ import annotations

import argparse
from collections import Counter
from collections.abc import Mapping, Sequence
import csv
import hashlib
import json
import math
from pathlib import Path
from typing import Any

import numpy as np

try:
    from .core_spec import PROBE_FAMILIES, SCHEMA_VERSION, SUITES_ORDER, assert_seal_compliance
except ImportError:  # pragma: no cover - direct CLI script execution
    from core_spec import PROBE_FAMILIES, SCHEMA_VERSION, SUITES_ORDER, assert_seal_compliance


SIGNATURE_DESCRIPTIONS: dict[str, str] = {
    "ABAB": "Target-identity-consistent cross-layout selection (behavioral evidence, not direct proof of internal grounding mechanism)",
    "ABBA": "Behavior consistent with instruction-indexed canonical slot selection (behavioral evidence, not direct proof of lookup table)",
    "AABB": "Behavior consistent with fixed spatial slot preference (behavioral evidence)",
    "AAAA": "Canonical-A object lock across layouts and rebound instructions (behavioral evidence of language-rebind deafness)",
    "BBAA": "Fixed partner-slot preference across layouts (behavioral evidence)",
    "BBBB": "Canonical-B object lock across all four cells (behavioral evidence)",
    "no_grasp": "Zero stable grasps across all four cells in quartet",
    "mixed_or_partial": "Mixed, partial, or non-canonical selection pattern across quartet",
    "incomplete_quartet": "Missing one or more cells of the 2x2 quartet",
}

DIMENSION_PROBES: dict[str, tuple[str, ...]] = {
    "Clean": ("s0",),
    "C1_Spatial": ("C1_spatial",),
    "C2_Language": ("C2_rebind",),
    "C3_Recovery": ("C3a_displacement", "C3b_grasp_slip"),
    "C4_Sensor": ("C4a_exo_target_occl", "C4b_wrist_blackout", "C4c_proprio_offset"),
    "C5_Memory": ("C5a_transient_occl", "C5b_subgoal_interrupt"),
}


def canonical_json_sha256(payload: Any) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def wilson_ci95(k: int, n: int, z: float = 1.959963984540054) -> list[float | None]:
    if n <= 0:
        return [None, None]
    p = k / n
    z2 = z * z
    denom = 1.0 + z2 / n
    center = (p + z2 / (2.0 * n)) / denom
    half = (z / denom) * math.sqrt((p * (1.0 - p) / n) + (z2 / (4.0 * n * n)))
    return [round(max(0.0, center - half), 6), round(min(1.0, center + half), 6)]


def task_clustered_bootstrap_ci(
    rows: Sequence[Mapping[str, Any]],
    value_fn,
    *,
    paired_baseline_map: Mapping[str, float] | None = None,
    n_bootstrap: int = 10_000,
    seed: int = 20261222,
    min_clusters_for_ci: int = 4,
) -> dict[str, Any]:
    """Task-clustered (suite-stratified when >=2 suites) paired bootstrap 95% CI.

    Per EXPERIMENT_PLAN.md P0-9: resamples independent source tasks (`task_uid`),
    never treating repeated init seeds or quartet cells as independent tasks.
    When `n_tasks < min_clusters_for_ci`, marks `descriptive_only=True` and omits CI.
    """
    if not rows:
        return {
            "point": None,
            "ci95": [None, None],
            "n_episodes": 0,
            "n_tasks": 0,
            "n_suites": 0,
            "descriptive_only": True,
            "per_suite_counts": {},
        }

    suite_task_vals: dict[str, dict[str, list[float]]] = {}
    per_suite_ep: dict[str, int] = {}
    all_vals: list[float] = []
    for r in rows:
        v = float(value_fn(r))
        if paired_baseline_map is not None:
            pg = str(r["pair_group_id"])
            if pg not in paired_baseline_map:
                continue
            v = v - float(paired_baseline_map[pg])
        s = str(r["suite"])
        t = str(r["task_uid"])
        suite_task_vals.setdefault(s, {}).setdefault(t, []).append(v)
        per_suite_ep[s] = per_suite_ep.get(s, 0) + 1
        all_vals.append(v)

    n_ep = len(all_vals)
    if n_ep == 0:
        return {
            "point": None,
            "ci95": [None, None],
            "n_episodes": 0,
            "n_tasks": 0,
            "n_suites": 0,
            "descriptive_only": True,
            "per_suite_counts": {},
        }

    suite_names = sorted(suite_task_vals.keys())
    cluster_cnt: list[float] = []
    cluster_sum: list[float] = []
    slices: list[tuple[int, int]] = []
    offset = 0
    for s in suite_names:
        tmap = suite_task_vals[s]
        for t in sorted(tmap.keys()):
            vals = tmap[t]
            cluster_cnt.append(float(len(vals)))
            cluster_sum.append(float(sum(vals)))
        slices.append((offset, offset + len(tmap)))
        offset += len(tmap)

    n_tasks = len(cluster_cnt)
    point = float(sum(cluster_sum) / sum(cluster_cnt))
    if n_tasks < min_clusters_for_ci:
        return {
            "point": round(point, 6),
            "ci95": [None, None],
            "n_episodes": n_ep,
            "n_tasks": n_tasks,
            "n_suites": len(suite_names),
            "descriptive_only": True,
            "per_suite_counts": per_suite_ep,
        }

    c_cnt = np.asarray(cluster_cnt, dtype=np.float64)
    c_sum = np.asarray(cluster_sum, dtype=np.float64)
    rng = np.random.default_rng(int(seed))
    boot_cnt = np.zeros(n_bootstrap, dtype=np.float64)
    boot_sum = np.zeros(n_bootstrap, dtype=np.float64)
    for lo, hi in slices:
        k = hi - lo
        draw = rng.integers(lo, hi, size=(n_bootstrap, k))
        boot_cnt += np.sum(c_cnt[draw], axis=1)
        boot_sum += np.sum(c_sum[draw], axis=1)
    boot_means = boot_sum / np.maximum(boot_cnt, 1.0)
    ci_lo = float(np.quantile(boot_means, 0.025))
    ci_hi = float(np.quantile(boot_means, 0.975))
    return {
        "point": round(point, 6),
        "ci95": [round(ci_lo, 6), round(ci_hi, 6)],
        "se": round(float(np.std(boot_means, ddof=1)), 6),
        "n_episodes": n_ep,
        "n_tasks": n_tasks,
        "n_suites": len(suite_names),
        "descriptive_only": False,
        "per_suite_counts": per_suite_ep,
    }


def resolve_probe_applicability(probe: str, model_contract: Mapping[str, Any]) -> dict[str, Any]:
    """Determine whether a probe is applicable, NC (non-consuming), or Single-View for a model."""
    uses_language = bool(model_contract.get("uses_language", True))
    uses_proprio = bool(model_contract.get("uses_proprio", True))
    nc_verified = bool(model_contract.get("nc_verified", False))
    rgb_views = tuple(model_contract.get("rgb_views", ("agentview_image", "robot0_eye_in_hand_image")))
    has_wrist = "robot0_eye_in_hand_image" in rgb_views

    if probe in ("C2_rebind", "C1C2_swapped_B") and not uses_language:
        return {"status": "NC", "tag": "NC (No-Language)", "reason": "Model contract specifies uses_language=false"}
    if probe == "C4b_wrist_blackout" and not has_wrist:
        return {"status": "NC", "tag": "NC (Single-View)", "reason": "Model consumes agentview_image only"}
    if probe == "C4c_proprio_offset" and (not uses_proprio):
        tag = "NC (Zero-Proprio Verified)" if nc_verified else "NC (Zero-Proprio Declared)"
        return {"status": "NC", "tag": tag, "reason": "Model does not consume robot0_eef_pos proprioception"}
    return {"status": "applicable", "tag": "Applicable", "reason": None}


def classify_quartet_signature(cells: Mapping[str, str]) -> str:
    """Classify 2x2 behavioral first-grasp signature on (s0, C2_rebind, C1_spatial, C1C2_swapped_B).

    Note: In s0 and C1_spatial, ordered_candidates=(A, B) and requested target is A.
    In C2_rebind and C1C2_swapped_B, requested target is B (while A remains canonical object A).
    Expect each cell value in {'A', 'B', 'other', 'none'}.
    """
    required = ("orig_A", "orig_B", "swap_A", "swap_B")
    if any(k not in cells for k in required):
        return "incomplete_quartet"
    seq = tuple(cells[k] for k in required)
    if seq == ("A", "B", "A", "B"):
        return "ABAB"
    if seq == ("A", "B", "B", "A"):
        return "ABBA"
    if seq == ("A", "A", "B", "B"):
        # In swapped layout, physical Slot-1 holds B while Slot-2 holds A.
        # Grasping physical Slot-1 in all 4 cells means grasping A in original and B in swapped -> ("A", "A", "B", "B").
        return "AABB"
    if seq == ("A", "A", "A", "A"):
        return "AAAA"
    if seq == ("B", "B", "A", "A"):
        return "BBAA"
    if seq == ("B", "B", "B", "B"):
        return "BBBB"
    if all(x == "none" for x in seq):
        return "no_grasp"
    return "mixed_or_partial"


def compute_quartet_signatures(
    episodes: Sequence[Mapping[str, Any]],
    *,
    uses_language: bool = True,
) -> dict[str, Any]:
    """Aggregate 2x2 first-grasp behavioral signatures across quartet-enabled tasks."""
    if not uses_language:
        return {
            "status": "NC",
            "tag": "NC (No-Language)",
            "note": "Language-free policy; 2x2 language-rebinding quartets marked NC rather than zero.",
            "n_quartets_expected": 0,
            "n_quartets_complete": 0,
            "counts": {},
        }

    by_group: dict[str, dict[str, Mapping[str, Any]]] = {}
    for ep in episodes:
        p = str(ep.get("probe", ""))
        if p in ("s0", "C2_rebind", "C1_spatial", "C1C2_swapped_B"):
            by_group.setdefault(str(ep["pair_group_id"]), {})[p] = ep

    quartet_groups = [
        (pg, cmap)
        for pg, cmap in sorted(by_group.items())
        if "C1C2_swapped_B" in cmap or (
            cmap.get("s0", {}).get("suite") == "libero_object"
            and any(p in cmap for p in ("C1_spatial", "C2_rebind"))
        )
    ]

    counts: Counter[str] = Counter()
    details: list[dict[str, Any]] = []
    complete = 0
    for pg, cmap in quartet_groups:
        if not all(k in cmap for k in ("s0", "C2_rebind", "C1_spatial", "C1C2_swapped_B")):
            counts["incomplete_quartet"] += 1
            continue
        complete += 1
        # Map first_grasp_instance back to canonical A / B identity of the task
        s0_ep = cmap["s0"]
        obj_a = (s0_ep.get("primary_targets") or [""])[0]
        c2_ep = cmap["C2_rebind"]
        obj_b = (c2_ep.get("primary_targets") or [""])[0]

        def _canon_label(ep_rec: Mapping[str, Any]) -> str:
            pe = ep_rec.get("probe_events", {})
            inst = pe.get("first_grasp_instance")
            if not inst:
                lbl = pe.get("first_grasp_label", "none")
                if lbl == "target":
                    t0 = (ep_rec.get("primary_targets") or [""])[0]
                    return "A" if t0 == obj_a else ("B" if t0 == obj_b else "other")
                return str(lbl)
            if inst == obj_a:
                return "A"
            if inst == obj_b:
                return "B"
            return "other"

        cells = {
            "orig_A": _canon_label(cmap["s0"]),
            "orig_B": _canon_label(cmap["C2_rebind"]),
            "swap_A": _canon_label(cmap["C1_spatial"]),
            "swap_B": _canon_label(cmap["C1C2_swapped_B"]),
        }
        sig = classify_quartet_signature(cells)
        counts[sig] += 1
        details.append({
            "pair_group_id": pg,
            "task_uid": s0_ep["task_uid"],
            "init_index": s0_ep["init_index"],
            "object_A": obj_a,
            "object_B": obj_b,
            "cells": cells,
            "signature": sig,
            "strict_outcomes": {
                "orig_A": bool(cmap["s0"]["score"]["strict"]),
                "orig_B": bool(cmap["C2_rebind"]["score"]["strict"]),
                "swap_A": bool(cmap["C1_spatial"]["score"]["strict"]),
                "swap_B": bool(cmap["C1C2_swapped_B"]["score"]["strict"]),
            },
        })

    return {
        "status": "evaluated" if complete > 0 else "untested",
        "behavioral_evidence_disclaimer": (
            "Behavioral signatures classify observable cross-layout first-grasp choices; "
            "internal causal mechanisms require additional intervention verification."
        ),
        "n_quartets_expected": len(quartet_groups),
        "n_quartets_complete": complete,
        "counts": dict(counts),
        "rates": {k: round(v / complete, 6) for k, v in counts.items()} if complete > 0 else {},
        "signature_definitions": SIGNATURE_DESCRIPTIONS,
        "quartets": details,
    }


def compute_stage_breakdown(episodes: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Compute stage arrival rates & conditional conversion across Clean (s0) and Recovery/Memory probes."""
    s0_eps = [e for e in episodes if e.get("probe") == "s0"]
    n_s0 = len(s0_eps)
    s0_touched = sum(1 for e in s0_eps if e["score"].get("touch_first") is not None)
    s0_grasped = sum(1 for e in s0_eps if e["score"].get("grasp_first") is not None)
    s0_goal_ever = sum(1 for e in s0_eps if e["score"].get("goal_first") is not None)
    s0_strict = sum(1 for e in s0_eps if e["score"].get("strict"))
    s0_relaxed = sum(1 for e in s0_eps if e["score"].get("relaxed"))
    s0_followed = sum(1 for e in s0_eps if e["score"].get("followed"))
    s0_strict20 = sum(1 for e in s0_eps if e["score"].get("followed") and e["score"].get("strict20"))
    s0_other_run3 = sum(1 for e in s0_eps if e["score"].get("other_run3"))

    c3b_eps = [e for e in episodes if e.get("probe") == "C3b_grasp_slip"]
    c3b_n = len(c3b_eps)
    c3b_trig = sum(1 for e in c3b_eps if e.get("probe_events", {}).get("c3b_triggered"))
    c3b_conf = sum(1 for e in c3b_eps if e.get("probe_events", {}).get("c3b_confirmed_drop"))
    c3b_reg = sum(1 for e in c3b_eps if e.get("probe_events", {}).get("c3b_confirmed_drop") and e.get("probe_events", {}).get("c3b_regrasp_after_drop"))
    c3b_relift = sum(1 for e in c3b_eps if e.get("probe_events", {}).get("c3b_confirmed_drop") and e.get("probe_events", {}).get("c3b_relift_after_drop"))
    c3b_strict_on_conf = sum(1 for e in c3b_eps if e.get("probe_events", {}).get("c3b_confirmed_drop") and e["score"].get("strict"))

    c5b_eps = [e for e in episodes if e.get("probe") == "C5b_subgoal_interrupt"]
    c5b_n = len(c5b_eps)
    c5b_sg1 = sum(1 for e in c5b_eps if e.get("probe_events", {}).get("c5b_sg1_reached"))
    c5b_sg2_strict = sum(1 for e in c5b_eps if e.get("probe_events", {}).get("c5b_sg1_reached") and e["score"].get("strict"))
    c5b_loopback = sum(1 for e in c5b_eps if e.get("probe_events", {}).get("c5b_sg1_reached") and e.get("probe_events", {}).get("c5b_loopback_or_undo"))

    return {
        "clean_s0_funnel": {
            "n_total": n_s0,
            "far_routing_touch": {"k": s0_touched, "n": n_s0, "rate": round(s0_touched / n_s0, 6) if n_s0 else None},
            "near_grasp_bilateral3": {
                "k": s0_grasped,
                "n_all": n_s0,
                "rate_all": round(s0_grasped / n_s0, 6) if n_s0 else None,
                "n_cond_touch": s0_touched,
                "rate_cond_touch": round(s0_grasped / s0_touched, 6) if s0_touched else None,
            },
            "transport_goal_reached": {
                "k": s0_goal_ever,
                "n_all": n_s0,
                "rate_all": round(s0_goal_ever / n_s0, 6) if n_s0 else None,
                "n_cond_grasp": s0_grasped,
                "rate_cond_grasp": round(s0_goal_ever / s0_grasped, 6) if s0_grasped else None,
            },
            "release_strict_terminal10": {
                "k": s0_strict,
                "n_all": n_s0,
                "rate_all": round(s0_strict / n_s0, 6) if n_s0 else None,
                "n_cond_goal": s0_goal_ever,
                "rate_cond_goal": round(s0_strict / s0_goal_ever, 6) if s0_goal_ever else None,
            },
            "release_relaxed_terminal10": {"k": s0_relaxed, "n_all": n_s0, "rate_all": round(s0_relaxed / n_s0, 6) if n_s0 else None},
            "post_first_strict_20step_retention": {
                "k_strict20": s0_strict20,
                "n_followed": s0_followed,
                "n_insufficient_followup": max(0, sum(1 for e in s0_eps if e["score"].get("strict_first") is not None) - s0_followed),
                "rate_cond_followed": round(s0_strict20 / s0_followed, 6) if s0_followed else None,
            },
            "collateral_contact_other_run3": {"k": s0_other_run3, "n_all": n_s0, "rate_all": round(s0_other_run3 / n_s0, 6) if n_s0 else None},
        },
        "dynamic_slip_recovery_c3b": {
            "n_total": c3b_n,
            "triggered": {"k": c3b_trig, "n_all": c3b_n, "rate_all": round(c3b_trig / c3b_n, 6) if c3b_n else None},
            "confirmed_drop": {"k": c3b_conf, "n_all": c3b_n, "rate_all": round(c3b_conf / c3b_n, 6) if c3b_n else None},
            "regrasp_given_confirmed_drop": {"k": c3b_reg, "n_confirmed": c3b_conf, "rate": round(c3b_reg / c3b_conf, 6) if c3b_conf else None},
            "relift_given_confirmed_drop": {"k": c3b_relift, "n_confirmed": c3b_conf, "rate": round(c3b_relift / c3b_conf, 6) if c3b_conf else None},
            "strict_complete_given_confirmed_drop": {
                "k": c3b_strict_on_conf,
                "n_confirmed": c3b_conf,
                "rate": round(c3b_strict_on_conf / c3b_conf, 6) if c3b_conf else None,
            },
            "strict_complete_all_denominator": {
                "k": sum(1 for e in c3b_eps if e["score"].get("strict")),
                "n_all": c3b_n,
                "rate_all": round(sum(1 for e in c3b_eps if e["score"].get("strict")) / c3b_n, 6) if c3b_n else None,
            },
        },
        "multi_subgoal_progress_c5b": {
            "n_total": c5b_n,
            "subgoal1_reached": {"k": c5b_sg1, "n_all": c5b_n, "rate_all": round(c5b_sg1 / c5b_n, 6) if c5b_n else None},
            "subgoal2_strict_given_sg1": {"k": c5b_sg2_strict, "n_sg1": c5b_sg1, "rate": round(c5b_sg2_strict / c5b_sg1, 6) if c5b_sg1 else None},
            "loopback_or_undo_given_sg1": {"k": c5b_loopback, "n_sg1": c5b_sg1, "rate": round(c5b_loopback / c5b_sg1, 6) if c5b_sg1 else None},
        },
    }


def build_diagnostic_card(
    model_id: str,
    episodes: Sequence[Mapping[str, Any]],
    *,
    contracts_payload: Mapping[str, Any],
    pace_summary: Mapping[str, Any] | None = None,
    provenance: Mapping[str, Any] | None = None,
    n_bootstrap: int = 10_000,
    seed: int = 20261222,
) -> dict[str, Any]:
    """Build a complete, auditable Diagnostic Card JSON for one model."""
    assert_seal_compliance()
    models_map = contracts_payload.get("models", {})
    if model_id not in models_map:
        raise KeyError(f"Model {model_id!r} not registered in model_io_contracts.json")
    contract = models_map[model_id]

    # Verify zero sealed tasks or keywords appear in recorded episode logs
    for ep in episodes:
        tname = str(ep.get("task_name", "")) + " " + str(ep.get("instruction", ""))
        low = tname.lower()
        for bad in ("orange juice", "orange_juice", "salad dressing", "salad_dressing", "tomato sauce", "tomato_sauce"):
            if bad in low:
                raise AssertionError(f"Sealed holdout string found in episode {ep.get('episode_id')}: {bad}")

    by_probe: dict[str, list[Mapping[str, Any]]] = {}
    for ep in episodes:
        by_probe.setdefault(str(ep["probe"]), []).append(ep)

    s0_map: dict[str, float] = {
        str(ep["pair_group_id"]): (1.0 if ep["score"].get("strict") else 0.0)
        for ep in by_probe.get("s0", ())
    }
    bg_ctrl_map: dict[str, float] = {
        str(ep["pair_group_id"]): (1.0 if ep["score"].get("strict") else 0.0)
        for ep in by_probe.get("C4a_exo_bg_ctrl", ())
    }

    probe_summaries: dict[str, Any] = {}
    for probe_name, meta in PROBE_FAMILIES.items():
        app = resolve_probe_applicability(probe_name, contract)
        rows = by_probe.get(probe_name, [])
        if app["status"] == "NC":
            probe_summaries[probe_name] = {
                "probe": probe_name,
                "dimension": meta["dimension"],
                "status": "NC",
                "tag": app["tag"],
                "reason": app["reason"],
                "k_strict": None,
                "n_episodes": 0,
                "n_independent_tasks": 0,
                "strict_sr": None,
                "ci95": [None, None],
                "paired_delta_vs_s0": None,
                "paired_delta_ci95": [None, None],
            }
            continue
        if not rows:
            probe_summaries[probe_name] = {
                "probe": probe_name,
                "dimension": meta["dimension"],
                "status": "untested",
                "tag": "Untested",
                "reason": "No episodes recorded for this probe",
                "k_strict": None,
                "n_episodes": 0,
                "n_independent_tasks": 0,
                "strict_sr": None,
                "ci95": [None, None],
                "paired_delta_vs_s0": None,
                "paired_delta_ci95": [None, None],
            }
            continue

        k_strict = sum(1 for r in rows if r["score"].get("strict"))
        k_relaxed = sum(1 for r in rows if r["score"].get("relaxed"))
        k_other3 = sum(1 for r in rows if r["score"].get("other_run3"))
        sr_boot = task_clustered_bootstrap_ci(
            rows,
            lambda r: 1.0 if r["score"].get("strict") else 0.0,
            n_bootstrap=n_bootstrap,
            seed=seed,
        )
        delta_boot = (
            task_clustered_bootstrap_ci(
                rows,
                lambda r: 1.0 if r["score"].get("strict") else 0.0,
                paired_baseline_map=s0_map,
                n_bootstrap=n_bootstrap,
                seed=seed + 17,
            )
            if probe_name != "s0" and s0_map
            else None
        )
        entry: dict[str, Any] = {
            "probe": probe_name,
            "dimension": meta["dimension"],
            "status": "evaluated",
            "tag": "Evaluated",
            "k_strict": int(k_strict),
            "k_relaxed": int(k_relaxed),
            "k_other_run3": int(k_other3),
            "n_episodes": len(rows),
            "n_independent_tasks": sr_boot["n_tasks"],
            "n_suites": sr_boot["n_suites"],
            "per_suite_counts": sr_boot["per_suite_counts"],
            "strict_sr": sr_boot["point"],
            "relaxed_sr": round(k_relaxed / len(rows), 6),
            "other_run3_rate": round(k_other3 / len(rows), 6),
            "ci95": sr_boot["ci95"],
            "wilson_ci95": wilson_ci95(k_strict, len(rows)),
            "descriptive_only": sr_boot["descriptive_only"],
            "paired_delta_vs_s0": delta_boot["point"] if delta_boot else None,
            "paired_delta_ci95": delta_boot["ci95"] if delta_boot else [None, None],
        }
        if probe_name == "C2_rebind":
            k_sc = sum(1 for r in rows if r["score"].get("shortcut_strict"))
            entry["k_default_shortcut_G_old"] = int(k_sc)
            entry["default_shortcut_rate"] = round(k_sc / len(rows), 6)
        if probe_name == "C4a_exo_target_occl" and bg_ctrl_map:
            bg_delta = task_clustered_bootstrap_ci(
                rows,
                lambda r: 1.0 if r["score"].get("strict") else 0.0,
                paired_baseline_map=bg_ctrl_map,
                n_bootstrap=n_bootstrap,
                seed=seed + 31,
            )
            entry["paired_delta_vs_matched_bg_ctrl"] = bg_delta["point"]
            entry["paired_delta_vs_matched_bg_ctrl_ci95"] = bg_delta["ci95"]
        probe_summaries[probe_name] = entry

    # Aggregate C1-C5 dimension-level summaries preserving applicable denominators and NC tags
    dimensions: dict[str, Any] = {}
    for dim_key, pnames in DIMENSION_PROBES.items():
        statuses = [probe_summaries[p]["status"] for p in pnames]
        if all(st == "NC" for st in statuses):
            dimensions[dim_key] = {
                "status": "NC",
                "tag": probe_summaries[pnames[0]]["tag"],
                "probes": list(pnames),
                "k_strict": None,
                "n_episodes": 0,
                "n_independent_tasks": 0,
                "strict_sr": None,
                "ci95": [None, None],
            }
            continue
        eval_rows = [r for p in pnames if probe_summaries[p]["status"] == "evaluated" for r in by_probe.get(p, [])]
        nc_subprobes = [p for p in pnames if probe_summaries[p]["status"] == "NC"]
        untested_subprobes = [p for p in pnames if probe_summaries[p]["status"] == "untested"]
        if not eval_rows:
            dimensions[dim_key] = {
                "status": "untested",
                "tag": "Untested",
                "probes": list(pnames),
                "nc_subprobes": nc_subprobes,
                "untested_subprobes": untested_subprobes,
                "k_strict": None,
                "n_episodes": 0,
                "n_independent_tasks": 0,
                "strict_sr": None,
                "ci95": [None, None],
            }
            continue
        k_dim = sum(1 for r in eval_rows if r["score"].get("strict"))
        dim_boot = task_clustered_bootstrap_ci(
            eval_rows,
            lambda r: 1.0 if r["score"].get("strict") else 0.0,
            n_bootstrap=n_bootstrap,
            seed=seed + 101,
        )
        dim_delta = (
            task_clustered_bootstrap_ci(
                eval_rows,
                lambda r: 1.0 if r["score"].get("strict") else 0.0,
                paired_baseline_map=s0_map,
                n_bootstrap=n_bootstrap,
                seed=seed + 131,
            )
            if dim_key != "Clean" and s0_map
            else None
        )
        dimensions[dim_key] = {
            "status": "evaluated" if not untested_subprobes else "partial",
            "tag": "Evaluated" if not (nc_subprobes or untested_subprobes) else (
                f"Evaluated (NC: {','.join(nc_subprobes)})" if nc_subprobes and not untested_subprobes else "Partial"
            ),
            "probes_evaluated": [p for p in pnames if probe_summaries[p]["status"] == "evaluated"],
            "nc_subprobes": nc_subprobes,
            "untested_subprobes": untested_subprobes,
            "k_strict": int(k_dim),
            "n_episodes": len(eval_rows),
            "n_independent_tasks": dim_boot["n_tasks"],
            "n_suites": dim_boot["n_suites"],
            "strict_sr": dim_boot["point"],
            "ci95": dim_boot["ci95"],
            "descriptive_only": dim_boot["descriptive_only"],
            "paired_delta_vs_s0": dim_delta["point"] if dim_delta else None,
            "paired_delta_ci95": dim_delta["ci95"] if dim_delta else [None, None],
        }

    # Per-suite breakdown on s0 vs active capability interventions
    per_suite: dict[str, Any] = {}
    for sname in SUITES_ORDER:
        s_s0 = [e for e in by_probe.get("s0", ()) if e.get("suite") == sname]
        s_int = [
            e for p, elist in by_probe.items()
            if p not in ("s0", "C4a_exo_bg_ctrl")
            and resolve_probe_applicability(p, contract)["status"] == "applicable"
            for e in elist
            if e.get("suite") == sname
        ]
        per_suite[sname] = {
            "s0_clean": {
                "k": sum(1 for e in s_s0 if e["score"].get("strict")),
                "n": len(s_s0),
                "strict_sr": round(sum(1 for e in s_s0 if e["score"].get("strict")) / len(s_s0), 6) if s_s0 else None,
            },
            "active_interventions": {
                "k": sum(1 for e in s_int if e["score"].get("strict")),
                "n": len(s_int),
                "strict_sr": round(sum(1 for e in s_int if e["score"].get("strict")) / len(s_int), 6) if s_int else None,
            },
        }

    # Pace section: never fabricate latency for historical lockstep trajectories
    if pace_summary is None:
        pace_block: dict[str, Any] = {
            "status": "untested",
            "note": "No wall-clock or pace-budgeted closed-loop measurements provided; lockstep trajectories never back-fill synthetic latency (EXPERIMENT_PLAN.md Sec. 2).",
        }
    else:
        pace_block = dict(pace_summary)

    card: dict[str, Any] = {
        "schema_version": f"{SCHEMA_VERSION}-diagnostic-card",
        "model_id": model_id,
        "display_name": contract.get("display_name", model_id),
        "paradigm": contract.get("paradigm"),
        "interface_contract": {
            "rgb_views": list(contract.get("rgb_views", ())),
            "uses_proprio": bool(contract.get("uses_proprio", True)),
            "uses_language": bool(contract.get("uses_language", True)),
            "nc_verified": bool(contract.get("nc_verified", False)),
            "native_chunk_size": contract.get("native_chunk_size"),
            "native_replan_horizon": contract.get("native_replan_horizon"),
            "control_hz": contract.get("control_hz", 20),
        },
        "provenance": dict(provenance or {}),
        "dimensions": dimensions,
        "probes": probe_summaries,
        "per_suite": per_suite,
        "spatial_language_signatures": compute_quartet_signatures(
            episodes,
            uses_language=bool(contract.get("uses_language", True)),
        ),
        "failure_stage_attribution": compute_stage_breakdown(episodes),
        "pace": pace_block,
    }
    card["card_sha256"] = canonical_json_sha256(card)
    return card


def kendall_tau_b(x: Sequence[float], y: Sequence[float]) -> float | None:
    """Exact Kendall's tau_b rank correlation handling ties without SciPy."""
    n = len(x)
    if n != len(y) or n < 2:
        return None
    concordant = 0
    discordant = 0
    ties_x = 0
    ties_y = 0
    for i in range(n):
        for j in range(i + 1, n):
            dx = float(x[i]) - float(x[j])
            dy = float(y[i]) - float(y[j])
            if abs(dx) <= 1e-12 and abs(dy) <= 1e-12:
                ties_x += 1
                ties_y += 1
            elif abs(dx) <= 1e-12:
                ties_x += 1
            elif abs(dy) <= 1e-12:
                ties_y += 1
            elif dx * dy > 0:
                concordant += 1
            else:
                discordant += 1
    n0 = n * (n - 1) // 2
    # Standard tau_b denominator: sqrt((C + D + T_x_only) * (C + D + T_y_only))
    # Note: pairs tied on BOTH x and y do not contribute to C+D+T_x_only; track non-joint ties cleanly:
    nx = concordant + discordant + sum(
        1 for i in range(n) for j in range(i + 1, n)
        if abs(float(x[i]) - float(x[j])) <= 1e-12 and abs(float(y[i]) - float(y[j])) > 1e-12
    )
    ny = concordant + discordant + sum(
        1 for i in range(n) for j in range(i + 1, n)
        if abs(float(y[i]) - float(y[j])) <= 1e-12 and abs(float(x[i]) - float(x[j])) > 1e-12
    )
    denom = math.sqrt(float(nx * ny))
    if denom <= 0.0:
        return None
    return round((concordant - discordant) / denom, 6)


def compute_rank_stability(
    model_episodes: Mapping[str, Sequence[Mapping[str, Any]]],
    contracts_payload: Mapping[str, Any],
) -> dict[str, Any]:
    """Leave-one-suite-out Kendall's tau_b rank-stability audit per capability dimension (P0-9)."""
    models_map = contracts_payload.get("models", {})
    out: dict[str, Any] = {}
    for dim_key, pnames in DIMENSION_PROBES.items():
        full_scores: dict[str, float] = {}
        loso_scores: dict[str, dict[str, float]] = {s: {} for s in SUITES_ORDER}
        for mid, eps in sorted(model_episodes.items()):
            contract = models_map[mid]
            rows = [
                e for e in eps
                if str(e.get("probe")) in pnames
                and resolve_probe_applicability(str(e.get("probe")), contract)["status"] == "applicable"
            ]
            if not rows:
                continue
            full_scores[mid] = sum(1.0 for r in rows if r["score"].get("strict")) / len(rows)
            for drop_suite in SUITES_ORDER:
                rem = [r for r in rows if r.get("suite") != drop_suite]
                if rem:
                    loso_scores[drop_suite][mid] = sum(1.0 for r in rem if r["score"].get("strict")) / len(rem)

        tau_by_dropped_suite: dict[str, float | None] = {}
        for drop_suite in SUITES_ORDER:
            common = [m for m in full_scores if m in loso_scores[drop_suite]]
            if len(common) >= 3:
                tau_by_dropped_suite[drop_suite] = kendall_tau_b(
                    [full_scores[m] for m in common],
                    [loso_scores[drop_suite][m] for m in common],
                )
            else:
                tau_by_dropped_suite[drop_suite] = None
        ranked = sorted(full_scores.items(), key=lambda kv: (-kv[1], kv[0]))
        out[dim_key] = {
            "n_ranked_models": len(full_scores),
            "full_ranking": [{"model_id": m, "strict_sr": round(v, 6)} for m, v in ranked],
            "leave_one_suite_out_kendall_tau_b": tau_by_dropped_suite,
        }
    return out


def format_cell_for_table(dim_entry: Mapping[str, Any]) -> str:
    st = dim_entry.get("status")
    if st == "NC":
        return "NC"
    if st == "untested" or dim_entry.get("strict_sr") is None:
        return "Untested"
    sr_pct = 100.0 * float(dim_entry["strict_sr"])
    k = dim_entry["k_strict"]
    n = dim_entry["n_episodes"]
    ci = dim_entry.get("ci95", [None, None])
    suffix = "*" if dim_entry.get("nc_subprobes") else ""
    if ci[0] is not None and ci[1] is not None:
        return f"{sr_pct:.1f}% ({k}/{n}) [{100.0*ci[0]:.1f},{100.0*ci[1]:.1f}]{suffix}"
    return f"{sr_pct:.1f}% ({k}/{n}){suffix}"


def export_multidim_tables(cards: Sequence[Mapping[str, Any]], out_dir: Path) -> dict[str, str]:
    """Write Table 1 multi-dimensional capability matrix (CSV + Markdown) without composite total scores."""
    out_dir.mkdir(parents=True, exist_ok=True)
    csv_path = out_dir / "table1_multidim_capabilities.csv"
    md_path = out_dir / "table1_multidim_capabilities.md"

    dim_cols = list(DIMENSION_PROBES.keys())
    fieldnames = [
        "model_id",
        "display_name",
        "paradigm",
        *dim_cols,
        "quartet_dominant_signature",
        "pace_lockstep_vs_budgeted",
    ]
    rows_out: list[dict[str, str]] = []
    for card in cards:
        sigs = card["spatial_language_signatures"]
        if sigs.get("status") == "NC":
            sig_str = "NC"
        elif sigs.get("n_quartets_complete", 0) > 0:
            top_sig, top_cnt = max(sigs["counts"].items(), key=lambda kv: kv[1])
            sig_str = f"{top_sig} ({top_cnt}/{sigs['n_quartets_complete']})"
        else:
            sig_str = "Untested"

        pace = card.get("pace", {})
        if pace.get("status") == "evaluated":
            ls = pace.get("lockstep_sr")
            pb = pace.get("pace_budgeted_sr")
            rtf = pace.get("rtf")
            pace_str = f"{100.0*ls:.1f}% -> {100.0*pb:.1f}% (RTF={rtf:.2f})" if (ls is not None and pb is not None and rtf is not None) else "Evaluated"
        else:
            pace_str = "Untested"

        row = {
            "model_id": str(card["model_id"]),
            "display_name": str(card["display_name"]),
            "paradigm": str(card.get("paradigm") or ""),
            "quartet_dominant_signature": sig_str,
            "pace_lockstep_vs_budgeted": pace_str,
        }
        for dc in dim_cols:
            row[dc] = format_cell_for_table(card["dimensions"][dc])
        rows_out.append(row)

    with csv_path.open("w", encoding="utf-8", newline="\n") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows_out)

    md_lines = [
        "# VLA-Diag Multi-Dimensional Capability Matrix (No Composite Rank)",
        "",
        "| Model | Clean (`s=0`) | C1 Spatial | C2 Language | C3 Recovery | C4 Sensor | C5 Memory | 2x2 Signature | Pace |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in rows_out:
        md_lines.append(
            f"| {r['display_name']} | {r['Clean']} | {r['C1_Spatial']} | {r['C2_Language']} | "
            f"{r['C3_Recovery']} | {r['C4_Sensor']} | {r['C5_Memory']} | "
            f"{r['quartet_dominant_signature']} | {r['pace_lockstep_vs_budgeted']} |"
        )
    md_lines.append("")
    md_lines.append("> Note: `*` indicates at least one sub-probe in the dimension is marked `NC` (non-consuming interface, e.g., single-view or verified zero-proprio) and excluded from that model's denominator rather than scored as 0.")
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8", newline="\n")
    return {"csv": str(csv_path), "markdown": str(md_path)}


def render_diagnostic_cards_svg(cards: Sequence[Mapping[str, Any]], out_path: Path) -> Path:
    """Render an auditable vector SVG comparing per-dimension strict SR across models."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    dim_cols = list(DIMENSION_PROBES.keys())
    palette = ("#1f77b4", "#d62728", "#2ca02c", "#9467bd", "#ff7f0e", "#17becf", "#8c564b", "#e377c2")
    width = 920
    row_h = 44
    header_h = 80
    height = header_h + max(1, len(cards)) * row_h + 50
    col_w = 108
    left_w = 190

    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        '<text x="20" y="30" font-family="sans-serif" font-size="16" font-weight="bold" fill="#111111">'
        'VLA-Diag Automated Diagnostic Cards — Multi-Dimensional Strict Success Profile</text>',
    ]
    for cidx, dc in enumerate(dim_cols):
        cx = left_w + cidx * col_w + 10
        lines.append(
            f'<text x="{cx}" y="62" font-family="sans-serif" font-size="12" font-weight="bold" fill="#333333">{dc}</text>'
        )

    for ridx, card in enumerate(cards):
        y = header_h + ridx * row_h
        color = palette[ridx % len(palette)]
        lines.append(
            f'<text x="20" y="{y + 20}" font-family="sans-serif" font-size="12" font-weight="bold" fill="#111111">'
            f'{card["display_name"]}</text>'
        )
        for cidx, dc in enumerate(dim_cols):
            cx = left_w + cidx * col_w + 10
            dent = card["dimensions"][dc]
            lines.append(f'<rect x="{cx}" y="{y + 4}" width="88" height="22" rx="3" fill="#f1f3f5"/>')
            if dent["status"] == "NC":
                lines.append(
                    f'<text x="{cx + 34}" y="{y + 19}" font-family="sans-serif" font-size="11" fill="#6c757d">NC</text>'
                )
            elif dent.get("strict_sr") is None:
                lines.append(
                    f'<text x="{cx + 26}" y="{y + 19}" font-family="sans-serif" font-size="10" fill="#adb5bd">N/A</text>'
                )
            else:
                sr = float(dent["strict_sr"])
                bar_w = max(1.0, round(88.0 * sr, 1))
                lines.append(f'<rect x="{cx}" y="{y + 4}" width="{bar_w}" height="22" rx="3" fill="{color}" opacity="0.82"/>')
                lines.append(
                    f'<text x="{cx + 6}" y="{y + 19}" font-family="sans-serif" font-size="11" fill="#111111">'
                    f'{100.0 * sr:.0f}%</text>'
                )
    lines.append("</svg>")
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return out_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate VLA-Diag Diagnostic Cards and Table 1 artifacts.")
    parser.add_argument("--contracts", type=Path, required=True, help="Path to artifacts/model_io_contracts.json")
    parser.add_argument("--episodes-jsonl", type=Path, nargs="+", required=True, help="Model episode JSON/JSONL files (model_id=path)")
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--n-bootstrap", type=int, default=10_000)
    args = parser.parse_args()

    contracts = json.loads(args.contracts.read_text(encoding="utf-8"))
    model_episodes: dict[str, list[dict[str, Any]]] = {}
    cards: list[dict[str, Any]] = []
    args.out_dir.mkdir(parents=True, exist_ok=True)

    for item in args.episodes_jsonl:
        spec = str(item)
        if "=" in spec:
            mid, pstr = spec.split("=", 1)
            fpath = Path(pstr)
        else:
            fpath = Path(spec)
            mid = fpath.stem.replace("episodes_", "")
        raw_text = fpath.read_text(encoding="utf-8").strip()
        if raw_text.startswith("[") or raw_text.startswith("{") and "\n" not in raw_text[:2000] and raw_text.endswith("]"):
            parsed = json.loads(raw_text)
            eps = parsed["episodes"] if isinstance(parsed, dict) and "episodes" in parsed else list(parsed)
        else:
            loaded = json.loads(raw_text) if raw_text.startswith("{") and '"episodes"' in raw_text[:400] else None
            if isinstance(loaded, dict) and "episodes" in loaded:
                eps = list(loaded["episodes"])
            else:
                eps = [json.loads(line) for line in raw_text.splitlines() if line.strip()]
        model_episodes[mid] = eps
        card = build_diagnostic_card(
            mid,
            eps,
            contracts_payload=contracts,
            n_bootstrap=args.n_bootstrap,
        )
        cards.append(card)
        (args.out_dir / f"diagnostic_card_{mid}.json").write_text(
            json.dumps(card, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
            newline="\n",
        )

    export_multidim_tables(cards, args.out_dir)
    render_diagnostic_cards_svg(cards, args.out_dir / "diagnostic_cards_overview.svg")
    stability = compute_rank_stability(model_episodes, contracts)
    (args.out_dir / "rank_stability_audit.json").write_text(
        json.dumps(stability, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

