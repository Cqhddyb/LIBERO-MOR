#!/usr/bin/env python3
"""Analyze paired clean and perturbed VLA evaluation JSONL files."""

from __future__ import annotations

import argparse
import importlib.util
import json
import math
import os
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

ANALYSIS_SOURCE = ROOT / "libero" / "libero" / "benchmark" / "paired_analysis.py"
analysis_spec = importlib.util.spec_from_file_location("libero_paired_analysis", ANALYSIS_SOURCE)
if analysis_spec is None or analysis_spec.loader is None:
    raise ImportError(ANALYSIS_SOURCE)
analysis_api = importlib.util.module_from_spec(analysis_spec)
sys.modules[analysis_spec.name] = analysis_api
analysis_spec.loader.exec_module(analysis_api)
analyze_pairs = analysis_api.analyze_pairs
load_jsonl = analysis_api.load_jsonl
pair_records = analysis_api.pair_records
write_analysis = analysis_api.write_analysis


POLICY_COLORS = ("#007C83", "#D55E00", "#3C5488", "#8F5DA2", "#2E8B57", "#B07C00")
SEVERITY_ORDER = {"easy": 0, "medium": 1, "hard": 2}


def _configure_plots() -> Any:
    # Avoid attempts to create a cache under a read-only home on compute nodes.
    os.environ.setdefault("MPLCONFIGDIR", str(ROOT / ".cache" / "matplotlib"))
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "font.size": 9,
        "axes.labelsize": 9,
        "axes.titlesize": 10,
        "axes.titleweight": "bold",
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.linewidth": 0.8,
        "xtick.labelsize": 8,
        "ytick.labelsize": 8,
        "legend.fontsize": 8,
        "figure.dpi": 120,
        "savefig.dpi": 300,
        "savefig.bbox": "tight",
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
    })
    return plt


def _save_figure(figure: Any, output_dir: Path, stem: str) -> list[str]:
    paths = []
    for suffix in ("pdf", "png"):
        path = output_dir / f"{stem}.{suffix}"
        figure.savefig(path, facecolor="white")
        paths.append(str(path))
    return paths


def _policies(summary: dict[str, Any]) -> list[str]:
    return list(summary["policies"])


def _rows_for_policy(rows: list[dict[str, Any]], policy: str) -> list[dict[str, Any]]:
    return [row for row in rows if row["policy_name"] == policy]


def plot_overall(summary: dict[str, Any], output_dir: Path) -> list[str]:
    plt = _configure_plots()
    policies = _policies(summary)
    rows = {row["policy_name"]: row for row in summary["tables"]["overall"]}
    figure, axes = plt.subplots(1, 3, figsize=(8.4, 2.7), constrained_layout=True)
    x = list(range(len(policies)))
    width = 0.36
    clean = [100.0 * rows[policy]["clean_success_rate"] for policy in policies]
    perturbed = [100.0 * rows[policy]["perturbed_success_rate"] for policy in policies]
    axes[0].bar([value - width / 2 for value in x], clean, width, color="#4C6A92", label="Clean")
    axes[0].bar([value + width / 2 for value in x], perturbed, width, color="#D55E00", label="Perturbed")
    axes[0].set_ylabel("Success rate (%)")
    axes[0].set_ylim(0, 100)
    axes[0].set_title("Overall success")
    axes[0].legend(frameon=False, loc="upper right")

    delta = [100.0 * rows[policy]["delta_sr"] for policy in policies]
    axes[1].bar(x, delta, width=0.62, color=["#007C83" if value >= 0 else "#C44E52" for value in delta])
    axes[1].axhline(0, color="#333333", linewidth=0.8)
    axes[1].set_ylabel(r"$\Delta$SR (percentage points)")
    axes[1].set_title("Paired degradation")

    relative = [rows[policy]["relative_robustness"] for policy in policies]
    defined = [(index, value) for index, value in enumerate(relative) if value is not None and math.isfinite(value)]
    if defined:
        axes[2].bar(
            [item[0] for item in defined], [item[1] for item in defined], width=0.62, color="#7A5195"
        )
        upper = max(1.05, max(item[1] for item in defined) * 1.12)
        axes[2].set_ylim(0, upper)
    else:
        axes[2].text(0.5, 0.5, "Undefined\n(clean SR = 0)", ha="center", va="center", transform=axes[2].transAxes)
        axes[2].set_ylim(0, 1.05)
    axes[2].axhline(1, color="#333333", linewidth=0.8, linestyle="--")
    axes[2].set_ylabel("Relative robustness")
    axes[2].set_title(r"SR$_{perturbed}$ / SR$_{clean}$")

    for axis in axes:
        axis.set_xticks(x)
        axis.set_xticklabels(policies, rotation=25, ha="right")
        axis.grid(axis="y", color="#D9D9D9", linewidth=0.6, alpha=0.75)
        axis.set_axisbelow(True)
    return _save_figure(figure, output_dir, "overall_robustness")


