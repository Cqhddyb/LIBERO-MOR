"""Paired clean-versus-perturbed robustness analysis for LIBERO-MOR / VLA-Diag v2.0.

This module is intentionally simulator-free. It operates only on episode JSONL
records produced by the VLA evaluation interface and keeps undefined relative
scores explicit instead of silently replacing them with zero.

Preserves all v1 tables and public functions while adding VLA-Diag v2.0
statistical rigor:
- Suite-stratified task-clustered paired bootstrap 95% CI (B = 10,000)
- Pairwise model ΔRR tests with Holm-Bonferroni FWER control
- 5-domain equal-weight Macro-RR (and 4-domain Macro-RR* for NC vision-only models)
- Worst-Domain RR and Tail-10% Op RR
- Kendall's tau-b rank-stability audit (1,000 Dirichlet(1,...,1) weight vectors,
  uniform operator weights, S1-S2 slice, S2-S3 slice)
- Dual-Track comparison (Track 1 native vs Track 2 unified replan_horizon=8)
- Matched RoBustVLA slice export
- Gate 0.1 s=0 equivalence summary and Gate 0.2 dual-bucket ambiguity summary
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np


PAIRING_FIELDS = ("suite", "task_id", "seed_index", "init_state_id")
V2_DOMAINS: tuple[str, ...] = (
    "vision",
    "language",
    "proprioception",
    "action",
    "environment",
)
TRACK2_CONTROL_OPS: tuple[str, ...] = (
    "action_delay",
    "action_dropout",
    "action_execution_noise",
    "proprio_dropout_hold",
    "proprio_dropout_zero",
    "motion_blur",
    "distractor_instruction",
)
ROBUSTVLA_MATCHED_OPS: tuple[str, ...] = (
    "gaussian_noise",
    "motion_blur",
    "illumination_shift",
    "occlusion",
    "camera_pose_shift",
    "paraphrase",
    "ambiguous_instruction",
    "distractor_instruction",
    "typo",
    "proprio_sensor_noise",
    "proprio_dropout_zero",
    "action_execution_noise",
    "action_delay",
    "action_dropout",
    "object_dynamics",
    "distractor_object",
)

TABLE_FIELDS = (
    "policy_name",
    "group",
    "pairs",
    "clean_successes",
    "perturbed_successes",
    "clean_success_rate",
    "perturbed_success_rate",
    "delta_sr",
    "absolute_drop",
    "relative_robustness",
    "confidence_level",
    "clean_success_rate_ci_low",
    "clean_success_rate_ci_high",
    "perturbed_success_rate_ci_low",
    "perturbed_success_rate_ci_high",
    "delta_sr_ci_low",
    "delta_sr_ci_high",
    "both_success",
    "clean_only_success",
    "perturbed_only_success",
    "neither_success",
)
SEVERITY_CURVE_FIELDS = (
    "policy_name",
    "perturbation",
    "severity",
    "severity_level",
    *(field for field in TABLE_FIELDS if field not in {"policy_name", "group"}),
)
PAIR_FIELDS = (
    "policy_name",
    "paired_variant_id",
    "suite",
    "task_id",
    "seed_index",
    "init_state_id",
    "modality",
    "severity",
    "severity_level",
    "perturbation",
    "clean_success",
    "perturbed_success",
    "success_delta",
    "clean_episode_length",
    "perturbed_episode_length",
    "clean_runtime",
    "perturbed_runtime",
)
MONOTONICITY_FIELDS = (
    "policy_name",
    "perturbation",
    "easy_pairs",
    "medium_pairs",
    "hard_pairs",
    "easy_success_rate",
    "medium_success_rate",
    "hard_success_rate",
    "easy_success_rate_ci_low",
    "easy_success_rate_ci_high",
    "medium_success_rate_ci_low",
    "medium_success_rate_ci_high",
    "hard_success_rate_ci_low",
    "hard_success_rate_ci_high",
    "easy_to_medium_change",
    "medium_to_hard_change",
    "monotonic_nonincreasing",
    "status",
    "trend_test",
    "trend_z",
    "trend_p_value_one_sided_decreasing",
    "trend_direction",
    "trend_significant_decreasing",
    "trend_test_status",
)
EFFECTIVENESS_FIELDS = (
    "policy_name",
    "perturbation",
    "pairs",
    "clean_success_rate",
    "perturbed_success_rate",
    "absolute_drop",
    "clean_only_success",
    "perturbed_only_success",
    "failure_induction_rate",
    "hard_pairs",
    "hard_absolute_drop",
    "hard_failure_induction_rate",
    "effective",
)


@dataclass(frozen=True)
class EpisodeRecord:
    policy_name: str
    condition: str
    paired_variant_id: str
    pairing_key: tuple[str, int, int, int]
    suite: str
    modality: str
    severity: str
    severity_level: int
    perturbation: str
    success: bool
    episode_length: int
    runtime: float
    source: str
    line_number: int
    s0_identity: bool = False
    replan_horizon: int | None = None
    multi_goal_success: bool | None = None
    manifest_sha256: str | None = None


@dataclass(frozen=True)
class PairedEpisode:
    clean: EpisodeRecord
    perturbed: EpisodeRecord

    def as_dict(self) -> dict[str, Any]:
        return {
            "policy_name": self.perturbed.policy_name,
            "paired_variant_id": self.perturbed.paired_variant_id,
            "suite": self.perturbed.suite,
            "task_id": self.perturbed.pairing_key[1],
            "seed_index": self.perturbed.pairing_key[2],
            "init_state_id": self.perturbed.pairing_key[3],
            "modality": self.perturbed.modality,
            "severity": self.perturbed.severity,
            "severity_level": self.perturbed.severity_level,
            "perturbation": self.perturbed.perturbation,
            "clean_success": int(self.clean.success),
            "perturbed_success": int(self.perturbed.success),
            "success_delta": int(self.perturbed.success) - int(self.clean.success),
            "clean_episode_length": self.clean.episode_length,
            "perturbed_episode_length": self.perturbed.episode_length,
            "clean_runtime": self.clean.runtime,
            "perturbed_runtime": self.perturbed.runtime,
        }


CONFIDENCE_LEVEL = 0.95
NORMAL_975 = 1.959963984540054
BOOTSTRAP_REPLICATES = 10_000


def wilson_interval(successes: int, total: int) -> tuple[float | None, float | None]:
    """Return a two-sided 95% Wilson score interval for a Bernoulli rate."""
    if total <= 0:
        return None, None
    proportion = float(successes) / float(total)
    z2 = NORMAL_975**2
    denominator = 1.0 + z2 / total
    center = (proportion + z2 / (2.0 * total)) / denominator
    radius = (
        NORMAL_975
        * math.sqrt(proportion * (1.0 - proportion) / total + z2 / (4.0 * total**2))
        / denominator
    )
    return max(0.0, center - radius), min(1.0, center + radius)


def _stable_bootstrap_seed(*parts: object) -> int:
    payload = json.dumps([str(part) for part in parts], separators=(",", ":")).encode("utf-8")
    return int.from_bytes(hashlib.sha256(payload).digest()[:8], "big", signed=False)


def _is_s0_pair(pair: PairedEpisode) -> bool:
    return bool(
        pair.perturbed.s0_identity
        or pair.perturbed.severity == "s0"
        or (pair.perturbed.severity_level == 0 and pair.perturbed.condition == "perturbed")
    )


def _task_clusters(pairs: Sequence[PairedEpisode]) -> dict[str, list[tuple[str, int]]]:
    by_suite: dict[str, set[tuple[str, int]]] = defaultdict(set)
    for pair in pairs:
        by_suite[pair.perturbed.suite].add((pair.perturbed.suite, pair.perturbed.pairing_key[1]))
    return {suite: sorted(tasks) for suite, tasks in sorted(by_suite.items())}


def _suite_stratified_task_weights(
    suite_tasks: Mapping[str, Sequence[tuple[str, int]]],
    *,
    replicates: int,
    seed: int,
) -> tuple[list[tuple[str, int]], np.ndarray]:
    """Return (ordered_tasks, weights[B, n_tasks]) using suite-stratified resampling."""
    ordered_tasks: list[tuple[str, int]] = []
    suite_slices: list[tuple[int, int]] = []
    for suite in sorted(suite_tasks):
        tasks = list(suite_tasks[suite])
        start = len(ordered_tasks)
        ordered_tasks.extend(tasks)
        suite_slices.append((start, len(ordered_tasks)))
    n_tasks = len(ordered_tasks)
    b_rep = max(1, int(replicates))
    weights = np.zeros((b_rep, n_tasks), dtype=np.float64)
    rng = np.random.default_rng(seed)
    for start, end in suite_slices:
        k = end - start
        if k <= 0:
            continue
        probs = np.full(k, 1.0 / float(k), dtype=np.float64)
        weights[:, start:end] = rng.multinomial(k, probs, size=b_rep)
    return ordered_tasks, weights


def paired_delta_interval(
    pairs: Sequence[PairedEpisode],
    *,
    policy_name: str,
    group: str,
    replicates: int = BOOTSTRAP_REPLICATES,
    task_clustered: bool = True,
) -> tuple[float | None, float | None]:
    """Bootstrap the paired SR difference while preserving joint outcomes.

    When multiple ``(suite, task_id)`` clusters exist and ``task_clustered`` is
    True, uses suite-stratified task-clustered resampling so clean baseline reuse
    and within-task correlation are properly accounted for. Falls back to paired
    episode multinomial resampling when only a single task cluster is present.
    """
    count = len(pairs)
    if count <= 0:
        return None, None
    suite_tasks = _task_clusters(pairs)
    total_clusters = sum(len(tasks) for tasks in suite_tasks.values())
    if task_clustered and total_clusters >= 2:
        ordered_tasks, weights = _suite_stratified_task_weights(
            suite_tasks,
            replicates=replicates,
            seed=_stable_bootstrap_seed(
                "task-clustered-paired-delta-v2",
                policy_name,
                group,
                count,
                [f"{s}:{t}" for s, t in sum(suite_tasks.values(), [])],
            ),
        )
        task_index = {task: idx for idx, task in enumerate(ordered_tasks)}
        n_tasks = len(ordered_tasks)
        delta_sum = np.zeros(n_tasks, dtype=np.float64)
        pair_count = np.zeros(n_tasks, dtype=np.float64)
        for pair in pairs:
            idx = task_index[(pair.perturbed.suite, pair.perturbed.pairing_key[1])]
            delta_sum[idx] += float(int(pair.perturbed.success) - int(pair.clean.success))
            pair_count[idx] += 1.0
        denom = weights @ pair_count
        numer = weights @ delta_sum
        valid = denom > 0
        if not np.any(valid):
            return None, None
        deltas = numer[valid] / denom[valid]
        low, high = np.quantile(deltas, [0.025, 0.975])
        return float(low), float(high)

    categories = np.asarray(
        [
            sum(pair.clean.success and pair.perturbed.success for pair in pairs),
            sum(pair.clean.success and not pair.perturbed.success for pair in pairs),
            sum(not pair.clean.success and pair.perturbed.success for pair in pairs),
            sum(not pair.clean.success and not pair.perturbed.success for pair in pairs),
        ],
        dtype=np.float64,
    )
    probabilities = categories / float(count)
    rng = np.random.default_rng(
        _stable_bootstrap_seed(
            "paired-delta-bootstrap-v1",
            policy_name,
            group,
            count,
            *categories.astype(int).tolist(),
        )
    )
    draws = rng.multinomial(count, probabilities, size=max(1, int(replicates)))
    deltas = (draws[:, 2] - draws[:, 1]) / float(count)
    low, high = np.quantile(deltas, [0.025, 0.975])
    return float(low), float(high)


def _as_bool(value: Any, field: str, source: str, line_number: int) -> bool:
    if isinstance(value, bool):
        return value
    if value in (0, 1):
        return bool(value)
    raise ValueError(f"{source}:{line_number}: {field} must be boolean or 0/1")


def _condition(row: Mapping[str, Any]) -> str:
    value = str(row.get("condition", "")).strip().lower()
    if value in {"clean", "perturbed"}:
        return value
    variant_id = str(row.get("variant_id", ""))
    if variant_id.startswith("clean:"):
        return "clean"
    perturbation = row.get("perturbation")
    if isinstance(perturbation, Mapping) and str(perturbation.get("type", "")).lower() in {
        "",
        "none",
        "clean",
    }:
        return "clean"
    return "clean" if perturbation is None else "perturbed"


def _pairing_key(row: Mapping[str, Any], source: str, line_number: int) -> tuple[str, int, int, int]:
    nested = row.get("pairing_key", {})
    nested = nested if isinstance(nested, Mapping) else {}
    values = []
    for field in PAIRING_FIELDS:
        value = nested.get(field, row.get(field))
        if value is None:
            raise ValueError(f"{source}:{line_number}: missing pairing field {field!r}")
        values.append(value)
    try:
        return str(values[0]), int(values[1]), int(values[2]), int(values[3])
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{source}:{line_number}: invalid pairing key {values!r}") from exc


def _perturbation_fields(row: Mapping[str, Any]) -> tuple[str, str, int, str]:
    perturbation = row.get("perturbation")
    perturbation = perturbation if isinstance(perturbation, Mapping) else {}
    active = row.get("active_task_variant")
    active = active if isinstance(active, Mapping) else {}
    multimodal = row.get("multimodal")
    multimodal = multimodal if isinstance(multimodal, Mapping) else {}
    operations = multimodal.get("perturbations", [])
    operation = (
        operations[0]
        if isinstance(operations, list) and operations and isinstance(operations[0], Mapping)
        else {}
    )

    kind = str(
        perturbation.get("type", row.get("kind", active.get("kind", operation.get("kind", "unknown"))))
    )
    modality = str(
        perturbation.get(
            "modality",
            row.get("modality", active.get("modality", multimodal.get("modality", "unknown"))),
        )
    )
    severity_value = perturbation.get(
        "severity", row.get("severity_label", active.get("severity_label", "unknown"))
    )
    severity = str(severity_value).lower()
    severity_level_value = perturbation.get(
        "severity_level",
        row.get("severity_level", active.get("severity", operation.get("severity", 0))),
    )
    try:
        severity_level = int(severity_level_value)
    except (TypeError, ValueError):
        severity_level = 0
    if severity == "unknown":
        severity = {0: "s0", 1: "easy", 2: "medium", 3: "hard", 5: "hard"}.get(
            severity_level, str(severity_level)
        )
    return modality, severity, severity_level, kind


def normalize_row(
    row: Mapping[str, Any],
    *,
    source: str,
    line_number: int,
) -> EpisodeRecord:
    required = ("variant_id", "policy_name", "success", "episode_length", "runtime")
    missing = [field for field in required if field not in row]
    if missing:
        raise ValueError(f"{source}:{line_number}: missing required result fields {missing}")
    if not _as_bool(row.get("execution_valid", True), "execution_valid", source, line_number):
        raise ValueError(f"{source}:{line_number}: execution_valid is false")
    if row.get("error") not in (None, "", {}):
        raise ValueError(f"{source}:{line_number}: episode contains an execution error")

    condition = _condition(row)
    raw_variant_id = str(row["variant_id"])
    default_pair_id = raw_variant_id[len("clean:") :] if raw_variant_id.startswith("clean:") else raw_variant_id
    paired_variant_id = str(row.get("paired_variant_id", default_pair_id))
    modality, severity, severity_level, perturbation = _perturbation_fields(row)
    s0_flag = bool(row.get("s0_identity", False))
    if condition == "clean":
        modality, severity, severity_level, perturbation = "clean", "clean", 0, "none"
        s0_flag = False
    elif severity == "s0" or severity_level == 0:
        s0_flag = True

    runtime = float(row["runtime"])
    episode_length = int(row["episode_length"])
    if not math.isfinite(runtime) or runtime < 0:
        raise ValueError(f"{source}:{line_number}: runtime must be finite and non-negative")
    if episode_length < 0:
        raise ValueError(f"{source}:{line_number}: episode_length must be non-negative")
    pair_key = _pairing_key(row, source, line_number)

    replan_raw = row.get("replan_horizon")
    replan_horizon = int(replan_raw) if replan_raw is not None else None
    mg_raw = row.get("multi_goal_success")
    multi_goal_success = bool(mg_raw) if mg_raw is not None else None
    manifest_sha = str(row["manifest_sha256"]) if row.get("manifest_sha256") else None

    return EpisodeRecord(
        policy_name=str(row["policy_name"]),
        condition=condition,
        paired_variant_id=paired_variant_id,
        pairing_key=pair_key,
        suite=str(row.get("suite", pair_key[0])),
        modality=modality,
        severity=severity,
        severity_level=severity_level,
        perturbation=perturbation,
        success=_as_bool(row["success"], "success", source, line_number),
        episode_length=episode_length,
        runtime=runtime,
        source=source,
        line_number=line_number,
        s0_identity=s0_flag,
        replan_horizon=replan_horizon,
        multi_goal_success=multi_goal_success,
        manifest_sha256=manifest_sha,
    )


def load_jsonl(path: str | Path, *, expected_condition: str | None = None) -> list[EpisodeRecord]:
    source = str(Path(path))
    records = []
    with Path(path).open("r", encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, start=1):
            if not line.strip():
                continue
            value = json.loads(line)
            if not isinstance(value, Mapping):
                raise ValueError(f"{source}:{line_number}: JSONL row must be an object")
            condition = _condition(value)
            if expected_condition is not None and condition != expected_condition:
                continue
            records.append(normalize_row(value, source=source, line_number=line_number))
    if not records:
        suffix = f" matching condition {expected_condition!r}" if expected_condition else ""
        raise ValueError(f"{source}: no episode records{suffix}")
    return records


def _equivalent_clean(left: EpisodeRecord, right: EpisodeRecord) -> bool:
    return (
        left.policy_name == right.policy_name
        and left.pairing_key == right.pairing_key
        and left.success == right.success
        and left.episode_length == right.episode_length
    )


def pair_records(
    clean_records: Sequence[EpisodeRecord],
    perturbed_records: Sequence[EpisodeRecord],
) -> list[PairedEpisode]:
    if any(row.condition != "clean" for row in clean_records):
        raise ValueError("clean input contains a perturbed record")
    if any(row.condition != "perturbed" for row in perturbed_records):
        raise ValueError("perturbed input contains a clean record")

    exact: dict[tuple[str, str], EpisodeRecord] = {}
    fallback: dict[tuple[str, tuple[str, int, int, int]], list[EpisodeRecord]] = defaultdict(list)
    for row in clean_records:
        exact_key = (row.policy_name, row.paired_variant_id)
        if exact_key in exact and not _equivalent_clean(exact[exact_key], row):
            raise ValueError(f"conflicting clean records for policy/variant {exact_key!r}")
        exact[exact_key] = row
        fallback[(row.policy_name, row.pairing_key)].append(row)

    seen_perturbed: set[tuple[str, str]] = set()
    pairs = []
    missing = []
    for perturbed in perturbed_records:
        exact_key = (perturbed.policy_name, perturbed.paired_variant_id)
        if exact_key in seen_perturbed:
            raise ValueError(f"duplicate perturbed record for policy/variant {exact_key!r}")
        seen_perturbed.add(exact_key)
        clean = exact.get(exact_key)
        if clean is None:
            candidates = fallback.get((perturbed.policy_name, perturbed.pairing_key), [])
            if candidates and all(_equivalent_clean(candidates[0], item) for item in candidates[1:]):
                clean = candidates[0]
        if clean is None:
            missing.append(exact_key)
            continue
        if clean.pairing_key != perturbed.pairing_key:
            raise ValueError(
                f"pairing key mismatch for {exact_key!r}: {clean.pairing_key!r} != {perturbed.pairing_key!r}"
            )
        pairs.append(PairedEpisode(clean=clean, perturbed=perturbed))
    if missing:
        preview = ", ".join(f"{policy}/{variant}" for policy, variant in missing[:5])
        raise ValueError(f"{len(missing)} perturbed records have no unambiguous clean pair: {preview}")
    if not pairs:
        raise ValueError("no clean-perturbed pairs were formed")
    return pairs


def metric_row(policy_name: str, group: str, pairs: Sequence[PairedEpisode]) -> dict[str, Any]:
    count = len(pairs)
    clean_successes = sum(pair.clean.success for pair in pairs)
    perturbed_successes = sum(pair.perturbed.success for pair in pairs)
    clean_sr = clean_successes / count
    perturbed_sr = perturbed_successes / count
    delta = perturbed_sr - clean_sr
    clean_ci = wilson_interval(clean_successes, count)
    perturbed_ci = wilson_interval(perturbed_successes, count)
    delta_ci = paired_delta_interval(pairs, policy_name=policy_name, group=group)
    return {
        "policy_name": policy_name,
        "group": str(group),
        "pairs": count,
        "clean_successes": clean_successes,
        "perturbed_successes": perturbed_successes,
        "clean_success_rate": clean_sr,
        "perturbed_success_rate": perturbed_sr,
        "delta_sr": delta,
        "absolute_drop": clean_sr - perturbed_sr,
        "relative_robustness": perturbed_sr / clean_sr if clean_sr > 0 else None,
        "confidence_level": CONFIDENCE_LEVEL,
        "clean_success_rate_ci_low": clean_ci[0],
        "clean_success_rate_ci_high": clean_ci[1],
        "perturbed_success_rate_ci_low": perturbed_ci[0],
        "perturbed_success_rate_ci_high": perturbed_ci[1],
        "delta_sr_ci_low": delta_ci[0],
        "delta_sr_ci_high": delta_ci[1],
        "both_success": sum(pair.clean.success and pair.perturbed.success for pair in pairs),
        "clean_only_success": sum(pair.clean.success and not pair.perturbed.success for pair in pairs),
        "perturbed_only_success": sum(not pair.clean.success and pair.perturbed.success for pair in pairs),
        "neither_success": sum(not pair.clean.success and not pair.perturbed.success for pair in pairs),
    }


def grouped_metrics(
    pairs: Sequence[PairedEpisode],
    dimension: str | None = None,
) -> list[dict[str, Any]]:
    groups: dict[tuple[str, str], list[PairedEpisode]] = defaultdict(list)
    for pair in pairs:
        if dimension is None:
            group = "overall"
        else:
            group = str(getattr(pair.perturbed, dimension))
        groups[(pair.perturbed.policy_name, group)].append(pair)
    return [
        metric_row(policy, group, values)
        for (policy, group), values in sorted(groups.items())
    ]


def severity_curve_metrics(pairs: Sequence[PairedEpisode]) -> list[dict[str, Any]]:
    """Return one confidence-aware row per policy/perturbation/severity cell."""
    groups: dict[tuple[str, str, str, int], list[PairedEpisode]] = defaultdict(list)
    for pair in pairs:
        key = (
            pair.perturbed.policy_name,
            pair.perturbed.perturbation,
            pair.perturbed.severity,
            pair.perturbed.severity_level,
        )
        groups[key].append(pair)
    rows = []
    for (policy, perturbation, severity, severity_level), values in sorted(
        groups.items(), key=lambda item: (item[0][0], item[0][1], item[0][3], item[0][2])
    ):
        row = metric_row(policy, f"{perturbation}:{severity}", values)
        row.update({
            "perturbation": perturbation,
            "severity": severity,
            "severity_level": severity_level,
        })
        rows.append(row)
    return rows


def cochran_armitage_decreasing(
    successes: Sequence[int], totals: Sequence[int]
) -> dict[str, Any]:
    """One-sided Cochran-Armitage test for decreasing success with severity."""
    if len(successes) != 3 or len(totals) != 3 or any(total <= 0 for total in totals):
        return {
            "trend_test": "Cochran-Armitage, one-sided decreasing",
            "trend_z": None,
            "trend_p_value_one_sided_decreasing": None,
            "trend_direction": "unknown",
            "trend_significant_decreasing": None,
            "trend_test_status": "insufficient_data",
        }
    total = int(sum(totals))
    success_total = int(sum(successes))
    pooled = success_total / total
    scores = (1.0, 2.0, 3.0)
    weighted_score = sum(n * score for n, score in zip(totals, scores))
    numerator = sum(
        score * (success - n * pooled)
        for score, success, n in zip(scores, successes, totals)
    )
    variance = pooled * (1.0 - pooled) * (
        sum(n * score**2 for n, score in zip(totals, scores))
        - weighted_score**2 / total
    )
    if variance <= 0.0:
        return {
            "trend_test": "Cochran-Armitage, one-sided decreasing",
            "trend_z": None,
            "trend_p_value_one_sided_decreasing": None,
            "trend_direction": "flat",
            "trend_significant_decreasing": False,
            "trend_test_status": "degenerate_all_same_outcome",
        }
    z_value = numerator / math.sqrt(variance)
    p_value = 0.5 * (1.0 + math.erf(z_value / math.sqrt(2.0)))
    direction = "decreasing" if z_value < 0 else "increasing" if z_value > 0 else "flat"
    return {
        "trend_test": "Cochran-Armitage, one-sided decreasing",
        "trend_z": z_value,
        "trend_p_value_one_sided_decreasing": p_value,
        "trend_direction": direction,
        "trend_significant_decreasing": bool(p_value < 0.05),
        "trend_test_status": "ok",
    }


def severity_monotonicity(pairs: Sequence[PairedEpisode]) -> list[dict[str, Any]]:
    """Check whether perturbed SR decreases from easy to medium to hard."""
    groups: dict[tuple[str, str], list[PairedEpisode]] = defaultdict(list)
    for pair in pairs:
        if _is_s0_pair(pair):
            continue
        groups[(pair.perturbed.policy_name, pair.perturbed.perturbation)].append(pair)
    rows = []
    for (policy, perturbation), values in sorted(groups.items()):
        by_severity = {
            severity: [pair for pair in values if pair.perturbed.severity == severity]
            for severity in ("easy", "medium", "hard")
        }
        rates = {
            severity: (
                sum(pair.perturbed.success for pair in subset) / len(subset)
                if subset
                else None
            )
            for severity, subset in by_severity.items()
        }
        intervals = {
            severity: wilson_interval(
                sum(pair.perturbed.success for pair in subset), len(subset)
            )
            for severity, subset in by_severity.items()
        }
        complete = all(rates[severity] is not None for severity in ("easy", "medium", "hard"))
        monotonic = (
            bool(rates["easy"] >= rates["medium"] >= rates["hard"])
            if complete
            else None
        )
        trend = cochran_armitage_decreasing(
            [sum(pair.perturbed.success for pair in by_severity[severity]) for severity in ("easy", "medium", "hard")],
            [len(by_severity[severity]) for severity in ("easy", "medium", "hard")],
        )
        rows.append({
            "policy_name": policy,
            "perturbation": perturbation,
            **{f"{severity}_pairs": len(by_severity[severity]) for severity in ("easy", "medium", "hard")},
            **{f"{severity}_success_rate": rates[severity] for severity in ("easy", "medium", "hard")},
            **{
                f"{severity}_success_rate_ci_{bound}": intervals[severity][index]
                for severity in ("easy", "medium", "hard")
                for index, bound in enumerate(("low", "high"))
            },
            "easy_to_medium_change": (rates["medium"] - rates["easy"] if complete else None),
            "medium_to_hard_change": (rates["hard"] - rates["medium"] if complete else None),
            "monotonic_nonincreasing": monotonic,
            "status": "pass" if monotonic is True else "violation" if monotonic is False else "insufficient_data",
            **trend,
        })
    return rows


def perturbation_effectiveness(pairs: Sequence[PairedEpisode]) -> list[dict[str, Any]]:
    """Quantify whether each perturbation induces paired clean-to-failure transitions."""
    groups: dict[tuple[str, str], list[PairedEpisode]] = defaultdict(list)
    for pair in pairs:
        if _is_s0_pair(pair):
            continue
        groups[(pair.perturbed.policy_name, pair.perturbed.perturbation)].append(pair)
    rows = []
    for (policy, perturbation), values in sorted(groups.items()):
        overall = metric_row(policy, perturbation, values)
        hard_values = [pair for pair in values if pair.perturbed.severity == "hard"]
        hard = metric_row(policy, perturbation, hard_values) if hard_values else None
        clean_successes = int(overall["clean_successes"])
        hard_clean_successes = int(hard["clean_successes"]) if hard else 0
        rows.append({
            "policy_name": policy,
            "perturbation": perturbation,
            "pairs": len(values),
            "clean_success_rate": overall["clean_success_rate"],
            "perturbed_success_rate": overall["perturbed_success_rate"],
            "absolute_drop": overall["absolute_drop"],
            "clean_only_success": overall["clean_only_success"],
            "perturbed_only_success": overall["perturbed_only_success"],
            "failure_induction_rate": (
                overall["clean_only_success"] / clean_successes if clean_successes else None
            ),
            "hard_pairs": len(hard_values),
            "hard_absolute_drop": hard["absolute_drop"] if hard else None,
            "hard_failure_induction_rate": (
                hard["clean_only_success"] / hard_clean_successes
                if hard and hard_clean_successes
                else None
            ),
            "effective": bool(overall["absolute_drop"] > 0 or (hard and hard["absolute_drop"] > 0)),
        })
    return rows


# ---------------------------------------------------------------------------
# VLA-Diag v2.0 Statistical Engine
# ---------------------------------------------------------------------------


def _ci_summary(point: float | None, draws: np.ndarray | None) -> dict[str, float | None]:
    if point is None or not math.isfinite(point):
        return {"point": None, "ci_low": None, "ci_high": None}
    if draws is None:
        return {"point": float(point), "ci_low": None, "ci_high": None}
    finite = draws[np.isfinite(draws)]
    if finite.size == 0:
        return {"point": float(point), "ci_low": None, "ci_high": None}
    lo, hi = np.quantile(finite, [0.025, 0.975])
    return {"point": float(point), "ci_low": float(lo), "ci_high": float(hi)}


def _compute_group_rr_draws(
    pairs: Sequence[PairedEpisode],
    task_index: Mapping[tuple[str, int], int],
    weights: np.ndarray,
) -> tuple[float | None, np.ndarray]:
    """Compute point RR and vectorized task-clustered bootstrap RR draws."""
    n_tasks = weights.shape[1]
    clean_s = np.zeros(n_tasks, dtype=np.float64)
    pert_s = np.zeros(n_tasks, dtype=np.float64)
    counts = np.zeros(n_tasks, dtype=np.float64)
    for pair in pairs:
        idx = task_index[(pair.perturbed.suite, pair.perturbed.pairing_key[1])]
        clean_s[idx] += float(pair.clean.success)
        pert_s[idx] += float(pair.perturbed.success)
        counts[idx] += 1.0
    total_clean = float(clean_s.sum())
    total_pert = float(pert_s.sum())
    point = (total_pert / total_clean) if total_clean > 0.0 else None

    b_clean = weights @ clean_s
    b_pert = weights @ pert_s
    with np.errstate(divide="ignore", invalid="ignore"):
        draws = np.where(b_clean > 0.0, b_pert / b_clean, np.nan)
    return point, draws


def task_clustered_paired_bootstrap(
    pairs: Sequence[PairedEpisode],
    *,
    policy_name: str,
    replicates: int = BOOTSTRAP_REPLICATES,
    vision_only_nc: bool = False,
    seed_tag: str = "vla-diag-v2-bootstrap",
    precomputed_tasks: Sequence[tuple[str, int]] | None = None,
    precomputed_weights: np.ndarray | None = None,
    return_draws: bool = False,
) -> dict[str, Any]:
    """Suite-stratified task-clustered paired bootstrap (B=10,000) for one model.

    Resamples task IDs with replacement within each suite, preserving exact
    clean-vs-perturbed pairing across all seeds and operators inside each task.
    Excludes ``s0`` gate rows from Layer 1 robustness aggregations.
    """
    active_pairs = [
        p for p in pairs
        if p.perturbed.policy_name == policy_name and not _is_s0_pair(p)
    ]
    if not active_pairs:
        raise ValueError(f"no non-s0 paired episodes found for policy {policy_name!r}")

    if precomputed_tasks is not None and precomputed_weights is not None:
        ordered_tasks = list(precomputed_tasks)
        weights = precomputed_weights
    else:
        suite_tasks = _task_clusters(active_pairs)
        seed = _stable_bootstrap_seed(
            seed_tag,
            policy_name,
            len(active_pairs),
            [f"{s}:{t}" for s, t in sum(suite_tasks.values(), [])],
        )
        ordered_tasks, weights = _suite_stratified_task_weights(
            suite_tasks, replicates=replicates, seed=seed
        )
    task_index = {task: idx for idx, task in enumerate(ordered_tasks)}
    n_tasks = len(ordered_tasks)

    # Deduplicated clean baseline SR per (suite, task_id, seed_index, init_state_id)
    unique_clean: dict[tuple[str, int, int, int], bool] = {}
    for pair in active_pairs:
        unique_clean.setdefault(pair.clean.pairing_key, pair.clean.success)
    clean_task_s = np.zeros(n_tasks, dtype=np.float64)
    clean_task_n = np.zeros(n_tasks, dtype=np.float64)
    for key, ok in unique_clean.items():
        tkey = (key[0], key[1])
        if tkey in task_index:
            idx = task_index[tkey]
            clean_task_s[idx] += float(ok)
            clean_task_n[idx] += 1.0
    clean_sr_point = (
        float(clean_task_s.sum() / clean_task_n.sum()) if clean_task_n.sum() > 0 else None
    )
    b_clean_n = weights @ clean_task_n
    b_clean_s = weights @ clean_task_s
    with np.errstate(divide="ignore", invalid="ignore"):
        clean_sr_draws = np.where(b_clean_n > 0.0, b_clean_s / b_clean_n, np.nan)

    # Per-domain RR
    by_domain: dict[str, list[PairedEpisode]] = defaultdict(list)
    by_op: dict[str, list[PairedEpisode]] = defaultdict(list)
    by_sev: dict[str, list[PairedEpisode]] = defaultdict(list)
    for pair in active_pairs:
        by_domain[pair.perturbed.modality].append(pair)
        by_op[pair.perturbed.perturbation].append(pair)
        by_sev[pair.perturbed.severity].append(pair)

    active_domains = [
        d for d in sorted(by_domain)
        if not (vision_only_nc and d == "proprioception")
    ]
    domain_rr_summary: dict[str, Any] = {}
    domain_rr_draws_map: dict[str, np.ndarray] = {}
    domain_rr_points: dict[str, float] = {}
    for domain in sorted(by_domain):
        if vision_only_nc and domain == "proprioception":
            domain_rr_summary[domain] = {"status": "NC", "point": None, "ci_low": None, "ci_high": None}
            continue
        pt, dr = _compute_group_rr_draws(by_domain[domain], task_index, weights)
        domain_rr_summary[domain] = _ci_summary(pt, dr)
        domain_rr_draws_map[domain] = dr
        if pt is not None:
            domain_rr_points[domain] = pt

    # Equal-weight Macro-RR across active domains (5 domains standard; 4 for NC models)
    if domain_rr_draws_map:
        stacked_dom = np.stack([domain_rr_draws_map[d] for d in active_domains if d in domain_rr_draws_map], axis=0)
        with np.errstate(invalid="ignore"):
            macro_rr_draws = np.nanmean(stacked_dom, axis=0)
            worst_dom_draws = np.nanmin(stacked_dom, axis=0)
        macro_rr_point = (
            float(np.mean([domain_rr_points[d] for d in active_domains if d in domain_rr_points]))
            if domain_rr_points
            else None
        )
        worst_dom_point = (
            float(np.min([domain_rr_points[d] for d in active_domains if d in domain_rr_points]))
            if domain_rr_points
            else None
        )
    else:
        macro_rr_draws = np.full(weights.shape[0], np.nan)
        worst_dom_draws = np.full(weights.shape[0], np.nan)
        macro_rr_point = None
        worst_dom_point = None

    # Per-operator RR & Tail-10% Op RR
    op_rr_summary: dict[str, Any] = {}
    active_op_draws: list[np.ndarray] = []
    active_op_points: list[float] = []
    for op in sorted(by_op):
        if vision_only_nc and by_op[op][0].perturbed.modality == "proprioception":
            op_rr_summary[op] = {"status": "NC", "point": None, "ci_low": None, "ci_high": None}
            continue
        pt, dr = _compute_group_rr_draws(by_op[op], task_index, weights)
        op_rr_summary[op] = _ci_summary(pt, dr)
        active_op_draws.append(dr)
        if pt is not None:
            active_op_points.append(pt)

    if active_op_draws:
        k_tail = max(1, math.ceil(0.10 * len(active_op_draws)))
        stacked_ops = np.stack(active_op_draws, axis=0)  # (n_ops, B)
        sorted_ops = np.sort(stacked_ops, axis=0)
        with np.errstate(invalid="ignore"):
            tail10_draws = np.nanmean(sorted_ops[:k_tail, :], axis=0)
        tail10_point = (
            float(np.mean(sorted(active_op_points)[:k_tail])) if active_op_points else None
        )
    else:
        tail10_draws = np.full(weights.shape[0], np.nan)
        tail10_point = None

    # Per-severity RR
    sev_rr_summary: dict[str, Any] = {}
    for sev in sorted(by_sev, key=lambda s: ({"easy": 1, "medium": 2, "hard": 3}.get(s, 99), s)):
        filtered_sev = [
            p for p in by_sev[sev]
            if not (vision_only_nc and p.perturbed.modality == "proprioception")
        ]
        if not filtered_sev:
            continue
        pt, dr = _compute_group_rr_draws(filtered_sev, task_index, weights)
        sev_rr_summary[sev] = _ci_summary(pt, dr)

    result: dict[str, Any] = {
        "policy_name": policy_name,
        "vision_only_nc": bool(vision_only_nc),
        "active_domain_count": len(active_domains),
        "unique_clean_episodes": len(unique_clean),
        "perturbed_pairs": len(active_pairs),
        "task_clusters": n_tasks,
        "clean_sr": _ci_summary(clean_sr_point, clean_sr_draws),
        "macro_rr": _ci_summary(macro_rr_point, macro_rr_draws),
        "worst_domain_rr": _ci_summary(worst_dom_point, worst_dom_draws),
        "tail10_op_rr": _ci_summary(tail10_point, tail10_draws),
        "domain_rr": domain_rr_summary,
        "op_rr": op_rr_summary,
        "sev_rr": sev_rr_summary,
    }
    if return_draws:
        result["_draws"] = {
            "clean_sr": clean_sr_draws,
            "macro_rr": macro_rr_draws,
            "worst_domain_rr": worst_dom_draws,
            "tail10_op_rr": tail10_draws,
        }
    return result


def holm_bonferroni_adjust(p_values: Sequence[float]) -> list[float]:
    """Apply Holm-Bonferroni step-down FWER adjustment to raw p-values."""
    m = len(p_values)
    if m == 0:
        return []
    indexed = sorted(enumerate(float(p) for p in p_values), key=lambda item: item[1])
    adjusted = [0.0] * m
    running_max = 0.0
    for rank, (orig_idx, pval) in enumerate(indexed):
        scaled = min(1.0, pval * float(m - rank))
        running_max = max(running_max, scaled)
        adjusted[orig_idx] = running_max
    return adjusted


def pairwise_model_tests(
    pairs: Sequence[PairedEpisode],
    *,
    replicates: int = BOOTSTRAP_REPLICATES,
    vision_only_nc_models: Sequence[str] = (),
    alpha: float = 0.05,
) -> list[dict[str, Any]]:
    """Pairwise task-clustered ΔMacro-RR comparisons with Holm-Bonferroni control."""
    nc_set = set(vision_only_nc_models)
    by_policy: dict[str, list[PairedEpisode]] = defaultdict(list)
    for pair in pairs:
        if not _is_s0_pair(pair):
            by_policy[pair.perturbed.policy_name].append(pair)
    policies = sorted(by_policy)
    if len(policies) < 2:
        return []

    raw_rows: list[dict[str, Any]] = []
    for i in range(len(policies)):
        for j in range(i + 1, len(policies)):
            m1, m2 = policies[i], policies[j]
            tasks1 = {(p.perturbed.suite, p.perturbed.pairing_key[1]) for p in by_policy[m1]}
            tasks2 = {(p.perturbed.suite, p.perturbed.pairing_key[1]) for p in by_policy[m2]}
            shared = sorted(tasks1 & tasks2)
            if not shared:
                continue
            suite_tasks: dict[str, list[tuple[str, int]]] = defaultdict(list)
            for suite, tid in shared:
                suite_tasks[suite].append((suite, tid))
            seed = _stable_bootstrap_seed("pairwise-holm-v2", m1, m2, len(shared))
            ordered_tasks, weights = _suite_stratified_task_weights(
                suite_tasks, replicates=replicates, seed=seed
            )
            shared_set = set(ordered_tasks)
            p1 = [p for p in by_policy[m1] if (p.perturbed.suite, p.perturbed.pairing_key[1]) in shared_set]
            p2 = [p for p in by_policy[m2] if (p.perturbed.suite, p.perturbed.pairing_key[1]) in shared_set]
            r1 = task_clustered_paired_bootstrap(
                p1,
                policy_name=m1,
                replicates=replicates,
                vision_only_nc=(m1 in nc_set),
                precomputed_tasks=ordered_tasks,
                precomputed_weights=weights,
                return_draws=True,
            )
            r2 = task_clustered_paired_bootstrap(
                p2,
                policy_name=m2,
                replicates=replicates,
                vision_only_nc=(m2 in nc_set),
                precomputed_tasks=ordered_tasks,
                precomputed_weights=weights,
                return_draws=True,
            )
            d1 = r1["_draws"]["macro_rr"]
            d2 = r2["_draws"]["macro_rr"]
            diff = d1 - d2
            finite = diff[np.isfinite(diff)]
            pt1 = r1["macro_rr"]["point"]
            pt2 = r2["macro_rr"]["point"]
            pt_diff = (pt1 - pt2) if (pt1 is not None and pt2 is not None) else None
            if finite.size == 0 or pt_diff is None:
                p_raw = 1.0
                ci_lo, ci_hi = None, None
            else:
                ci_lo, ci_hi = (float(x) for x in np.quantile(finite, [0.025, 0.975]))
                p_pos = float(np.mean(finite >= 0.0))
                p_neg = float(np.mean(finite <= 0.0))
                p_raw = float(min(1.0, 2.0 * min(p_pos, p_neg)))
            raw_rows.append({
                "model_a": m1,
                "model_b": m2,
                "shared_tasks": len(ordered_tasks),
                "macro_rr_a": pt1,
                "macro_rr_b": pt2,
                "delta_macro_rr": pt_diff,
                "ci_low": ci_lo,
                "ci_high": ci_hi,
                "p_value_raw": p_raw,
            })

    adjusted = holm_bonferroni_adjust([row["p_value_raw"] for row in raw_rows])
    for row, p_adj in zip(raw_rows, adjusted):
        row["p_value_holm"] = p_adj
        row["significant_holm_0_05"] = bool(p_adj < alpha)
    return raw_rows


def kendall_tau_b(x: Sequence[float], y: Sequence[float]) -> float | None:
    """Compute exact Kendall's tau-b rank correlation without scipy."""
    if len(x) != len(y) or len(x) < 2:
        return None
    n = len(x)
    concordant = 0
    discordant = 0
    ties_x = 0
    ties_y = 0
    for i in range(n):
        for j in range(i + 1, n):
            dx = float(x[i]) - float(x[j])
            dy = float(y[i]) - float(y[j])
            if abs(dx) <= 1e-12 and abs(dy) <= 1e-12:
                continue
            if abs(dx) <= 1e-12:
                ties_x += 1
            elif abs(dy) <= 1e-12:
                ties_y += 1
            elif dx * dy > 0:
                concordant += 1
            else:
                discordant += 1
    denom = math.sqrt((concordant + discordant + ties_x) * (concordant + discordant + ties_y))
    if denom <= 0.0:
        return None
    return float((concordant - discordant) / denom)


