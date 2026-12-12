"""Stage 3A zero-training controls (3A-1 ~ 3A-4) compatible with LIBERO-MOR VLAAdapter.

Implements every micro-control specified in ``LAYER3_ATTRIBUTION_SPEC.md`` Sec. 3:
- 3A-1: ``distractor_instruction`` 5-way micro-control (``punct_only`` reproducing the
        verified v1 ``.?`` bug, ``distractor_normalized``, ``length_matched_filler`` +
        tokenizer truncation audit, ``prefix_vs_suffix``, and ``off_topic_chatter`` vs
        ``conflicting_in_scene_goal``).
- 3A-2: ``action_delay`` replan-horizon sweep (``{1, 4, 8, native}``) and queue alignment
        (``naive_fifo``, ``drop_stale_head``, ``temporal_ensemble``).
- 3A-3: ``proprio_dropout`` atomic all-key replacement contrast (``clean_hold``, ``zero``,
        ``train_mean``, ``small_noise``) with an immutable ``last_valid_obs`` buffer (fixing
        v1 sticky zeros) plus ``norm_stats`` z-score shock auditing.
- 3A-4: ``occlusion`` view-isolation behavioral control (``agentview_only``, ``wrist_only``,
        ``dual_view``) with deterministic seeded polygon masks and optional BBox hit tracking.
"""

from __future__ import annotations

import copy
import hashlib
import math
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping, Sequence

import numpy as np


# Suite-matched step caps locked in FRAMEWORK_V2_SPEC.md Gate 0.4
TASK_MAX_STEPS: dict[str, int] = {
    "libero_spatial": 220,
    "libero_object": 280,
    "libero_goal": 300,
    "libero_10": 520,
}

# Locked LIBERO render resolution & motion_blur base kernels at 256x256 (FRAMEWORK_V2_SPEC Gate 0.4)
CANONICAL_LIBERO_RENDER_HW: tuple[int, int] = (256, 256)
MOTION_BLUR_K256: dict[int, int] = {0: 0, 1: 5, 2: 9, 3: 15}

# Locked coherent 8-D proprio_sensor_noise sigmas (FRAMEWORK_V2_SPEC Sec. 2.2 & eval-v2 Sec. 1.4)
PROPRIO_SENSOR_NOISE_SIGMAS: dict[int, dict[str, float]] = {
    0: {"joint": 0.0, "eef_pos": 0.0, "eef_quat_rad": 0.0, "gripper": 0.0},
    1: {"joint": 0.01, "eef_pos": 0.005, "eef_quat_rad": 0.015, "gripper": 0.001},
    2: {"joint": 0.03, "eef_pos": 0.015, "eef_quat_rad": 0.045, "gripper": 0.003},
    3: {"joint": 0.06, "eef_pos": 0.030, "eef_quat_rad": 0.090, "gripper": 0.006},
}
GRIPPER_QPOS_CLIP: tuple[float, float] = (0.0, 0.04)


def scale_motion_blur_kernel(k_256: int, height: int, width: int) -> int:
    """Scale ``motion_blur`` kernel across camera resolutions: ``odd(round(k_256 * min(H,W)/256))``.

    Guarantees exact identity ``{5, 9, 15}`` at LIBERO ``256x256`` and matched fractional blur
    extent on RoboTwin 2.0 ``240x320`` (yielding ``{5, 9, 15}``). Returns ``0`` when ``k_256 <= 0``.
    """
    k = int(k_256)
    if k <= 0:
        return 0
    raw = int(round(k * min(int(height), int(width)) / 256.0))
    val = max(3, raw)
    return val if val % 2 == 1 else val + 1

# Verified v1 distractor clauses from Cqhddyb/LIBERO-MOR multimodal_perturbations.py:684
V1_DISTRACTOR_CLAUSES: tuple[str, ...] = (
    "Then straighten the table",
    "and ignore any other objects",
    "while keeping the workspace tidy",
    "and check the nearby item",
)

OFF_TOPIC_CHATTER_POOL: tuple[str, ...] = (
    "The room temperature is comfortable today",
    "the overhead lights were checked this morning",
    "a brief status check was logged earlier",
    "the laboratory schedule remains unchanged",
)

CONFLICTING_IN_SCENE_GOALS: tuple[str, ...] = (
    "Put the mug on the stove",
    "open the middle drawer of the cabinet",
    "place the black bowl inside the basket",
    "turn on the front stove burner",
)

NEUTRAL_FILLER_TOKENS: tuple[str, ...] = (
    "note", "item", "step", "info", "data", "view", "case", "mark",
    "line", "unit", "part", "form", "text", "mode", "list", "code",
)

