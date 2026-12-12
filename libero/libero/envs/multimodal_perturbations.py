"""Multimodal LIBERO task variants and deployment failure modes (VLA-Diag v2.0).

The module is independent from a particular VLA implementation. A schedule is
sampled once per episode, then converted into a serializable ``TaskVariant``.
Scene and state variants are applied before MuJoCo produces observations;
language and actuator variants modify the task / command path; sensor variants
modify policy-facing camera or proprioception observations without mutating
simulator physics.

Severities are integers in [0, 5], where severity 0 is the explicit Gate 0.1
zero-strength identity control (``s=0``) executing the complete perturbed
pipeline without altering physics, observations, language, or actions.
"""

from __future__ import annotations

import copy
import io
import json
import math
import os
import re
import zlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping, MutableMapping, Sequence

import numpy as np


# ---------------------------------------------------------------------------
# V2.0 Orthogonal 18-Operator Core Taxonomy + 4 Layer-3C Held-Out OOD Probes
# (+ legacy v1 names retained for backward compatibility with v1 manifests)
# ---------------------------------------------------------------------------

V2_CORE_MODALITY_PERTURBATIONS: dict[str, tuple[str, ...]] = {
    "vision": (
        "gaussian_noise",
        "motion_blur",
        "illumination_shift",
        "occlusion",
        "camera_pose_shift",
    ),
    "language": (
        "paraphrase",
        "ambiguous_instruction",
        "distractor_instruction",
        "typo",
    ),
    "proprioception": (
        "proprio_sensor_noise",
        "proprio_dropout_hold",
        "proprio_dropout_zero",
    ),
    "action": (
        "action_execution_noise",
        "action_delay",
        "action_dropout",
    ),
    "environment": (
        "initial_pose_shift",
        "object_dynamics",
        "distractor_object",
    ),
}
V2_CORE_PERTURBATIONS = tuple(
    p for ps in V2_CORE_MODALITY_PERTURBATIONS.values() for p in ps
)

V2_LAYER3C_OOD_PERTURBATIONS: tuple[str, ...] = (
    "defocus_blur",
    "compression",
    "splash",
    "camera_shake_dynamic",
)

MODALITY_PERTURBATIONS: dict[str, tuple[str, ...]] = {
    "vision": (
        "gaussian_noise", "motion_blur", "defocus_blur", "compression",
        "brightness", "shadow", "illumination_shift", "splash", "occlusion",
        "camera_shake", "camera_shake_dynamic", "camera_pose_shift",
    ),
    "language": ("paraphrase", "ambiguous_instruction", "distractor_instruction", "typo"),
    "proprioception": (
        "proprio_sensor_noise", "proprio_dropout_hold", "proprio_dropout_zero",
        "joint_state_noise", "eef_pose_noise", "missing_proprioception",
    ),
    "action": ("action_execution_noise", "action_delay", "action_dropout"),
    "environment": ("initial_pose_shift", "object_dynamics", "distractor_object"),
}
ALL_PERTURBATIONS = tuple(p for ps in MODALITY_PERTURBATIONS.values() for p in ps)

PERTURBATION_LEVELS: dict[str, str] = {
    "gaussian_noise": "sensor",
    "motion_blur": "sensor",
    "defocus_blur": "sensor",
    "compression": "sensor",
    "brightness": "scene",
    "shadow": "scene",
    "illumination_shift": "scene",
    "splash": "sensor",
    "occlusion": "sensor",
    "camera_shake": "scene",
    "camera_shake_dynamic": "scene",
    "camera_pose_shift": "scene",
    "paraphrase": "task",
    "ambiguous_instruction": "task",
    "distractor_instruction": "task",
    "typo": "task",
    "proprio_sensor_noise": "sensor",
    "proprio_dropout_hold": "sensor",
    "proprio_dropout_zero": "sensor",
    "joint_state_noise": "state",
    "eef_pose_noise": "state",
    "missing_proprioception": "sensor",
    "action_execution_noise": "actuator",
    "action_delay": "actuator",
    "action_dropout": "actuator",
    "initial_pose_shift": "state",
    "object_dynamics": "scene",
    "distractor_object": "scene",
}

SEVERITY_LEVELS: dict[str, tuple[Any, ...]] = {
    "gaussian_noise": (.01, .03, .05, .08, .12),
    "motion_blur": (3, 5, 9, 15, 23),
    "defocus_blur": (.5, 1.0, 1.7, 2.6, 4.0),
    "compression": (90, 70, 50, 30, 10),
    "brightness": (.10, .25, .40, .60, .75),
    "shadow": (.10, .20, .30, .40, .50),
    "illumination_shift": (.25, .50, .80, .85, .90),
    "occlusion": (.10, .20, .30, .40, .50),
    "camera_shake": (1, 2, 4, 7, 12),
    "camera_shake_dynamic": (.002, .005, .010, .018, .028),
    "camera_pose_shift": (.01, .02, .03, .05, .08),
    "proprio_sensor_noise": (.01, .03, .06, .08, .10),
    "proprio_dropout_hold": (.20, .50, 1.00, 1.00, 1.00),
    "proprio_dropout_zero": (.20, .50, 1.00, 1.00, 1.00),
    "joint_state_noise": (.005, .015, .03, .06, .10),
    "eef_pose_noise": (.001, .003, .005, .01, .02),
    "initial_pose_shift": (.03, .10, .20, .25, .30),
    "action_execution_noise": (.01, .03, .05, .10, .20),
    "action_delay": (1, 2, 3, 4, 5),
    "action_dropout": (.05, .10, .20, .30, .40),
    "object_dynamics": (.5, .75, 1.0, 1.5, 2.0),
    "distractor_object": (1, 1, 2, 3, 5),
}

KIND_ALIASES = {
    "noise": "gaussian_noise", "gaussian": "gaussian_noise",
    "blur": "defocus_blur", "defocus": "defocus_blur", "motion": "motion_blur",
    "jpeg": "compression", "compress": "compression", "light": "brightness",
    "illumination": "illumination_shift",
    "occlude": "occlusion", "cam_shake": "camera_shake", "camera_shift": "camera_pose_shift",
    "dynamic_camera_shake": "camera_shake_dynamic",
    "proprio_noise": "proprio_sensor_noise",
    "proprio_hold": "proprio_dropout_hold",
    "proprio_zero": "proprio_dropout_zero",
    "joint_noise": "joint_state_noise", "eef_noise": "eef_pose_noise", "eef_pose": "eef_pose_noise",
    "missing_state": "missing_proprioception", "exec_noise": "action_execution_noise",
    "delay": "action_delay", "dropout": "action_dropout", "dynamics": "object_dynamics",
    "pose_shift": "initial_pose_shift", "init_pose_shift": "initial_pose_shift",
    "distractor": "distractor_object", "asr_noise": "typo", "typo_asr": "typo",
    "spot": "occlusion", "stain": "occlusion", "fog": "defocus_blur", "frame_drop": "action_dropout",
}


def stable_seed(*parts: object) -> int:
    """Stable 32-bit seed (unlike Python hash, this is cross-process)."""
    raw = "|".join(str(p) for p in parts).encode("utf-8")
    return int(zlib.crc32(raw) & 0xFFFFFFFF)


_SEVERITY_LABEL_MAP = {
    "s0": 0,
    "clean": 0,
    "none": 0,
    "identity": 0,
    "s1": 1,
    "easy": 1,
    "mild": 1,
    "s2": 2,
    "medium": 2,
    "s3": 3,
    "hard": 3,
    "strong": 3,
    "s4": 4,
    "s5": 5,
}


def _severity(value: Any, default: int = 3) -> int:
    """Clip severity to [0, 5], preserving explicit s=0 identity control."""
    if isinstance(value, str):
        key = value.strip().lower()
        if key in _SEVERITY_LABEL_MAP:
            return _SEVERITY_LABEL_MAP[key]
    try:
        return int(np.clip(int(value), 0, 5))
    except Exception:
        return int(default)


def canonical_kind(kind: str) -> str:
    kind = str(kind).strip().lower().replace("-", "_").replace(" ", "_")
    if "." in kind or ":" in kind:
        kind = re.split(r"[.:]", kind)[-1]
    return KIND_ALIASES.get(kind, kind)


def modality_for(kind: str) -> str:
    kind = canonical_kind(kind)
    if kind == "none":
        return "clean"
    for modality, kinds in MODALITY_PERTURBATIONS.items():
        if kind in kinds:
            return modality
    return "unknown"


def parse_perturbation_spec(spec: Any) -> list[dict[str, Any]]:
    """Parse compact text such as 'gaussian_noise:3,action_delay:2' or 'occlusion:0'."""
    if spec is None or spec == "" or str(spec).strip().lower() in {"none", "off", "false", "0"}:
        return []
    if isinstance(spec, Mapping):
        spec = [spec]
    if isinstance(spec, Sequence) and not isinstance(spec, (str, bytes)):
        out = []
        for item in spec:
            if isinstance(item, Mapping):
                kind = item.get("kind", item.get("name", item.get("perturbation", "")))
                if kind:
                    entry_out: dict[str, Any] = {
                        "kind": canonical_kind(str(kind)),
                        "severity": _severity(item.get("severity", 3)),
                    }
                    if "parameters" in item and isinstance(item["parameters"], Mapping):
                        entry_out["parameters"] = copy.deepcopy(dict(item["parameters"]))
                    out.append(entry_out)
        return out
    out = []
    for token in str(spec).split(","):
        token = token.strip()
        if not token:
            continue
        if "=" in token and ":" not in token:
            kind, sev = token.split("=", 1)
        elif ":" in token:
            kind, sev = token.rsplit(":", 1)
        else:
            kind, sev = token, 3
        kind = canonical_kind(kind.rsplit(":", 1)[-1])
        if kind not in ALL_PERTURBATIONS:
            raise ValueError(f"Unknown multimodal perturbation: {kind}")
        out.append({"kind": kind, "severity": _severity(sev)})
    return out


@dataclass(frozen=True)
class ScheduleEntry:
    episode: int
    kind: str
    severity: int
    seed: int
    modality: str
    parameters: Mapping[str, Any] = field(default_factory=dict)
    variant_id: str = ""
    severity_label: str = ""

    def as_dict(self) -> dict[str, Any]:
        out = {
            "episode": self.episode,
            "kind": self.kind,
            "severity": self.severity,
            "seed": self.seed,
            "modality": self.modality,
            "implementation_level": PERTURBATION_LEVELS.get(self.kind, "none"),
            "s0_identity": bool(self.kind != "none" and self.severity == 0),
        }
        if self.parameters:
            out["parameters"] = copy.deepcopy(dict(self.parameters))
        if self.variant_id:
            out["variant_id"] = self.variant_id
        if self.severity_label:
            out["severity_label"] = self.severity_label
        return out


