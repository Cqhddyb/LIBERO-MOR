"""Promote the already audited ten-policy expansion to a canonical release.

Codex 024-B3 contains the independent audit for the two added policies
(TBD-VLA and MolmoAct2-LIBERO) plus the eight historical policies.  This
module does not rerun physics and does not reinterpret scores; it verifies the
existing release and writes a self-contained ten-policy pointer with hashes.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OLD = ROOT / "experiments/shared/vla-diag-multimodel-and-pace"
B3 = ROOT / "experiments/shared/codex-024-b3/ten_policy"
RELEASE = HERE / "release"
PROTOCOL = "vla-diag-multimodel-ten-policy-canonical-release-v1"
EXPERIMENT = "codex-079-multimodel-ten-policy-canonical-release"
CORE_MANIFEST_SHA256 = "dfc176704701903435cc9c47ed66ec99d04c0229c9110f900c468bea7d382c84"
MODEL_IDS = (
    "openvla_oft", "pi05", "univla", "groot_n1", "cogact", "pi0_fast",
    "smolvla", "intact_zero", "tbdvla", "molmoact2_libero",
)
BASE_CARD_FILES = {
    "openvla_oft": OLD / "diagnostic_card_openvla_oft.json",
    "pi05": OLD / "diagnostic_card_pi05.json",
    "univla": OLD / "diagnostic_card_univla.json",
    "groot_n1": OLD / "diagnostic_card_groot_n1.json",
    "cogact": OLD / "diagnostic_card_cogact.json",
    "pi0_fast": OLD / "diagnostic_card_pi0_fast.json",
    "smolvla": OLD / "diagnostic_card_smolvla.json",
    "intact_zero": OLD / "diagnostic_card_intact_zero.json",
}
ADDED_CARD_FILES = {
    "tbdvla": B3 / "diagnostic_card_tbdvla.json",
    "molmoact2_libero": B3 / "diagnostic_card_molmoact2_libero.json",
}
TABLE_FILES = (
    "table1_multidim_capabilities.csv",
    "table1_multidim_capabilities.md",
    "table2_stage7_pace_closed_loop.md",
    "figure5_stage7_pace_tradeoff.svg",
    "diagnostic_cards_overview.svg",
    "audit.json",
    "ledger.json",
    "matched_context.json",
)


class ReleaseError(ValueError):
    """Raised when the ten-policy release cannot be admitted."""


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise ReleaseError(message)


def sha256_file(path: Path) -> str:
    h = sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _read(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ReleaseError(f"cannot read {path}: {exc}") from exc
    _need(isinstance(value, dict), f"{path} must contain an object")
    return value


def _copy_to_release(source: Path, name: str) -> Path:
    _need(source.is_file(), f"missing source file: {source}")
    target = RELEASE / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(source.read_bytes())
    return target


def _copy_inputs() -> dict[str, Path]:
    RELEASE.mkdir(parents=True, exist_ok=True)
    targets: dict[str, Path] = {}
    for model_id, source in {**BASE_CARD_FILES, **ADDED_CARD_FILES}.items():
        targets[model_id] = _copy_to_release(source, f"diagnostic_card_{model_id}.json")
    for name in TABLE_FILES:
        _copy_to_release(B3 / name, name)
    return targets


def validate_sources() -> dict[str, Any]:
    audit_path = B3 / "audit.json"
    audit = _read(audit_path)
    _need(audit.get("core_n") == 5255, "ten-policy Core count drift")
    _need(audit.get("pace_n") == 1560, "ten-policy Pace count drift")
    clean_rank = audit.get("rank_stability", {}).get("Clean", {})
    _need(clean_rank.get("n_ranked_models") == 10, "ten-policy rank count drift")
    ranking = clean_rank.get("full_ranking")
    _need(isinstance(ranking, list) and {row.get("model_id") for row in ranking} == set(MODEL_IDS),
          "ten-policy model set drift")
    cards: dict[str, dict[str, Any]] = {}
    for model_id, path in {**BASE_CARD_FILES, **ADDED_CARD_FILES}.items():
        card = _read(path)
        _need(card.get("model_id") == model_id, f"card model mismatch: {model_id}")
        provenance = card.get("provenance", {})
        _need(provenance.get("manifest_vla_diag_core_v1_sha256") == CORE_MANIFEST_SHA256,
              f"{model_id}: manifest hash drift")
        _need(provenance.get("gate03_passed") is True, f"{model_id}: Gate 0.3 missing")
        _need(
            provenance.get("cpu_subprocess_replays_passed") ==
            provenance.get("cpu_subprocess_replays_total") ==
            provenance.get("n_evaluated_episodes") and
            int(provenance.get("n_evaluated_episodes")) > 0,
            f"{model_id}: CPU replay coverage drift",
        )
        cards[model_id] = {
            "source": str(path.relative_to(ROOT)).replace("\\", "/"),
            "source_sha256": sha256_file(path),
            "display_name": card.get("display_name"),
            "card_sha256": card.get("card_sha256"),
            "n_evaluated_episodes": provenance.get("n_evaluated_episodes"),
            "cpu_subprocess_replays_passed": provenance.get("cpu_subprocess_replays_passed"),
        }
    for name in TABLE_FILES:
        _need((B3 / name).is_file(), f"missing ten-policy output: {name}")
    return {"audit": audit, "audit_path": audit_path, "cards": cards}


def build_release(*, copy_files: bool = True) -> dict[str, Any]:
    source_info = validate_sources()
    release_cards = _copy_inputs() if copy_files else {
        model_id: RELEASE / f"diagnostic_card_{model_id}.json" for model_id in MODEL_IDS
    }
    _need(all(path.is_file() for path in release_cards.values()), "release cards missing")
    copied_outputs = {}
    for name in TABLE_FILES:
        path = RELEASE / name
        _need(path.is_file(), f"release output missing: {name}")
        copied_outputs[name] = {
            "path": f"release/{name}",
            "sha256": sha256_file(path),
        }
    model_rows: dict[str, Any] = {}
    for model_id in MODEL_IDS:
        card_path = release_cards[model_id]
        card = _read(card_path)
        model_rows[model_id] = {
            "display_name": card.get("display_name"),
            "card_path": f"release/{card_path.name}",
            "card_file_sha256": sha256_file(card_path),
            "card_sha256": card.get("card_sha256"),
            "n_evaluated_episodes": card["provenance"]["n_evaluated_episodes"],
            "cpu_subprocess_replays_passed": card["provenance"]["cpu_subprocess_replays_passed"],
        }
    body: dict[str, Any] = {
        "protocol": PROTOCOL,
        "experiment": EXPERIMENT,
        "schema_version": "ten-policy-release-v1",
        "status": "verified_ten_policy_release",
        "model_count": len(MODEL_IDS),
        "model_ids": list(MODEL_IDS),
        "models": model_rows,
        "source_audit": {
            "path": str(source_info["audit_path"].relative_to(ROOT)).replace("\\", "/"),
            "sha256": sha256_file(source_info["audit_path"]),
            "core_applicable_outcomes": source_info["audit"]["core_n"],
            "pace_outcomes": source_info["audit"]["pace_n"],
            "ranked_models": source_info["audit"]["rank_stability"]["Clean"]["n_ranked_models"],
        },
        "canonical_outputs": copied_outputs,
        "score_boundary": {
            "physical_trials": 0,
            "model_scores": 0,
            "official_score_imported": False,
            "native_vla_leaderboard": False,
            "rua_claims_made": False,
        },
        "sealed_holdout_touched": False,
        "note": "Promotion of the independently audited Codex 024-B3 ten-policy release; no GPU rerun or score reinterpretation.",
    }
    body["release_sha256"] = sha256(json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return body


def validate_release(value: Mapping[str, Any], *, check_digest: bool = True) -> bool:
    _need(value.get("protocol") == PROTOCOL, "release protocol drift")
    _need(value.get("experiment") == EXPERIMENT, "release experiment drift")
    _need(value.get("status") == "verified_ten_policy_release", "release status drift")
    _need(value.get("model_count") == 10, "release model count drift")
    _need(value.get("model_ids") == list(MODEL_IDS), "release model ordering drift")
    _need(value.get("source_audit", {}).get("core_applicable_outcomes") == 5255, "release Core count drift")
    _need(value.get("source_audit", {}).get("pace_outcomes") == 1560, "release Pace count drift")
    _need(value.get("score_boundary", {}).get("official_score_imported") is False, "official score leakage")
    _need(value.get("score_boundary", {}).get("rua_claims_made") is False, "RUA claim leakage")
    _need(value.get("sealed_holdout_touched") is False, "sealed holdout touched")
    models = value.get("models")
    _need(isinstance(models, Mapping) and set(models) == set(MODEL_IDS), "release card set drift")
    for model_id in MODEL_IDS:
        row = models[model_id]
        _need(
            isinstance(row.get("n_evaluated_episodes"), int) and
            row.get("n_evaluated_episodes") > 0,
            f"{model_id}: episode count drift",
        )
        _need(
            row.get("cpu_subprocess_replays_passed") == row.get("n_evaluated_episodes"),
            f"{model_id}: replay count drift",
        )
        path = HERE / row["card_path"]
        _need(path.is_file() and sha256_file(path) == row["card_file_sha256"], f"{model_id}: card hash drift")
    if check_digest:
        body = {key: val for key, val in value.items() if key != "release_sha256"}
        expected = sha256(json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        _need(value.get("release_sha256") == expected, "release digest drift")
    return True


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    value = build_release(copy_files=True)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    validate_release(value)
    print(json.dumps({
        "status": value["status"],
        "model_count": value["model_count"],
        "core_applicable_outcomes": value["source_audit"]["core_applicable_outcomes"],
        "pace_outcomes": value["source_audit"]["pace_outcomes"],
        "release_sha256": value["release_sha256"],
        "out": str(args.out),
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