PROPRIO_KEY_TERMS: tuple[str, ...] = ("joint", "eef", "gripper", "proprio", "state")


def stable_seed(*parts: Any) -> int:
    """Deterministic 32-bit seed matching LIBERO-MOR convention."""
    payload = "|".join(str(p) for p in parts).encode("utf-8")
    digest = hashlib.sha256(payload).digest()
    return int.from_bytes(digest[:4], "little")


def is_proprio_key(key: str) -> bool:
    kl = key.lower()
    if kl.endswith("_image") or kl == "render":
        return False
    return any(term in kl for term in PROPRIO_KEY_TERMS)


def is_agentview_key(key: str) -> bool:
    kl = key.lower()
    return kl.endswith("_image") and ("agentview" in kl or "front" in kl or "third" in kl or "main" in kl)


def is_wrist_key(key: str) -> bool:
    kl = key.lower()
    return kl.endswith("_image") and ("eye_in_hand" in kl or "wrist" in kl or "hand" in kl)


# ---------------------------------------------------------------------------
# 3A-1: Language distractor 5-way micro-control + tokenizer truncation audit
# ---------------------------------------------------------------------------


def audit_token_truncation(
    text: str,
    *,
    tokenizer: Any | None = None,
    tokenizer_max_length: int | None = None,
    prompt_overhead_tokens: int = 0,
) -> dict[str, Any]:
    """Audit exact token count and whether ``tokenizer_max_length`` truncates the instruction."""
    if tokenizer is not None:
        try:
            encoded = tokenizer(text, add_special_tokens=True, truncation=False)
            ids = encoded["input_ids"] if isinstance(encoded, Mapping) else encoded
            token_count = len(ids) + int(prompt_overhead_tokens)
            method = "tokenizer"
        except Exception:
            token_count = len(text.split()) + int(prompt_overhead_tokens)
            method = "whitespace_fallback"
    else:
        # Conservative BPE/WordPiece approximation (~1.3x words) when tokenizer object isn't attached.
        words = text.split()
        token_count = int(math.ceil(len(words) * 1.3)) + int(prompt_overhead_tokens)
        method = "whitespace_approx"

    truncated = (
        bool(token_count > int(tokenizer_max_length))
        if tokenizer_max_length is not None
        else False
    )
    overflow = max(0, token_count - int(tokenizer_max_length)) if tokenizer_max_length else 0
    return {
        "token_count": int(token_count),
        "tokenizer_max_length": int(tokenizer_max_length) if tokenizer_max_length is not None else None,
        "prompt_overhead_tokens": int(prompt_overhead_tokens),
        "truncated": truncated,
        "overflow_tokens": int(overflow),
        "method": method,
    }