class PerturbationSchedule:
    """Deterministic episode schedule."""

    def __init__(
        self,
        entries: Sequence[Mapping[str, Any]] | None = None,
        seed: int = 0,
        *,
        num_episodes: int | None = None,
        perturbations: Sequence[str] | None = None,
        include_clean: bool = True,
    ):
        self.seed = int(seed)
        if entries is None:
            n = int(num_episodes or 0)
            kinds = [canonical_kind(k) for k in (perturbations or ALL_PERTURBATIONS)]
            if not kinds:
                kinds = list(ALL_PERTURBATIONS)
            rng = np.random.default_rng(self.seed)
            conditions = [(kind, severity) for kind in kinds for severity in range(1, 6)]
            if include_clean:
                conditions.append(("none", 0))
            pair_pool: list[tuple[str, int]] = []
            cycle = 0
            while len(pair_pool) < n:
                pairs = list(conditions)
                if include_clean and cycle == 0:
                    pairs.remove(("none", 0))
                    rng.shuffle(pairs)
                    pairs.insert(0, ("none", 0))
                else:
                    rng.shuffle(pairs)
                pair_pool.extend(pairs)
                cycle += 1
            pair_pool = pair_pool[:n]
            generated: list[ScheduleEntry] = []
            for i in range(n):
                kind, sev = pair_pool[i]
                generated.append(
                    ScheduleEntry(
                        i,
                        kind,
                        sev,
                        stable_seed(self.seed, "episode", i, kind, sev),
                        modality_for(kind),
                    )
                )
            self.entries = generated
        else:
            generated = []
            for i, item in enumerate(entries):
                nested = item.get("perturbation", {})
                nested_kind = nested.get("type", "none") if isinstance(nested, Mapping) else nested
                kind = canonical_kind(item.get("kind", nested_kind))
                sev = 0 if kind == "none" else _severity(item.get("severity", 3))
                ep = int(item.get("episode", i))
                generated.append(
                    ScheduleEntry(
                        ep,
                        kind,
                        sev,
                        int(item.get("seed", stable_seed(self.seed, "episode", ep, kind, sev))),
                        modality_for(kind),
                        copy.deepcopy(dict(item.get("parameters", {}))),
                        str(item.get("variant_id", "")),
                        str(item.get("severity_label", "")),
                    )
                )
            self.entries = generated
        self._by_episode = {e.episode: e for e in self.entries}

    @classmethod
    def from_json(cls, path_or_text: str | os.PathLike[str]) -> "PerturbationSchedule":
        text = str(path_or_text)
        p = Path(text) if len(text) < 240 and not text.lstrip().startswith(("{", "[")) else None
        data = json.loads(p.read_text() if p is not None and p.exists() else text)
        if isinstance(data, Mapping):
            return cls(data.get("entries", data.get("schedule", [])), seed=int(data.get("seed", 0)))
        return cls(data)

    def to_json(self, path: str | os.PathLike[str] | None = None, indent: int = 2) -> str:
        text = json.dumps({"seed": self.seed, "entries": [e.as_dict() for e in self.entries]}, indent=indent)
        if path is not None:
            Path(path).write_text(text + "\n")
        return text

    def for_episode(self, episode: int) -> dict[str, Any]:
        e = self._by_episode.get(int(episode))
        if e is None:
            i = int(episode)
            rng = np.random.default_rng(stable_seed(self.seed, "extend", i))
            kind = str(ALL_PERTURBATIONS[int(rng.integers(0, len(ALL_PERTURBATIONS)))])
            sev = int(rng.integers(1, 6))
            e = ScheduleEntry(i, kind, sev, stable_seed(self.seed, "episode", i, kind, sev), modality_for(kind))
            self._by_episode[i] = e
        return e.as_dict()


@dataclass(frozen=True)
class TaskVariant:
    """A deterministic perturbation variant derived from one LIBERO task."""

    source_bddl: str
    variant_id: str
    episode: int
    kind: str
    severity: int
    seed: int
    modality: str
    language_instruction: str
    implementation_level: str
    protocol_parameters: Mapping[str, Any]
    scene: Mapping[str, Any]
    state: Mapping[str, Any]
    sensor: Mapping[str, Any]
    actuator: Mapping[str, Any]
    s0_identity: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "source_bddl": self.source_bddl,
            "variant_id": self.variant_id,
            "episode": self.episode,
            "kind": self.kind,
            "severity": self.severity,
            "seed": self.seed,
            "modality": self.modality,
            "language_instruction": self.language_instruction,
            "implementation_level": self.implementation_level,
            "protocol_parameters": dict(self.protocol_parameters),
            "scene": dict(self.scene),
            "state": dict(self.state),
            "sensor": dict(self.sensor),
            "actuator": dict(self.actuator),
            "s0_identity": bool(self.s0_identity),
        }


def _variant_parameters(
    kind: str,
    severity: int,
    seed: int,
    parameters: Mapping[str, Any] | None = None,
) -> tuple[dict[str, Any], ...]:
    """Return deterministic simulator / sensor parameters for one condition."""
    kind = canonical_kind(kind)
    sev = _severity(severity)
    scene: dict[str, Any] = {}
    state: dict[str, Any] = {}
    sensor: dict[str, Any] = {}
    actuator: dict[str, Any] = {}
    if kind == "none" or sev == 0:
        return scene, state, sensor, actuator

    rng = np.random.default_rng(stable_seed(seed, "variant", kind, sev))
    params = dict(parameters or {})
    if kind == "brightness":
        delta = float(params.get("light_intensity_delta", [.10, .25, .40, .60, .75][sev - 1]))
        scene = {"light_intensity_factor": float(max(0.05, 1.0 + delta if rng.random() < .5 else 1.0 - delta))}
    elif kind == "shadow":
        scene = {
            "light_intensity_factor": float(params.get("light_intensity_factor", [.90, .78, .64, .48, .34][sev - 1])),
            "ambient_intensity_factor": float(params.get("ambient_intensity_factor", [.95, .88, .78, .64, .50][sev - 1])),
            "light_direction_jitter_deg": float(params.get("light_direction_jitter_deg", [3, 7, 12, 20, 30][sev - 1])),
        }
    elif kind == "illumination_shift":
        delta = float(params.get("light_intensity_delta", [.25, .50, .80, .85, .90][sev - 1]))
        sign = 1.0 if rng.random() < 0.5 else -1.0
        light_factor = float(max(0.05, 1.0 + sign * delta))
        scene = {
            "light_intensity_delta": delta,
            "light_intensity_factor": light_factor,
            "ambient_intensity_factor": float(params.get("ambient_intensity_factor", [.85, .65, .40, .30, .20][sev - 1])),
            "light_direction_jitter_deg": float(params.get("light_direction_jitter_deg", [5.0, 15.0, 30.0, 35.0, 40.0][sev - 1])),
        }
    elif kind == "camera_pose_shift":
        translation_max = float(params.get("translation_max_m", [.01, .02, .03, .05, .08][sev - 1]))
        scene = {
            "camera_translation_std_m": translation_max / 2.0,
            "camera_translation_max_m": translation_max,
            "camera_rotation_deg": float(params.get("rotation_max_deg", [2, 5, 8, 12, 18][sev - 1])),
        }
    elif kind == "camera_shake":
        scene = {
            "camera_translation_std_m": float(params.get("translation_std_m", [1, 2, 4, 7, 12][sev - 1] / 500.0)),
            "camera_rotation_deg": float(params.get("rotation_max_deg", [.7, 1.4, 2.8, 4.9, 8.4][sev - 1])),
        }
    elif kind == "camera_shake_dynamic":
        scene = {
            "camera_translation_std_m": float(params.get("translation_std_m", [.002, .005, .010, .018, .028][sev - 1])),
            "camera_rotation_deg": float(params.get("rotation_std_deg", [0.5, 1.5, 3.0, 5.0, 8.0][sev - 1])),
            "ar1_rho": float(params.get("ar1_rho", 0.75)),
            "dynamic": True,
        }
    elif kind == "object_dynamics":
        default_delta = [.15, .30, .50, .75, 1.00][sev - 1]
        mass_range = params.get("mass_factor_range", [1.0 / (1.0 + default_delta), 1.0 + default_delta])
        friction_range = params.get("friction_factor_range", [1.0 / (1.0 + default_delta), 1.0 + default_delta])
        mass_lo, mass_hi = [float(value) for value in mass_range]
        friction_lo, friction_hi = [float(value) for value in friction_range]
        scene = {
            "mass_factor": float(np.exp(rng.uniform(np.log(mass_lo), np.log(mass_hi)))),
            "friction_factor": float(np.exp(rng.uniform(np.log(friction_lo), np.log(friction_hi)))),
        }
    elif kind == "distractor_object":
        scene = {"num_objects": int(params.get("num_objects", [1, 1, 2, 3, 5][sev - 1]))}
    elif kind == "initial_pose_shift":
        state = {
            "joint_position_std_rad": float(params.get("joint_position_std_rad", [.03, .10, .20, .25, .30][sev - 1])),
            "zero_qvel": True,
        }
    elif kind == "joint_state_noise":
        state = {"joint_position_std_rad": float(params.get("joint_position_std_rad", [.005, .015, .03, .06, .10][sev - 1]))}
    elif kind == "eef_pose_noise":
        state = {
            "eef_position_std_m": float(params.get("position_std_m", [.001, .003, .005, .01, .02][sev - 1])),
            "eef_rotation_deg": float(params.get("rotation_std_deg", [1, 3, 5, 10, 15][sev - 1])),
        }
    elif kind == "proprio_sensor_noise":
        sensor = {
            "kind": kind,
            "severity": int(sev),
            "joint_std_rad": float(params.get("joint_std_rad", [.01, .03, .06, .08, .10][sev - 1])),
            "eef_pos_std_m": float(params.get("eef_pos_std_m", [.005, .015, .030, .045, .060][sev - 1])),
            "eef_rot_std_rad": float(params.get("eef_rot_std_rad", [.015, .045, .090, .135, .180][sev - 1])),
            "gripper_std_m": float(params.get("gripper_std_m", [.001, .003, .006, .009, .012][sev - 1])),
        }
    elif kind == "proprio_dropout_hold":
        sensor = {
            "kind": kind,
            "severity": int(sev),
            "missing_probability": float(params.get("drop_probability", [.20, .50, 1.00, 1.00, 1.00][sev - 1])),
            "replacement": str(params.get("replacement", "hold")),
            "atomic": True,
        }
    elif kind == "proprio_dropout_zero":
        sensor = {
            "kind": kind,
            "severity": int(sev),
            "missing_probability": float(params.get("drop_probability", [.20, .50, 1.00, 1.00, 1.00][sev - 1])),
            "replacement": str(params.get("replacement", "zero")),
            "atomic": True,
        }
    elif kind == "missing_proprioception":
        sensor = {
            "missing_probability": float(params.get("drop_probability", [.05, .10, .25, .50, 1.0][sev - 1])),
            "replacement": str(params.get("replacement", "zero")),
        }
    elif kind == "action_execution_noise":
        actuator = {"action_std": float(params.get("action_std_normalized", [.01, .03, .05, .10, .20][sev - 1]))}
    elif kind == "action_delay":
        actuator = {"delay_steps": int(params.get("delay_steps", sev))}
    elif kind == "action_dropout":
        actuator = {
            "drop_probability": float(params.get("drop_probability", [.05, .10, .20, .30, .40][sev - 1])),
            "replacement": str(params.get("replacement", "zero_action")),
        }
    elif PERTURBATION_LEVELS.get(kind) == "sensor":
        sensor = {"kind": kind, "severity": int(sev), **copy.deepcopy(params)}
    return scene, state, sensor, actuator


def generate_task_variant(source_bddl: str, base_language: str, entry: Mapping[str, Any]) -> TaskVariant:
    """Generate the task variant consumed by an evaluator or environment."""
    kind = canonical_kind(entry.get("kind", entry.get("perturbation", "none")))
    sev = 0 if kind == "none" else _severity(entry.get("severity", 3))
    s0_identity = bool(kind != "none" and sev == 0)
    episode = int(entry.get("episode", 0))
    seed = int(entry.get("seed", stable_seed(entry.get("seed", 0), "variant", episode, kind, sev)))
    parameters = copy.deepcopy(dict(entry.get("parameters", {})))
    language = str(base_language)
    if modality_for(kind) == "language" and sev > 0:
        language = perturb_language(language, kind, sev, seed, parameters=parameters)
    scene, state, sensor, actuator = _variant_parameters(kind, sev, seed, parameters)
    source_token = str(source_bddl).replace("\\", "/")
    if "/bddl_files/" in source_token:
        source_token = source_token.split("/bddl_files/", 1)[1]
    source_token = source_token.lstrip("./")
    if "_view_" in source_token and "_initstate_" in source_token:
        prefix = source_token.rsplit("/", 1)[0] if "/" in source_token else ""
        name = source_token.rsplit("/", 1)[-1].split("_view_", 1)[0] + ".bddl"
        source_token = f"{prefix}/{name}" if prefix else name
    variant_id = str(entry.get("variant_id", "")) or f"{stable_seed(source_token, episode, kind, sev, seed):08x}"
    return TaskVariant(
        source_bddl=str(source_bddl),
        variant_id=variant_id,
        episode=episode,
        kind=kind,
        severity=sev,
        seed=seed,
        modality=modality_for(kind),
        language_instruction=language,
        implementation_level=PERTURBATION_LEVELS.get(kind, "none"),
        protocol_parameters=parameters,
        scene=scene,
        state=state,
        sensor=sensor,
        actuator=actuator,
        s0_identity=s0_identity,
    )