def rank_stability_audit(
    model_summaries: Mapping[str, Mapping[str, Any]],
    *,
    pairs: Sequence[PairedEpisode] | None = None,
    dirichlet_samples: int = 1_000,
    seed: int = 2026,
) -> dict[str, Any]:
    """Audit Kendall's tau rank stability across weight vectors and severity slices."""
    models = sorted(
        m for m, info in model_summaries.items()
        if info.get("macro_rr", {}).get("point") is not None
    )
    if len(models) < 2:
        return {
            "models": models,
            "status": "insufficient_models",
            "dirichlet_1000": None,
            "uniform_op_weight_tau": None,
            "s1_s2_slice_tau": None,
            "s2_s3_slice_tau": None,
        }

    baseline_scores = [float(model_summaries[m]["macro_rr"]["point"]) for m in models]

    # (a) 1,000 Dirichlet(1,...,1) random 5-domain weight vectors
    rng = np.random.default_rng(int(seed))
    w_draws = rng.dirichlet(np.ones(len(V2_DOMAINS), dtype=np.float64), size=max(1, int(dirichlet_samples)))
    taus: list[float] = []
    for w in w_draws:
        weighted_scores: list[float] = []
        valid_draw = True
        for m in models:
            dom_map = model_summaries[m].get("domain_rr", {})
            vals = []
            ws = []
            for d_idx, dom in enumerate(V2_DOMAINS):
                pt = dom_map.get(dom, {}).get("point")
                if pt is not None:
                    vals.append(float(pt))
                    ws.append(float(w[d_idx]))
            if not vals or sum(ws) <= 0:
                valid_draw = False
                break
            weighted_scores.append(sum(v * wt for v, wt in zip(vals, ws)) / sum(ws))
        if valid_draw:
            tau = kendall_tau_b(baseline_scores, weighted_scores)
            if tau is not None:
                taus.append(tau)
    dirichlet_summary = (
        {
            "samples": len(taus),
            "mean_tau": float(np.mean(taus)),
            "median_tau": float(np.median(taus)),
            "min_tau": float(np.min(taus)),
            "p05_tau": float(np.quantile(taus, 0.05)),
            "p95_tau": float(np.quantile(taus, 0.95)),
        }
        if taus
        else None
    )

    # (b) Uniform operator weight vs 5-domain equal-weight Macro-RR
    op_scores = []
    for m in models:
        pts = [
            float(v["point"])
            for v in model_summaries[m].get("op_rr", {}).values()
            if isinstance(v, Mapping) and v.get("point") is not None
        ]
        op_scores.append(float(np.mean(pts)) if pts else float("nan"))
    uniform_tau = (
        kendall_tau_b(baseline_scores, op_scores)
        if all(math.isfinite(x) for x in op_scores)
        else None
    )

    # (c) S1-S2 slice and (d) S2-S3 slice
    def _slice_tau(allowed_sevs: set[str]) -> float | None:
        if pairs is None:
            return None
        slice_scores = []
        for m in models:
            sub = [
                p for p in pairs
                if p.perturbed.policy_name == m
                and not _is_s0_pair(p)
                and p.perturbed.severity in allowed_sevs
            ]
            if not sub:
                return None
            clean_s = sum(p.clean.success for p in sub)
            pert_s = sum(p.perturbed.success for p in sub)
            if clean_s <= 0:
                return None
            slice_scores.append(float(pert_s) / float(clean_s))
        return kendall_tau_b(baseline_scores, slice_scores)

    return {
        "models": models,
        "status": "ok",
        "dirichlet_1000": dirichlet_summary,
        "uniform_op_weight_tau": uniform_tau,
        "s1_s2_slice_tau": _slice_tau({"easy", "medium"}),
        "s2_s3_slice_tau": _slice_tau({"medium", "hard"}),
    }