def apply_stage3a_language_control(
    original_instruction: str,
    variant: str,
    *,
    severity: int = 1,
    seed: int = 0,
    tokenizer: Any | None = None,
    tokenizer_max_length: int | None = None,
    prompt_overhead_tokens: int = 0,
) -> tuple[str, dict[str, Any]]:
    """Transform an instruction under a Stage 3A-1 micro-control variant.

    Supported variants:
    - ``"clean"``: unmodified baseline.
    - ``"v1_legacy_distractor"``: exact reproduction of v1 bug (``multimodal_perturbations.py:686``,
      appending clauses with trailing ``"."`` creating ``.?`` in OpenVLA-OFT/AVA-VLA templates).
    - ``"punct_only"``: appends only trailing ``"."`` to clean text (zero distractor words).
    - ``"distractor_normalized"``: adds ``n`` distractor clauses with clean separator and NO trailing ``"."``.
    - ``"length_matched_filler"``: appends neutral filler matching exact word count of ``n`` clauses.
    - ``"prefix_distractor"``: prepends ``n`` distractor clauses before the true goal (normalized).
    - ``"suffix_distractor"``: appends ``n`` distractor clauses after the true goal (normalized).
    - ``"off_topic_chatter"``: appends ``n`` off-topic neutral clauses (normalized).
    - ``"conflicting_in_scene_goal"``: appends ``n`` conflicting manipulation goals (normalized).
    """
    orig = str(original_instruction).strip()
    clean_stem = orig.rstrip(' ."')
    sev_idx = max(1, min(3, int(severity)))
    n_clauses = sev_idx  # S1=1, S2=2, S3=3 matching Manifest v2 Table 4
    rng = np.random.default_rng(stable_seed("stage3a_lang", variant, sev_idx, seed))

    def _pick_clauses(pool: Sequence[str], n: int) -> list[str]:
        perm = rng.permutation(len(pool))
        return [str(pool[int(perm[i % len(pool)])]) for i in range(n)]

    if variant == "clean":
        out = orig
        distractor_span = ""
    elif variant == "v1_legacy_distractor":
        clauses = list(V1_DISTRACTOR_CLAUSES[:n_clauses])
        distractor_span = " ".join(clauses)
        out = f"{clean_stem} {distractor_span}."
    elif variant == "punct_only":
        distractor_span = "."
        out = f"{clean_stem}."
    elif variant in {"distractor_normalized", "suffix_distractor"}:
        clauses = _pick_clauses(V1_DISTRACTOR_CLAUSES, n_clauses)
        distractor_span = ", ".join(clauses)
        out = f"{clean_stem}; {distractor_span}"
    elif variant == "prefix_distractor":
        clauses = _pick_clauses(V1_DISTRACTOR_CLAUSES, n_clauses)
        distractor_span = ", ".join(clauses)
        out = f"{distractor_span}; {clean_stem}"
    elif variant == "length_matched_filler":
        ref_words = sum(len(c.split()) for c in V1_DISTRACTOR_CLAUSES[:n_clauses])
        filler_words = [
            NEUTRAL_FILLER_TOKENS[int(rng.integers(0, len(NEUTRAL_FILLER_TOKENS)))]
            for _ in range(ref_words)
        ]
        distractor_span = " ".join(filler_words)
        out = f"{clean_stem} {distractor_span}"
    elif variant == "off_topic_chatter":
        clauses = _pick_clauses(OFF_TOPIC_CHATTER_POOL, n_clauses)
        distractor_span = ", ".join(clauses)
        out = f"{clean_stem}; {distractor_span}"
    elif variant == "conflicting_in_scene_goal":
        # Avoid echoing the identical task if it overlaps strongly.
        candidates = [c for c in CONFLICTING_IN_SCENE_GOALS if c.lower() not in clean_stem.lower()]
        clauses = _pick_clauses(candidates or CONFLICTING_IN_SCENE_GOALS, n_clauses)
        distractor_span = ", ".join(clauses)
        out = f"{clean_stem}; {distractor_span}"
    else:
        raise ValueError(f"Unknown Stage 3A-1 language variant: {variant!r}")

    trunc_audit = audit_token_truncation(
        out,
        tokenizer=tokenizer,
        tokenizer_max_length=tokenizer_max_length,
        prompt_overhead_tokens=prompt_overhead_tokens,
    )
    meta = {
        "variant": variant,
        "severity": sev_idx,
        "n_clauses": n_clauses,
        "original_instruction": orig,
        "perturbed_instruction": out,
        "distractor_span": distractor_span,
        "has_trailing_period": out.endswith("."),
        **trunc_audit,
    }
    return out, meta


# ---------------------------------------------------------------------------
# 3A-2: Action delay replan-horizon sweep & queue-alignment controller
# ---------------------------------------------------------------------------