def _ordered_groups(table_name: str, rows: list[dict[str, Any]]) -> list[str]:
    groups = {str(row["group"]) for row in rows}
    if table_name == "by_severity":
        return sorted(groups, key=lambda value: (SEVERITY_ORDER.get(value, 99), value))
    return sorted(groups)


def plot_breakdown(
    summary: dict[str, Any],
    output_dir: Path,
    *,
    metric: str,
    stem: str,
    ylabel: str,
) -> list[str]:
    plt = _configure_plots()
    table_specs = (
        ("by_modality", "Modality"),
        ("by_severity", "Severity"),
        ("by_suite", "LIBERO suite"),
    )
    policies = _policies(summary)
    figure, axes = plt.subplots(1, 3, figsize=(10.2, 3.15))
    for axis, (table_name, title) in zip(axes, table_specs):
        rows = summary["tables"][table_name]
        groups = _ordered_groups(table_name, rows)
        lookup = {(row["policy_name"], str(row["group"])): row for row in rows}
        x = list(range(len(groups)))
        any_defined = False
        for policy_index, policy in enumerate(policies):
            offset = (policy_index - (len(policies) - 1) / 2) * 0.10
            points = []
            positions = []
            for index, group in enumerate(groups):
                row = lookup.get((policy, group))
                value = None if row is None else row[metric]
                if value is None or not math.isfinite(value):
                    continue
                any_defined = True
                positions.append(index + offset)
                points.append(100.0 * value if metric == "delta_sr" else value)
            if positions:
                axis.plot(
                    positions,
                    points,
                    marker="o",
                    markersize=4.5,
                    linewidth=1.4,
                    color=POLICY_COLORS[policy_index % len(POLICY_COLORS)],
                    label=policy,
                )
        reference = 0 if metric == "delta_sr" else 1
        axis.axhline(reference, color="#333333", linewidth=0.8, linestyle="--")
        if not any_defined:
            axis.text(0.5, 0.5, "Undefined\n(clean SR = 0)", ha="center", va="center", transform=axis.transAxes)
        axis.set_xticks(x)
        axis.set_xticklabels(groups, rotation=32, ha="right")
        axis.set_title(title)
        axis.grid(axis="y", color="#D9D9D9", linewidth=0.6, alpha=0.75)
        axis.set_axisbelow(True)
    axes[0].set_ylabel(ylabel)
    handles, labels = axes[-1].get_legend_handles_labels()
    if handles:
        figure.legend(
            handles,
            labels,
            frameon=False,
            loc="upper center",
            bbox_to_anchor=(0.5, 1.01),
            ncol=max(1, min(4, len(labels))),
        )
        figure.tight_layout(rect=(0, 0, 1, 0.88))
    else:
        figure.tight_layout()
    return _save_figure(figure, output_dir, stem)