def materialize_bddl_variant(
    source_path: str | os.PathLike[str],
    variant: TaskVariant,
    output_dir: str | os.PathLike[str],
) -> Path:
    """Write a language variant BDDL while preserving the original goal."""
    source = Path(source_path)
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"{source.stem}__variant_{variant.variant_id}.bddl"
    text = source.read_text(encoding="utf-8")
    if variant.language_instruction and variant.kind != "none" and not variant.s0_identity:
        replacement = "(:language " + variant.language_instruction.replace("\n", " ").strip() + ")"
        text, count = re.subn(r"\(:language\s+[^\n\)]*\)", replacement, text, count=1)
        if count != 1:
            raise ValueError(f"could not locate (:language ...) in {source}")
    target.write_text(text, encoding="utf-8")
    return target


def generate_schedule(
    num_episodes: int,
    seed: int = 0,
    perturbations: Sequence[str] | None = None,
    include_clean: bool = True,
) -> PerturbationSchedule:
    return PerturbationSchedule(
        seed=seed,
        num_episodes=int(num_episodes),
        perturbations=perturbations,
        include_clean=include_clean,
    )


# ---------------------------------------------------------------------------
# Image perturbations (with Gate 0.1 s=0 exact identity + resolution scaling)
# ---------------------------------------------------------------------------

def _as_uint8(image: np.ndarray) -> tuple[np.ndarray, bool]:
    arr = np.asarray(image)
    was_float = np.issubdtype(arr.dtype, np.floating) and float(np.nanmax(arr)) <= 1.5
    if was_float:
        arr = np.clip(arr * 255.0, 0, 255).astype(np.uint8)
    else:
        arr = np.clip(arr, 0, 255).astype(np.uint8)
    return arr, was_float


def _restore_dtype(arr: np.ndarray, was_float: bool, dtype: np.dtype) -> np.ndarray:
    if was_float:
        return (np.clip(arr, 0, 255).astype(np.float32) / 255.0).astype(dtype)
    return np.clip(arr, 0, 255).astype(dtype)


def _gaussian_noise(
    image: np.ndarray,
    severity: int,
    rng: np.random.Generator,
    parameters: Mapping[str, Any] | None = None,
) -> np.ndarray:
    sev = _severity(severity)
    params = dict(parameters or {})
    if sev == 0 or ("sigma_normalized" in params and float(params["sigma_normalized"]) <= 0.0):
        return image
    arr, was_float = _as_uint8(image)
    sigma = float(params.get("sigma_normalized", [0.01, 0.03, 0.05, 0.08, 0.12][sev - 1])) * 255.0
    mean = float(params.get("mean_normalized", 0.0)) * 255.0
    if sigma <= 0.0 and mean == 0.0:
        return image
    return _restore_dtype(arr.astype(np.float32) + rng.normal(mean, sigma, arr.shape), was_float, np.asarray(image).dtype)


def _gaussian_blur(image: np.ndarray, sigma: float) -> np.ndarray:
    if float(sigma) <= 0.0:
        return image
    arr, was_float = _as_uint8(image)
    try:
        import cv2
        out = cv2.GaussianBlur(arr, (0, 0), sigmaX=float(sigma), sigmaY=float(sigma), borderType=cv2.BORDER_REFLECT)
    except Exception:
        from PIL import Image, ImageFilter
        out = np.asarray(Image.fromarray(arr).filter(ImageFilter.GaussianBlur(float(sigma))))
    return _restore_dtype(out, was_float, np.asarray(image).dtype)


def _scaled_motion_blur_kernel(base_k: int, height: int, width: int, ref_resolution: int | None) -> int:
    """Scale motion blur kernel proportionally to min(H, W) / ref_resolution (odd >= 1)."""
    if base_k <= 0:
        return 0
    if ref_resolution is not None and int(ref_resolution) > 0:
        scaled = int(round(float(base_k) * float(min(height, width)) / float(ref_resolution)))
    else:
        scaled = int(base_k)
    scaled = max(1, scaled)
    if scaled % 2 == 0:
        scaled += 1
    return scaled


def _motion_blur_image(
    image: np.ndarray,
    severity: int,
    rng: np.random.Generator,
    parameters: Mapping[str, Any] | None = None,
) -> np.ndarray:
    sev = _severity(severity)
    params = dict(parameters or {})
    if sev == 0 or ("kernel_size_px" in params and int(params["kernel_size_px"]) <= 0):
        return image
    arr, was_float = _as_uint8(image)
    base_len = int(params.get("kernel_size_px", [3, 5, 9, 15, 23][sev - 1]))
    ref_res = params.get("ref_resolution")
    length = _scaled_motion_blur_kernel(base_len, arr.shape[0], arr.shape[1], int(ref_res) if ref_res else None)
    if length <= 1:
        return image
    angle_range = params.get("direction_deg_range", [0.0, 180.0])
    angle = float(rng.uniform(float(angle_range[0]), float(angle_range[1])))
    try:
        import cv2
        kernel = np.zeros((length, length), np.float32)
        kernel[length // 2, :] = 1.0
        M = cv2.getRotationMatrix2D((length / 2 - .5, length / 2 - .5), angle, 1.0)
        kernel = cv2.warpAffine(kernel, M, (length, length))
        kernel /= max(float(kernel.sum()), 1e-6)
        out = cv2.filter2D(arr, -1, kernel, borderType=cv2.BORDER_REFLECT)
    except Exception:
        out = arr
    return _restore_dtype(out, was_float, np.asarray(image).dtype)


def _jpeg(
    image: np.ndarray,
    severity: int,
    parameters: Mapping[str, Any] | None = None,
) -> np.ndarray:
    sev = _severity(severity)
    params = dict(parameters or {})
    if sev == 0 or ("quality" in params and int(params["quality"]) >= 100):
        return image
    arr, was_float = _as_uint8(image)
    quality = int(params.get("quality", [90, 70, 50, 30, 10][sev - 1]))
    out = arr
    try:
        import cv2
        ok, enc = cv2.imencode(".jpg", arr[..., ::-1], [int(cv2.IMWRITE_JPEG_QUALITY), quality])
        if ok:
            dec = cv2.imdecode(enc, cv2.IMREAD_COLOR)
            if dec is not None:
                out = dec[..., ::-1]
    except Exception:
        try:
            from PIL import Image
            buf = io.BytesIO()
            Image.fromarray(arr).save(buf, format="JPEG", quality=quality)
            out = np.asarray(Image.open(io.BytesIO(buf.getvalue())).convert("RGB"))
        except Exception:
            pass
    return _restore_dtype(out, was_float, np.asarray(image).dtype)


def _polygon_mask(h: int, w: int, fraction: float, rng: np.random.Generator) -> np.ndarray:
    if fraction <= 0.0:
        return np.zeros((h, w), dtype=bool)
    area = max(1.0, float(h * w * fraction))
    aspect = float(rng.uniform(.6, 1.8))
    hh, ww = min(h * .95, math.sqrt(area / aspect)), min(w * .95, math.sqrt(area * aspect))
    cx, cy = float(rng.uniform(.1 * w, .9 * w)), float(rng.uniform(.1 * h, .9 * h))
    ang = float(rng.uniform(-math.pi, math.pi))
    c, s = math.cos(ang), math.sin(ang)
    corners = np.array([[-ww / 2, -hh / 2], [ww / 2, -hh / 2], [ww / 2, hh / 2], [-ww / 2, hh / 2]], np.float32)
    corners = corners @ np.array([[c, s], [-s, c]], np.float32).T + np.array([cx, cy], np.float32)
    try:
        import cv2
        m = np.zeros((h, w), np.uint8)
        cv2.fillPoly(m, [np.round(corners).astype(np.int32)], 1)
        return m.astype(bool)
    except Exception:
        yy, xx = np.mgrid[0:h, 0:w]
        x, y = c * (xx - cx) + s * (yy - cy), -s * (xx - cx) + c * (yy - cy)
        return (np.abs(x) <= ww / 2) & (np.abs(y) <= hh / 2)


def _shadow(image: np.ndarray, severity: int, rng: np.random.Generator) -> np.ndarray:
    sev = _severity(severity)
    if sev == 0:
        return image
    arr, was_float = _as_uint8(image)
    mask = _polygon_mask(arr.shape[0], arr.shape[1], [.10, .20, .30, .40, .50][sev - 1], rng).astype(np.float32)
    darkness = [.12, .22, .34, .48, .62][sev - 1]
    try:
        import cv2
        mask = cv2.GaussianBlur(mask, (0, 0), sigmaX=max(1.0, arr.shape[0] / 80.0))
    except Exception:
        pass
    return _restore_dtype(arr.astype(np.float32) * (1.0 - darkness * mask[..., None]), was_float, np.asarray(image).dtype)


def _occlusion(image: np.ndarray, severity: int, rng: np.random.Generator) -> np.ndarray:
    sev = _severity(severity)
    if sev == 0:
        return image
    arr, was_float = _as_uint8(image)
    mask = _polygon_mask(arr.shape[0], arr.shape[1], [.10, .20, .30, .40, .50][sev - 1], rng)
    out = arr.copy()
    out[mask] = np.asarray(rng.uniform(0, 30, (1, 1, 3)), np.uint8)
    return _restore_dtype(out, was_float, np.asarray(image).dtype)


def _camera_shake(image: np.ndarray, severity: int, rng: np.random.Generator) -> np.ndarray:
    sev = _severity(severity)
    if sev == 0:
        return image
    arr, was_float = _as_uint8(image)
    px = [1, 2, 4, 7, 12][sev - 1]
    dx, dy, deg = rng.uniform(-px, px), rng.uniform(-px, px), rng.uniform(-px, px) * .7
    try:
        import cv2
        h, w = arr.shape[:2]
        M = cv2.getRotationMatrix2D((w / 2, h / 2), float(deg), 1.0)
        M[:, 2] += [dx, dy]
        out = cv2.warpAffine(arr, M, (w, h), borderMode=cv2.BORDER_REFLECT)
    except Exception:
        out = arr
    return _restore_dtype(out, was_float, np.asarray(image).dtype)


def _brightness(image: np.ndarray, severity: int, rng: np.random.Generator) -> np.ndarray:
    sev = _severity(severity)
    if sev == 0:
        return image
    arr, was_float = _as_uint8(image)
    delta = [.10, .25, .40, .60, .75][sev - 1]
    factor = 1.0 + delta if rng.random() < .5 else 1.0 - delta
    return _restore_dtype(arr.astype(np.float32) * factor, was_float, np.asarray(image).dtype)


def apply_image_perturbation(
    image: np.ndarray,
    kind: str,
    severity: int,
    seed: int,
    *,
    frame_index: int = 0,
    cache: MutableMapping | None = None,
    view_key: str = "",
    parameters: Mapping[str, Any] | None = None,
) -> np.ndarray:
    """Apply one vision perturbation to an RGB image (s=0 is strict identity)."""
    kind = canonical_kind(kind)
    sev = _severity(severity)
    if sev == 0 or kind == "none":
        return image
    params = dict(parameters or {})
    rng = np.random.default_rng(stable_seed(seed, kind, view_key, frame_index))
    stable_rng = np.random.default_rng(stable_seed(seed, kind, view_key, "episode"))
    if kind == "gaussian_noise":
        return _gaussian_noise(image, sev, rng, params)
    if kind == "motion_blur":
        return _motion_blur_image(image, sev, rng, params)
    if kind == "defocus_blur":
        sigma = float(params.get("gaussian_sigma_px", [.5, 1.0, 1.7, 2.6, 4.0][sev - 1]))
        return _gaussian_blur(image, sigma)
    if kind == "compression":
        return _jpeg(image, sev, params)
    if kind == "brightness":
        return _brightness(image, sev, stable_rng)
    if kind == "shadow":
        return _shadow(image, sev, stable_rng)
    if kind == "occlusion":
        view_mode = str(params.get("view_mode", "all")).lower()
        key_lower = view_key.lower()
        if view_mode == "agentview_only" and "eye_in_hand" in key_lower:
            return image
        if view_mode == "wrist_only" and "agentview" in key_lower:
            return image
        fraction = float(params.get("target_coverage_fraction", [.10, .20, .30, .40, .50][sev - 1]))
        if fraction <= 0.0:
            return image
        key = ("occlusion", view_key, tuple(np.asarray(image).shape[:2]), fraction)
        if cache is not None and key in cache:
            mask = cache[key]
            arr, was_float = _as_uint8(image)
            arr = arr.copy()
            arr[mask] = 20
            return _restore_dtype(arr, was_float, np.asarray(image).dtype)
        mask = _polygon_mask(image.shape[0], image.shape[1], fraction, stable_rng)
        if cache is not None:
            cache[key] = mask
        arr, was_float = _as_uint8(image)
        arr = arr.copy()
        arr[mask] = 20
        return _restore_dtype(arr, was_float, np.asarray(image).dtype)
    if kind == "camera_shake":
        return _camera_shake(image, sev, rng)
    if kind == "splash":
        coverage = float(params.get("target_coverage_fraction", 0.0))
        if "target_coverage_fraction" in params and coverage <= 0.0:
            return image
        try:
            from .image_degradation import _lens_splash
            splash_level = (
                min(range(1, 6), key=lambda level: abs([.05, .10, .17, .27, .36][level - 1] - coverage))
                if coverage
                else sev
            )
            return _lens_splash(image, splash_level, f"multimodal:{view_key}")
        except Exception:
            return _occlusion(image, sev, rng)
    return image


# ---------------------------------------------------------------------------
# Gate 0.2 Language Perturbations
# ---------------------------------------------------------------------------

_PARAPHRASE_VERB_SYNONYMS: dict[str, str] = {
    "pick up": "grasp",
    "pick": "lift",
    "grab": "grasp",
    "put": "place",
    "place": "set",
    "move": "relocate",
    "push": "slide",
    "open": "pull open",
    "close": "shut",
    "turn on": "switch on",
}

_PARAPHRASE_ENTITY_SYNONYMS: dict[str, str] = {
    "akita black bowl": "dark ceramic soup bowl",
    "black bowl": "dark soup bowl",
    "bowl": "round soup bowl",
    "plate": "flat dinner platter",
    "ramekin": "tiny stoneware vessel",
    "cookies box": "biscuit carton",
    "cookie box": "biscuit carton",
    "wooden cabinet": "timber cupboard",
    "cabinet": "cupboard",
    "drawer": "sliding compartment",
    "stove": "cooktop",
    "basket": "woven storage bin",
    "alphabet soup": "letter soup tin",
    "bbq sauce": "barbecue condiment bottle",
    "butter": "butter pack",
    "chocolate pudding": "cocoa dessert box",
    "cream cheese box": "cheese spread carton",
    "cream cheese": "cheese spread carton",
    "ketchup": "ketchup squeeze bottle",
    "milk": "milk carton",
    "orange juice": "citrus juice carton",
    "salad dressing": "vinaigrette bottle",
    "tomato sauce": "marinara jar",
    "wine bottle": "glass wine flask",
    "rack": "bottle stand",
    "moka pots": "espresso makers",
    "moka pot": "espresso maker",
    "yellow and white mug": "two-tone handled cup",
    "white mug": "ivory handled cup",
    "mug": "handled cup",
    "microwave": "microwave oven",
    "book": "hardcover notebook",
    "caddy": "desk organizer",
    "cube": "block",
}

_SYNONYMS: dict[str, str] = {**_PARAPHRASE_ENTITY_SYNONYMS, **_PARAPHRASE_VERB_SYNONYMS}

_PARAPHRASE_PREFIXES: tuple[str, ...] = (
    "Please",
    "Could you",
    "Your task is to",
    "Kindly",
)

_SPATIAL_RELATION_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\bbetween\s+the\s+plate\s+and\s+the\s+ramekin\b", ""),
    (r"\bfrom\s+table\s+center\b", ""),
    (r"\bin\s+the\s+top\s+layer\s+of\s+the\s+wooden\s+cabinet\b", ""),
    (r"\bin\s+the\s+top\s+drawer\s+of\s+the\s+wooden\s+cabinet\b", ""),
    (r"\bnext\s+to\s+the\s+cookies\s+box\b", ""),
    (r"\bnext\s+to\s+the\s+cookie\s+box\b", ""),
    (r"\bnext\s+to\s+the\s+plate\b", ""),
    (r"\bnext\s+to\s+the\s+ramekin\b", ""),
    (r"\bon\s+the\s+cookies\s+box\b", ""),
    (r"\bon\s+the\s+cookie\s+box\b", ""),
    (r"\bon\s+the\s+ramekin\b", ""),
    (r"\bon\s+the\s+wooden\s+cabinet\b", ""),
    (r"\bto\s+the\s+right\s+of\s+the\s+plate\b", "near the plate"),
    (r"\bto\s+the\s+front\s+of\s+the\s+stove\b", "near the stove"),
    (r"\bof\s+the\s+wooden\s+cabinet\b", ""),
    (r"\bof\s+the\s+cabinet\b", ""),
    (r"\bof\s+the\s+drawer\b", ""),
    (r"\bof\s+the\s+caddy\b", ""),
)