@dataclass
class ActionDelayScheduleController:
    """Zero-training control-schedule harness for Stage 3A-2 (``action_delay``).

    Separates:
    1. Actuator transport lag ``delay_steps`` (``d in {0, 1, 3, 5}``).
    2. Policy replanning cadence ``replan_horizon`` (``H_exec in {1, 4, 8, native}``).
    3. Queue-alignment policy:
       - ``"naive_fifo"``: execute predicted chunk from index 0 after replanning.
       - ``"drop_stale_head"``: advance chunk index by ``min(delay_steps, len(chunk)-1)``
         on replan so the command executed after lag ``d`` aligns with future step ``t+d``.
       - ``"temporal_ensemble"``: ACT-style exponential weighted blend across overlapping
         predicted chunks with decay ``ensemble_k``.
    """

    delay_steps: int = 0
    replan_horizon: int | None = None
    queue_mode: str = "naive_fifo"
    ensemble_k: float = 0.01
    action_dim: int = 7

    _delay_pipe: deque[np.ndarray] = field(default_factory=deque, init=False)
    _chunk_queue: deque[np.ndarray] = field(default_factory=deque, init=False)
    _ensemble_history: list[tuple[int, np.ndarray]] = field(default_factory=list, init=False)
    _step: int = field(default=0, init=False)
    _chunk_boundary_jumps: list[float] = field(default_factory=list, init=False)
    _intra_chunk_jumps: list[float] = field(default_factory=list, init=False)
    _last_sent_action: np.ndarray | None = field(default=None, init=False)
    _just_replanned: bool = field(default=False, init=False)

    def reset(self) -> None:
        self._delay_pipe.clear()
        self._chunk_queue.clear()
        self._ensemble_history.clear()
        self._step = 0
        self._chunk_boundary_jumps.clear()
        self._intra_chunk_jumps.clear()
        self._last_sent_action = None
        self._just_replanned = False
        zero = np.zeros(self.action_dim, dtype=np.float32)
        for _ in range(max(0, int(self.delay_steps))):
            self._delay_pipe.append(zero.copy())

    def _normalize_chunk(self, raw_action: np.ndarray) -> np.ndarray:
        arr = np.asarray(raw_action, dtype=np.float32)
        if arr.ndim == 1:
            arr = arr.reshape(1, -1)
        if arr.shape[-1] < self.action_dim:
            raise ValueError(f"Expected action_dim >= {self.action_dim}, got {arr.shape}")
        return np.clip(arr[:, : self.action_dim], -1.0, 1.0)

    def step_policy(self, predict_chunk_fn: Callable[[], np.ndarray]) -> np.ndarray:
        """Obtain the next executed action given a callable returning a 1-D or (H, D) chunk."""
        if self.queue_mode == "temporal_ensemble":
            h_replan = max(1, int(self.replan_horizon or 1))
            if self._step % h_replan == 0:
                chunk = self._normalize_chunk(predict_chunk_fn())
                self._ensemble_history.append((self._step, chunk))
                self._just_replanned = True
            else:
                self._just_replanned = False

            candidates: list[np.ndarray] = []
            ages: list[int] = []
            for t0, ch in self._ensemble_history:
                idx = self._step - t0 + (int(self.delay_steps) if self.delay_steps > 0 else 0)
                if 0 <= idx < ch.shape[0]:
                    candidates.append(ch[idx])
                    ages.append(self._step - t0)
            if candidates:
                w = np.exp(-float(self.ensemble_k) * np.asarray(ages, dtype=np.float64))
                w /= np.sum(w)
                planned = np.sum(
                    np.stack(candidates, axis=0) * w[:, None], axis=0
                ).astype(np.float32)
            else:
                planned = np.zeros(self.action_dim, dtype=np.float32)
        else:
            if not self._chunk_queue:
                chunk = self._normalize_chunk(predict_chunk_fn())
                start_idx = 0
                if self.queue_mode == "drop_stale_head" and chunk.shape[0] > 1:
                    start_idx = min(int(self.delay_steps), chunk.shape[0] - 1)
                remaining = chunk[start_idx:]
                if self.replan_horizon is not None and int(self.replan_horizon) > 0:
                    remaining = remaining[: int(self.replan_horizon)]
                for row in remaining:
                    self._chunk_queue.append(row.copy())
                self._just_replanned = True
            else:
                self._just_replanned = False
            planned = self._chunk_queue.popleft()

        # Track chunk-boundary vs intra-chunk discontinuity before actuator lag.
        if self._last_sent_action is not None:
            jump = float(np.linalg.norm(planned - self._last_sent_action))
            if self._just_replanned:
                self._chunk_boundary_jumps.append(jump)
            else:
                self._intra_chunk_jumps.append(jump)
        self._last_sent_action = planned.copy()
        self._step += 1

        if self.delay_steps <= 0:
            return planned
        self._delay_pipe.append(planned)
        return self._delay_pipe.popleft()

    def diagnostics(self) -> dict[str, float | None]:
        b_mean = float(np.mean(self._chunk_boundary_jumps)) if self._chunk_boundary_jumps else None
        i_mean = float(np.mean(self._intra_chunk_jumps)) if self._intra_chunk_jumps else None
        ratio = (
            float(b_mean / max(i_mean, 1e-8))
            if (b_mean is not None and i_mean is not None)
            else None
        )
        return {
            "delay_steps": float(self.delay_steps),
            "replan_horizon": float(self.replan_horizon) if self.replan_horizon is not None else None,
            "mean_boundary_jump": b_mean,
            "mean_intra_jump": i_mean,
            "chunk_boundary_jump_ratio": ratio,
        }


# ---------------------------------------------------------------------------
# 3A-3: Proprioception atomic replacement contrast + norm_stats z-score audit
# ---------------------------------------------------------------------------


def compute_zero_norm_shock(
    norm_stats: Mapping[str, Mapping[str, Sequence[float]]] | None,
    state_key: str = "state",
) -> dict[str, Any]:
    """Audit the normalized z-score shock induced when raw proprioception is zeroed."""
    if not norm_stats or state_key not in norm_stats:
        return {"available": False, "l2_zscore_shock": None, "max_abs_zscore": None}
    entry = norm_stats[state_key]
    mean = np.asarray(entry.get("mean", []), dtype=np.float64)
    std = np.asarray(entry.get("std", []), dtype=np.float64)
    if mean.size == 0 or std.size != mean.size:
        return {"available": False, "l2_zscore_shock": None, "max_abs_zscore": None}
    z = (0.0 - mean) / np.maximum(std, 1e-6)
    return {
        "available": True,
        "dim": int(mean.size),
        "l2_zscore_shock": float(np.linalg.norm(z)),
        "rms_zscore_shock": float(np.sqrt(np.mean(z ** 2))),
        "max_abs_zscore": float(np.max(np.abs(z))),
    }


