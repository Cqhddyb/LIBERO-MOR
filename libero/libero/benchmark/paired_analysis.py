"""Paired clean-versus-perturbed robustness analysis.

This module is intentionally simulator-free. It operates only on episode
JSONL records produced by the VLA evaluation interface and keeps undefined
relative scores explicit instead of silently replacing them with zero.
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
    radius = NORMAL_975 * math.sqrt(
        proportion * (1.0 - proportion) / total + z2 / (4.0 * total**2)
    ) / denominator
    return max(0.0, center - radius), min(1.0, center + radius)


def _stable_bootstrap_seed(*parts: object) -> int:
    payload = json.dumps([str(part) for part in parts], separators=(",", ":")).encode("utf-8")
    return int.from_bytes(hashlib.sha256(payload).digest()[:8], "big", signed=False)


def paired_delta_interval(
    pairs: Sequence[PairedEpisode],
    *,
    policy_name: str,
    group: str,
    replicates: int = BOOTSTRAP_REPLICATES,
) -> tuple[float | None, float | None]:
    """Bootstrap the paired SR difference while preserving joint outcomes."""

    count = len(pairs)
    if count <= 0:
        return None, None
    categories = np.asarray([
        sum(pair.clean.success and pair.perturbed.success for pair in pairs),
        sum(pair.clean.success and not pair.perturbed.success for pair in pairs),
        sum(not pair.clean.success and pair.perturbed.success for pair in pairs),
        sum(not pair.clean.success and not pair.perturbed.success for pair in pairs),
    ], dtype=np.float64)
    probabilities = categories / float(count)
    rng = np.random.default_rng(_stable_bootstrap_seed(
        "paired-delta-bootstrap-v1", policy_name, group, count, *categories.astype(int).tolist()
    ))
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
    if isinstance(perturbation, Mapping) and str(perturbation.get("type", "")).lower() in {"", "none", "clean"}:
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
    operation = operations[0] if isinstance(operations, list) and operations and isinstance(operations[0], Mapping) else {}

    kind = str(
        perturbation.get("type", row.get("kind", active.get("kind", operation.get("kind", "unknown"))))
    )
    modality = str(
        perturbation.get("modality", row.get("modality", active.get("modality", multimodal.get("modality", "unknown"))))
    )
    severity_value = perturbation.get("severity", row.get("severity_label", active.get("severity_label", "unknown")))
    severity = str(severity_value).lower()
    severity_level_value = perturbation.get(
        "severity_level", row.get("severity_level", active.get("severity", operation.get("severity", 0)))
    )
    try:
        severity_level = int(severity_level_value)
    except (TypeError, ValueError):
        severity_level = 0
    if severity == "unknown" and severity_level:
        severity = {1: "easy", 3: "medium", 5: "hard"}.get(severity_level, str(severity_level))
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
    default_pair_id = raw_variant_id[len("clean:"):] if raw_variant_id.startswith("clean:") else raw_variant_id
    paired_variant_id = str(row.get("paired_variant_id", default_pair_id))
    modality, severity, severity_level, perturbation = _perturbation_fields(row)
    if condition == "clean":
        modality, severity, severity_level, perturbation = "clean", "clean", 0, "none"
    runtime = float(row["runtime"])
    episode_length = int(row["episode_length"])
    if not math.isfinite(runtime) or runtime < 0:
        raise ValueError(f"{source}:{line_number}: runtime must be finite and non-negative")
    if episode_length < 0:
        raise ValueError(f"{source}:{line_number}: episode_length must be non-negative")
    pair_key = _pairing_key(row, source, line_number)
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
    # Lower-tail probability: a large negative z supports decreasing success.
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
                if subset else None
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
            if complete else None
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
            "easy_to_medium_change": (
                rates["medium"] - rates["easy"] if complete else None
            ),
            "medium_to_hard_change": (
                rates["hard"] - rates["medium"] if complete else None
            ),
            "monotonic_nonincreasing": monotonic,
            "status": "pass" if monotonic is True else "violation" if monotonic is False else "insufficient_data",
            **trend,
        })
    return rows


def perturbation_effectiveness(pairs: Sequence[PairedEpisode]) -> list[dict[str, Any]]:
    """Quantify whether each perturbation induces paired clean-to-failure transitions."""

    groups: dict[tuple[str, str], list[PairedEpisode]] = defaultdict(list)
    for pair in pairs:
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
                if hard and hard_clean_successes else None
            ),
            # A positive net paired drop rules out gains offsetting induced failures.
            "effective": bool(overall["absolute_drop"] > 0 or (hard and hard["absolute_drop"] > 0)),
        })
    return rows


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
            "delta_sr_ci": "paired nonparametric bootstrap interval at 95% confidence (10,000 resamples)",
            "monotonicity_test": "one-sided Cochran-Armitage ordered trend test; negative z supports decreasing success",
        },
        "pairs": len(pairs),
        "policies": policies,
        "coverage": {
            "modalities": sorted({pair.perturbed.modality for pair in pairs}),
            "severities": sorted(
                {pair.perturbed.severity for pair in pairs},
                key=lambda item: ({"easy": 1, "medium": 2, "hard": 3}.get(item, 99), item),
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
    "analyze_pairs",
    "grouped_metrics",
    "load_jsonl",
    "metric_row",
    "normalize_row",
    "pair_records",
    "perturbation_effectiveness",
    "severity_curve_metrics",
    "severity_monotonicity",
    "cochran_armitage_decreasing",
    "wilson_interval",
    "write_analysis",
    "write_csv",
]
