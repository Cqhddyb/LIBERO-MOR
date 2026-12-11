"""Multimodal LIBERO task variants and deployment failure modes.

The module is independent from a particular VLA implementation. A schedule is
sampled once per episode, then converted into a serializable ``TaskVariant``.
Scene and state variants are applied before MuJoCo produces observations;
language and actuator variants modify the task / command path; only failures
that genuinely belong to the camera sensor chain are applied at the render
boundary. This keeps the original LIBERO success checker unchanged while
avoiding a separate evaluation script for every corruption.

All severities are integers in [1, 5] (weak to strong).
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


MODALITY_PERTURBATIONS: dict[str, tuple[str, ...]] = {
    "vision": (
        "gaussian_noise", "motion_blur", "defocus_blur", "compression",
        "brightness", "shadow", "splash", "occlusion", "camera_shake",
        "camera_pose_shift",
    ),
    "language": ("paraphrase", "ambiguous_instruction", "distractor_instruction", "typo"),
    "proprioception": ("joint_state_noise", "eef_pose_noise", "missing_proprioception"),
    "action": ("action_execution_noise", "action_delay", "action_dropout"),
    "environment": ("object_dynamics", "distractor_object"),
}
ALL_PERTURBATIONS = tuple(p for ps in MODALITY_PERTURBATIONS.values() for p in ps)
# The implementation level is part of the protocol.  ``scene`` and ``state``
# perturbations are applied before MuJoCo produces the next observation;
# ``sensor`` perturbations model failures in the camera pipeline itself.
PERTURBATION_LEVELS: dict[str, str] = {
    "gaussian_noise": "sensor",
    "motion_blur": "sensor",
    "defocus_blur": "sensor",
    "compression": "sensor",
    "brightness": "scene",
    "shadow": "scene",
    "splash": "sensor",
    "occlusion": "sensor",
    "camera_shake": "scene",
    "camera_pose_shift": "scene",
    "paraphrase": "task",
    "ambiguous_instruction": "task",
    "distractor_instruction": "task",
    "typo": "task",
    "joint_state_noise": "state",
    "eef_pose_noise": "state",
    "missing_proprioception": "sensor",
    "action_execution_noise": "actuator",
    "action_delay": "actuator",
    "action_dropout": "actuator",
    "object_dynamics": "scene",
    "distractor_object": "scene",
}
# Canonical severity values are part of the benchmark protocol and are
# exported so papers / external evaluators can report exactly what was used.
SEVERITY_LEVELS: dict[str, tuple[Any, ...]] = {
    "gaussian_noise": (.01, .03, .05, .08, .12),
    "motion_blur": (3, 5, 9, 15, 23),
    "defocus_blur": (.5, 1.0, 1.7, 2.6, 4.0),
    "compression": (90, 70, 50, 30, 10),
    "brightness": (.10, .25, .40, .60, .75),  # absolute deviation from nominal
    "shadow": (.10, .20, .30, .40, .50),
    "occlusion": (.10, .20, .30, .40, .50),
    "camera_shake": (1, 2, 4, 7, 12),
    "camera_pose_shift": (.01, .02, .03, .05, .08),
    "joint_state_noise": (.005, .015, .03, .06, .10),
    "eef_pose_noise": (.001, .003, .005, .01, .02),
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
    "occlude": "occlusion", "cam_shake": "camera_shake", "camera_shift": "camera_pose_shift",
    "joint_noise": "joint_state_noise", "eef_noise": "eef_pose_noise", "eef_pose": "eef_pose_noise",
    "missing_state": "missing_proprioception", "exec_noise": "action_execution_noise",
    "delay": "action_delay", "dropout": "action_dropout", "dynamics": "object_dynamics",
    "distractor": "distractor_object", "asr_noise": "typo", "typo_asr": "typo",
    "spot": "occlusion", "stain": "occlusion", "fog": "defocus_blur", "frame_drop": "action_dropout",
}


def stable_seed(*parts: object) -> int:
    """Stable 32-bit seed (unlike Python's hash, this is cross-process)."""
    raw = "|".join(str(p) for p in parts).encode("utf-8")
    return int(zlib.crc32(raw) & 0xFFFFFFFF)


def _severity(value: Any, default: int = 3) -> int:
    try:
        return int(np.clip(int(value), 1, 5))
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
    """Parse compact text such as 'gaussian_noise:3,action_delay:2'."""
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
                    out.append({"kind": canonical_kind(str(kind)), "severity": _severity(item.get("severity", 3))})
        return out
    out: list[dict[str, Any]] = []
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
        out = {"episode": self.episode, "kind": self.kind, "severity": self.severity,
               "seed": self.seed, "modality": self.modality,
               "implementation_level": PERTURBATION_LEVELS.get(self.kind, "none")}
        if self.parameters:
            out["parameters"] = copy.deepcopy(dict(self.parameters))
        if self.variant_id:
            out["variant_id"] = self.variant_id
        if self.severity_label:
            out["severity_label"] = self.severity_label
        return out


class PerturbationSchedule:
    """Deterministic episode schedule."""

    def __init__(self, entries: Sequence[Mapping[str, Any]] | None = None, seed: int = 0,
                 *, num_episodes: int | None = None,
                 perturbations: Sequence[str] | None = None,
                 include_clean: bool = True):
        self.seed = int(seed)
        if entries is None:
            n = int(num_episodes or 0)
            kinds = [canonical_kind(k) for k in (perturbations or ALL_PERTURBATIONS)]
            if not kinds:
                kinds = list(ALL_PERTURBATIONS)
            rng = np.random.default_rng(self.seed)
            # Draw shuffled *condition cycles*, not iid samples.  A complete
            # cycle contains every (perturbation, severity) pair once and, if
            # requested, one clean episode.  Repeating clean in every cycle is
            # important for large manifests: a 2,500-episode evaluation must
            # not estimate its clean baseline from a single rollout.
            conditions = [(kind, severity) for kind in kinds for severity in range(1, 6)]
            if include_clean:
                conditions.append(("none", 0))
            pair_pool: list[tuple[str, int]] = []
            cycle = 0
            while len(pair_pool) < n:
                pairs = list(conditions)
                if include_clean and cycle == 0:
                    # Preserve the convenient historical invariant that
                    # episode zero is clean while shuffling the rest.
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
                generated.append(ScheduleEntry(i, kind, sev,
                                               stable_seed(self.seed, "episode", i, kind, sev),
                                               modality_for(kind)))
            self.entries = generated
        else:
            generated = []
            for i, item in enumerate(entries):
                nested = item.get("perturbation", {})
                nested_kind = nested.get("type", "none") if isinstance(nested, Mapping) else nested
                kind = canonical_kind(item.get("kind", nested_kind))
                sev = 0 if kind == "none" else _severity(item.get("severity", 3))
                ep = int(item.get("episode", i))
                generated.append(ScheduleEntry(ep, kind, sev,
                                               int(item.get("seed", stable_seed(self.seed, "episode", ep, kind, sev))),
                                               modality_for(kind),
                                               copy.deepcopy(dict(item.get("parameters", {}))),
                                               str(item.get("variant_id", "")),
                                               str(item.get("severity_label", ""))))
            self.entries = generated
        self._by_episode = {e.episode: e for e in self.entries}

    @classmethod
    def from_json(cls, path_or_text: str | os.PathLike[str]) -> "PerturbationSchedule":
        text = str(path_or_text)
        # Avoid Path.exists on an inline JSON string (which can exceed the
        # filesystem's maximum filename length).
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
    """A deterministic perturbation variant derived from one LIBERO task.

    This is deliberately data-only so manifests can be generated without
    importing MuJoCo.  The simulator consumes ``scene``, ``state``, and
    ``actuator`` parameters through :class:`MultimodalPerturbationController`,
    while a model-facing camera sensor consumes ``sensor`` parameters.  The
    original BDDL goal and success checker are never changed.
    """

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
        }