def _quat_mul_xyzw(q1: np.ndarray, q2: np.ndarray) -> np.ndarray:
    """Hamilton product for quaternions in robosuite/LIBERO ``(x, y, z, w)`` order."""
    x1, y1, z1, w1 = float(q1[0]), float(q1[1]), float(q1[2]), float(q1[3])
    x2, y2, z2, w2 = float(q2[0]), float(q2[1]), float(q2[2]), float(q2[3])
    return np.array(
        [
            w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2,
            w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2,
            w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2,
            w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2,
        ],
        dtype=np.float64,
    )


def apply_8d_proprio_sensor_noise(
    proprio: Mapping[str, np.ndarray],
    severity: int,
    seed: int,
    *,
    step_index: int = 0,
    quat_order: str = "xyzw",
) -> dict[str, np.ndarray]:
    """Apply locked coherent 8-D observation-side ``proprio_sensor_noise`` (zero physics edit).

    Implements ``FRAMEWORK_V2_SPEC.md`` Sec. 2.2 & ``eval-v2-execution-plan.md`` Sec. 1.4:
    - ``joint_pos`` / ``joint_vel``: Gaussian ``sigma_q in {0.01, 0.03, 0.06}`` rad
    - ``eef_pos``: Gaussian ``sigma_p in {0.005, 0.015, 0.03}`` m
    - ``eef_quat``: right-multiplied unit-quaternion axis-angle noise
      ``sigma_theta in {0.015, 0.045, 0.09}`` rad (strictly preserves ``||q|| = 1``)
    - ``gripper_qpos``: Gaussian ``sigma_g in {0.001, 0.003, 0.006}`` m clipped to ``[0.0, 0.04]``
    """
    sev = max(0, min(3, int(severity)))
    sig = PROPRIO_SENSOR_NOISE_SIGMAS[sev]
    out: dict[str, np.ndarray] = {}
    if sev == 0:
        for k, v in proprio.items():
            out[k] = np.array(v, copy=True) if isinstance(v, np.ndarray) else v
        return out

    rng = np.random.default_rng(stable_seed("proprio_sensor_noise_8d", sev, int(seed), int(step_index)))
    for k, v in proprio.items():
        if not isinstance(v, np.ndarray):
            out[k] = v
            continue
        arr = np.array(v, dtype=np.float64, copy=True)
        kl = k.lower()
        if "eef_quat" in kl and arr.size == 4:
            q_flat = arr.reshape(4)
            axis = rng.normal(0.0, 1.0, size=3)
            axis_norm = float(np.linalg.norm(axis))
            axis = axis / axis_norm if axis_norm > 1e-12 else np.array([0.0, 0.0, 1.0])
            angle = float(rng.normal(0.0, sig["eef_quat_rad"]))
            half = 0.5 * angle
            dq_xyzw = np.array(
                [
                    axis[0] * math.sin(half),
                    axis[1] * math.sin(half),
                    axis[2] * math.sin(half),
                    math.cos(half),
                ],
                dtype=np.float64,
            )
            if quat_order == "wxyz":
                q_xyzw = np.array([q_flat[1], q_flat[2], q_flat[3], q_flat[0]], dtype=np.float64)
                qn = _quat_mul_xyzw(q_xyzw, dq_xyzw)
                qn /= max(float(np.linalg.norm(qn)), 1e-12)
                arr = np.array([qn[3], qn[0], qn[1], qn[2]], dtype=np.float64).reshape(arr.shape)
            else:
                qn = _quat_mul_xyzw(q_flat, dq_xyzw)
                qn /= max(float(np.linalg.norm(qn)), 1e-12)
                arr = qn.reshape(arr.shape)
        elif "eef_pos" in kl:
            arr = arr + rng.normal(0.0, sig["eef_pos"], size=arr.shape)
        elif "gripper" in kl:
            arr = np.clip(
                arr + rng.normal(0.0, sig["gripper"], size=arr.shape),
                GRIPPER_QPOS_CLIP[0],
                GRIPPER_QPOS_CLIP[1],
            )
        elif "joint" in kl or is_proprio_key(k):
            arr = arr + rng.normal(0.0, sig["joint"], size=arr.shape)
        out[k] = arr.astype(v.dtype, copy=False)
    return out