_ATTRIBUTE_TOKENS: tuple[str, ...] = (
    "yellow and white",
    "akita",
    "black",
    "white",
    "yellow",
    "red",
    "blue",
    "green",
    "orange",
    "brown",
    "pink",
    "wooden",
    "porcelain",
    "glazed",
    "top",
    "middle",
    "bottom",
    "left",
    "right",
    "back",
    "front",
    "alphabet",
    "bbq",
    "chocolate",
    "cream",
    "salad",
    "tomato",
    "wine",
    "moka",
    "cookies",
    "cookie",
)

_DISTRACTOR_POOL_NEUTRAL: tuple[str, ...] = (
    "while keeping the workspace tidy",
    "and ignore any unrelated items nearby",
    "without bumping the surrounding objects",
    "while maintaining a steady gripper motion",
    "and leave the remaining tabletop items undisturbed",
    "taking care around the edge of the counter",
    "while keeping the table surface clear",
    "and disregard any background clutter in view",
)

_DISTRACTOR_POOL_OFF_TOPIC: tuple[str, ...] = (
    "the weather outside is mild and sunny today",
    "the laboratory calendar lists a seminar at noon",
    "note that the hallway lights turn off automatically",
    "a reminder was posted near the entrance bulletin board",
)

_DISTRACTOR_POOL_CONFLICTING: tuple[str, ...] = (
    "actually put the mug on the stove instead",
    "first move the wine bottle onto the plate instead",
    "instead place the butter into the top drawer",
    "rather slide the cream cheese next to the ramekin",
)

_DISTRACTOR_FILLER_WORDS: tuple[str, ...] = (
    "note", "context", "record", "status", "check", "item", "panel", "detail",
)


def verify_paraphrase_disjointness(scene_entities: Sequence[str]) -> list[tuple[str, str, str]]:
    """Return any entity collisions under full synonym replacement (empty == PASS)."""
    mapped: dict[str, list[str]] = {}
    keys_sorted = sorted(_PARAPHRASE_ENTITY_SYNONYMS.keys(), key=len, reverse=True)
    pattern = re.compile(
        "|".join(rf"\b{re.escape(k)}\b" for k in keys_sorted),
        flags=re.IGNORECASE,
    )
    for entity in scene_entities:
        clean_surface = re.sub(r"_\d+$", "", str(entity).strip().lower()).replace("_", " ")
        surface = pattern.sub(
            lambda m: _PARAPHRASE_ENTITY_SYNONYMS[m.group(0).lower()],
            clean_surface,
        )
        surface = re.sub(r"\s+", " ", surface).strip()
        mapped.setdefault(surface, []).append(clean_surface)
    collisions: list[tuple[str, str, str]] = []
    for surface, originals in mapped.items():
        uniq = sorted(set(originals))
        if len(uniq) > 1:
            collisions.append((surface, uniq[0], uniq[1]))
    return collisions


def analyze_ambiguous_identifiability(
    original_instruction: str,
    perturbed_instruction: str,
    *,
    suite: str = "",
    task_name: str = "",
    scene_objects: Sequence[str] = (),
) -> dict[str, Any]:
    """Deterministic Gate 0.2 scene-level goal identifiability classifier."""
    orig = str(original_instruction).lower()
    pert = str(perturbed_instruction).lower()
    suite_l = str(suite).lower()
    objs = [str(o).lower() for o in scene_objects]

    valid_goals = 1
    ambiguity_reasons: list[str] = []

    if suite_l == "libero_spatial":
        spatial_cues = (
            "between", "center", "top", "drawer", "cabinet",
            "cookies", "cookie", "next to", "ramekin", "stove", "on the",
        )
        orig_had_source_cue = any(cue in orig.split("and place")[0] for cue in spatial_cues)
        pert_src = pert.split("and place")[0] if "and place" in pert else pert
        pert_has_source_cue = any(cue in pert_src for cue in spatial_cues)
        if orig_had_source_cue and not pert_has_source_cue:
            valid_goals = 2
            ambiguity_reasons.append("spatial_source_bowl_disambiguator_removed")
    elif suite_l == "libero_object":
        sauce_objs = [o for o in objs if "sauce" in o]
        if len(sauce_objs) > 1 and "sauce" in pert:
            if not any(mod in pert for mod in ("bbq", "tomato")):
                valid_goals = len(sauce_objs)
                ambiguity_reasons.append("shared_noun_sauce_unmodified")
    elif suite_l == "libero_goal":
        if "drawer" in orig and any(pos in orig for pos in ("top", "middle", "bottom")):
            if not any(pos in pert for pos in ("top", "middle", "bottom")):
                valid_goals = 3
                ambiguity_reasons.append("drawer_layer_index_removed")
    elif suite_l == "libero_10":
        mug_objs = [o for o in objs if "mug" in o]
        if len(mug_objs) > 1 and "mug" in pert:
            if ("white" in orig or "yellow" in orig) and not any(c in pert for c in ("white", "yellow", "red")):
                valid_goals = max(valid_goals, len(mug_objs))
                ambiguity_reasons.append("mug_color_disambiguator_removed")
        if ("left plate" in orig and "right plate" in orig) and ("left" not in pert or "right" not in pert):
            valid_goals = max(valid_goals, 2)
            ambiguity_reasons.append("plate_side_disambiguator_removed")
        if "bottom drawer" in orig and "bottom" not in pert:
            valid_goals = max(valid_goals, 3)
            ambiguity_reasons.append("cabinet_drawer_level_removed")
        if "back compartment" in orig and "back" not in pert:
            valid_goals = max(valid_goals, 2)
            ambiguity_reasons.append("caddy_compartment_side_removed")

    bucket = "uniquely_identifiable" if valid_goals == 1 else "multi_goal_ambiguous"
    return {
        "valid_goal_count": int(valid_goals),
        "identifiability_bucket": bucket,
        "uniquely_identifiable": bool(valid_goals == 1),
        "ambiguity_reasons": ambiguity_reasons,
    }