def dual_track_comparison(
    track1_pairs: Sequence[PairedEpisode],
    track2_pairs: Sequence[PairedEpisode],
    *,
    control_ops: Sequence[str] = TRACK2_CONTROL_OPS,
) -> dict[str, Any]:
    """Compare Track 1 (native horizon) vs Track 2 (unified replan_horizon=8)."""
    op_set = set(control_ops)
    t1 = [p for p in track1_pairs if not _is_s0_pair(p) and p.perturbed.perturbation in op_set]
    t2 = [p for p in track2_pairs if not _is_s0_pair(p) and p.perturbed.perturbation in op_set]
    policies = sorted(
        {p.perturbed.policy_name for p in t1} & {p.perturbed.policy_name for p in t2}
    )
    per_model: dict[str, Any] = {}
    t1_scores: list[float] = []
    t2_scores: list[float] = []
    for policy in policies:
        by_op_delta: dict[str, float | None] = {}
        op_rr1 = []
        op_rr2 = []
        for op in sorted(op_set):
            p1 = [p for p in t1 if p.perturbed.policy_name == policy and p.perturbed.perturbation == op]
            p2 = [p for p in t2 if p.perturbed.policy_name == policy and p.perturbed.perturbation == op]
            if not p1 or not p2:
                continue
            c1, s1 = sum(p.clean.success for p in p1), sum(p.perturbed.success for p in p1)
            c2, s2 = sum(p.clean.success for p in p2), sum(p.perturbed.success for p in p2)
            rr1 = (s1 / c1) if c1 > 0 else None
            rr2 = (s2 / c2) if c2 > 0 else None
            by_op_delta[op] = (rr2 - rr1) if (rr1 is not None and rr2 is not None) else None
            if rr1 is not None and rr2 is not None:
                op_rr1.append(rr1)
                op_rr2.append(rr2)
        mean1 = float(np.mean(op_rr1)) if op_rr1 else None
        mean2 = float(np.mean(op_rr2)) if op_rr2 else None
        per_model[policy] = {
            "track1_mean_rr": mean1,
            "track2_mean_rr": mean2,
            "delta_rr_track2_minus_track1": (mean2 - mean1) if (mean1 is not None and mean2 is not None) else None,
            "per_op_delta_rr": by_op_delta,
        }
        if mean1 is not None and mean2 is not None:
            t1_scores.append(mean1)
            t2_scores.append(mean2)
    return {
        "control_ops": list(control_ops),
        "models": policies,
        "kendall_tau": kendall_tau_b(t1_scores, t2_scores) if len(t1_scores) >= 2 else None,
        "per_model": per_model,
    }