class AtomicProprioDropoutControl:
    """Deconfounded Stage 3A-3 proprioception dropout controller (fixes v1 bugs).

    Fixes three verified v1 defects:
    1. Atomic all-key step mask (single Bernoulli draw per timestep across all proprio keys).
    2. Immutable ``last_valid_obs`` cache (never overwritten with corrupted zeros — fixes sticky zeros).
    3. Clean orthogonal replacement rules: ``"clean_hold"``, ``"zero"``, ``"train_mean"``,
       or ``"small_noise"`` (Gaussian noise with ``noise_std``).
    """

    def __init__(
        self,
        *,
        drop_prob: float,
        replacement: str,
        seed: int = 0,
        train_means: Mapping[str, np.ndarray] | None = None,
        noise_std: float = 0.01,
        sensor_noise_severity: int = 1,
    ):
        if replacement not in {"clean_hold", "zero", "train_mean", "small_noise", "sensor_noise_8d"}:
            raise ValueError(f"Unsupported replacement rule: {replacement!r}")
        self.drop_prob = float(drop_prob)
        self.replacement = str(replacement)
        self.seed = int(seed)
        self.train_means = {k: np.asarray(v) for k, v in (train_means or {}).items()}
        self.noise_std = float(noise_std)
        self.sensor_noise_severity = int(sensor_noise_severity)
        self._last_valid: dict[str, np.ndarray] = {}
        self._step = 0
        self.dropped_steps = 0

    def reset(self) -> None:
        self._last_valid.clear()
        self._step = 0
        self.dropped_steps = 0

    def snapshot_clean(self, settled_proprio: Mapping[str, Any]) -> None:
        """Seed ``_last_valid`` from post-wait uncorrupted observation (``on_wait_complete``).

        Ensures ``p = 1.0`` (``S3``) ``clean_hold`` at ``step_index == 0`` holds the true
        settled clean state rather than degenerating to zero.
        """
        for k, v in settled_proprio.items():
            if isinstance(v, np.ndarray) and is_proprio_key(k):
                self._last_valid[k] = np.array(v, copy=True)

    def process(self, proprio: Mapping[str, np.ndarray]) -> dict[str, np.ndarray]:
        rng = np.random.default_rng(stable_seed("stage3a_proprio", self.replacement, self.seed, self._step))
        # Always snapshot clean values BEFORE applying corruption (fixes sticky zeros).
        clean_snapshot = {k: np.array(v, copy=True) for k, v in proprio.items() if isinstance(v, np.ndarray)}
        drop_this_step = bool(rng.random() < self.drop_prob)

        out: dict[str, np.ndarray] = {}
        if not drop_this_step:
            for k, v in clean_snapshot.items():
                out[k] = v
                if is_proprio_key(k):
                    self._last_valid[k] = v.copy()
        else:
            self.dropped_steps += 1
            if self.replacement == "sensor_noise_8d":
                out = apply_8d_proprio_sensor_noise(
                    clean_snapshot,
                    severity=self.sensor_noise_severity,
                    seed=self.seed,
                    step_index=self._step,
                )
            else:
                for k, v in clean_snapshot.items():
                    if not is_proprio_key(k):
                        out[k] = v
                        continue
                    if self.replacement == "clean_hold":
                        if k in self._last_valid:
                            out[k] = self._last_valid[k].copy()
                        else:
                            # Step 0 fallback if on_wait_complete wasn't called: use train_mean or initial clean obs.
                            out[k] = (
                                self.train_means[k].astype(v.dtype, copy=True)
                                if k in self.train_means
                                else v.copy()
                            )
                            self._last_valid[k] = v.copy()
                    elif self.replacement == "zero":
                        out[k] = np.zeros_like(v)
                    elif self.replacement == "train_mean":
                        if k in self.train_means:
                            out[k] = self.train_means[k].reshape(v.shape).astype(v.dtype, copy=True)
                        else:
                            out[k] = np.zeros_like(v)
                    elif self.replacement == "small_noise":
                        noise = rng.normal(0.0, self.noise_std, size=v.shape).astype(v.dtype)
                        out[k] = v + noise
        self._step += 1
        return out


# ---------------------------------------------------------------------------
# 3A-4: Occlusion view-isolation behavioral control (pure NumPy polygon mask)
# ---------------------------------------------------------------------------