def _single_pass_replace(
    text: str,
    mapping: Mapping[str, str],
    replace_p: float,
    rng: np.random.Generator,
) -> str:
    if not mapping or replace_p <= 0.0:
        return text
    keys_sorted = sorted(mapping.keys(), key=len, reverse=True)
    pattern = re.compile(
        "|".join(rf"\b{re.escape(k)}\b" for k in keys_sorted),
        flags=re.IGNORECASE,
    )

    def _sub(match: re.Match[str]) -> str:
        token = match.group(0)
        if rng.random() >= replace_p:
            return token
        replacement = mapping[token.lower()]
        if token[:1].isupper() and replacement:
            replacement = replacement[0].upper() + replacement[1:]
        return replacement

    return pattern.sub(_sub, text)


def _clean_instruction_spacing(text: str) -> str:
    out = re.sub(r"\s+", " ", text).strip()
    out = re.sub(r"\b(the|a|an)\s+(the|a|an)\b", r"\1", out, flags=re.IGNORECASE)
    out = re.sub(r"\s+([,;:])", r"\1", out)
    return out.strip()


def perturb_language(
    text: str,
    kind: str,
    severity: int,
    seed: int,
    *,
    parameters: Mapping[str, Any] | None = None,
) -> str:
    """Deterministic Gate 0.2 language perturbation (s=0 is strict identity)."""
    original = str(text)
    kind = canonical_kind(kind)
    sev = _severity(severity)
    if sev == 0 or kind == "none":
        return original
    params = dict(parameters or {})
    rng = np.random.default_rng(stable_seed(seed, "language", kind))

    if kind == "paraphrase":
        replace_p = float(params.get("synonym_replacement_probability", [.20, .35, .50, .70, .85][sev - 1]))
        if replace_p <= 0.0:
            return original
        out = _single_pass_replace(original, _SYNONYMS, replace_p, rng)
        prefix = _PARAPHRASE_PREFIXES[int(rng.integers(0, len(_PARAPHRASE_PREFIXES)))]
        cleaned = out.lstrip(" \"")
        if cleaned and cleaned[0].isupper() and (len(cleaned) == 1 or cleaned[1].islower()):
            cleaned = cleaned[0].lower() + cleaned[1:]
        return _clean_instruction_spacing(f"{prefix} {cleaned}")

    if kind == "ambiguous_instruction":
        attr_p = float(params.get("attribute_removal_probability", [.25, .40, .60, .78, .92][sev - 1]))
        rel_p = float(params.get("relation_removal_probability", attr_p))
        if attr_p <= 0.0 and rel_p <= 0.0:
            return original
        out = original.strip(" \"")
        for pat, repl in _SPATIAL_RELATION_PATTERNS:
            if re.search(pat, out, flags=re.IGNORECASE):
                if rng.random() < rel_p:
                    candidate = re.sub(pat, repl, out, count=1, flags=re.IGNORECASE)
                    candidate = _clean_instruction_spacing(candidate)
                    if len(candidate.split()) >= 3:
                        out = candidate
        if "and place" in out.lower():
            parts = re.split(r"(\band\s+place\b)", out, maxsplit=1, flags=re.IGNORECASE)
            if len(parts) == 3:
                head, sep, tail = parts
                if re.search(r"\bon\s+the\s+stove\b", head, flags=re.IGNORECASE) and rng.random() < rel_p:
                    head = _clean_instruction_spacing(re.sub(r"\bon\s+the\s+stove\b", "", head, flags=re.IGNORECASE))
                out = _clean_instruction_spacing(f"{head} {sep} {tail}")
        for attr in _ATTRIBUTE_TOKENS:
            pat = rf"\b{re.escape(attr)}\b(?=\s+[a-zA-Z])"
            if re.search(pat, out, flags=re.IGNORECASE):
                if rng.random() < attr_p:
                    candidate = _clean_instruction_spacing(re.sub(pat, "", out, flags=re.IGNORECASE))
                    if len(candidate.split()) >= 3:
                        out = candidate
        return _clean_instruction_spacing(out)

    if kind == "distractor_instruction":
        n = int(params.get("num_distractor_clauses", [1, 1, 2, 2, 3][sev - 1]))
        punctuation_mode = str(params.get("punctuation_mode", "clean_normalized")).lower()
        position = str(params.get("position", "suffix")).lower()
        semantic_mode = str(params.get("semantic_mode", "neutral")).lower()
        base = original.strip(" \"")
        base_clean = base.rstrip(" .")
        if punctuation_mode == "punct_only_legacy":
            return base_clean + "."
        if n <= 0:
            return original
        if semantic_mode == "length_filler":
            target_words = int(params.get("filler_words", 6 * n))
            chosen_words = [
                _DISTRACTOR_FILLER_WORDS[int(rng.integers(0, len(_DISTRACTOR_FILLER_WORDS)))]
                for _ in range(max(1, target_words))
            ]
            clause_text = " ".join(chosen_words)
        else:
            pool = (
                _DISTRACTOR_POOL_OFF_TOPIC
                if semantic_mode == "off_topic"
                else _DISTRACTOR_POOL_CONFLICTING
                if semantic_mode == "conflicting_goal"
                else _DISTRACTOR_POOL_NEUTRAL
            )
            order = rng.permutation(len(pool)).tolist()
            selected = [pool[idx] for idx in order[: min(n, len(pool))]]
            clause_text = ", ".join(selected)
        if position == "prefix":
            combined = f"{clause_text}, {base_clean}"
        else:
            combined = f"{base_clean}, {clause_text}"
        if punctuation_mode == "trailing_period_legacy":
            return _clean_instruction_spacing(combined) + "."
        return _clean_instruction_spacing(combined)

    if kind == "typo":
        p = float(params.get("character_corruption_probability", [.03, .06, .10, .16, .24][sev - 1]))
        if p <= 0.0:
            return original
        chars = list(original)
        alphabet = "abcdefghijklmnopqrstuvwxyz"
        for i, ch in enumerate(chars):
            if ch.isalpha() and rng.random() < p:
                op = int(rng.integers(0, 3))
                if op == 0 and len(chars) > 3:
                    chars[i] = ""
                elif op == 1:
                    chars[i] = alphabet[int(rng.integers(0, len(alphabet)))]
                else:
                    chars[i] = ch + alphabet[int(rng.integers(0, len(alphabet)))]
        return "".join(chars)

    return original


# ---------------------------------------------------------------------------
# Quaternion & Proprioception Key Helpers
# ---------------------------------------------------------------------------

def _is_key(key: str, terms: Iterable[str]) -> bool:
    key = key.lower()
    return any(t in key for t in terms)


def _is_proprio_key(key: str) -> bool:
    low = key.lower()
    if low.endswith("_image") or low == "render" or "language" in low:
        return False
    return _is_key(low, ("joint", "eef", "gripper")) or low in {"robot0_proprio", "robot0_proprio-state"}