def _variant_parameters(kind: str, severity: int, seed: int,
                        parameters: Mapping[str, Any] | None = None) -> tuple[dict[str, Any], ...]:
    """Return deterministic simulator / sensor parameters for one condition."""
    kind = canonical_kind(kind)
    sev = _severity(severity)
    rng = np.random.default_rng(stable_seed(seed, "variant", kind, sev))
    params = dict(parameters or {})
    scene: dict[str, Any] = {}
    state: dict[str, Any] = {}
    sensor: dict[str, Any] = {}
    actuator: dict[str, Any] = {}
    if kind == "brightness":
        delta = float(params.get("light_intensity_delta", [.10, .25, .40, .60, .75][sev - 1]))
        scene = {"light_intensity_factor": float(1.0 + delta if rng.random() < .5 else 1.0 - delta)}
    elif kind == "shadow":
        scene = {
            "light_intensity_factor": float(params.get("light_intensity_factor", [.90, .78, .64, .48, .34][sev - 1])),
            "ambient_intensity_factor": float(params.get("ambient_intensity_factor", [.95, .88, .78, .64, .50][sev - 1])),
            "light_direction_jitter_deg": float(params.get("light_direction_jitter_deg", [3, 7, 12, 20, 30][sev - 1])),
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
    elif kind == "joint_state_noise":
        state = {"joint_position_std_rad": float(params.get("joint_position_std_rad", [.005, .015, .03, .06, .10][sev - 1]))}
    elif kind == "eef_pose_noise":
        state = {
            "eef_position_std_m": float(params.get("position_std_m", [.001, .003, .005, .01, .02][sev - 1])),
            "eef_rotation_deg": float(params.get("rotation_std_deg", [1, 3, 5, 10, 15][sev - 1])),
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
    episode = int(entry.get("episode", 0))
    seed = int(entry.get("seed", stable_seed(entry.get("seed", 0), "variant", episode, kind, sev)))
    parameters = copy.deepcopy(dict(entry.get("parameters", {})))
    language = str(base_language)
    if modality_for(kind) == "language":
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
        source_bddl=str(source_bddl), variant_id=variant_id, episode=episode,
        kind=kind, severity=sev, seed=seed, modality=modality_for(kind),
        language_instruction=language,
        implementation_level=PERTURBATION_LEVELS.get(kind, "none"),
        protocol_parameters=parameters,
        scene=scene, state=state, sensor=sensor, actuator=actuator,
    )


def materialize_bddl_variant(source_path: str | os.PathLike[str], variant: TaskVariant,
                            output_dir: str | os.PathLike[str]) -> Path:
    """Write a language variant BDDL while preserving the original goal.

    Most simulator changes are applied to the compiled model because this is
    cheaper and lets many episodes share one task scene.  Language is part of
    the task definition, so this helper optionally materializes the exact BDDL
    artifact for dataset export and auditability.
    """
    source = Path(source_path)
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"{source.stem}__variant_{variant.variant_id}.bddl"
    text = source.read_text(encoding="utf-8")
    if variant.language_instruction and variant.kind != "none":
        replacement = "(:language " + variant.language_instruction.replace("\n", " ").strip() + ")"
        text, count = re.subn(r"\(:language\s+[^\n\)]*\)", replacement, text, count=1)
        if count != 1:
            raise ValueError(f"could not locate (:language ...) in {source}")
    target.write_text(text, encoding="utf-8")
    return target


def generate_schedule(num_episodes: int, seed: int = 0, perturbations: Sequence[str] | None = None,
                      include_clean: bool = True) -> PerturbationSchedule:
    return PerturbationSchedule(seed=seed, num_episodes=int(num_episodes),
                                perturbations=perturbations, include_clean=include_clean)


# ---------------------------------------------------------------------------
# Image perturbations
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


def _gaussian_noise(image: np.ndarray, severity: int, rng: np.random.Generator,
                    parameters: Mapping[str, Any] | None = None) -> np.ndarray:
    arr, was_float = _as_uint8(image)
    params = dict(parameters or {})
    sigma = float(params.get("sigma_normalized", [0.01, 0.03, 0.05, 0.08, 0.12][_severity(severity) - 1])) * 255.0
    mean = float(params.get("mean_normalized", 0.0)) * 255.0
    return _restore_dtype(arr.astype(np.float32) + rng.normal(mean, sigma, arr.shape), was_float, np.asarray(image).dtype)


def _gaussian_blur(image: np.ndarray, sigma: float) -> np.ndarray:
    arr, was_float = _as_uint8(image)
    try:
        import cv2
        out = cv2.GaussianBlur(arr, (0, 0), sigmaX=float(sigma), sigmaY=float(sigma), borderType=cv2.BORDER_REFLECT)
    except Exception:
        from PIL import Image, ImageFilter
        out = np.asarray(Image.fromarray(arr).filter(ImageFilter.GaussianBlur(float(sigma))))
    return _restore_dtype(out, was_float, np.asarray(image).dtype)


def _motion_blur_image(image: np.ndarray, severity: int, rng: np.random.Generator,
                       parameters: Mapping[str, Any] | None = None) -> np.ndarray:
    arr, was_float = _as_uint8(image)
    params = dict(parameters or {})
    length = int(params.get("kernel_size_px", [3, 5, 9, 15, 23][_severity(severity) - 1]))
    length = max(1, length + (1 - length % 2))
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


def _jpeg(image: np.ndarray, severity: int,
          parameters: Mapping[str, Any] | None = None) -> np.ndarray:
    arr, was_float = _as_uint8(image)
    quality = int(dict(parameters or {}).get("quality", [90, 70, 50, 30, 10][_severity(severity) - 1]))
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
    area = max(1.0, float(h * w * fraction))
    aspect = float(rng.uniform(.6, 1.8))
    hh, ww = min(h * .95, math.sqrt(area / aspect)), min(w * .95, math.sqrt(area * aspect))
    cx, cy = float(rng.uniform(.1*w, .9*w)), float(rng.uniform(.1*h, .9*h))
    ang = float(rng.uniform(-math.pi, math.pi))
    c, s = math.cos(ang), math.sin(ang)
    corners = np.array([[-ww/2,-hh/2],[ww/2,-hh/2],[ww/2,hh/2],[-ww/2,hh/2]], np.float32)
    corners = corners @ np.array([[c, s],[-s, c]], np.float32).T + np.array([cx, cy], np.float32)
    try:
        import cv2
        m = np.zeros((h, w), np.uint8)
        cv2.fillPoly(m, [np.round(corners).astype(np.int32)], 1)
        return m.astype(bool)
    except Exception:
        yy, xx = np.mgrid[0:h, 0:w]
        x, y = c*(xx-cx) + s*(yy-cy), -s*(xx-cx) + c*(yy-cy)
        return (np.abs(x) <= ww/2) & (np.abs(y) <= hh/2)


def _shadow(image: np.ndarray, severity: int, rng: np.random.Generator) -> np.ndarray:
    arr, was_float = _as_uint8(image)
    sev = _severity(severity)
    mask = _polygon_mask(arr.shape[0], arr.shape[1], [.10, .20, .30, .40, .50][sev-1], rng).astype(np.float32)
    darkness = [.12, .22, .34, .48, .62][sev-1]
    try:
        import cv2
        mask = cv2.GaussianBlur(mask, (0, 0), sigmaX=max(1.0, arr.shape[0] / 80.0))
    except Exception:
        pass
    return _restore_dtype(arr.astype(np.float32) * (1.0 - darkness * mask[..., None]), was_float, np.asarray(image).dtype)


def _occlusion(image: np.ndarray, severity: int, rng: np.random.Generator) -> np.ndarray:
    arr, was_float = _as_uint8(image)
    mask = _polygon_mask(arr.shape[0], arr.shape[1], [.10,.20,.30,.40,.50][_severity(severity)-1], rng)
    out = arr.copy()
    out[mask] = np.asarray(rng.uniform(0, 30, (1, 1, 3)), np.uint8)
    return _restore_dtype(out, was_float, np.asarray(image).dtype)


def _camera_shake(image: np.ndarray, severity: int, rng: np.random.Generator) -> np.ndarray:
    arr, was_float = _as_uint8(image)
    px = [1, 2, 4, 7, 12][_severity(severity)-1]
    dx, dy, deg = rng.uniform(-px, px), rng.uniform(-px, px), rng.uniform(-px, px) * .7
    try:
        import cv2
        h, w = arr.shape[:2]
        M = cv2.getRotationMatrix2D((w/2, h/2), float(deg), 1.0)
        M[:, 2] += [dx, dy]
        out = cv2.warpAffine(arr, M, (w, h), borderMode=cv2.BORDER_REFLECT)
    except Exception:
        out = arr
    return _restore_dtype(out, was_float, np.asarray(image).dtype)


def _brightness(image: np.ndarray, severity: int, rng: np.random.Generator) -> np.ndarray:
    arr, was_float = _as_uint8(image)
    delta = [.10, .25, .40, .60, .75][_severity(severity)-1]
    factor = 1.0 + delta if rng.random() < .5 else 1.0 - delta
    return _restore_dtype(arr.astype(np.float32) * factor, was_float, np.asarray(image).dtype)


def apply_image_perturbation(image: np.ndarray, kind: str, severity: int, seed: int,
                             *, frame_index: int = 0, cache: MutableMapping | None = None,
                             view_key: str = "", parameters: Mapping[str, Any] | None = None) -> np.ndarray:
    """Apply one vision perturbation to an RGB image."""
    kind = canonical_kind(kind)
    params = dict(parameters or {})
    rng = np.random.default_rng(stable_seed(seed, kind, view_key, frame_index))
    stable_rng = np.random.default_rng(stable_seed(seed, kind, view_key, "episode"))
    if kind == "gaussian_noise":
        return _gaussian_noise(image, severity, rng, params)
    if kind == "motion_blur":
        return _motion_blur_image(image, severity, rng, params)
    if kind == "defocus_blur":
        sigma = float(params.get("gaussian_sigma_px", [.5, 1.0, 1.7, 2.6, 4.0][_severity(severity)-1]))
        return _gaussian_blur(image, sigma)
    if kind == "compression":
        return _jpeg(image, severity, params)
    if kind == "brightness":
        return _brightness(image, severity, stable_rng)
    if kind == "shadow":
        return _shadow(image, severity, stable_rng)
    if kind == "occlusion":
        fraction = float(params.get("target_coverage_fraction", [.10,.20,.30,.40,.50][_severity(severity)-1]))
        key = ("occlusion", view_key, tuple(np.asarray(image).shape[:2]), fraction)
        if cache is not None and key in cache:
            mask = cache[key]
            arr, was_float = _as_uint8(image)
            arr = arr.copy(); arr[mask] = 20
            return _restore_dtype(arr, was_float, np.asarray(image).dtype)
        mask = _polygon_mask(image.shape[0], image.shape[1], fraction, stable_rng)
        if cache is not None:
            cache[key] = mask
        arr, was_float = _as_uint8(image)
        arr = arr.copy(); arr[mask] = 20
        return _restore_dtype(arr, was_float, np.asarray(image).dtype)
    if kind == "camera_shake":
        return _camera_shake(image, severity, rng)
    if kind == "splash":
        try:
            from .image_degradation import _lens_splash
            coverage = float(params.get("target_coverage_fraction", 0.0))
            splash_level = min(range(1, 6), key=lambda level: abs([.05, .10, .17, .27, .36][level - 1] - coverage)) if coverage else severity
            return _lens_splash(image, splash_level, f"multimodal:{view_key}")
        except Exception:
            return _occlusion(image, severity, rng)
    return image


# ---------------------------------------------------------------------------
# Language, state, action and physical perturbations
# ---------------------------------------------------------------------------

_SYNONYMS = {
    "pick up": "grasp", "grab": "pick up", "put": "place", "move": "relocate",
    "cube": "block", "mug": "cup", "bowl": "dish", "plate": "dish",
        "drawer": "compartment", "open": "pull open", "close": "shut",
}


def perturb_language(text: str, kind: str, severity: int, seed: int,
                     *, parameters: Mapping[str, Any] | None = None) -> str:
    """Deterministic language perturbation preserving the original task text."""
    original = str(text)
    kind = canonical_kind(kind)
    params = dict(parameters or {})
    rng = np.random.default_rng(stable_seed(seed, "language", kind))
    if kind == "paraphrase":
        out = original
        replace_p = float(params.get("synonym_replacement_probability", [.20, .35, .50, .70, .85][_severity(severity) - 1]))
        for src, dst in _SYNONYMS.items():
            if rng.random() < replace_p:
                out = re.sub(rf"\b{re.escape(src)}\b", dst, out, flags=re.IGNORECASE)
        prefixes = ["Please", "Could you", "Your task is to", "Kindly"]
        prefix = prefixes[int(rng.integers(0, len(prefixes)))]
        return (prefix + " " + out.lstrip(' \"')).strip()
    if kind == "ambiguous_instruction":
        words = original.strip(' \"').split()
        attrs = {"red","blue","green","yellow","black","white","orange","pink","brown","left","right","front","back","top","bottom","next","between","inside","on","to"}
        remove_p = float(params.get("attribute_removal_probability", [.25, .40, .60, .78, .92][_severity(severity) - 1]))
        kept = [w for w in words if w.lower().strip(',.') not in attrs or rng.random() > remove_p]
        shortened = " ".join(kept[: max(2, len(kept)//2)])
        if re.search(r"\b(put|place|move|pick|grab)\b", original, flags=re.IGNORECASE):
            return shortened + " and put it there"
        return shortened
    if kind == "distractor_instruction":
        distractors = ["Then straighten the table", "and ignore any other objects", "while keeping the workspace tidy", "and check the nearby item"]
        n = int(params.get("num_distractor_clauses", [1, 1, 2, 2, 3][_severity(severity) - 1]))
        return original.rstrip(' .\"') + " " + " ".join(distractors[:n]) + "."
    if kind == "typo":
        chars = list(original)
        p = float(params.get("character_corruption_probability", [.03, .06, .10, .16, .24][_severity(severity)-1]))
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


def _is_key(key: str, terms: Iterable[str]) -> bool:
    key = key.lower()
    return any(t in key for t in terms)


def _quat_mul(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    aw, ax, ay, az = [float(x) for x in a]
    bw, bx, by, bz = [float(x) for x in b]
    return np.array([aw*bw-ax*bx-ay*by-az*bz, aw*bx+ax*bw+ay*bz-az*by,
                     aw*by-ax*bz+ay*bw+az*bx, aw*bz+ax*by-ay*bx+az*bw], np.float64)


def _axis_angle_quat(axis: np.ndarray, angle: float) -> np.ndarray:
    axis = np.asarray(axis, np.float64)
    axis /= max(np.linalg.norm(axis), 1e-8)
    return np.r_[math.cos(angle/2), axis * math.sin(angle/2)]


class MultimodalPerturbationController:
    """Stateful adapter attached to a LIBERO ControlEnv instance."""

    def __init__(self, host: Any, spec: Any = None, *, schedule: Any = None,
                 seed: int | None = None, episode_index: int = 0):
        self.host = host
        self.seed = int(seed if seed is not None else os.getenv("LIBERO_MULTIMODAL_SEED", "0"))
        self.episode_index = int(episode_index)
        self.static_ops = parse_perturbation_spec(spec) if spec is not None else parse_perturbation_spec(os.getenv("LIBERO_MULTIMODAL_PERTURBATION", ""))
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
        self.previous_obs: dict[str, np.ndarray] = {}
        self.action_queue: list[np.ndarray] = []
        self.stats: dict[str, Any] = {}
        self._image_cache: dict[Any, Any] = {}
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
        self._base_language = str(getattr(host, "language_instruction", ""))
        self.begin_episode(self.episode_index)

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
            self.ops = [] if entry.get("kind", "none") == "none" else [{"kind": canonical_kind(entry["kind"]), "severity": _severity(entry.get("severity", 3))}]
        self.episode_seed = int(entry.get("seed", stable_seed(self.seed, self.episode_index)))
        self.variant = generate_task_variant(
            str(getattr(self.host, "bddl_file_name", "")),
            self._base_language,
            {**entry, "episode": self.episode_index},
        )
        self.step_index = 0
        self._state_applied_for_episode = False
        self.previous_obs = {}
        self.action_queue = []
        self._image_cache = {}
        self.stats = {"episode": self.episode_index, "seed": self.episode_seed,
                      "perturbations": copy.deepcopy(self.ops), "action_dropout": 0,
                      "action_delay": 0, "steps": 0,
                      "modality": modality_for(self.ops[0]["kind"]) if self.ops else "clean",
                      "application": {
                          "scene": False, "state": False, "task": False,
                          "sensor": False, "actuator": False,
                      }}
        if any(op["kind"] == "splash" for op in self.ops):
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
        """Discard reset-only temporal state before restoring a saved state.

        LIBERO must reset the environment before ``set_init_state``. The
        observation produced by that reset is not shown to the policy, so it
        must not consume sensor frame zero or seed action/proprio history.
        Scene and task variants remain active on the compiled model.
        """
        self.step_index = 0
        self.previous_obs = {}
        self.action_queue = []
        self._image_cache = {}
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
            field = f"_original_{attr}"
            original = getattr(self, field)
            if original is None:
                setattr(self, field, np.array(current, copy=True))
            else:
                current[:] = original

    def _apply_state_variant(self) -> None:
        """Perturb MuJoCo robot state before observations are generated."""
        if self._state_applied_for_episode or self.variant is None:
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
        if eef_std > 0:
            # Convert a Cartesian deployment error into a conservative arm
            # joint disturbance; the disturbance is applied to qpos/qvel.
            joint_std = max(joint_std, eef_std / 0.15)
        if eef_rot > 0:
            joint_std = max(joint_std, eef_rot / 3.0)
        if joint_std > 0:
            data.qpos[qpos_idx] += rng.normal(0.0, joint_std, qpos_idx.shape)
            if qvel_idx:
                data.qvel[np.asarray(qvel_idx, dtype=np.int64)] += rng.normal(0.0, joint_std, len(qvel_idx))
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
        rng = np.random.default_rng(stable_seed(self.episode_seed, "physics"))
        scene = dict(self.variant.scene) if self.variant is not None else {}
        wrapped = getattr(self.host, "env", self.host)
        pool_names = list(getattr(wrapped, "benchmark_distractor_names", []))
        pool_qpos: dict[str, np.ndarray] = {}
        # A compiled pool is hidden by default; only the scheduled level is
        # made visible below. This keeps non-distractor episodes identical to
        # the original LIBERO scene.
        if pool_names and hasattr(sim, "data"):
            for name in pool_names:
                obj = getattr(wrapped, "objects_dict", {}).get(name)
                if obj is None or not getattr(obj, "joints", None):
                    continue
                try:
                    qpos = np.array(sim.data.get_joint_qpos(obj.joints[-1]), copy=True)
                    pool_qpos[name] = qpos.copy()
                    qpos[:3] = [0.0, 0.0, -1.0]
                    sim.data.set_joint_qpos(obj.joints[-1], qpos)
                except Exception:
                    pass
        for op in self.ops:
            kind, sev = op["kind"], _severity(op["severity"])
            applied = False
            if kind == "object_dynamics":
                mass_factor = float(scene.get("mass_factor", 1.0))
                friction_factor = float(scene.get("friction_factor", 1.0))
                body_ids = []
                wrapped = getattr(self.host, "env", self.host)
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
                # The domain optionally compiles a pool of simple physical
                # distractors. Hide the unused part below the table so the
                # episode contains exactly the requested clutter level.
                names = list(getattr(wrapped, "benchmark_distractor_names", []))
                if names:
                    rng_d = np.random.default_rng(stable_seed(self.episode_seed, "distractor_visibility"))
                    rng_d.shuffle(names)
                n = min(len(names), int(scene.get("num_objects", [1, 1, 2, 3, 5][sev - 1])))
                chosen = set(names[:n])
                for name in names:
                    obj = getattr(wrapped, "objects_dict", {}).get(name)
                    if obj is None or not getattr(obj, "joints", None):
                        continue
                    try:
                        qpos = pool_qpos.get(name, np.array(sim.data.get_joint_qpos(obj.joints[-1]), copy=True)).copy()
                        if name not in chosen:
                            qpos[:3] = [0.0, 0.0, -1.0]
                        sim.data.set_joint_qpos(obj.joints[-1], qpos)
                        applied = True
                    except Exception:
                        continue
            elif kind == "camera_pose_shift" and hasattr(model, "cam_pos"):
                max_dist = float(scene.get(
                    "camera_translation_max_m",
                    2.0 * float(scene.get("camera_translation_std_m", [.005, .01, .015, .025, .04][sev-1])),
                ))
                degrees = float(scene.get("camera_rotation_deg", [2, 5, 8, 12, 18][sev-1]))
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
                # A deployment camera shake is represented as an extrinsic
                # perturbation in the rendered scene, not a 2-D image warp.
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
            elif kind in ("brightness", "shadow"):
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
                if kind == "shadow" and hasattr(model, "light_dir"):
                    max_angle = math.radians(float(scene.get("light_direction_jitter_deg", 0.0)))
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

    def process_action(self, action: Any) -> Any:
        arr = np.asarray(action)
        out = arr.copy()
        actuator = dict(self.variant.actuator) if self.variant is not None else {}
        for op in self.ops:
            kind, sev = op["kind"], _severity(op["severity"])
            rng = np.random.default_rng(stable_seed(self.episode_seed, "action", self.step_index, kind))
            if kind == "action_execution_noise":
                std = float(actuator.get("action_std", [.01, .03, .05, .10, .20][sev-1]))
                out = out + rng.normal(0.0, std, out.shape).astype(out.dtype, copy=False)
                self.stats["application"]["actuator"] = True
            elif kind == "action_delay":
                delay_steps = int(actuator.get("delay_steps", sev))
                self.action_queue.append(out.copy())
                if len(self.action_queue) <= delay_steps:
                    out = np.zeros_like(out)
                else:
                    out = self.action_queue.pop(0)
                self.stats["action_delay"] = delay_steps
                self.stats["application"]["actuator"] = True
            elif kind == "action_dropout":
                drop_p = float(actuator.get("drop_probability", [.05, .10, .20, .30, .40][sev-1]))
                if rng.random() < drop_p:
                    out = np.zeros_like(out)
                    self.stats["action_dropout"] += 1
                self.stats["application"]["actuator"] = True
        # Controllers in LIBERO expect normalized action ranges. Execution
        # noise should cause saturation, not an unrelated simulator exception.
        if np.issubdtype(out.dtype, np.number):
            out = np.clip(out, -1.0, 1.0)
        return out

    def process_observation(self, obs: Any) -> Any:
        if not isinstance(obs, MutableMapping):
            return obs
        for op in self.ops:
            kind, sev = op["kind"], _severity(op["severity"])
            if modality_for(kind) == "vision" and PERTURBATION_LEVELS.get(kind) == "sensor":
                parameters = dict(op.get("parameters", {}))
                for key, value in list(obs.items()):
                    if isinstance(value, np.ndarray) and value.ndim == 3 and value.shape[-1] >= 3 and (key.endswith("_image") or key == "render"):
                        obs[key] = apply_image_perturbation(value, kind, sev, self.episode_seed,
                                                            frame_index=self.step_index, cache=self._image_cache,
                                                            view_key=key, parameters=parameters)
                        self.stats["application"]["sensor"] = True
            elif modality_for(kind) == "proprioception" and PERTURBATION_LEVELS.get(kind) == "sensor":
                rng = np.random.default_rng(stable_seed(self.episode_seed, "proprio", self.step_index, kind))
                for key, value in list(obs.items()):
                    if not isinstance(value, np.ndarray) or not np.issubdtype(value.dtype, np.number):
                        continue
                    if kind == "joint_state_noise" and _is_key(key, ("joint_pos", "joint_vel", "joint_state")):
                        obs[key] = value + rng.normal(0, [.005, .015, .03, .06, .10][sev-1], value.shape).astype(value.dtype)
                    elif kind == "eef_pose_noise" and "eef_pos" in key.lower():
                        obs[key] = value + rng.normal(0, [.001, .003, .005, .01, .02][sev-1], value.shape).astype(value.dtype)
                    elif kind == "eef_pose_noise" and "eef_quat" in key.lower():
                        angle = math.radians([1, 3, 5, 10, 15][sev - 1])
                        noisy = value.astype(np.float64) + rng.normal(0, math.sin(angle / 2.0), value.shape)
                        norm = np.linalg.norm(noisy, axis=-1, keepdims=True) if noisy.ndim > 0 else np.linalg.norm(noisy)
                        obs[key] = (noisy / np.maximum(norm, 1e-8)).astype(value.dtype)
                    elif kind == "missing_proprioception" and (_is_key(key, ("joint", "eef", "gripper")) or key == "robot0_proprio"):
                        self.stats["application"]["sensor"] = True
                        drop_p = float((self.variant.sensor if self.variant is not None else {}).get(
                            "missing_probability", [.05, .10, .25, .50, 1.0][sev - 1]
                        ))
                        if rng.random() < drop_p:
                            replacement = str((self.variant.sensor if self.variant is not None else {}).get(
                                "replacement", "previous_value" if sev <= 2 else "zero"
                            ))
                            if replacement == "previous_value" and key in self.previous_obs:
                                obs[key] = np.array(self.previous_obs[key], copy=True)
                            else:
                                obs[key] = np.zeros_like(value)
            elif kind == "distractor_object":
                wrapped = getattr(self.host, "env", self.host)
                if getattr(wrapped, "benchmark_distractor_names", []):
                    continue
                for key, value in list(obs.items()):
                    if isinstance(value, np.ndarray) and value.ndim == 3 and value.shape[-1] >= 3 and (key.endswith("_image") or key == "render"):
                        obs[key] = self._draw_distractors(value, sev, key)
        # Keep the perturbed instruction available to generic VLA clients
        # without forcing them to reach through a vector-env wrapper.
        if any(modality_for(op["kind"]) == "language" for op in self.ops):
            obs["language_instruction"] = str(getattr(self.host, "language_instruction", self._base_language))
        self.previous_obs = {k: np.array(v, copy=True) for k, v in obs.items() if isinstance(v, np.ndarray)}
        self.step_index += 1
        self.stats["steps"] = self.step_index
        return obs

    def _draw_distractors(self, image: np.ndarray, severity: int, key: str) -> np.ndarray:
        arr, was_float = _as_uint8(image)
        scene = dict(self.variant.scene) if self.variant is not None else {}
        n = int(scene.get("num_objects", [1, 1, 2, 3, 5][_severity(severity)-1]))
        rng = np.random.default_rng(stable_seed(self.episode_seed, "distractor", key))
        try:
            import cv2
            h, w = arr.shape[:2]
            out = arr.copy()
            for _ in range(n):
                cx, cy = int(rng.uniform(.1*w,.9*w)), int(rng.uniform(.1*h,.9*h))
                r = int(rng.uniform(.025,.07) * min(h,w))
                color = tuple(int(x) for x in rng.integers(30, 230, 3))
                cv2.circle(out, (cx, cy), max(2,r), color, -1)
                cv2.circle(out, (cx, cy), max(2,r), (20,20,20), 1)
        except Exception:
            out = arr
        return _restore_dtype(out, was_float, np.asarray(image).dtype)

    def metadata(self) -> dict[str, Any]:
        out = copy.deepcopy(self.stats)
        if self.variant is not None:
            out["variant_id"] = self.variant.variant_id
            out["implementation_level"] = self.variant.implementation_level
            out["variant"] = self.variant.as_dict()
        return out


class MultimodalPerturbationWrapper:
    """Gym-style wrapper for environments other than ``ControlEnv``.

    ``ControlEnv`` already owns an instance of the controller; this class is
    provided for robosuite/Gym users who construct an environment directly.
    It follows both the four-value and five-value Gym step conventions.
    """

    def __init__(self, env: Any, spec: Any = None, *, schedule: Any = None,
                 seed: int | None = None):
        self.env = env
        self._episode = -1
        self._controller = MultimodalPerturbationController(self, spec=spec, schedule=schedule, seed=seed, episode_index=-1)

    def __getattr__(self, name: str) -> Any:
        return getattr(self.env, name)

    @property
    def language_instruction(self) -> str:
        return getattr(self, "_language_instruction", getattr(self.env, "language_instruction", ""))

    @language_instruction.setter
    def language_instruction(self, value: str) -> None:
        self._language_instruction = value

    def reset(self, *args: Any, **kwargs: Any) -> Any:
        out = self.env.reset(*args, **kwargs)
        self._episode += 1
        self._controller.begin_episode(self._episode)
        if isinstance(out, tuple) and len(out) == 2 and isinstance(out[0], Mapping):
            return self._controller.process_observation(out[0]), out[1]
        return self._controller.process_observation(out)

    def step(self, action: Any) -> Any:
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


# Backwards-friendly short names for downstream benchmark scripts.
parse_spec = parse_perturbation_spec


def apply_perturbation(value: Any, kind: str, severity: int = 3, seed: int = 0, **kwargs: Any) -> Any:
    """Dispatch a perturbation for small standalone experiments."""
    modality = modality_for(kind)
    if modality == "vision" and isinstance(value, np.ndarray):
        return apply_image_perturbation(value, kind, severity, seed, **kwargs)
    if modality == "language":
        return perturb_language(str(value), kind, severity, seed)
    return value