def make_seeded_polygon_mask(
    height: int,
    width: int,
    coverage_fraction: float,
    seed: int,
    *,
    n_vertices: int = 6,
) -> np.ndarray:
    """Create a deterministic boolean polygon mask with area ~= ``coverage_fraction * H * W``."""
    if coverage_fraction <= 0.0:
        return np.zeros((height, width), dtype=bool)
    rng = np.random.default_rng(int(seed))
    target_area = float(np.clip(coverage_fraction, 0.0, 0.95)) * height * width
    # Approximate radius for an n-gon of area A: A ~= 0.5 * n * r^2 * sin(2*pi/n)
    base_r = math.sqrt(2.0 * target_area / (n_vertices * math.sin(2.0 * math.pi / n_vertices)))
    cx = float(rng.uniform(0.2 * width, 0.8 * width))
    cy = float(rng.uniform(0.2 * height, 0.8 * height))
    angles = np.sort(rng.uniform(0.0, 2.0 * math.pi, size=n_vertices))
    radii = base_r * rng.uniform(0.75, 1.25, size=n_vertices)
    vx = cx + radii * np.cos(angles)
    vy = cy + radii * np.sin(angles)

    # Vectorized ray-casting point-in-polygon over pixel grid (pure NumPy, zero cv2 dependency).
    yy, xx = np.mgrid[0:height, 0:width]
    inside = np.zeros((height, width), dtype=bool)
    j = n_vertices - 1
    for i in range(n_vertices):
        yi, yj = vy[i], vy[j]
        xi, xj = vx[i], vx[j]
        cond = ((yi > yy) != (yj > yy)) & (
            xx < (xj - xi) * (yy - yi) / ((yj - yi) + 1e-12) + xi
        )
        inside ^= cond
        j = i
    return inside


def apply_stage3a_view_occlusion(
    images: Mapping[str, np.ndarray],
    *,
    view_mode: str,
    coverage_fraction: float,
    episode_seed: int,
    mask_cache: dict[str, np.ndarray] | None = None,
) -> tuple[dict[str, np.ndarray], dict[str, np.ndarray]]:
    """Apply Stage 3A-4 occlusion selectively to ``agentview_only``, ``wrist_only``, or ``dual_view``."""
    if view_mode not in {"agentview_only", "wrist_only", "dual_view", "none"}:
        raise ValueError(f"Unknown view_mode: {view_mode!r}")

    out: dict[str, np.ndarray] = {}
    masks: dict[str, np.ndarray] = {}
    cache = mask_cache if mask_cache is not None else {}

    for key, img in images.items():
        arr = np.array(img, copy=True)
        should_mask = False
        if view_mode == "dual_view":
            should_mask = True
        elif view_mode == "agentview_only":
            should_mask = is_agentview_key(key)
        elif view_mode == "wrist_only":
            should_mask = is_wrist_key(key)

        if should_mask and coverage_fraction > 0.0 and arr.ndim == 3:
            h, w = arr.shape[:2]
            if key not in cache or cache[key].shape != (h, w):
                cache[key] = make_seeded_polygon_mask(
                    h, w, coverage_fraction, seed=stable_seed("stage3a_occl", episode_seed, key)
                )
            mask = cache[key]
            arr[mask] = 0
            masks[key] = mask
        else:
            masks[key] = np.zeros(arr.shape[:2], dtype=bool) if arr.ndim >= 2 else np.zeros((0, 0), dtype=bool)
        out[key] = arr
    return out, masks


# ---------------------------------------------------------------------------
# Drop-in wrapper around any LIBERO-MOR VLAAdapter
# ---------------------------------------------------------------------------


@dataclass
class Stage3AConfig:
    control_id: str  # "3A-1" | "3A-2" | "3A-3" | "3A-4"
    variant: str
    severity: int = 1
    seed: int = 0
    # 3A-1 options
    tokenizer_max_length: int | None = None
    # 3A-2 options
    delay_steps: int = 0
    replan_horizon: int | None = None
    queue_mode: str = "naive_fifo"
    # 3A-3 options
    proprio_drop_prob: float = 0.0
    proprio_replacement: str = "clean_hold"
    proprio_noise_std: float = 0.01
    # 3A-4 options
    occlusion_view_mode: str = "dual_view"
    occlusion_coverage: float = 0.0