def robustvla_matched_slice(
    pairs: Sequence[PairedEpisode],
    *,
    matched_ops: Sequence[str] = ROBUSTVLA_MATCHED_OPS,
) -> dict[str, Any]:
    """Extract and summarize the tagged RoBustVLA (ICLR 2026) matched slice."""
    op_set = set(matched_ops)
    sliced = [p for p in pairs if not _is_s0_pair(p) and p.perturbed.perturbation in op_set]
    if not sliced:
        return {"matched_ops": list(matched_ops), "pairs": 0, "overall": [], "by_perturbation": []}
    return {
        "matched_ops": list(matched_ops),
        "pairs": len(sliced),
        "overall": grouped_metrics(sliced),
        "by_perturbation": grouped_metrics(sliced, "perturbation"),
    }


def s0_equivalence_summary(
    pairs: Sequence[PairedEpisode],
    *,
    replicates: int = BOOTSTRAP_REPLICATES,
) -> list[dict[str, Any]]:
    """Gate 0.1 s=0 vs Clean equivalence summary per (policy, perturbation)."""
    groups: dict[tuple[str, str], list[PairedEpisode]] = defaultdict(list)
    for pair in pairs:
        if _is_s0_pair(pair):
            groups[(pair.perturbed.policy_name, pair.perturbed.perturbation)].append(pair)
    rows: list[dict[str, Any]] = []
    for (policy, op), values in sorted(groups.items()):
        count = len(values)
        clean_sr = sum(p.clean.success for p in values) / count
        s0_sr = sum(p.perturbed.success for p in values) / count
        delta_sr = s0_sr - clean_sr
        exact_matches = sum(
            (p.clean.success == p.perturbed.success)
            and (p.clean.episode_length == p.perturbed.episode_length)
            for p in values
        )
        ci_lo, ci_hi = paired_delta_interval(
            values, policy_name=policy, group=f"s0:{op}", replicates=replicates
        )
        ci_covers_zero = bool(
            ci_lo is not None and ci_hi is not None and ci_lo <= 0.0 <= ci_hi
        )
        rows.append({
            "policy_name": policy,
            "perturbation": op,
            "pairs": count,
            "sr_clean": clean_sr,
            "sr_s0": s0_sr,
            "delta_sr_pp": round(delta_sr * 100.0, 4),
            "delta_sr_ci_low": ci_lo,
            "delta_sr_ci_high": ci_hi,
            "exact_match_count": exact_matches,
            "exact_match_rate": exact_matches / count,
            "ci_covers_zero": ci_covers_zero,
            "exact_identity_pass": bool(exact_matches == count and abs(delta_sr) == 0.0),
            "stochastic_gate_pass": bool(ci_covers_zero and abs(delta_sr) <= 0.005),
        })
    return rows