def plot_success_rate_breakdown(summary: dict[str, Any], output_dir: Path) -> list[str]:
    plt = _configure_plots()
    table_specs = (
        ("by_modality", "Modality"),
        ("by_severity", "Severity"),
        ("by_suite", "LIBERO suite"),
    )
    policies = _policies(summary)
    figure, axes = plt.subplots(1, 3, figsize=(10.2, 3.15))
    for axis, (table_name, title) in zip(axes, table_specs):
        rows = summary["tables"][table_name]
        groups = _ordered_groups(table_name, rows)
        lookup = {(row["policy_name"], str(row["group"])): row for row in rows}
        x = list(range(len(groups)))
        for policy_index, policy in enumerate(policies):
            color = POLICY_COLORS[policy_index % len(POLICY_COLORS)]
            positions = [index for index, group in enumerate(groups) if (policy, group) in lookup]
            clean = [100.0 * lookup[(policy, groups[index])]["clean_success_rate"] for index in positions]
            perturbed = [100.0 * lookup[(policy, groups[index])]["perturbed_success_rate"] for index in positions]
            axis.plot(
                positions,
                clean,
                marker="o",
                markerfacecolor="white",
                markersize=4.5,
                linewidth=1.25,
                linestyle="--",
                color=color,
                label=f"{policy} clean",
            )
            axis.plot(
                positions,
                perturbed,
                marker="s",
                markersize=4.5,
                linewidth=1.5,
                color=color,
                label=f"{policy} perturbed",
            )
        axis.set_xticks(x)
        axis.set_xticklabels(groups, rotation=32, ha="right")
        axis.set_ylim(0, 100)
        axis.set_title(title)
        axis.grid(axis="y", color="#D9D9D9", linewidth=0.6, alpha=0.75)
        axis.set_axisbelow(True)
    axes[0].set_ylabel("Success rate (%)")
    handles, labels = axes[-1].get_legend_handles_labels()
    if handles:
        figure.legend(
            handles,
            labels,
            frameon=False,
            loc="upper center",
            bbox_to_anchor=(0.5, 1.01),
            ncol=max(1, min(4, len(labels))),
        )
        figure.tight_layout(rect=(0, 0, 1, 0.86))
    else:
        figure.tight_layout()
    return _save_figure(figure, output_dir, "success_rate_breakdown")


def plot_severity_curves(summary: dict[str, Any], output_dir: Path) -> list[str]:
    """Plot confidence-aware severity curves, prioritizing monotonicity violations."""

    plt = _configure_plots()
    rows = summary["tables"].get("severity_curves", [])
    if not rows:
        return []
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[(str(row["policy_name"]), str(row["perturbation"]))].append(row)
    monotonic = {
        (str(row["policy_name"]), str(row["perturbation"])): row
        for row in summary["tables"].get("severity_monotonicity", [])
    }
    combinations = sorted(
        grouped,
        key=lambda key: (
            monotonic.get(key, {}).get("status") != "violation",
            key[0],
            key[1],
        ),
    )
    # A targeted refinement analysis has five panels. For broader analyses,
    # keep the figure readable and prioritize the diagnosed violations.
    combinations = combinations[:8]
    columns = min(3, len(combinations))
    rows_count = int(math.ceil(len(combinations) / columns))
    figure, axes = plt.subplots(
        rows_count,
        columns,
        figsize=(3.35 * columns, 2.65 * rows_count),
        squeeze=False,
    )
    for axis, key in zip(axes.flat, combinations):
        values = sorted(grouped[key], key=lambda row: int(row["severity_level"]))
        x = list(range(len(values)))
        clean = [100.0 * float(row["clean_success_rate"]) for row in values]
        perturbed = [100.0 * float(row["perturbed_success_rate"]) for row in values]
        lower = [100.0 * float(row["perturbed_success_rate_ci_low"]) for row in values]
        upper = [100.0 * float(row["perturbed_success_rate_ci_high"]) for row in values]
        yerr = [
            [max(0.0, value - low) for value, low in zip(perturbed, lower)],
            [max(0.0, high - value) for value, high in zip(perturbed, upper)],
        ]
        axis.plot(x, clean, color="#6B7280", linestyle="--", marker="o", label="Clean")
        axis.errorbar(
            x,
            perturbed,
            yerr=yerr,
            color="#D55E00",
            marker="s",
            linewidth=1.6,
            capsize=3,
            label="Perturbed (95% CI)",
        )
        diagnostic = monotonic.get(key, {})
        p_value = diagnostic.get("trend_p_value_one_sided_decreasing")
        suffix = "p=n/a" if p_value is None else f"p={float(p_value):.3g}"
        status = str(diagnostic.get("status", "unknown"))
        # Keep long perturbation names from colliding across neighboring panels.
        axis.set_title(f"{key[0]}\n{key[1]}\n{status}, {suffix}", fontsize=9, pad=4)
        axis.set_xticks(x)
        axis.set_xticklabels([str(row["severity"]).title() for row in values])
        axis.set_ylim(0, 105)
        axis.grid(axis="y", color="#D9D9D9", linewidth=0.6, alpha=0.75)
        axis.set_axisbelow(True)
    for axis in axes.flat[len(combinations):]:
        axis.set_visible(False)
    for axis in axes[:, 0]:
        axis.set_ylabel("Success rate (%)")
    handles, labels = axes.flat[0].get_legend_handles_labels()
    figure.legend(handles, labels, frameon=False, loc="upper center", ncol=2)
    figure.tight_layout(rect=(0, 0, 1, 0.94), h_pad=1.8, w_pad=1.2)
    return _save_figure(figure, output_dir, "severity_curves")