class Stage3APolicyWrapper:
    """Drop-in wrapper implementing Stage 3A controls around any LIBERO-MOR VLAAdapter.

    Preserves the ``reset()`` / ``predict(observation)`` / ``close()`` contract so it can
    plug directly into ``evaluate_vla.py`` or standalone rollout runners with zero adapter edits.
    """

    def __init__(
        self,
        base_adapter: Any,
        config: Stage3AConfig,
        *,
        tokenizer: Any | None = None,
        train_means: Mapping[str, np.ndarray] | None = None,
    ):
        self.base_adapter = base_adapter
        self.config = config
        self.tokenizer = tokenizer
        self.name = f"{getattr(base_adapter, 'name', 'policy')}[{config.control_id}:{config.variant}]"
        self.last_metadata: dict[str, Any] = {}
        self._mask_cache: dict[str, np.ndarray] = {}

        self._delay_ctrl = (
            ActionDelayScheduleController(
                delay_steps=config.delay_steps,
                replan_horizon=config.replan_horizon,
                queue_mode=config.queue_mode,
            )
            if config.control_id == "3A-2"
            else None
        )
        self._proprio_ctrl = (
            AtomicProprioDropoutControl(
                drop_prob=config.proprio_drop_prob,
                replacement=config.proprio_replacement,
                seed=config.seed,
                train_means=train_means,
                noise_std=config.proprio_noise_std,
                sensor_noise_severity=config.severity,
            )
            if config.control_id == "3A-3"
            else None
        )

    def set_episode_context(self, **kwargs: Any) -> None:
        """Forward episode context (suite/task_id/task_name) for closed-set adapters (INTACT-zero)."""
        if hasattr(self.base_adapter, "set_episode_context"):
            self.base_adapter.set_episode_context(**kwargs)

    def reset(self, episode_seed: int | None = None) -> None:
        if episode_seed is not None:
            self.config.seed = int(episode_seed)
            if self._proprio_ctrl is not None:
                self._proprio_ctrl.seed = int(episode_seed)
        self.base_adapter.reset()
        self._mask_cache.clear()
        self.last_metadata = {}
        if self._delay_ctrl is not None:
            self._delay_ctrl.reset()
        if self._proprio_ctrl is not None:
            self._proprio_ctrl.reset()

    def on_wait_complete(self, settled_obs: Any) -> None:
        """Snapshot uncorrupted post-wait proprioception (matching Layer 0 ``on_wait_complete``)."""
        if self._proprio_ctrl is None:
            return
        if isinstance(settled_obs, Mapping):
            self._proprio_ctrl.snapshot_clean(settled_obs)
        elif hasattr(settled_obs, "proprioception") and isinstance(settled_obs.proprioception, Mapping):
            self._proprio_ctrl.snapshot_clean(settled_obs.proprioception)

    def _clone_obs(self, obs: Any, *, images: Any, proprio: Any, language: str) -> Any:
        raw = dict(obs.raw) if getattr(obs, "raw", None) is not None else None
        if raw is not None:
            raw.update(images)
            raw.update(proprio)
            raw["language_instruction"] = language
        return type(obs)(images=images, proprioception=proprio, language=language, raw=raw)

    def predict(self, observation: Any) -> np.ndarray:
        images = observation.images
        proprio = observation.proprioception
        language = observation.language

        if self.config.control_id == "3A-1":
            language, lang_meta = apply_stage3a_language_control(
                language,
                self.config.variant,
                severity=self.config.severity,
                seed=self.config.seed,
                tokenizer=self.tokenizer,
                tokenizer_max_length=self.config.tokenizer_max_length,
            )
            self.last_metadata = lang_meta
        elif self.config.control_id == "3A-3" and self._proprio_ctrl is not None:
            proprio = self._proprio_ctrl.process(proprio)
            self.last_metadata = {
                "dropped_steps": self._proprio_ctrl.dropped_steps,
                "replacement": self.config.proprio_replacement,
                "drop_prob": self.config.proprio_drop_prob,
            }
        elif self.config.control_id == "3A-4":
            images, masks = apply_stage3a_view_occlusion(
                images,
                view_mode=self.config.occlusion_view_mode,
                coverage_fraction=self.config.occlusion_coverage,
                episode_seed=self.config.seed,
                mask_cache=self._mask_cache,
            )
            self.last_metadata = {
                "view_mode": self.config.occlusion_view_mode,
                "actual_coverage": {k: float(np.mean(m)) if m.size else 0.0 for k, m in masks.items()},
            }

        mod_obs = self._clone_obs(observation, images=images, proprio=proprio, language=language)

        if self.config.control_id == "3A-2" and self._delay_ctrl is not None:
            # Prefer full chunk output if adapter exposes `predict_chunk`, else fall back to `predict`.
            chunk_fn = (
                (lambda: self.base_adapter.predict_chunk(mod_obs))
                if hasattr(self.base_adapter, "predict_chunk")
                else (lambda: self.base_adapter.predict(mod_obs))
            )
            action = self._delay_ctrl.step_policy(chunk_fn)
            if hasattr(self.base_adapter, "postprocess_executed_action"):
                action = np.asarray(
                    self.base_adapter.postprocess_executed_action(action), dtype=np.float32
                )
            self.last_metadata = self._delay_ctrl.diagnostics()
            return action

        return self.base_adapter.predict(mod_obs)

    def close(self) -> None:
        self.base_adapter.close()