def dual_bucket_ambiguous_summary(
    pairs: Sequence[PairedEpisode],
    identifiability_by_variant: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    """Gate 0.2 dual-bucket reporting for ambiguous_instruction (|G|=1 vs |G|>1)."""
    ambig = [
        p for p in pairs
        if p.perturbed.perturbation == "ambiguous_instruction" and not _is_s0_pair(p)
    ]
    by_sev: dict[str, dict[str, list[PairedEpisode]]] = defaultdict(lambda: {"unique": [], "multi_goal": []})
    for pair in ambig:
        info = identifiability_by_variant.get(pair.perturbed.paired_variant_id, {})
        bucket = str(info.get("bucket", "unique"))
        if bucket not in {"unique", "multi_goal"}:
            bucket = "multi_goal" if int(info.get("valid_goal_count", 1)) > 1 else "unique"
        by_sev[pair.perturbed.severity][bucket].append(pair)

    report: dict[str, Any] = {}
    for sev in sorted(by_sev, key=lambda s: ({"easy": 1, "medium": 2, "hard": 3}.get(s, 99), s)):
        uniq = by_sev[sev]["unique"]
        multi = by_sev[sev]["multi_goal"]
        total = len(uniq) + len(multi)
        uniq_sr = (sum(p.perturbed.success for p in uniq) / len(uniq)) if uniq else None
        multi_orig_sr = (sum(p.perturbed.success for p in multi) / len(multi)) if multi else None
        multi_union_sr = (
            sum(
                bool(p.perturbed.multi_goal_success if p.perturbed.multi_goal_success is not None else p.perturbed.success)
                for p in multi
            )
            / len(multi)
            if multi
            else None
        )
        report[sev] = {
            "total_pairs": total,
            "unique_pairs": len(uniq),
            "multi_goal_pairs": len(multi),
            "unique_goal_fraction": (len(uniq) / total) if total else None,
            "unique_bucket_sr": uniq_sr,
            "multi_goal_original_checker_sr": multi_orig_sr,
            "multi_goal_union_checker_sr": multi_union_sr,
        }
    return report


def build_paired_bootstrap_ci_artifact(
    pairs: Sequence[PairedEpisode],
    *,
    manifest_v2_sha256: str = "",
    git_commit: str | None = None,
    replicates: int = BOOTSTRAP_REPLICATES,
    vision_only_nc_models: Sequence[str] = (),
    track2_pairs: Sequence[PairedEpisode] | None = None,
    dirichlet_samples: int = 1_000,
) -> dict[str, Any]:
    """Emit the machine-readable ``artifacts/paired_bootstrap_ci.json`` contract."""
    nc_set = set(vision_only_nc_models)
    non_s0 = [p for p in pairs if not _is_s0_pair(p)]
    policies = sorted({p.perturbed.policy_name for p in non_s0})
    per_model: dict[str, Any] = {}
    for policy in policies:
        per_model[policy] = task_clustered_paired_bootstrap(
            non_s0,
            policy_name=policy,
            replicates=replicates,
            vision_only_nc=(policy in nc_set),
        )
    return {
        "schema_version": "vla-diag-paired-bootstrap-ci-v2",
        "manifest_v2_sha256": str(manifest_v2_sha256),
        "git_commit": git_commit,
        "bootstrap_B": int(replicates),
        "stratification": "4_suites_x_10_tasks",
        "models": per_model,
        "pairwise_holm_bonferroni": pairwise_model_tests(
            non_s0,
            replicates=replicates,
            vision_only_nc_models=vision_only_nc_models,
        ),
        "dual_track_kendall_tau": (
            dual_track_comparison(non_s0, track2_pairs)
            if track2_pairs is not None
            else None
        ),
        "rank_stability_dirichlet_1000": rank_stability_audit(
            per_model,
            pairs=non_s0,
            dirichlet_samples=dirichlet_samples,
        ),
        "robustvla_matched_slice": robustvla_matched_slice(non_s0),
        "s0_equivalence": s0_equivalence_summary(pairs, replicates=replicates),
    }


def analyze_pairs(pairs: Sequence[PairedEpisode]) -> dict[str, Any]:
    policies = sorted({pair.perturbed.policy_name for pair in pairs})
    tables = {
        "overall": grouped_metrics(pairs),
        "by_modality": grouped_metrics(pairs, "modality"),
        "by_severity": grouped_metrics(pairs, "severity"),
        "by_suite": grouped_metrics(pairs, "suite"),
        "by_perturbation": grouped_metrics(pairs, "perturbation"),
        "severity_curves": severity_curve_metrics(pairs),
        "severity_monotonicity": severity_monotonicity(pairs),
        "perturbation_effectiveness": perturbation_effectiveness(pairs),
    }
    monotonicity_rows = tables["severity_monotonicity"]
    effectiveness_rows = tables["perturbation_effectiveness"]
    return {
        "schema_version": "paired-robustness-analysis-v2",
        "metric_definitions": {
            "success_rate": "successful episodes / paired episodes",
            "delta_sr": "SR_perturbed - SR_clean (higher is better; zero means no degradation)",
            "absolute_drop": "SR_clean - SR_perturbed",
            "relative_robustness": "SR_perturbed / SR_clean; null when SR_clean is zero",
            "success_rate_ci": "two-sided Wilson score interval at 95% confidence",
            "delta_sr_ci": "suite-stratified task-clustered paired bootstrap interval at 95% confidence (10,000 resamples)",
            "monotonicity_test": "one-sided Cochran-Armitage ordered trend test; negative z supports decreasing success",
        },
        "pairs": len(pairs),
        "policies": policies,
        "coverage": {
            "modalities": sorted({pair.perturbed.modality for pair in pairs}),
            "severities": sorted(
                {pair.perturbed.severity for pair in pairs},
                key=lambda item: ({"s0": 0, "easy": 1, "medium": 2, "hard": 3}.get(item, 99), item),
            ),
            "suites": sorted({pair.perturbed.suite for pair in pairs}),
            "perturbations": sorted({pair.perturbed.perturbation for pair in pairs}),
            "pairs_by_policy": dict(sorted(Counter(pair.perturbed.policy_name for pair in pairs).items())),
        },
        "tables": tables,
        "diagnostics": {
            "severity_monotonicity": {
                "definition": "strict point-estimate check plus one-sided Cochran-Armitage decreasing-trend test, per policy and perturbation",
                "checks": len(monotonicity_rows),
                "passes": sum(row["status"] == "pass" for row in monotonicity_rows),
                "violations": sum(row["status"] == "violation" for row in monotonicity_rows),
                "insufficient_data": sum(row["status"] == "insufficient_data" for row in monotonicity_rows),
            },
            "perturbation_effectiveness": {
                "definition": "positive net SR drop overall or at hard severity",
                "checks": len(effectiveness_rows),
                "effective": sum(bool(row["effective"]) for row in effectiveness_rows),
                "ineffective": sum(not bool(row["effective"]) for row in effectiveness_rows),
            },
        },
    }


def write_csv(path: str | Path, rows: Iterable[Mapping[str, Any]], fields: Sequence[str]) -> None:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(fields), extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({field: "" if row.get(field) is None else row.get(field) for field in fields})


def write_analysis(output_dir: str | Path, pairs: Sequence[PairedEpisode], summary: Mapping[str, Any]) -> dict[str, str]:
    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    outputs = {}
    field_map = {
        "severity_curves": SEVERITY_CURVE_FIELDS,
        "severity_monotonicity": MONOTONICITY_FIELDS,
        "perturbation_effectiveness": EFFECTIVENESS_FIELDS,
    }
    for table_name, rows in summary["tables"].items():
        path = destination / f"{table_name}.csv"
        write_csv(path, rows, field_map.get(table_name, TABLE_FIELDS))
        outputs[table_name] = str(path)
    pair_path = destination / "paired_episodes.csv"
    write_csv(pair_path, (pair.as_dict() for pair in pairs), PAIR_FIELDS)
    outputs["paired_episodes"] = str(pair_path)
    summary_path = destination / "summary.json"
    summary_path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    outputs["summary"] = str(summary_path)
    return outputs


__all__ = [
    "EpisodeRecord",
    "PairedEpisode",
    "PAIRING_FIELDS",
    "PAIR_FIELDS",
    "TABLE_FIELDS",
    "SEVERITY_CURVE_FIELDS",
    "MONOTONICITY_FIELDS",
    "EFFECTIVENESS_FIELDS",
    "V2_DOMAINS",
    "TRACK2_CONTROL_OPS",
    "ROBUSTVLA_MATCHED_OPS",
    "analyze_pairs",
    "build_paired_bootstrap_ci_artifact",
    "cochran_armitage_decreasing",
    "dual_bucket_ambiguous_summary",
    "dual_track_comparison",
    "grouped_metrics",
    "holm_bonferroni_adjust",
    "kendall_tau_b",
    "load_jsonl",
    "metric_row",
    "normalize_row",
    "pair_records",
    "paired_delta_interval",
    "pairwise_model_tests",
    "perturbation_effectiveness",
    "rank_stability_audit",
    "robustvla_matched_slice",
    "s0_equivalence_summary",
    "severity_curve_metrics",
    "severity_monotonicity",
    "task_clustered_paired_bootstrap",
    "wilson_interval",
    "write_analysis",
    "write_csv",
]