def plot_robustness_radar(summary: dict[str, Any], output_dir: Path) -> list[str]:
    """Plot modality-level relative robustness on a compact radar chart."""

    plt = _configure_plots()
    table = summary["tables"].get("by_modality", [])
    modalities = sorted({str(row["group"]) for row in table})
    if len(modalities) < 3:
        return []
    policies = _policies(summary)
    lookup = {(str(row["policy_name"]), str(row["group"])): row for row in table}
    angles = [2.0 * math.pi * index / len(modalities) for index in range(len(modalities))]
    closed_angles = angles + angles[:1]
    figure, axis = plt.subplots(figsize=(5.0, 4.5), subplot_kw={"projection": "polar"})
    for policy_index, policy in enumerate(policies):
        values = []
        for modality in modalities:
            value = lookup.get((policy, modality), {}).get("relative_robustness")
            values.append(float(value) if value is not None else float("nan"))
        closed_values = values + values[:1]
        color = POLICY_COLORS[policy_index % len(POLICY_COLORS)]
        axis.plot(closed_angles, closed_values, marker="o", linewidth=1.8, color=color, label=policy)
        axis.fill(closed_angles, closed_values, color=color, alpha=0.10)
    axis.set_xticks(angles)
    axis.set_xticklabels([value.title() for value in modalities])
    axis.set_ylim(0, 1.05)
    axis.set_yticks((0.25, 0.50, 0.75, 1.0))
    axis.set_yticklabels(("0.25", "0.50", "0.75", "1.00"))
    axis.set_title("Relative robustness by modality", pad=18)
    axis.legend(frameon=False, loc="upper right", bbox_to_anchor=(1.28, 1.12))
    return _save_figure(figure, output_dir, "robustness_radar")


