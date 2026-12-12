"""VLA-Diag v2.0 12-Model I/O & Control-Loop Contract Matrix generator.

Emits ``artifacts/model_io_contracts.json`` following the frozen VLA-Diag v2.0
specification (``framework-v2-spec.md`` Sec. 4.2, ``eval-v2-execution-plan.md``
Sec. 3 & 7, and ``layer3-attribution-spec.md``).
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from libero.libero.benchmark.multimodal_manifest import (
    TASK_MAX_STEPS,
    V2_DEFAULT_CAMERA_HEIGHT,
    V2_DEFAULT_CAMERA_WIDTH,
    build_benchmark_manifest,
    load_benchmark_config,
    manifest_sha256,
)

SCHEMA_VERSION = "vla-diag-v2-model-io-contracts"
CONTROL_HZ = 20

REQUIRED_MODEL_FIELDS = (
    "model_id",
    "group",
    "upstream_repo",
    "upstream_commit_or_tag",
    "checkpoint_id",
    "paradigm",
    "rgb_views",
    "render_res",
    "model_input_res",
    "proprio_fields_consumed",
    "uses_proprio",
    "nc_verified",
    "native_chunk_size",
    "native_replan_horizon",
    "track2_replan_horizon",
    "obs_history_len",
    "tokenizer_max_length",
    "action_space_norm",
    "control_hz",
    "supports_robotwin",
)


def _default_model_contracts() -> list[dict[str, Any]]:
    render_res = [V2_DEFAULT_CAMERA_HEIGHT, V2_DEFAULT_CAMERA_WIDTH]
    return [
        {
            "order": 1,
            "model_id": "openvla_oft",
            "display_name": "OpenVLA-OFT",
            "group": "orig_7",
            "wave": "W2",
            "upstream_repo": "https://github.com/moojink/openvla-oft",
            "upstream_commit_or_tag": "main (LIBERO-OFT 4-suite)",
            "checkpoint_id": "moojink/openvla-7b-oft-finetuned-libero-spatial-object-goal-10",
            "paradigm": "Prismatic-7B + L1 parallel continuous chunk regression",
            "rgb_views": ["agentview_image", "robot0_eye_in_hand_image"],
            "render_res": list(render_res),
            "model_input_res": [224, 224],
            "proprio_fields_consumed": ["robot0_eef_pos", "robot0_eef_quat", "robot0_gripper_qpos"],
            "uses_proprio": True,
            "expected_nc_vision_only": False,
            "nc_verified": False,
            "native_chunk_size": 8,
            "native_replan_horizon": 8,
            "track2_replan_horizon": 8,
            "obs_history_len": 1,
            "tokenizer_max_length": 256,
            "action_space_norm": "dataset_statistics.json q01-q99 + inverted_binary_gripper",
            "control_hz": CONTROL_HZ,
            "supports_robotwin": False,
            "probe_tier": "tier1_pytorch",
            "supports_torch_hooks": True,
            "probe_cutpoints": {
                "C1": "model.vision_backbone",
                "C2": "model.language_model.model.norm",
                "C3": "action_head",
            },
            "causal_pair_role": "Baseline continuous chunk regression; v1 distractor_instruction collapse anchor",
        },
        {
            "order": 2,
            "model_id": "pi05",
            "display_name": "pi0.5",
            "group": "orig_7",
            "wave": "W2",
            "upstream_repo": "https://github.com/Physical-Intelligence/openpi",
            "upstream_commit_or_tag": "215abfb (pi05_libero; discrete_state_input=False)",
            "checkpoint_id": "gs://openpi-assets/checkpoints/pi05_libero",
            "paradigm": "PaliGemma + Continuous Flow Matching expert",
            "rgb_views": ["agentview_image", "robot0_eye_in_hand_image"],
            "render_res": list(render_res),
            "model_input_res": [224, 224],
            "proprio_fields_consumed": [],
            "uses_proprio": False,
            "discrete_state_input": False,
            "expected_nc_vision_only": True,
            "nc_verified": True,
            "proprio_audit_note": (
                "Audited in openpi@215abfb (PyTorch pi0_pytorch.py & JAX pi0.py) and "
                "pi05_libero_official_torch/model.safetensors (812 keys, 0 state_proj weights): "
                "pi05_libero sets pi05=True (no state_proj) and discrete_state_input=False "
                "(no state tokenization); live Gate 0.3 NC max_abs_diff=0.0."
            ),
            "native_chunk_size": 10,
            "native_replan_horizon": 5,
            "track2_replan_horizon": 8,
            "obs_history_len": 1,
            "tokenizer_max_length": 200,
            "action_space_norm": "openpi per-config norm_stats.json (quantile/z-score)",
            "control_hz": CONTROL_HZ,
            "supports_robotwin": True,
            "probe_tier": "tier1_pytorch",
            "supports_torch_hooks": True,
            "probe_cutpoints": {
                "C1": "paligemma_with_expert.paligemma.model.multi_modal_projector",
                "C2": "paligemma_with_expert.paligemma.model.language_model.model.norm",
                "C3": "paligemma_with_expert.gemma_expert.model.norm",
            },
            "causal_pair_role": "Pair 1A: Flow Matching vs pi0-fast FAST discrete AR on shared openpi family; verified Gate 0.3 Vision-Only NC (discrete_state_input=False)",
        },
        {
            "order": 3,
            "model_id": "univla",
            "display_name": "UniVLA",
            "group": "orig_7",
            "wave": "W2",
            "upstream_repo": "https://github.com/OpenDriveLab/UniVLA",
            "upstream_commit_or_tag": "main (per-suite SFT)",
            "checkpoint_id": "qwbu/univla-7b-224-sft-libero",
            "paradigm": "Task-centric discrete latent action tokenizer + 12-step action decoder",
            "rgb_views": ["agentview_image"],
            "render_res": list(render_res),
            "model_input_res": [224, 224],
            "proprio_fields_consumed": [],
            "uses_proprio": False,
            "expected_nc_vision_only": True,
            "nc_verified": False,
            "native_chunk_size": 12,
            "native_replan_horizon": 1,
            "track2_replan_horizon": None,
            "obs_history_len": 1,
            "tokenizer_max_length": 256,
            "action_space_norm": "get_action_stats(unnorm_key) q01-q99 + inverted_sign_gripper",
            "control_hz": CONTROL_HZ,
            "supports_robotwin": False,
            "probe_tier": "tier1_pytorch",
            "supports_torch_hooks": True,
            "probe_cutpoints": {
                "C1": "model.vision_backbone",
                "C2": "model.language_model.model.norm",
                "C3": "decoder",
            },
            "causal_pair_role": "Latent-action closed-loop paradigm; Vision-Only NC sentinel & motion_blur anchor",
        },
        {
            "order": 4,
            "model_id": "groot_n1",
            "display_name": "GR00T-N1.7-LIBERO",
            "group": "orig_7",
            "wave": "W2",
            "upstream_repo": "https://github.com/NVIDIA/Isaac-GR00T",
            "upstream_commit_or_tag": "main (GR00T-N1.7 LIBERO)",
            "checkpoint_id": "nvidia/GR00T-N1.7-LIBERO",
            "paradigm": "Generalist multi-embodiment VLM (Cosmos-Reason2-2B) + Flow DiT",
            "rgb_views": ["agentview_image", "robot0_eye_in_hand_image"],
            "render_res": list(render_res),
            "model_input_res": [256, 256],
            "proprio_fields_consumed": ["robot0_eef_pos", "robot0_eef_quat", "robot0_gripper_qpos"],
            "uses_proprio": True,
            "expected_nc_vision_only": False,
            "nc_verified": False,
            "native_chunk_size": 16,
            "native_replan_horizon": 8,
            "track2_replan_horizon": 8,
            "obs_history_len": 1,
            "tokenizer_max_length": 512,
            "action_space_norm": "experiment_cfg modality statistics + LIBERO 7D",
            "control_hz": CONTROL_HZ,
            "supports_robotwin": True,
            "probe_tier": "tier2_rpc",
            "supports_torch_hooks": False,
            "probe_cutpoints": {
                "C1": "worker:backbone.vision_model",
                "C2": "worker:backbone.language_model.norm",
                "C3": "worker:action_head",
            },
            "causal_pair_role": "Pair 2A: Generalist Flow DiT baseline vs RoVLA consistency/PGD robust training",
        },
        {
            "order": 5,
            "model_id": "avavla",
            "display_name": "AVA-VLA",
            "group": "orig_7",
            "wave": "W2",
            "upstream_repo": "https://github.com/LiAuto-DSR/AVA-VLA",
            "upstream_commit_or_tag": "main (4-in-1 LIBERO)",
            "checkpoint_id": "LiAuto-DSR/avavla-libero-4in1",
            "paradigm": "Active visual attention + task history + continuous chunk head",
            "rgb_views": ["agentview_image", "robot0_eye_in_hand_image"],
            "render_res": list(render_res),
            "model_input_res": [224, 224],
            "proprio_fields_consumed": ["robot0_eef_pos", "robot0_eef_quat", "robot0_gripper_qpos"],
            "uses_proprio": True,
            "expected_nc_vision_only": False,
            "nc_verified": False,
            "native_chunk_size": 8,
            "native_replan_horizon": 8,
            "track2_replan_horizon": 8,
            "obs_history_len": 1,
            "tokenizer_max_length": 256,
            "action_space_norm": "dataset_statistics.json + 8-step hardcoded chunk",
            "control_hz": CONTROL_HZ,
            "supports_robotwin": False,
            "probe_tier": "tier2_rpc",
            "supports_torch_hooks": False,
            "probe_cutpoints": {
                "C1": "worker:vision_attn_weight_generator",
                "C2": "worker:language_model.norm",
                "C3": "worker:action_head",
            },
            "causal_pair_role": "Active visual attention paradigm; dual language/proprio collapse anchor",
        },
        {
            "order": 6,
            "model_id": "tbdvla",
            "display_name": "TBD-VLA",
            "group": "orig_7",
            "wave": "W2",
            "upstream_repo": "https://github.com/TBD-VLA/lerobot",
            "upstream_commit_or_tag": "main (tbdvla_libero)",
            "checkpoint_id": "sean1295/tbdvla_libero",
            "paradigm": "Qwen3-VL-2B + Discrete temporal block diffusion",
            "rgb_views": ["agentview_image", "robot0_eye_in_hand_image"],
            "render_res": list(render_res),
            "model_input_res": [256, 256],
            "proprio_fields_consumed": ["robot0_eef_pos", "robot0_eef_quat", "robot0_gripper_qpos"],
            "uses_proprio": True,
            "expected_nc_vision_only": False,
            "nc_verified": False,
            "native_chunk_size": 16,
            "native_replan_horizon": 16,
            "track2_replan_horizon": 8,
            "obs_history_len": 1,
            "tokenizer_max_length": 512,
            "action_space_norm": "LeRobot policy_preprocessor/postprocessor safetensors",
            "control_hz": CONTROL_HZ,
            "supports_robotwin": False,
            "probe_tier": "tier2_rpc",
            "supports_torch_hooks": False,
            "probe_cutpoints": {
                "C1": "worker:vlm.visual",
                "C2": "worker:vlm.model.norm",
                "C3": "worker:action_head",
            },
            "causal_pair_role": "Temporal block diffusion paradigm; anti-blur/delay yet proprio-sensitive",
        },
        {
            "order": 7,
            "model_id": "cogact",
            "display_name": "CogACT-Libero",
            "group": "orig_7",
            "wave": "W2",
            "upstream_repo": "https://github.com/dexmal/dexbotic",
            "upstream_commit_or_tag": "main (DB-CogACT LIBERO)",
            "checkpoint_id": "Dexmal/libero-db-cogact",
            "paradigm": "Dexbotic Qwen2.5-7B + CLIP-ViT-L/14-336 + DiT action head",
            "rgb_views": ["agentview_image"],
            "render_res": list(render_res),
            "model_input_res": [336, 336],
            "proprio_fields_consumed": [],
            "uses_proprio": False,
            "expected_nc_vision_only": True,
            "nc_verified": False,
            "native_chunk_size": 16,
            "native_replan_horizon": 16,
            "track2_replan_horizon": 8,
            "obs_history_len": 1,
            "tokenizer_max_length": 512,
            "action_space_norm": "Dexbotic norm_stats.json + explicit native gripper_mode",
            "control_hz": CONTROL_HZ,
            "supports_robotwin": False,
            "probe_tier": "tier1_pytorch",
            "supports_torch_hooks": True,
            "probe_cutpoints": {
                "C1": "model.get_vision_tower().vision_tower",
                "C2": "model.model.norm",
                "C3": "model.action_model",
            },
            "causal_pair_role": "Decoupled DiT baseline; verified Vision-Only NC sentinel",
        },
        {
            "order": 8,
            "model_id": "pi0_fast",
            "display_name": "pi0-fast",
            "group": "new_5",
            "wave": "W1",
            "upstream_repo": "https://github.com/Physical-Intelligence/openpi",
            "upstream_commit_or_tag": "215abfb (pi0_fast_libero; FASTTokenizer state tokens)",
            "checkpoint_id": "gs://openpi-assets/checkpoints/pi0_fast_libero",
            "paradigm": "PaliGemma + FAST discrete autoregressive action tokens",
            "rgb_views": ["agentview_image", "robot0_eye_in_hand_image"],
            "render_res": list(render_res),
            "model_input_res": [224, 224],
            "proprio_fields_consumed": ["robot0_eef_pos", "robot0_eef_quat", "robot0_gripper_qpos"],
            "uses_proprio": True,
            "discrete_state_input": True,
            "expected_nc_vision_only": False,
            "nc_verified": False,
            "proprio_audit_note": (
                "Audited in openpi@215abfb (config.py, transforms.py, tokenizer.py): "
                "Pi0FASTConfig + TokenizeFASTInputs(FASTTokenizer) always discretizes 8-D "
                "state into 256-bin prefix tokens (Task: ..., State: ...)."
            ),
            "native_chunk_size": 10,
            "native_replan_horizon": 10,
            "track2_replan_horizon": 8,
            "obs_history_len": 1,
            "tokenizer_max_length": 180,
            "action_space_norm": "openpi pi0_fast_libero norm_stats.json + FAST DCT tokenizer",
            "control_hz": CONTROL_HZ,
            "supports_robotwin": True,
            "probe_tier": "tier4_jax_flax",
            "supports_torch_hooks": False,
            "probe_cutpoints": {
                "C1": "jax:paligemma.img_embed",
                "C2": "jax:paligemma.llm_norm",
                "C3": "jax:fast_logits_in",
            },
            "causal_pair_role": "Pair 1B: Isolates Flow Matching (pi0.5) vs Discrete AR (pi0-fast) within openpi; consumes discretized proprio tokens",
        },
        {
            "order": 9,
            "model_id": "molmoact2_libero",
            "display_name": "MolmoAct2-LIBERO",
            "group": "new_5",
            "wave": "W1b",
            "upstream_repo": "https://huggingface.co/allenai/MolmoAct2-LIBERO",
            "upstream_commit_or_tag": "main",
            "checkpoint_id": "allenai/MolmoAct2-LIBERO",
            "paradigm": "Molmo2-ER embodied spatial reasoning + 36L Flow Matching expert",
            "rgb_views": ["agentview_image", "robot0_eye_in_hand_image"],
            "render_res": list(render_res),
            "model_input_res": [378, 378],
            "proprio_fields_consumed": ["robot0_eef_pos", "robot0_eef_quat", "robot0_gripper_qpos"],
            "uses_proprio": True,
            "expected_nc_vision_only": False,
            "nc_verified": False,
            "native_chunk_size": 10,
            "native_replan_horizon": 10,
            "track2_replan_horizon": 8,
            "obs_history_len": 1,
            "tokenizer_max_length": 512,
            "action_space_norm": "MolmoAct2 LIBERO continuous 7D [-1, 1]",
            "control_hz": CONTROL_HZ,
            "supports_robotwin": False,
            "probe_tier": "tier1_pytorch",
            "supports_torch_hooks": True,
            "probe_cutpoints": {
                "C1": "vision_backbone",
                "C2": "transformer.ln_f",
                "C3": "action_expert",
            },
            "causal_pair_role": "Probe 3: Tests explicit embodied spatial reasoning under occlusion/pose/ambiguity",
        },
        {
            "order": 10,
            "model_id": "rovla",
            "display_name": "RoVLA",
            "group": "new_5",
            "wave": "W1",
            "upstream_repo": "https://github.com/HCPLab-SYSU/RoVLA",
            "upstream_commit_or_tag": "main (arXiv:2605.19678)",
            "checkpoint_id": "HCPLab-SYSU/RoVLA (author checkpoint or 8x5090 PGD+consistency finetune)",
            "paradigm": "GR00T-N1.6 / InternVL-3.5 + IC/EC/OC consistency regularization + PGD",
            "rgb_views": ["agentview_image", "robot0_eye_in_hand_image"],
            "render_res": list(render_res),
            "model_input_res": [256, 256],
            "proprio_fields_consumed": ["robot0_eef_pos", "robot0_eef_quat", "robot0_gripper_qpos"],
            "uses_proprio": True,
            "expected_nc_vision_only": False,
            "nc_verified": False,
            "native_chunk_size": 16,
            "native_replan_horizon": 8,
            "track2_replan_horizon": 8,
            "obs_history_len": 1,
            "tokenizer_max_length": 512,
            "action_space_norm": "GR00T-N1.6 / RoVLA modality stats + LIBERO 7D",
            "control_hz": CONTROL_HZ,
            "supports_robotwin": True,
            "probe_tier": "tier2_rpc",
            "supports_torch_hooks": False,
            "probe_cutpoints": {
                "C1": "worker:backbone.vision_model",
                "C2": "worker:backbone.language_model.norm",
                "C3": "worker:action_head",
            },
            "causal_pair_role": "Pair 2B: Robust-training control vs GR00T-N1.7 isolating what consistency/PGD fixes",
        },
        {
            "order": 11,
            "model_id": "smolvla",
            "display_name": "SmolVLA",
            "group": "new_5",
            "wave": "W1b",
            "upstream_repo": "https://github.com/huggingface/lerobot",
            "upstream_commit_or_tag": "main (lerobot/smolvla_libero)",
            "checkpoint_id": "lerobot/smolvla_libero",
            "paradigm": "SmolVLM2-500M + Flow Matching expert (450M compact)",
            "rgb_views": ["agentview_image", "robot0_eye_in_hand_image"],
            "render_res": list(render_res),
            "model_input_res": [256, 256],
            "proprio_fields_consumed": ["robot0_eef_pos", "robot0_eef_quat", "robot0_gripper_qpos"],
            "uses_proprio": True,
            "expected_nc_vision_only": False,
            "nc_verified": False,
            "native_chunk_size": 50,
            "native_replan_horizon": 10,
            "track2_replan_horizon": 8,
            "obs_history_len": 1,
            "tokenizer_max_length": 48,
            "action_space_norm": "LeRobot policy_preprocessor/postprocessor safetensors (mean-std)",
            "control_hz": CONTROL_HZ,
            "supports_robotwin": False,
            "probe_tier": "tier1_pytorch",
            "supports_torch_hooks": True,
            "probe_cutpoints": {
                "C1": "policy.model.vlm_with_expert.vlm.model.connector",
                "C2": "policy.model.vlm_with_expert.vlm.model.text_model.norm",
                "C3": "policy.model.vlm_with_expert.lm_expert.norm",
            },
            "causal_pair_role": "Probe 4: Compact 450M scale point + tokenizer_max_length=48 truncation sentinel",
        },
        {
            "order": 12,
            "model_id": "intact_zero",
            "display_name": "INTACT-zero",
            "group": "new_5",
            "wave": "W1",
            "upstream_repo": "https://github.com/Roboparty/INTACT-zero",
            "upstream_commit_or_tag": "dual-arm:junhanpro@6bed47a",
            "checkpoint_id": "Roboparty/INTACT-zero dual-arm/junhanpro @ 6bed47a (STRICTLY junhanpro, NEVER junhanplus)",
            "paradigm": "Search-free JEPA World-Model (BF16 + torch.compile + CUDA Graph; eager probe_mode=True)",
            "rgb_views": ["agentview_image", "robot0_eye_in_hand_image"],
            "render_res": list(render_res),
            "model_input_res": [224, 224],
            "proprio_fields_consumed": [],
            "action_feedback_consumed": ["last_sent_7d_cmd"],
            "uses_proprio": False,
            "uses_language": False,
            "expected_nc_vision_only": True,
            "nc_verified": True,
            "native_chunk_size": 16,
            "native_replan_horizon": 8,
            "track2_replan_horizon": 8,
            "obs_history_len": 1,
            "tokenizer_max_length": None,
            "action_space_norm": "junhanpro/Libero Policy(strict=True) normalization (agentview 180-deg, eye_in_hand unrotated, gripper binarized -1/+1)",
            "control_hz": CONTROL_HZ,
            "supports_robotwin": True,
            "probe_tier": "tier3_compiled_eager",
            "supports_torch_hooks": True,
            "probe_cutpoints": {
                "C1": "encoder",
                "C2": "predictor.norm",
                "C3": "actor.trunk",
            },
            "causal_pair_role": "Probe 5: JEPA World-Model paradigm + native Layer 2 RoboTwin 2.0 anchor",
            "strict_constraint": "MUST use Roboparty/INTACT-zero branch dual-arm dir junhanpro commit 6bed47a; NEVER junhanplus",
        },
    ]


CAUSAL_PAIRS = [
    {
        "pair_id": "pair_1_fm_vs_ar",
        "title": "Flow Matching vs Discrete AR on Shared OpenPI Family",
        "models": ["pi05", "pi0_fast"],
        "hypothesis": "Isolates continuous flow matching vs FAST discrete autoregressive action tokenization.",
    },
    {
        "pair_id": "pair_2_robust_training_control",
        "title": "Standard Generalist DiT vs Consistency/PGD Robust Training",
        "models": ["groot_n1", "rovla"],
        "hypothesis": "Separates what IC/EC/OC consistency + PGD training fixes vs leaves unsolved.",
    },
    {
        "pair_id": "probe_3_embodied_reasoning",
        "title": "Explicit Embodied Spatial Reasoning",
        "models": ["molmoact2_libero"],
        "hypothesis": "Tests whether embodied spatial reasoning mitigates occlusion, camera pose shift, and ambiguity.",
    },
    {
        "pair_id": "probe_4_compact_scale_and_truncation",
        "title": "Compact 450M Scale & Short Tokenizer Budget Sentinel",
        "models": ["smolvla"],
        "hypothesis": "Isolates scale effects and Stage 3A-1 tokenizer_max_length=48 prompt truncation.",
    },
    {
        "pair_id": "probe_5_jepa_world_model",
        "title": "Search-Free JEPA World-Model & Cross-Env Anchor",
        "models": ["intact_zero"],
        "hypothesis": "Evaluates predictive latent dynamics under visual/action perturbations across LIBERO & RoboTwin 2.0.",
    },
]


def _git_head(repo_root: Path) -> str | None:
    try:
        out = subprocess.check_output(
            ["git", "-C", str(repo_root), "rev-parse", "HEAD"],
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        return out or None
    except Exception:
        return None


def validate_model_io_contracts(payload: dict[str, Any]) -> None:
    models = payload.get("models")
    if not isinstance(models, dict) or len(models) != 12:
        raise ValueError(f"Expected 12 model entries, got {len(models) if isinstance(models, dict) else type(models)}")
    for model_id, entry in models.items():
        missing = [k for k in REQUIRED_MODEL_FIELDS if k not in entry]
        if missing:
            raise ValueError(f"Model {model_id!r} missing required contract fields: {missing}")
        if entry["model_id"] != model_id:
            raise ValueError(f"Model key {model_id!r} != entry.model_id {entry['model_id']!r}")
        if entry["render_res"] != [V2_DEFAULT_CAMERA_HEIGHT, V2_DEFAULT_CAMERA_WIDTH]:
            raise ValueError(f"Model {model_id!r} render_res {entry['render_res']} != [256, 256]")
        if entry["control_hz"] != CONTROL_HZ:
            raise ValueError(f"Model {model_id!r} control_hz {entry['control_hz']} != {CONTROL_HZ}")
    intact = models["intact_zero"]
    if "junhanpro" not in str(intact["upstream_commit_or_tag"]) or "6bed47a" not in str(intact["upstream_commit_or_tag"]):
        raise ValueError("INTACT-zero contract must lock dual-arm:junhanpro@6bed47a")
    if "junhanplus" in str(intact["upstream_commit_or_tag"]).lower():
        raise ValueError("INTACT-zero contract MUST NEVER reference junhanplus")


def build_model_io_contracts(
    *,
    repo_root: Path | None = None,
    manifest_v2_sha256: str | None = None,
    nc_verification: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    root = (repo_root or Path(__file__).resolve().parents[3]).resolve()
    sha = manifest_v2_sha256
    if not sha:
        cfg_path = root / "configs" / "benchmark" / "v2_core.yaml"
        if cfg_path.exists():
            cfg = load_benchmark_config(cfg_path)
            manifest = build_benchmark_manifest(cfg, root / "libero" / "libero")
            sha = manifest_sha256(manifest)
    entries = _default_model_contracts()
    nc_map = nc_verification or {}
    models_by_id: dict[str, dict[str, Any]] = {}
    for entry in entries:
        mid = entry["model_id"]
        if mid in nc_map:
            info = nc_map[mid]
            entry["nc_verified"] = bool(info.get("nc_verified", entry["nc_verified"]))
            if "verified_episodes" in info:
                entry["nc_verified_episodes"] = int(info["verified_episodes"])
            if "max_abs_delta_sr" in info:
                entry["nc_max_abs_delta_sr"] = float(info["max_abs_delta_sr"])
        models_by_id[mid] = entry

    payload: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "protocol_version": "vla-diag-v2",
        "manifest_v2_sha256": sha,
        "git_commit": _git_head(root),
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "render_resolution_lock": [V2_DEFAULT_CAMERA_HEIGHT, V2_DEFAULT_CAMERA_WIDTH],
        "task_max_steps": dict(TASK_MAX_STEPS),
        "control_hz": CONTROL_HZ,
        "num_models": len(models_by_id),
        "model_order": [e["model_id"] for e in entries],
        "vision_only_nc_candidates": [e["model_id"] for e in entries if not e["uses_proprio"]],
        "robotwin_supported_models": [e["model_id"] for e in entries if e["supports_robotwin"]],
        "causal_pairs": CAUSAL_PAIRS,
        "models": models_by_id,
    }
    validate_model_io_contracts(payload)
    return payload


def write_model_io_contracts(
    output_path: str | Path,
    *,
    repo_root: Path | None = None,
    manifest_v2_sha256: str | None = None,
    nc_verification: dict[str, dict[str, Any]] | None = None,
) -> Path:
    payload = build_model_io_contracts(
        repo_root=repo_root,
        manifest_v2_sha256=manifest_v2_sha256,
        nc_verification=nc_verification,
    )
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2, sort_keys=False) + "\n", encoding="utf-8")
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate VLA-Diag v2.0 12-Model I/O Contract Matrix JSON.")
    parser.add_argument("--output", default="artifacts/model_io_contracts.json")
    parser.add_argument("--manifest-sha256", default=None)
    parser.add_argument("--repo-root", default=None)
    args = parser.parse_args(argv)
    root = Path(args.repo_root).resolve() if args.repo_root else Path(__file__).resolve().parents[3].resolve()
    out = write_model_io_contracts(
        args.output,
        repo_root=root,
        manifest_v2_sha256=args.manifest_sha256,
    )
    print(f"Wrote 12-model I/O contract matrix to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