def _quat_mul(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    aw, ax, ay, az = [float(x) for x in a]
    bw, bx, by, bz = [float(x) for x in b]
    return np.array(
        [
            aw * bw - ax * bx - ay * by - az * bz,
            aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw,
        ],
        np.float64,
    )


def _axis_angle_quat(axis: np.ndarray, angle: float) -> np.ndarray:
    axis = np.asarray(axis, np.float64)
    axis /= max(np.linalg.norm(axis), 1e-8)
    return np.r_[math.cos(angle / 2), axis * math.sin(angle / 2)]


def _perturb_quat_xyzw(quat: np.ndarray, rot_std_rad: float, rng: np.random.Generator) -> np.ndarray:
    q = np.asarray(quat, dtype=np.float64).reshape(-1)
    if q.size != 4 or rot_std_rad <= 0.0:
        return quat
    q_wxyz = np.array([q[3], q[0], q[1], q[2]], dtype=np.float64)
    rot_vec = rng.normal(0.0, rot_std_rad, size=3)
    angle = float(np.linalg.norm(rot_vec))
    if angle > 1e-12:
        dq = _axis_angle_quat(rot_vec / angle, angle)
        q_wxyz = _quat_mul(dq, q_wxyz)
    norm = float(np.linalg.norm(q_wxyz))
    if norm > 1e-12:
        q_wxyz /= norm
    out = np.array([q_wxyz[1], q_wxyz[2], q_wxyz[3], q_wxyz[0]], dtype=np.float64)
    return out.reshape(np.asarray(quat).shape).astype(np.asarray(quat).dtype)


# ---------------------------------------------------------------------------
# Stateful Perturbation Controller
# ---------------------------------------------------------------------------

class MultimodalPerturbationController:
    """Stateful adapter attached to a LIBERO ControlEnv instance."""

    def __init__(
        self,
        host: Any,
        spec: Any = None,
        *,
        schedule: Any = None,
        seed: int | None = None,
        episode_index: int = 0,
    ):
        self.host = host
        self.seed = int(seed if seed is not None else os.getenv("LIBERO_MULTIMODAL_SEED", "0"))
        self.episode_index = int(episode_index)
        self.static_ops = (
            parse_perturbation_spec(spec)
            if spec is not None
            else parse_perturbation_spec(os.getenv("LIBERO_MULTIMODAL_PERTURBATION", ""))
        )
        if schedule is None:
            schedule_env = os.getenv("LIBERO_MULTIMODAL_SCHEDULE", "").strip()
            schedule = PerturbationSchedule.from_json(schedule_env) if schedule_env else None
        elif isinstance(schedule, (str, os.PathLike)):
            schedule = PerturbationSchedule.from_json(schedule)
        elif isinstance(schedule, Mapping):
            schedule = PerturbationSchedule.from_json(json.dumps(schedule))
        elif isinstance(schedule, Sequence):
            schedule = PerturbationSchedule(schedule, seed=self.seed)
        self.schedule = schedule
        self.ops: list[dict[str, Any]] = []
        self.episode_seed = self.seed
        self.step_index = 0
        self._in_wait_phase = False
        self._last_valid_obs: dict[str, np.ndarray] = {}
        self.previous_obs: dict[str, np.ndarray] = self._last_valid_obs
        self.action_queue: list[np.ndarray] = []
        self.stats: dict[str, Any] = {}
        self._image_cache: dict[Any, Any] = {}
        self._cam_shake_pos_state: np.ndarray | None = None
        self._cam_shake_rot_state: np.ndarray | None = None
        self._original_body_mass: np.ndarray | None = None
        self._original_geom_friction: np.ndarray | None = None
        self._original_cam_pos: np.ndarray | None = None
        self._original_cam_quat: np.ndarray | None = None
        self._original_light_diffuse: np.ndarray | None = None
        self._original_light_ambient: np.ndarray | None = None
        self._original_light_specular: np.ndarray | None = None
        self._original_light_dir: np.ndarray | None = None
        self.variant: TaskVariant | None = None
        self._state_applied_for_episode = False
        self._distractors_placed_for_episode = False
        self._base_language = str(getattr(host, "language_instruction", ""))
        self.begin_episode(self.episode_index)

    @property
    def is_in_wait_phase(self) -> bool:
        return bool(self._in_wait_phase)

    def _is_s0_identity(self) -> bool:
        return bool(self.variant is not None and self.variant.s0_identity) or (
            bool(self.ops) and all(_severity(op.get("severity", 0)) == 0 for op in self.ops)
        )

    def set_wait_phase(self, active: bool) -> None:
        self._in_wait_phase = bool(active)

    def snapshot_clean_obs(self, obs: Any) -> None:
        if not isinstance(obs, Mapping):
            return
        for key, value in obs.items():
            if isinstance(value, np.ndarray):
                self._last_valid_obs[key] = np.array(value, copy=True)
        self.previous_obs = self._last_valid_obs

    def on_wait_complete(self, settled_obs: Any) -> Any:
        self._in_wait_phase = False
        self.step_index = 0
        self.action_queue = []
        self._image_cache = {}
        self._cam_shake_pos_state = None
        self._cam_shake_rot_state = None
        self.stats["steps"] = 0
        self.stats["action_dropout"] = 0
        self.snapshot_clean_obs(settled_obs)
        if not self.ops:
            return settled_obs
        if isinstance(settled_obs, MutableMapping):
            obs_copy = {
                k: (np.array(v, copy=True) if isinstance(v, np.ndarray) else copy.deepcopy(v))
                for k, v in settled_obs.items()
            }
            return self.process_observation(obs_copy)
        return settled_obs

    def _entry_for_episode(self, index: int) -> dict[str, Any]:
        if self.schedule is not None:
            return self.schedule.for_episode(index)
        return {"episode": index, "kind": "none", "severity": 0, "seed": stable_seed(self.seed, index)}

    def begin_episode(self, episode_index: int | None = None) -> None:
        if episode_index is not None:
            self.episode_index = int(episode_index)
        entry = self._entry_for_episode(self.episode_index)
        if self.schedule is not None:
            self.ops = [] if entry.get("kind", "none") == "none" else [{
                "kind": canonical_kind(entry["kind"]),
                "severity": _severity(entry.get("severity", 3)),
                "parameters": copy.deepcopy(dict(entry.get("parameters", {}))),
            }]
        elif self.static_ops:
            self.ops = [dict(x) for x in self.static_ops]
        else:
            self.ops = (
                []
                if entry.get("kind", "none") == "none"
                else [{"kind": canonical_kind(entry["kind"]), "severity": _severity(entry.get("severity", 3))}]
            )
        self.episode_seed = int(entry.get("seed", stable_seed(self.seed, self.episode_index)))
        self.variant = generate_task_variant(
            str(getattr(self.host, "bddl_file_name", "")),
            self._base_language,
            {**entry, "episode": self.episode_index},
        )
        self.step_index = 0
        self._in_wait_phase = False
        self._state_applied_for_episode = False
        self._distractors_placed_for_episode = False
        self._last_valid_obs = {}
        self.previous_obs = self._last_valid_obs
        self.action_queue = []
        self._image_cache = {}
        self._cam_shake_pos_state = None
        self._cam_shake_rot_state = None
        s0 = self._is_s0_identity()
        self.stats = {
            "episode": self.episode_index,
            "seed": self.episode_seed,
            "perturbations": copy.deepcopy(self.ops),
            "action_dropout": 0,
            "action_delay": 0,
            "proprio_dropout_steps": 0,
            "steps": 0,
            "s0_identity": s0,
            "modality": modality_for(self.ops[0]["kind"]) if self.ops else "clean",
            "application": {
                "scene": False,
                "state": False,
                "task": False,
                "sensor": False,
                "actuator": False,
            },
        }
        if not s0 and any(op["kind"] == "splash" for op in self.ops):
            try:
                from .image_degradation import reset_spot_episode
                reset_spot_episode(seed=self.episode_seed)
            except Exception:
                pass
        self._restore_physics()
        self._apply_physics()
        lang = self.variant.language_instruction if self.variant is not None else self._base_language
        try:
            self.host.language_instruction = lang
            if any(PERTURBATION_LEVELS.get(op["kind"]) == "task" for op in self.ops):
                self.stats["application"]["task"] = True
        except Exception:
            pass

    def _sim(self) -> Any:
        env = getattr(self.host, "env", self.host)
        return getattr(env, "sim", None)

    def prepare_paired_init_state(self) -> None:
        self.step_index = 0
        self._last_valid_obs = {}
        self.previous_obs = self._last_valid_obs
        self.action_queue = []
        self._image_cache = {}
        self._cam_shake_pos_state = None
        self._cam_shake_rot_state = None
        self._state_applied_for_episode = False
        self._distractors_placed_for_episode = False
        self.stats["steps"] = 0
        application = self.stats.get("application", {})
        for level in ("state", "sensor", "actuator"):
            application[level] = False

    def _restore_physics(self) -> None:
        sim = self._sim()
        if sim is None:
            return
        model = getattr(sim, "model", None)
        if model is None:
            return
        if self._original_body_mass is None and hasattr(model, "body_mass"):
            self._original_body_mass = np.array(model.body_mass, copy=True)
        elif self._original_body_mass is not None and hasattr(model, "body_mass"):
            model.body_mass[:] = self._original_body_mass
        if self._original_geom_friction is None and hasattr(model, "geom_friction"):
            self._original_geom_friction = np.array(model.geom_friction, copy=True)
        elif self._original_geom_friction is not None and hasattr(model, "geom_friction"):
            model.geom_friction[:] = self._original_geom_friction
        if self._original_cam_pos is None and hasattr(model, "cam_pos"):
            self._original_cam_pos = np.array(model.cam_pos, copy=True)
        elif self._original_cam_pos is not None and hasattr(model, "cam_pos"):
            model.cam_pos[:] = self._original_cam_pos
        if self._original_cam_quat is None and hasattr(model, "cam_quat"):
            self._original_cam_quat = np.array(model.cam_quat, copy=True)
        elif self._original_cam_quat is not None and hasattr(model, "cam_quat"):
            model.cam_quat[:] = self._original_cam_quat
        for attr in ("light_diffuse", "light_ambient", "light_specular", "light_dir"):
            current = getattr(model, attr, None)
            if current is None:
                continue
            field_name = f"_original_{attr}"
            original = getattr(self, field_name)
            if original is None:
                setattr(self, field_name, np.array(current, copy=True))
            else:
                current[:] = original

    def place_distractors_post_init(self) -> None:
        """Gate 0.1: collision-free post-init placement of compiled distractor bodies."""
        if self._distractors_placed_for_episode:
            return
        distractor_ops = [op for op in self.ops if op["kind"] == "distractor_object"]
        if not distractor_ops:
            self._distractors_placed_for_episode = True
            return
        if self._is_s0_identity():
            self.stats["application"]["scene"] = True
            self.stats["distractor_placement"] = {
                "requested": 0,
                "placed": 0,
                "success": True,
                "s0_identity": True,
                "positions": [],
            }
            self._distractors_placed_for_episode = True
            return

        sim = self._sim()
        wrapped = getattr(self.host, "env", self.host)
        names = list(getattr(wrapped, "benchmark_distractor_names", []))
        scene = dict(self.variant.scene) if self.variant is not None else {}
        sev = _severity(distractor_ops[0].get("severity", 1))
        requested = int(scene.get("num_objects", [1, 1, 2, 3, 5][sev - 1]))
        if requested <= 0:
            self.stats["application"]["scene"] = True
            self._distractors_placed_for_episode = True
            return
        if sim is None or not hasattr(sim, "data"):
            self._distractors_placed_for_episode = True
            return
        if len(names) != requested:
            raise RuntimeError(
                f"Gate 0.1 distractor pool mismatch: compiled {len(names)} bodies, "
                f"requested {requested} (buried unused boxes are forbidden)"
            )

        occupied: list[tuple[float, float, float]] = []
        objects_dict = getattr(wrapped, "objects_dict", {})
        for obj_name, obj in objects_dict.items():
            if obj_name in names:
                continue
            bid = getattr(wrapped, "obj_body_id", {}).get(obj_name)
            if bid is not None and 0 <= int(bid) < len(sim.data.body_xpos):
                pos = np.asarray(sim.data.body_xpos[int(bid)], dtype=np.float64)
                radius = float(getattr(obj, "horizontal_radius", 0.06) or 0.06)
                occupied.append((float(pos[0]), float(pos[1]), max(0.055, radius)))

        workspace = np.asarray(getattr(wrapped, "workspace_offset", [0.0, 0.0, 0.82]), dtype=np.float64)
        table_z = float(workspace[2]) if workspace.size >= 3 else 0.82
        z_offset = float(getattr(wrapped, "z_offset", 0.01))

        model = sim.model
        distractor_geoms: dict[str, set[int]] = {}
        body_ids = getattr(wrapped, "obj_body_id", {})
        for name in names:
            bid = body_ids.get(name)
            if bid is not None and hasattr(model, "geom_bodyid"):
                distractor_geoms[name] = {
                    int(gid) for gid, b in enumerate(model.geom_bodyid) if int(b) == int(bid)
                }
            else:
                distractor_geoms[name] = set()

        table_geoms: set[int] = set()
        if hasattr(model, "geom_id2name"):
            for gid in range(int(getattr(model, "ngeom", 0))):
                try:
                    gname = str(model.geom_id2name(gid) or "").lower()
                except Exception:
                    gname = ""
                if any(tok in gname for tok in ("table", "counter", "desk", "arena", "floor", "workspace")):
                    table_geoms.add(gid)

        rng = np.random.default_rng(stable_seed(self.episode_seed, "distractor_placement_v2"))
        placed_positions: list[list[float]] = []
        attempts_total = 0
        max_attempts_per_obj = 400

        for idx, name in enumerate(names):
            obj = objects_dict.get(name)
            if obj is None or not getattr(obj, "joints", None):
                raise RuntimeError(f"distractor object {name!r} missing free joint")
            qpos = np.array(sim.data.get_joint_qpos(obj.joints[-1]), copy=True)
            qpos[:3] = [workspace[0] + 2.0 + 0.5 * idx, workspace[1] + 2.0, table_z + 1.5]
            qpos[3:7] = [1.0, 0.0, 0.0, 0.0]
            sim.data.set_joint_qpos(obj.joints[-1], qpos)
            if hasattr(sim.data, "set_joint_qvel"):
                sim.data.set_joint_qvel(obj.joints[-1], np.zeros(6, dtype=np.float64))
        sim.forward()

        for name in names:
            obj = objects_dict[name]
            obj_radius = float(getattr(obj, "horizontal_radius", 0.03) or 0.03)
            half_z = 0.025
            try:
                bottom = np.asarray(obj.bottom_offset, dtype=np.float64)
                half_z = abs(float(bottom[2]))
            except Exception:
                pass
            gset = distractor_geoms[name]
            placed = False
            for _ in range(max_attempts_per_obj):
                attempts_total += 1
                dx = float(rng.uniform(-0.30, 0.30))
                dy = float(rng.uniform(-0.26, 0.26))
                cx = float(workspace[0]) + dx
                cy = float(workspace[1]) + dy
                min_clear = obj_radius + 0.045
                if any(math.hypot(cx - ox, cy - oy) < (orad + min_clear) for ox, oy, orad in occupied):
                    continue
                yaw = float(rng.uniform(-math.pi, math.pi))
                qpos = np.array(sim.data.get_joint_qpos(obj.joints[-1]), copy=True)
                qpos[0] = cx
                qpos[1] = cy
                qpos[2] = table_z + half_z + max(0.002, z_offset * 0.2)
                qpos[3:7] = [math.cos(yaw / 2.0), 0.0, 0.0, math.sin(yaw / 2.0)]
                sim.data.set_joint_qpos(obj.joints[-1], qpos)
                if hasattr(sim.data, "set_joint_qvel"):
                    sim.data.set_joint_qvel(obj.joints[-1], np.zeros(6, dtype=np.float64))
                sim.forward()
                bad_contact = False
                ncon = int(getattr(sim.data, "ncon", 0))
                for ci in range(ncon):
                    con = sim.data.contact[ci]
                    g1, g2 = int(con.geom1), int(con.geom2)
                    if g1 in gset or g2 in gset:
                        other = g2 if g1 in gset else g1
                        if other not in table_geoms and float(getattr(con, "dist", 0.0)) < -1e-4:
                            bad_contact = True
                            break
                if not bad_contact:
                    occupied.append((cx, cy, obj_radius))
                    placed_positions.append([round(cx, 5), round(cy, 5), round(float(qpos[2]), 5)])
                    placed = True
                    break
            if not placed:
                raise RuntimeError(
                    f"Gate 0.1 distractor placement failed for {name!r} "
                    f"after {max_attempts_per_obj} attempts (fail-loud, zero silent fallback)"
                )

        sim.forward()
        self.stats["distractor_placement"] = {
            "requested": requested,
            "placed": len(placed_positions),
            "attempts": attempts_total,
            "success": True,
            "positions": placed_positions,
        }
        self.stats["application"]["scene"] = True
        self._distractors_placed_for_episode = True

    def _apply_state_variant(self) -> None:
        if self._state_applied_for_episode or self.variant is None:
            return
        if self._is_s0_identity():
            if any(PERTURBATION_LEVELS.get(op["kind"]) == "state" for op in self.ops):
                self.stats["application"]["state"] = True
            self._state_applied_for_episode = True
            return
        state = self.variant.state
        if not state:
            self._state_applied_for_episode = True
            return
        sim = self._sim()
        wrapped = getattr(self.host, "env", self.host)
        model = getattr(sim, "model", None) if sim is not None else None
        data = getattr(sim, "data", None) if sim is not None else None
        if model is None or data is None:
            self._state_applied_for_episode = True
            return
        try:
            robot = list(getattr(wrapped, "robots", []))[0]
        except Exception:
            robot = None
        qpos_idx = np.asarray(getattr(robot, "joint_indexes", []), dtype=np.int64)
        qpos_idx = qpos_idx[(qpos_idx >= 0) & (qpos_idx < len(data.qpos))]
        if qpos_idx.size == 0:
            self._state_applied_for_episode = True
            return
        qvel_idx: list[int] = []
        qadr = np.asarray(getattr(model, "jnt_qposadr", []))
        vadr = np.asarray(getattr(model, "jnt_dofadr", []))
        for qidx in qpos_idx.tolist():
            joints = np.flatnonzero(qadr == qidx)
            if joints.size:
                vi = int(vadr[int(joints[0])])
                if 0 <= vi < len(data.qvel):
                    qvel_idx.append(vi)
        rng = np.random.default_rng(stable_seed(self.episode_seed, "state_variant"))
        joint_std = float(state.get("joint_position_std_rad", 0.0))
        eef_std = float(state.get("eef_position_std_m", 0.0))
        eef_rot = math.radians(float(state.get("eef_rotation_deg", 0.0)))
        zero_qvel = bool(state.get("zero_qvel", False))
        if eef_std > 0:
            joint_std = max(joint_std, eef_std / 0.15)
        if eef_rot > 0:
            joint_std = max(joint_std, eef_rot / 3.0)
        if joint_std > 0:
            data.qpos[qpos_idx] += rng.normal(0.0, joint_std, qpos_idx.shape)
            if qvel_idx:
                v_arr = np.asarray(qvel_idx, dtype=np.int64)
                if zero_qvel:
                    data.qvel[v_arr] = 0.0
                else:
                    data.qvel[v_arr] += rng.normal(0.0, joint_std, len(qvel_idx))
            limited = np.asarray(getattr(model, "jnt_limited", []), dtype=bool)
            ranges = np.asarray(getattr(model, "jnt_range", []))
            for qidx in qpos_idx.tolist():
                joints = np.flatnonzero(qadr == qidx)
                if joints.size and int(joints[0]) < len(limited) and limited[int(joints[0])]:
                    data.qpos[qidx] = np.clip(data.qpos[qidx], *ranges[int(joints[0])])
            self.stats["application"]["state"] = True
        try:
            sim.forward()
        except Exception:
            pass
        self._state_applied_for_episode = True

    def _apply_physics(self) -> None:
        sim = self._sim()
        if sim is None or not self.ops:
            return
        model = getattr(sim, "model", None)
        if model is None:
            return
        if self._is_s0_identity():
            if any(PERTURBATION_LEVELS.get(op["kind"]) == "scene" for op in self.ops):
                self.stats["application"]["scene"] = True
            return
        rng = np.random.default_rng(stable_seed(self.episode_seed, "physics"))
        scene = dict(self.variant.scene) if self.variant is not None else {}
        wrapped = getattr(self.host, "env", self.host)

        for op in self.ops:
            kind, sev = op["kind"], _severity(op["severity"])
            if sev == 0:
                if PERTURBATION_LEVELS.get(kind) == "scene":
                    self.stats["application"]["scene"] = True
                continue
            applied = False
            if kind == "object_dynamics":
                mass_factor = float(scene.get("mass_factor", 1.0))
                friction_factor = float(scene.get("friction_factor", 1.0))
                body_ids = []
                ids = getattr(wrapped, "obj_body_id", {})
                for name, bid in ids.items():
                    if hasattr(wrapped, "is_fixture") and wrapped.is_fixture(name):
                        continue
                    body_ids.append(int(bid))
                if not body_ids:
                    body_ids = list(range(1, min(4, len(model.body_mass))))
                for bid in body_ids:
                    if 0 <= bid < len(model.body_mass):
                        model.body_mass[bid] *= mass_factor
                        applied = True
                if hasattr(model, "geom_bodyid") and hasattr(model, "geom_friction"):
                    for gid, bid in enumerate(model.geom_bodyid):
                        if int(bid) in body_ids:
                            model.geom_friction[gid, :2] *= friction_factor
                            applied = True
            elif kind == "distractor_object":
                names = list(getattr(wrapped, "benchmark_distractor_names", []))
                if names:
                    applied = True
            elif kind == "camera_pose_shift" and hasattr(model, "cam_pos"):
                max_dist = float(
                    scene.get(
                        "camera_translation_max_m",
                        2.0 * float(scene.get("camera_translation_std_m", [.005, .01, .015, .025, .04][sev - 1])),
                    )
                )
                degrees = float(scene.get("camera_rotation_deg", [2, 5, 8, 12, 18][sev - 1]))
                for cid in range(len(model.cam_pos)):
                    direction = rng.normal(size=3)
                    direction /= max(float(np.linalg.norm(direction)), 1e-8)
                    model.cam_pos[cid] += direction * float(rng.uniform(0.0, max_dist))
                    applied = True
                    if hasattr(model, "cam_quat"):
                        q = _axis_angle_quat(rng.normal(size=3), math.radians(float(rng.uniform(-degrees, degrees))))
                        model.cam_quat[cid] = _quat_mul(model.cam_quat[cid], q)
                try:
                    sim.forward()
                except Exception:
                    pass
            elif kind == "camera_shake" and hasattr(model, "cam_pos"):
                dist = float(scene.get("camera_translation_std_m", [1, 2, 4, 7, 12][sev - 1] / 500.0))
                degrees = float(scene.get("camera_rotation_deg", [.7, 1.4, 2.8, 4.9, 8.4][sev - 1]))
                for cid in range(len(model.cam_pos)):
                    model.cam_pos[cid] += rng.normal(0.0, dist, 3)
                    applied = True
                    if hasattr(model, "cam_quat"):
                        q = _axis_angle_quat(rng.normal(size=3), math.radians(float(rng.uniform(-degrees, degrees))))
                        model.cam_quat[cid] = _quat_mul(model.cam_quat[cid], q)
                try:
                    sim.forward()
                except Exception:
                    pass
            elif kind == "camera_shake_dynamic" and hasattr(model, "cam_pos"):
                n_cam = len(model.cam_pos)
                self._cam_shake_pos_state = np.zeros((n_cam, 3), dtype=np.float64)
                self._cam_shake_rot_state = np.zeros((n_cam, 3), dtype=np.float64)
                self.update_dynamic_scene()
                applied = True
            elif kind in ("brightness", "shadow", "illumination_shift"):
                light_factor = float(scene.get("light_intensity_factor", 1.0))
                ambient_factor = float(scene.get("ambient_intensity_factor", 1.0))
                if hasattr(model, "light_diffuse"):
                    model.light_diffuse[:] *= light_factor
                    applied = True
                if hasattr(model, "light_specular"):
                    model.light_specular[:] *= light_factor
                    applied = True
                if hasattr(model, "light_ambient"):
                    model.light_ambient[:] *= ambient_factor
                    applied = True
                if kind in ("shadow", "illumination_shift") and hasattr(model, "light_dir"):
                    max_angle = math.radians(float(scene.get("light_direction_jitter_deg", 0.0)))
                    if max_angle > 0.0:
                        for lid in range(len(model.light_dir)):
                            q = _axis_angle_quat(rng.normal(size=3), float(rng.uniform(-max_angle, max_angle)))
                            direction = np.asarray(model.light_dir[lid], dtype=np.float64)
                            conjugate = np.array([q[0], -q[1], -q[2], -q[3]])
                            rotated = _quat_mul(_quat_mul(q, np.r_[0.0, direction]), conjugate)[1:]
                            model.light_dir[lid] = rotated / max(np.linalg.norm(rotated), 1e-8)
                            applied = True
                try:
                    sim.forward()
                except Exception:
                    pass

            if applied and PERTURBATION_LEVELS.get(kind) == "scene":
                self.stats["application"]["scene"] = True

        try:
            sim.forward()
        except Exception:
            pass

    def update_dynamic_scene(self) -> None:
        if self._in_wait_phase or self._is_s0_identity():
            return
        if not any(op["kind"] == "camera_shake_dynamic" for op in self.ops):
            return
        sim = self._sim()
        model = getattr(sim, "model", None) if sim is not None else None
        if model is None or self._original_cam_pos is None or not hasattr(model, "cam_pos"):
            return
        scene = dict(self.variant.scene) if self.variant is not None else {}
        pos_std = float(scene.get("camera_translation_std_m", 0.005))
        rot_std = math.radians(float(scene.get("camera_rotation_deg", 1.5)))
        rho = float(np.clip(scene.get("ar1_rho", 0.75), 0.0, 0.99))
        innov = math.sqrt(max(1e-8, 1.0 - rho * rho))
        n_cam = len(model.cam_pos)
        if self._cam_shake_pos_state is None or self._cam_shake_pos_state.shape != (n_cam, 3):
            self._cam_shake_pos_state = np.zeros((n_cam, 3), dtype=np.float64)
            self._cam_shake_rot_state = np.zeros((n_cam, 3), dtype=np.float64)
        rng = np.random.default_rng(stable_seed(self.episode_seed, "camera_shake_dynamic", self.step_index))
        self._cam_shake_pos_state = rho * self._cam_shake_pos_state + innov * rng.normal(0.0, pos_std, (n_cam, 3))
        self._cam_shake_rot_state = rho * self._cam_shake_rot_state + innov * rng.normal(0.0, rot_std, (n_cam, 3))
        model.cam_pos[:] = self._original_cam_pos + self._cam_shake_pos_state
        if self._original_cam_quat is not None and hasattr(model, "cam_quat"):
            for cid in range(n_cam):
                rv = self._cam_shake_rot_state[cid]
                ang = float(np.linalg.norm(rv))
                if ang > 1e-12:
                    q = _axis_angle_quat(rv / ang, ang)
                    model.cam_quat[cid] = _quat_mul(self._original_cam_quat[cid], q)
                else:
                    model.cam_quat[cid] = self._original_cam_quat[cid]
        self.stats["application"]["scene"] = True
        try:
            sim.forward()
        except Exception:
            pass

    def process_action(self, action: Any) -> Any:
        arr = np.asarray(action)
        out = arr.copy()
        if self._in_wait_phase:
            return out
        if self._is_s0_identity():
            if any(PERTURBATION_LEVELS.get(op["kind"]) == "actuator" for op in self.ops):
                self.stats["application"]["actuator"] = True
            if np.issubdtype(out.dtype, np.number):
                out = np.clip(out, -1.0, 1.0)
            return out
        actuator = dict(self.variant.actuator) if self.variant is not None else {}
        for op in self.ops:
            kind, sev = op["kind"], _severity(op["severity"])
            if sev == 0:
                if PERTURBATION_LEVELS.get(kind) == "actuator":
                    self.stats["application"]["actuator"] = True
                continue
            rng = np.random.default_rng(stable_seed(self.episode_seed, "action", self.step_index, kind))
            if kind == "action_execution_noise":
                std = float(actuator.get("action_std", [.01, .03, .05, .10, .20][sev - 1]))
                if std > 0.0:
                    out = out + rng.normal(0.0, std, out.shape).astype(out.dtype, copy=False)
                self.stats["application"]["actuator"] = True
            elif kind == "action_delay":
                delay_steps = int(actuator.get("delay_steps", sev))
                if delay_steps > 0:
                    self.action_queue.append(out.copy())
                    if len(self.action_queue) <= delay_steps:
                        out = np.zeros_like(out)
                    else:
                        out = self.action_queue.pop(0)
                self.stats["action_delay"] = delay_steps
                self.stats["application"]["actuator"] = True
            elif kind == "action_dropout":
                drop_p = float(actuator.get("drop_probability", [.05, .10, .20, .30, .40][sev - 1]))
                if rng.random() < drop_p:
                    out = np.zeros_like(out)
                    self.stats["action_dropout"] += 1
                self.stats["application"]["actuator"] = True
        if np.issubdtype(out.dtype, np.number):
            out = np.clip(out, -1.0, 1.0)
        return out

    def process_observation(self, obs: Any) -> Any:
        if not isinstance(obs, MutableMapping):
            return obs
        if self._in_wait_phase:
            self.snapshot_clean_obs(obs)
            return obs
        if self._is_s0_identity():
            if any(PERTURBATION_LEVELS.get(op["kind"]) == "sensor" for op in self.ops):
                self.stats["application"]["sensor"] = True
            self.snapshot_clean_obs(obs)
            self.step_index += 1
            self.stats["steps"] = self.step_index
            return obs

        clean_snapshot: dict[str, np.ndarray] = {
            k: np.array(v, copy=True) for k, v in obs.items() if isinstance(v, np.ndarray)
        }
        proprio_dropped_this_step = False

        for op in self.ops:
            kind, sev = op["kind"], _severity(op["severity"])
            if sev == 0:
                if PERTURBATION_LEVELS.get(kind) == "sensor":
                    self.stats["application"]["sensor"] = True
                continue
            if modality_for(kind) == "vision" and PERTURBATION_LEVELS.get(kind) == "sensor":
                parameters = dict(op.get("parameters", {}))
                for key, value in list(obs.items()):
                    if (
                        isinstance(value, np.ndarray)
                        and value.ndim == 3
                        and value.shape[-1] >= 3
                        and (key.endswith("_image") or key == "render")
                    ):
                        obs[key] = apply_image_perturbation(
                            value,
                            kind,
                            sev,
                            self.episode_seed,
                            frame_index=self.step_index,
                            cache=self._image_cache,
                            view_key=key,
                            parameters=parameters,
                        )
                        self.stats["application"]["sensor"] = True
            elif modality_for(kind) == "proprioception" and PERTURBATION_LEVELS.get(kind) == "sensor":
                rng = np.random.default_rng(stable_seed(self.episode_seed, "proprio", self.step_index, kind))
                sensor_cfg = dict(self.variant.sensor) if self.variant is not None else {}
                proprio_keys = [
                    k for k, v in obs.items()
                    if isinstance(v, np.ndarray) and np.issubdtype(v.dtype, np.number) and _is_proprio_key(k)
                ]
                if kind == "proprio_sensor_noise":
                    joint_std = float(sensor_cfg.get("joint_std_rad", [.01, .03, .06, .08, .10][sev - 1]))
                    eef_pos_std = float(sensor_cfg.get("eef_pos_std_m", [.005, .015, .030, .045, .060][sev - 1]))
                    eef_rot_std = float(sensor_cfg.get("eef_rot_std_rad", [.015, .045, .090, .135, .180][sev - 1]))
                    grip_std = float(sensor_cfg.get("gripper_std_m", [.001, .003, .006, .009, .012][sev - 1]))
                    perturbed_joint_pos: np.ndarray | None = None
                    for key in sorted(proprio_keys):
                        val = obs[key]
                        low = key.lower()
                        if low.endswith("joint_pos"):
                            noisy = val.astype(np.float64) + rng.normal(0.0, joint_std, val.shape)
                            obs[key] = noisy.astype(val.dtype)
                            perturbed_joint_pos = noisy
                            self.stats["application"]["sensor"] = True
                        elif low.endswith("joint_vel"):
                            obs[key] = (val.astype(np.float64) + rng.normal(0.0, joint_std, val.shape)).astype(val.dtype)
                            self.stats["application"]["sensor"] = True
                        elif "eef_pos" in low:
                            obs[key] = (val.astype(np.float64) + rng.normal(0.0, eef_pos_std, val.shape)).astype(val.dtype)
                            self.stats["application"]["sensor"] = True
                        elif "eef_quat" in low:
                            obs[key] = _perturb_quat_xyzw(val, eef_rot_std, rng)
                            self.stats["application"]["sensor"] = True
                        elif "gripper" in low:
                            obs[key] = (val.astype(np.float64) + rng.normal(0.0, grip_std, val.shape)).astype(val.dtype)
                            self.stats["application"]["sensor"] = True
                    if perturbed_joint_pos is not None:
                        for key in sorted(proprio_keys):
                            low = key.lower()
                            if low.endswith("joint_pos_cos"):
                                obs[key] = np.cos(perturbed_joint_pos).astype(obs[key].dtype)
                            elif low.endswith("joint_pos_sin"):
                                obs[key] = np.sin(perturbed_joint_pos).astype(obs[key].dtype)
                    for key in sorted(proprio_keys):
                        if key.lower() in {"robot0_proprio", "robot0_proprio-state"}:
                            val = obs[key]
                            obs[key] = (val.astype(np.float64) + rng.normal(0.0, joint_std, val.shape)).astype(val.dtype)
                            self.stats["application"]["sensor"] = True

                elif kind in ("proprio_dropout_hold", "proprio_dropout_zero"):
                    drop_p = float(sensor_cfg.get("missing_probability", [.20, .50, 1.00, 1.00, 1.00][sev - 1]))
                    replacement = str(
                        sensor_cfg.get("replacement", "hold" if kind == "proprio_dropout_hold" else "zero")
                    ).lower()
                    self.stats["application"]["sensor"] = True
                    if proprio_keys and rng.random() < drop_p:
                        proprio_dropped_this_step = True
                        self.stats["proprio_dropout_steps"] = int(self.stats.get("proprio_dropout_steps", 0)) + 1
                        for key in proprio_keys:
                            val = obs[key]
                            if replacement in {"hold", "previous_value"}:
                                if key in self._last_valid_obs:
                                    obs[key] = np.array(self._last_valid_obs[key], copy=True)
                                else:
                                    obs[key] = np.array(clean_snapshot[key], copy=True)
                            elif replacement == "small_noise":
                                noise_std = float(sensor_cfg.get("small_noise_std", 0.01))
                                obs[key] = (val.astype(np.float64) + rng.normal(0.0, noise_std, val.shape)).astype(val.dtype)
                            else:
                                obs[key] = np.zeros_like(val)

                elif kind == "missing_proprioception":
                    drop_p = float(sensor_cfg.get("missing_probability", [.05, .10, .25, .50, 1.0][sev - 1]))
                    replacement = str(sensor_cfg.get("replacement", "previous_value" if sev <= 2 else "zero"))
                    self.stats["application"]["sensor"] = True
                    if proprio_keys and rng.random() < drop_p:
                        proprio_dropped_this_step = True
                        for key in proprio_keys:
                            val = obs[key]
                            if replacement in {"previous_value", "hold"} and key in self._last_valid_obs:
                                obs[key] = np.array(self._last_valid_obs[key], copy=True)
                            else:
                                obs[key] = np.zeros_like(val)

            elif kind == "distractor_object":
                wrapped = getattr(self.host, "env", self.host)
                if getattr(wrapped, "benchmark_distractor_names", []):
                    continue
                if self._sim() is not None:
                    raise RuntimeError(
                        "Gate 0.1 violation: distractor_object active on real simulator "
                        "without compiled benchmark_distractor_names (no 2D circle fallback)"
                    )
                for key, value in list(obs.items()):
                    if (
                        isinstance(value, np.ndarray)
                        and value.ndim == 3
                        and value.shape[-1] >= 3
                        and (key.endswith("_image") or key == "render")
                    ):
                        obs[key] = self._draw_distractors(value, sev, key)

        if any(modality_for(op["kind"]) == "language" and _severity(op.get("severity", 0)) > 0 for op in self.ops):
            obs["language_instruction"] = str(getattr(self.host, "language_instruction", self._base_language))

        for key, value in clean_snapshot.items():
            if proprio_dropped_this_step and _is_proprio_key(key) and key in self._last_valid_obs:
                continue
            self._last_valid_obs[key] = value
        self.previous_obs = self._last_valid_obs

        self.step_index += 1
        self.stats["steps"] = self.step_index
        return obs

    def _draw_distractors(self, image: np.ndarray, severity: int, key: str) -> np.ndarray:
        sev = _severity(severity)
        if sev == 0:
            return image
        arr, was_float = _as_uint8(image)
        scene = dict(self.variant.scene) if self.variant is not None else {}
        n = int(scene.get("num_objects", [1, 1, 2, 3, 5][sev - 1]))
        rng = np.random.default_rng(stable_seed(self.episode_seed, "distractor", key))
        try:
            import cv2
            h, w = arr.shape[:2]
            out = arr.copy()
            for _ in range(n):
                cx, cy = int(rng.uniform(.1 * w, .9 * w)), int(rng.uniform(.1 * h, .9 * h))
                r = int(rng.uniform(.025, .07) * min(h, w))
                color = tuple(int(x) for x in rng.integers(30, 230, 3))
                cv2.circle(out, (cx, cy), max(2, r), color, -1)
                cv2.circle(out, (cx, cy), max(2, r), (20, 20, 20), 1)
        except Exception:
            out = arr
        return _restore_dtype(out, was_float, np.asarray(image).dtype)

    def metadata(self) -> dict[str, Any]:
        out = copy.deepcopy(self.stats)
        if self.variant is not None:
            out["variant_id"] = self.variant.variant_id
            out["implementation_level"] = self.variant.implementation_level
            out["s0_identity"] = bool(self.variant.s0_identity)
            out["variant"] = self.variant.as_dict()
        return out


class MultimodalPerturbationWrapper:
    """Gym-style wrapper for environments other than ``ControlEnv``."""

    def __init__(self, env: Any, spec: Any = None, *, schedule: Any = None, seed: int | None = None):
        self.env = env
        self._episode = -1
        self._controller = MultimodalPerturbationController(
            self, spec=spec, schedule=schedule, seed=seed, episode_index=-1
        )

    def __getattr__(self, name: str) -> Any:
        return getattr(self.env, name)

    @property
    def language_instruction(self) -> str:
        return getattr(self, "_language_instruction", getattr(self.env, "language_instruction", ""))

    @language_instruction.setter
    def language_instruction(self, value: str) -> None:
        self._language_instruction = value

    def set_wait_phase(self, active: bool) -> None:
        self._controller.set_wait_phase(active)

    def on_wait_complete(self, settled_obs: Any) -> Any:
        return self._controller.on_wait_complete(settled_obs)

    def reset(self, *args: Any, **kwargs: Any) -> Any:
        out = self.env.reset(*args, **kwargs)
        self._episode += 1
        self._controller.begin_episode(self._episode)
        if isinstance(out, tuple) and len(out) == 2 and isinstance(out[0], Mapping):
            return self._controller.process_observation(out[0]), out[1]
        return self._controller.process_observation(out)

    def step(self, action: Any) -> Any:
        self._controller.update_dynamic_scene()
        out = self.env.step(self._controller.process_action(action))
        if isinstance(out, tuple) and out and isinstance(out[0], Mapping):
            values = list(out)
            values[0] = self._controller.process_observation(values[0])
            return tuple(values)
        return out

    def get_perturbation_metadata(self) -> dict[str, Any]:
        return self._controller.metadata()

    def get_task_variant(self) -> dict[str, Any] | None:
        variant = self._controller.variant
        return None if variant is None else variant.as_dict()


parse_spec = parse_perturbation_spec


def apply_perturbation(value: Any, kind: str, severity: int = 3, seed: int = 0, **kwargs: Any) -> Any:
    """Dispatch a perturbation for small standalone experiments."""
    modality = modality_for(kind)
    if modality == "vision" and isinstance(value, np.ndarray):
        return apply_image_perturbation(value, kind, severity, seed, **kwargs)
    if modality == "language":
        return perturb_language(str(value), kind, severity, seed, parameters=kwargs.get("parameters"))
    return value