def plot_perturbation_ranking(summary: dict[str, Any], output_dir: Path) -> list[str]:
    """Rank all individual perturbations by paired absolute success-rate drop."""

    plt = _configure_plots()
    table = summary["tables"].get("by_perturbation", [])
    if not table:
        return []
    policies = _policies(summary)
    perturbations = sorted({str(row["group"]) for row in table})
    lookup = {(str(row["policy_name"]), str(row["group"])): row for row in table}
    perturbations.sort(
        key=lambda perturbation: -sum(
            float(lookup[(policy, perturbation)]["absolute_drop"])
            for policy in policies if (policy, perturbation) in lookup
        ) / max(1, sum((policy, perturbation) in lookup for policy in policies))
    )
    y = list(range(len(perturbations)))
    figure_height = max(4.2, 0.31 * len(perturbations) + 1.2)
    figure, axis = plt.subplots(figsize=(7.4, figure_height))
    for policy_index, policy in enumerate(policies):
        offset = (policy_index - (len(policies) - 1) / 2) * 0.16
        positions = []
        values = []
        left_errors = []
        right_errors = []
        for index, perturbation in enumerate(perturbations):
            row = lookup.get((policy, perturbation))
            if row is None:
                continue
            value = 100.0 * float(row["absolute_drop"])
            low = -100.0 * float(row["delta_sr_ci_high"])
            high = -100.0 * float(row["delta_sr_ci_low"])
            positions.append(index + offset)
            values.append(value)
            left_errors.append(max(0.0, value - low))
            right_errors.append(max(0.0, high - value))
        axis.errorbar(
            values,
            positions,
            xerr=[left_errors, right_errors],
            color=POLICY_COLORS[policy_index % len(POLICY_COLORS)],
            marker="o",
            linestyle="none",
            capsize=2.5,
            label=policy,
        )
    axis.axvline(0, color="#333333", linewidth=0.8, linestyle="--")
    axis.set_yticks(y)
    axis.set_yticklabels(perturbations)
    axis.invert_yaxis()
    axis.set_xlabel("Paired absolute SR drop (percentage points, 95% CI)")
    axis.set_title("Individual perturbation ranking")
    axis.grid(axis="x", color="#D9D9D9", linewidth=0.6, alpha=0.75)
    axis.set_axisbelow(True)
    axis.legend(frameon=False, loc="lower right")
    figure.tight_layout()
    return _save_figure(figure, output_dir, "perturbation_ranking")


def generate_plots(summary: dict[str, Any], output_dir: str | Path) -> list[str]:
    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    outputs = []
    outputs.extend(plot_overall(summary, destination))
    outputs.extend(plot_success_rate_breakdown(summary, destination))
    outputs.extend(plot_severity_curves(summary, destination))
    outputs.extend(plot_robustness_radar(summary, destination))
    outputs.extend(plot_perturbation_ranking(summary, destination))
    outputs.extend(plot_breakdown(
        summary,
        destination,
        metric="delta_sr",
        stem="degradation_breakdown",
        ylabel=r"$\Delta$SR (percentage points)",
    ))
    outputs.extend(plot_breakdown(
        summary,
        destination,
        metric="relative_robustness",
        stem="relative_robustness_breakdown",
        ylabel="Relative robustness",
    ))
    return outputs


def run(args: argparse.Namespace) -> int:
    clean_path = Path(args.clean_results).resolve()
    perturbed_path = Path(args.perturbed_results).resolve()
    clean = load_jsonl(clean_path, expected_condition="clean")
    perturbed = load_jsonl(perturbed_path, expected_condition="perturbed")
    pairs = pair_records(clean, perturbed)
    summary = analyze_pairs(pairs)
    summary["inputs"] = {
        "clean_results": str(clean_path),
        "perturbed_results": str(perturbed_path),
        "same_jsonl": clean_path == perturbed_path,
        "clean_records": len(clean),
        "perturbed_records": len(perturbed),
    }
    output_dir = Path(args.output_dir).resolve()
    outputs = write_analysis(output_dir, pairs, summary)
    if not args.no_plots:
        outputs["plots"] = generate_plots(summary, output_dir)
    print(json.dumps({
        "pairs": summary["pairs"],
        "policies": summary["policies"],
        "overall": summary["tables"]["overall"],
        "outputs": outputs,
    }, indent=2))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--clean-results", required=True, help="Clean episode result JSONL")
    parser.add_argument("--perturbed-results", required=True, help="Perturbed episode result JSONL")
    parser.add_argument("--output-dir", required=True, help="Directory for CSV, JSON, PDF, and PNG outputs")
    parser.add_argument("--no-plots", action="store_true", help="Write tables and JSON only")
    return run(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
