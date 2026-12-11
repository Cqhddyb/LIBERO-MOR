"""Image degradation utilities for LIBERO-plus.

Goal: apply degradations *inside* the env wrapper so that:
  1) model input frames are degraded
  2) rollout videos (built from observations) visualize the degradation

Env vars (recommended usage):
  - LIBERO_IMAGE_DEGRADATION: "blur:3" | "spot:2" | "blur:2,spot:3" | "none"
  - LIBERO_IMAGE_DEGRADATION_SEED: integer (optional, for determinism)
  - LIBERO_IMAGE_DEGRADATION_APPLY_TO: comma-separated obs keys to apply to
    (default: all keys matching .*_image$)
"""
#/data1/chenqihang/LIBERO-plus/libero/libero/envs/image_degradation.py
from __future__ import annotations

import os
import re
import zlib
import time
from collections import deque
from typing import Any, Dict, List, Sequence

import numpy as np

#print(f"[image_degradation] loaded from {__file__}, pid={os.getpid()}", flush=True)


_IMG_KEY_RE = re.compile(r".*_image$")
# -------------------------
# Episode-consistent "spot" occlusion (one irregular blob, pure black)
# -------------------------
#
# Motivation:
#   - Per-frame random spots cause flicker ("blinking" occlusion).
#   - Realistic lens occlusion (e.g., an insect on the lens) is fixed in image
#     coordinates within an episode.
#
# Design:
#   - Cache a binary mask per (obs_key, H, W, severity, episode_token).
#   - Provide `reset_spot_episode()` which you can call once after env.reset()
#     to re-sample masks per episode while remaining constant within an episode.
#
_SPOT_CACHE: Dict[tuple, np.ndarray] = {}
_SPOT_BASE_SEED: int | None = None
_SPOT_EPISODE_TOKEN: int = 0


def reset_spot_episode(seed: int | None = None) -> None:
    """Reset (re-sample) degradation state once per episode.

    Priority of seed source:
      1) explicit function arg `seed`
      2) env var LIBERO_IMAGE_DEGRADATION_EPISODE_SEED   <-- per-episode deterministic seed
      3) env var LIBERO_IMAGE_DEGRADATION_SEED           <-- global seed
      4) random entropy                                  <-- non-deterministic fallback
    """
    global _SPOT_EPISODE_TOKEN, _SPOT_CACHE, _SPOT_BASE_SEED
    _SPOT_CACHE.clear()

    env_seed = _seed_from_env()
    episode_seed = _episode_seed_from_env()

    # 方案B：显式 episode seed。只要存在，就让当前 episode 的 token 完全由它决定，
    # 不再混入 pid / time / counter，确保跨次运行严格可复现。
    explicit_episode_seed = seed if seed is not None else episode_seed
    if explicit_episode_seed is not None:
        _SPOT_BASE_SEED = int(explicit_episode_seed)
        _SPOT_EPISODE_TOKEN = _stable_u32("spot_episode_token", _SPOT_BASE_SEED)
        # print(
        #     f"[spot] reset called: explicit_episode_seed={_SPOT_BASE_SEED} "
        #     f"token={_SPOT_EPISODE_TOKEN} pid={os.getpid()}",
        #     flush=True,
        # )
        return

    # 原有逻辑：没有显式 episode seed 时，才走 global deterministic / nondeterministic 模式
    if env_seed is not None:
        _SPOT_BASE_SEED = int(env_seed)
    else:
        _SPOT_BASE_SEED = int(np.random.SeedSequence().entropy)

    det = os.getenv("LIBERO_IMAGE_DEGRADATION_DETERMINISTIC", "0").lower() in ("1", "true", "yes", "y")
    pid_part = 0 if det else os.getpid()
    time_part = 0 if det else time.time_ns()

    counter = (_SPOT_EPISODE_TOKEN + 1) & 0xFFFFFFFF
    _SPOT_EPISODE_TOKEN = _stable_u32(
        "spot_episode_token",
        _SPOT_BASE_SEED,
        pid_part,
        time_part,
        counter,
    )
    # print(
    #     f"[spot] reset called: base={_SPOT_BASE_SEED} token={_SPOT_EPISODE_TOKEN} pid={os.getpid()}",
    #     flush=True,
    # )


def _stable_u32(*parts: object) -> int:
    """Deterministic 32-bit hash across runs."""
    s = "|".join(str(p) for p in parts).encode("utf-8")
    return int(zlib.crc32(s) & 0xFFFFFFFF)


def _dilate(mask: np.ndarray, iters: int) -> np.ndarray:
    m = mask
    for _ in range(int(max(0, iters))):
        p = np.pad(m, 1, mode="constant", constant_values=False)
        m = (
            p[0:-2, 0:-2] | p[0:-2, 1:-1] | p[0:-2, 2:]
            | p[1:-1, 0:-2] | p[1:-1, 1:-1] | p[1:-1, 2:]
            | p[2:, 0:-2] | p[2:, 1:-1] | p[2:, 2:]
        )
    return m


def _extract_component(mask: np.ndarray, sy: int, sx: int) -> np.ndarray:
    """Return the connected component (8-neighborhood) containing (sy, sx)."""
    h, w = mask.shape
    if sy < 0 or sy >= h or sx < 0 or sx >= w or (not mask[sy, sx]):
        return np.zeros_like(mask, dtype=bool)

    comp = np.zeros_like(mask, dtype=bool)
    q = deque([(sy, sx)])
    comp[sy, sx] = True
    while q:
        y, x = q.popleft()
        for ny in (y - 1, y, y + 1):
            if ny < 0 or ny >= h:
                continue
            for nx in (x - 1, x, x + 1):
                if nx < 0 or nx >= w:
                    continue
                if (not comp[ny, nx]) and mask[ny, nx]:
                    comp[ny, nx] = True
                    q.append((ny, nx))
    return comp


def _fill_holes(mask: np.ndarray) -> np.ndarray:
    """Fill interior holes in a binary mask (8-neighborhood)."""
    h, w = mask.shape
    inv = ~mask
    vis = np.zeros_like(mask, dtype=bool)
    q = deque()

    # seed with border background pixels
    for x in range(w):
        if inv[0, x] and not vis[0, x]:
            vis[0, x] = True
            q.append((0, x))
        if inv[h - 1, x] and not vis[h - 1, x]:
            vis[h - 1, x] = True
            q.append((h - 1, x))
    for y in range(h):
        if inv[y, 0] and not vis[y, 0]:
            vis[y, 0] = True
            q.append((y, 0))
        if inv[y, w - 1] and not vis[y, w - 1]:
            vis[y, w - 1] = True
            q.append((y, w - 1))

    while q:
        y, x = q.popleft()
        for ny in (y - 1, y, y + 1):
            if ny < 0 or ny >= h:
                continue
            for nx in (x - 1, x, x + 1):
                if nx < 0 or nx >= w:
                    continue
                if inv[ny, nx] and (not vis[ny, nx]):
                    vis[ny, nx] = True
                    q.append((ny, nx))

    # holes are background pixels not connected to the border
    holes = inv & (~vis)
    return mask | holes


def _box_blur_3x3(x: np.ndarray, iters: int) -> np.ndarray:
    """Small 3x3 box blur repeated a few times (soft edges, no cv2 dependency)."""
    y = x.astype(np.float32)
    for _ in range(int(max(0, iters))):
        p = np.pad(y, ((1, 1), (1, 1)), mode="edge")
        y = (
            p[0:-2, 0:-2] + p[0:-2, 1:-1] + p[0:-2, 2:] +
            p[1:-1, 0:-2] + p[1:-1, 1:-1] + p[1:-1, 2:] +
            p[2:, 0:-2] + p[2:, 1:-1] + p[2:, 2:]
        ) / 9.0
    return y

def _smooth_noise_field(h: int, w: int, rng: np.random.Generator, down: int = 24, blur_iters: int = 6) -> np.ndarray:
    sh = max(4, h // down)
    sw = max(4, w // down)
    small = rng.random((sh, sw), dtype=np.float32)
    try:
        import cv2
        up = cv2.resize(small, (w, h), interpolation=cv2.INTER_LINEAR)
    except Exception:
        try:
            from PIL import Image
            pil = Image.fromarray((small * 255.0).astype(np.uint8))
            pil = pil.resize((w, h), resample=Image.BILINEAR)
            up = np.asarray(pil, dtype=np.float32) / 255.0
        except Exception:
            up = np.repeat(np.repeat(small, int(np.ceil(h / sh)), axis=0), int(np.ceil(w / sw)), axis=1)[:h, :w]
    out = up.astype(np.float32)
    for _ in range(blur_iters):
        out = _box_blur_3x3(out, iters=1)
    out = out - float(out.min())
    out = out / max(float(out.max()), 1e-6)
    return out

def _sample_spot_mask(h: int, w: int, severity: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(int(seed))
    severity = int(np.clip(severity, 1, 5))
    yy, xx = np.mgrid[0:h, 0:w]
    min_hw = float(min(h, w))
    area_frac = {1: 0.02, 2: 0.04, 3: 0.07, 4: 0.11, 5: 0.16}[severity]
    cx = float(rng.uniform(0.15 * w, 0.85 * w))
    cy = float(rng.uniform(0.15 * h, 0.85 * h))
    base_r = min_hw * {1: 0.06, 2: 0.08, 3: 0.11, 4: 0.14, 5: 0.18}[severity]
    aspect = float(rng.uniform(0.85, 1.20))
    theta = float(rng.uniform(0.0, 2.0 * np.pi))
    c, s = np.cos(theta), np.sin(theta)
    dx, dy = xx - cx, yy - cy
    x = (c * dx + s * dy) / max(base_r * aspect, 1e-6)
    y = (-s * dx + c * dy) / max(base_r / aspect, 1e-6)
    core = np.exp(-(x * x + y * y) * float(rng.uniform(1.2, 1.8))).astype(np.float32)
    noise = _smooth_noise_field(h, w, rng, down=28, blur_iters=5)
    field = core * (0.92 + 0.16 * noise)
    K = int(max(1, area_frac * h * w))
    flat = field.reshape(-1)
    thr = np.partition(flat, -K)[-K]
    mask = field >= thr
    py, px = np.unravel_index(int(np.argmax(core)), core.shape)
    mask = _extract_component(mask, int(py), int(px))
    mask = _dilate(mask, iters={1: 0, 2: 0, 3: 1, 4: 1, 5: 1}[severity])
    return _fill_holes(mask)

def _sample_splash_mask(h: int, w: int, severity: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(int(seed))
    severity = int(np.clip(severity, 1, 5))
    yy, xx = np.mgrid[0:h, 0:w]
    min_hw = float(min(h, w))
    field = np.zeros((h, w), dtype=np.float32)
    # main splash body
    cx0 = float(rng.uniform(0.15 * w, 0.85 * w))
    cy0 = float(rng.uniform(0.15 * h, 0.85 * h))
    base_r = min_hw * {1: 0.08, 2: 0.11, 3: 0.15, 4: 0.20, 5: 0.25}[severity]
    aspect = float(rng.uniform(0.75, 1.45))
    theta0 = float(rng.uniform(0.0, 2.0 * np.pi))
    c0, s0 = np.cos(theta0), np.sin(theta0)
    dx0, dy0 = xx - cx0, yy - cy0
    x0 = (c0 * dx0 + s0 * dy0) / max(base_r * aspect, 1e-6)
    y0 = (-s0 * dx0 + c0 * dy0) / max(base_r / aspect, 1e-6)
    p = float(rng.uniform(1.2, 2.4))
    core = np.exp(-(np.abs(x0) ** p + np.abs(y0) ** p) * float(rng.uniform(1.0, 1.8))).astype(np.float32)
    field = np.maximum(field, core)
    # side bulges
    n_lobes = int(rng.integers(4, 8))
    for _ in range(n_lobes):
        ang = float(rng.uniform(0.0, 2.0 * np.pi))
        dist = float(rng.uniform(0.20, 1.00)) * base_r
        cx, cy = cx0 + np.cos(ang) * dist, cy0 + np.sin(ang) * dist
        rx = base_r * float(rng.uniform(0.20, 0.65))
        ry = base_r * float(rng.uniform(0.20, 0.80))
        th = float(rng.uniform(0.0, 2.0 * np.pi))
        dx, dy = xx - cx, yy - cy
        c, s = np.cos(th), np.sin(th)
        x2 = (c * dx + s * dy) / max(rx, 1e-6)
        y2 = (-s * dx + c * dy) / max(ry, 1e-6)
        blob = np.exp(-(x2 * x2 + y2 * y2) * float(rng.uniform(0.8, 2.0))).astype(np.float32)
        field = np.maximum(field, blob)
    splash_ang = theta0 + float(rng.uniform(-0.8, 0.8))
    # near-body & far satellites
    for n_iter, dist_range, r_range, exp_range in [
        ({1: 3, 2: 5, 3: 8, 4: 12, 5: 16}[severity], (0.8, 2.8), (0.07, 0.24), (1.4, 2.8)),
        ({1: 1, 2: 3, 3: 6, 4: 10, 5: 14}[severity], (2.5, 5.6), (0.035, 0.11), (2.0, 3.5))
    ]:
        for _ in range(n_iter):
            ang = splash_ang + float(rng.uniform(-1.5, 1.5))
            dist = base_r * float(rng.uniform(*dist_range))
            cx, cy = cx0 + np.cos(ang) * dist, cy0 + np.sin(ang) * dist
            r = base_r * float(rng.uniform(*r_range))
            dx, dy = xx - cx, yy - cy
            dot = np.exp(-((dx / max(r, 1e-6)) ** 2 + (dy / max(r, 1e-6)) ** 2) * float(rng.uniform(*exp_range))).astype(np.float32)
            field = np.maximum(field, dot)
    noise = _smooth_noise_field(h, w, rng, down={1: 32, 2: 28, 3: 24, 4: 20, 5: 18}[severity], blur_iters={1: 5, 2: 5, 3: 6, 4: 6, 5: 7}[severity])
    field = field * (0.78 + 0.55 * noise)
    area_frac = {1: 0.05, 2: 0.10, 3: 0.17, 4: 0.27, 5: 0.36}[severity]
    K = int(max(1, area_frac * h * w))
    flat = field.reshape(-1)
    thr = np.partition(flat, -K)[-K]
    mask = field >= thr
    mask = _dilate(mask, iters={1: 0, 2: 0, 3: 1, 4: 1, 5: 2}[severity])
    return _fill_holes(mask)

# ==========================================
# 统一的缓存机制 (保证 Episode 内遮挡形状不闪烁)
# ==========================================
def _normalize01(x: np.ndarray) -> np.ndarray:
    x = x.astype(np.float32)
    x = x - float(x.min())
    return x / max(float(x.max()), 1e-6)


def _soft_mask(mask: np.ndarray, iters: int = 3, gamma: float = 1.0) -> np.ndarray:
    a = _box_blur_3x3(mask.astype(np.float32), iters=max(1, int(iters)))
    a = _normalize01(a)
    if gamma != 1.0:
        a = np.power(a, float(gamma)).astype(np.float32)
    return np.clip(a, 0.0, 1.0)


def _sample_splash_material(obs_key: str, severity: int) -> dict:
    global _SPOT_BASE_SEED
    seed = _stable_u32(_SPOT_BASE_SEED, _SPOT_EPISODE_TOKEN, obs_key, "splash_material", severity)
    rng = np.random.default_rng(int(seed))

    materials = ["water", "milk", "coffee", "juice"]
    probs = np.array([0.40, 0.22, 0.23, 0.15], dtype=np.float32)
    probs = probs / probs.sum()
    mat = str(rng.choice(materials, p=probs))

    if mat == "water":
        return {
            "name": "water",
            # Slight cool/blue tint — real water droplets have a faint blue cast
            "body_tint": np.array([218.0, 232.0, 255.0], dtype=np.float32),
            # Increased body_alpha so the semi-transparent blob is clearly visible
            "body_alpha": float(rng.uniform(0.40, 0.62)),
            # Strong rim alpha — bright white rim is the #1 visual cue for water on a lens
            "rim_alpha": float(rng.uniform(0.70, 0.92)),
            # Strong specular so rim_a * spec_alpha (~0.55+) creates a visible bright edge
            "spec_alpha": float(rng.uniform(0.62, 0.82)),
            # Larger blur sigma to simulate the refraction/distortion of a convex droplet
            "blur_sigma": float(rng.uniform(2.0, 4.0)),
        }
    if mat == "milk":
        return {
            "name": "milk",
            "body_tint": np.array([246.0, 242.0, 235.0], dtype=np.float32),
            "body_alpha": float(rng.uniform(0.82, 0.98)),
            "rim_alpha": float(rng.uniform(0.06, 0.12)),
            "spec_alpha": float(rng.uniform(0.02, 0.05)),
            "blur_sigma": float(rng.uniform(0.2, 0.5)),
        }
    if mat == "coffee":
        return {
            "name": "coffee",
            "body_tint": np.array([110.0, 72.0, 42.0], dtype=np.float32),
            "body_alpha": float(rng.uniform(0.58, 0.82)),
            "rim_alpha": float(rng.uniform(0.06, 0.12)),
            "spec_alpha": float(rng.uniform(0.02, 0.05)),
            "blur_sigma": float(rng.uniform(0.2, 0.5)),
        }
    return {
        "name": "juice",
        "body_tint": np.array([235.0, 175.0, 65.0], dtype=np.float32),
        "body_alpha": float(rng.uniform(0.45, 0.68)),
        "rim_alpha": float(rng.uniform(0.06, 0.12)),
        "spec_alpha": float(rng.uniform(0.02, 0.05)),
        "blur_sigma": float(rng.uniform(0.2, 0.5)),
    }


def _safe_gaussian_blur_rgb(img: np.ndarray, sigma: float) -> np.ndarray:
    sigma = float(max(0.0, sigma))
    if sigma <= 1e-6:
        return img
    try:
        import cv2
        return cv2.GaussianBlur(img, (0, 0), sigmaX=sigma, sigmaY=sigma, borderType=cv2.BORDER_REFLECT)
    except Exception:
        out = img.astype(np.float32)
        # 退化 fallback：多次 box blur
        iters = max(1, int(round(sigma * 2)))
        for c in range(out.shape[2]):
            out[..., c] = _box_blur_3x3(out[..., c], iters=iters)
        return np.clip(out, 0.0, 255.0).astype(img.dtype)

def _get_mask(kind: str, h: int, w: int, severity: int, obs_key: str) -> np.ndarray:
    global _SPOT_BASE_SEED
    if _SPOT_BASE_SEED is None:
        reset_spot_episode(seed=None)

    ck = (kind, str(obs_key), int(h), int(w), int(severity), int(_SPOT_EPISODE_TOKEN))
    m = _SPOT_CACHE.get(ck, None)
    if m is not None:
        return m

    seed = _stable_u32(_SPOT_BASE_SEED, _SPOT_EPISODE_TOKEN, obs_key, kind, severity)

    if kind == "spot":
        mask = _sample_spot_mask(h, w, int(severity), seed)
    elif kind == "splash":
        mask = _sample_splash_mask(h, w, int(severity), seed)
    else:
        raise ValueError(f"Unknown mask kind: {kind}")

    _SPOT_CACHE[ck] = mask
    return mask


# ==========================================
# 对齐训练集的颜色与透明度混合逻辑
# ==========================================
def _lens_spot(img: np.ndarray, severity: int, obs_key: str) -> np.ndarray:
    h, w, _ = img.shape
    severity = int(np.clip(severity, 1, 5))
    mask = _get_mask("spot", h, w, severity, obs_key)

    out_f = img.astype(np.float32).copy()

    # 核心：内部完全不透明，边缘仅做轻微软化
    soft = _soft_mask(mask, iters={1: 1, 2: 1, 3: 2, 4: 2, 5: 3}[severity], gamma=1.0)
    core = mask.astype(np.float32)

    # interior 完全不透明，edge 稍微软化
    a = np.where(core > 0.5, 1.0, np.clip((soft - 0.15) / 0.85, 0.0, 1.0) * 0.95).astype(np.float32)
    a = a[..., None]

    # spot 作为固体污点，用更深更中性的颜色
    seed = _stable_u32(_SPOT_BASE_SEED, _SPOT_EPISODE_TOKEN, obs_key, "spot_color", severity)
    rng = np.random.default_rng(int(seed))
    palette = [
        np.array([20.0, 20.0, 20.0], dtype=np.float32),   # 黑灰
        np.array([48.0, 36.0, 28.0], dtype=np.float32),   # 深棕/泥点
    ]
    stain = palette[int(rng.integers(0, len(palette)))]

    out_f[..., :3] = out_f[..., :3] * (1.0 - a) + stain[None, None, :] * a
    return np.clip(out_f, 0.0, 255.0).astype(img.dtype)

def _lens_fog(img: np.ndarray, severity: int, obs_key: str) -> np.ndarray:
    h, w, _ = img.shape
    severity = int(np.clip(severity, 1, 5))
    out = img.astype(np.float32)

    # 1) pseudo depth: 图像上方更远，桌面前景更近
    yy = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    depth = 0.30 + 0.70 * (1.0 - yy)   # top farther

    # 2) Spatially-varying scattering density via fBm β-field modulation (patchy fog).
    # Research basis: Koschmieder model I=J*t+A*(1-t) with heterogeneous β(x,y).
    # Modulating β directly (rather than depth) produces natural fog-patch structure.
    seed = _stable_u32(_SPOT_BASE_SEED, _SPOT_EPISODE_TOKEN, obs_key, "fog_depth", severity)
    rng = np.random.default_rng(int(seed))

    # Large-scale fog density field: low-frequency fBm for broad patch structure
    noise_beta = _smooth_noise_field(
        h, w, rng,
        down={1: 20, 2: 18, 3: 16, 4: 14, 5: 12}[severity],
        blur_iters={1: 9, 2: 10, 3: 11, 4: 12, 5: 13}[severity],
    )
    noise_beta = _normalize01(noise_beta)

    # β varies ±35% around the base value: dense patches and thin gaps
    beta = {1: 0.22, 2: 0.40, 3: 0.62, 4: 0.90, 5: 1.25}[severity]
    beta_map = beta * (0.65 + 0.70 * noise_beta)   # [0.65β … 1.35β]

    # Fine-grained depth perturbation (secondary detail)
    noise_d = _smooth_noise_field(h, w, rng, down=36, blur_iters=6)
    noise_d = _normalize01(noise_d)
    depth = np.clip(depth + 0.08 * (noise_d - 0.5), 0.0, 1.0)

    # 3) Koschmieder atmospheric scattering: I = J * t + A * (1 - t)
    t = np.exp(-beta_map * depth).astype(np.float32)[..., None]

    # Cool-blue airlight: Rayleigh scattering shifts atmospheric haze toward blue.
    # [215, 220, 230] is a neutral sky-haze colour vs the old warm [225, 225, 220].
    A = np.array([215.0, 220.0, 230.0], dtype=np.float32)

    out = out * t + A[None, None, :] * (1.0 - t)

    # 4) global contrast reduction — softened to avoid over-washing the scene
    mean = out.mean(axis=(0, 1), keepdims=True)
    contrast = {1: 0.97, 2: 0.94, 3: 0.89, 4: 0.82, 5: 0.74}[severity]
    out = mean + (out - mean) * contrast

    # 5) slight desaturation — reduced to keep scene recognizable at sev=5
    gray = out.mean(axis=2, keepdims=True)
    desat = {1: 0.01, 2: 0.02, 3: 0.04, 4: 0.07, 5: 0.11}[severity]
    out = out * (1.0 - desat) + gray * desat

    # 6) slight global blur
    blur_sigma = {1: 0.2, 2: 0.35, 3: 0.6, 4: 0.9, 5: 1.3}[severity]
    out = _safe_gaussian_blur_rgb(np.clip(out, 0.0, 255.0).astype(np.uint8), blur_sigma).astype(np.float32)

    return np.clip(out, 0.0, 255.0).astype(img.dtype)


def _lens_splash(img: np.ndarray, severity: int, obs_key: str) -> np.ndarray:
    h, w, _ = img.shape
    severity = int(np.clip(severity, 1, 5))
    mask = _get_mask("splash", h, w, severity, obs_key)

    # 主体液体 alpha
    body = _soft_mask(
        mask,
        iters={1: 2, 2: 3, 3: 4, 4: 5, 5: 6}[severity],
        gamma={1: 1.45, 2: 1.32, 3: 1.20, 4: 1.10, 5: 1.02}[severity],
    )

    # 厚薄变化：低频噪声
    seed_tex = _stable_u32(_SPOT_BASE_SEED, _SPOT_EPISODE_TOKEN, obs_key, "splash_texture", severity)
    rng_tex = np.random.default_rng(int(seed_tex))
    tex = _smooth_noise_field(
        h, w, rng_tex,
        down={1: 26, 2: 24, 3: 20, 4: 18, 5: 16}[severity],
        blur_iters={1: 4, 2: 4, 3: 5, 4: 5, 5: 6}[severity],
    )
    tex = 0.65 + 0.50 * _normalize01(tex)
    body = np.clip(body * tex, 0.0, 1.0)
    body = np.power(body, 0.85).astype(np.float32)

    # 边缘高光：dilate(mask)-mask 的近似
    rim_mask = np.logical_and(_dilate(mask, iters={1: 1, 2: 1, 3: 2, 4: 2, 5: 3}[severity]), np.logical_not(mask))
    rim = _soft_mask(rim_mask, iters=2, gamma=1.0)
    rim = np.clip(rim, 0.0, 1.0)

    material = _sample_splash_material(obs_key, severity)
    body_alpha = float(material["body_alpha"])
    rim_alpha = float(material["rim_alpha"])
    spec_alpha = float(material["spec_alpha"])
    tint = material["body_tint"].astype(np.float32)

    body_a = np.clip(body * body_alpha, 0.0, 1.0)[..., None]
    rim_a = np.clip(rim * rim_alpha, 0.0, 1.0)[..., None]

    out = img.astype(np.float32).copy()

    if material["name"] == "water":
        seed_disp = _stable_u32(_SPOT_BASE_SEED, _SPOT_EPISODE_TOKEN, obs_key, "splash_disp", severity)
        rng_disp = np.random.default_rng(int(seed_disp))
        disp_x = _smooth_noise_field(h, w, rng_disp, down=10, blur_iters=3)
        disp_y = _smooth_noise_field(h, w, rng_disp, down=10, blur_iters=3)
        disp_x = (disp_x - 0.5) * 2.0   # [-1, 1]
        disp_y = (disp_y - 0.5) * 2.0   # [-1, 1]
        disp_strength = {1: 4.0, 2: 7.0, 3: 11.0, 4: 15.0, 5: 20.0}[severity]
        disp_x = disp_x * body * disp_strength
        disp_y = disp_y * body * disp_strength

        yy_c, xx_c = np.mgrid[0:h, 0:w].astype(np.float32)
        map_x = np.clip(xx_c + disp_x, 0.0, w - 1.0)
        map_y = np.clip(yy_c + disp_y, 0.0, h - 1.0)
        try:
            import cv2 as _cv2
            refracted = _cv2.remap(
                img, map_x, map_y,
                interpolation=_cv2.INTER_LINEAR,
                borderMode=_cv2.BORDER_REFLECT,
            ).astype(np.float32)
        except Exception:
            # Fallback: blur as a proxy for refraction distortion
            refracted = _safe_gaussian_blur_rgb(img, material["blur_sigma"]).astype(np.float32)

        # Body: semi-transparent, showing displaced (refracted) background
        out = out * (1.0 - body_a) + refracted * body_a

        # ── Dark caustic shadow ring ─────────────────────────────────────────────
        # Between the bright outer rim and the centre there is a darker ring —
        # the shadow boundary of the caustic.  This is the key visual cue that
        # shadow_ring peaks at body ≈ 0.35–0.55 (the intermediate-thickness zone).
        shadow_ring = (np.clip((body - 0.18) / 0.38, 0.0, 1.0) *
                       np.clip(1.0 - (body - 0.52) / 0.38, 0.0, 1.0))
        out = out * (1.0 - shadow_ring[..., None] * 0.16)

        # Subtle cool/blue tint (water has a faint blue cast)
        out = out * (1.0 - body_a * 0.18) + tint[None, None, :] * (body_a * 0.18)

        # ── Bright Fresnel rim highlight ─────────────────────────────────────────
        spec = np.array([255.0, 255.0, 255.0], dtype=np.float32)
        out = out * (1.0 - rim_a * spec_alpha) + spec[None, None, :] * (rim_a * spec_alpha)

    else:
        # 牛奶 / 咖啡 / 果汁：有实体颜色
        out = out * (1.0 - body_a) + tint[None, None, :] * body_a

        # 边缘稍亮，模拟液体边缘高光/厚度变化
        highlight = np.clip(tint + np.array([35.0, 35.0, 35.0], dtype=np.float32), 0.0, 255.0)
        out = out * (1.0 - rim_a) + highlight[None, None, :] * rim_a

    # 保留少量飞溅点更亮一点
    if severity >= 3:
        spark = np.clip((body - 0.82) / 0.18, 0.0, 1.0)[..., None]
        out = out * (1.0 - spark * 0.05) + 255.0 * (spark * 0.05)

    return np.clip(out, 0.0, 255.0).astype(img.dtype)



def parse_spec(spec: str) -> List[Dict[str, Any]]:
    if spec is None:
        return []
    spec = spec.strip().lower()
    if spec in ("", "none", "off", "false", "0"):
        return []

    valid = {
        "blur",
        "motion_blur",
        "compression",
        "frame_drop",
        "spot",
        "splash",
        "fog",
    }

    ops: List[Dict[str, Any]] = []
    for part in [p.strip() for p in spec.split(",") if p.strip()]:
        if ":" in part:
            kind, sev = part.split(":", 1)
            kind = kind.strip()
            sev_i = int(sev.strip())
        else:
            kind = part
            sev_i = 3

        kind = kind.lower()
        sev_i = int(np.clip(sev_i, 1, 5))

        if kind == "stain":
            kind = "spot"
        if kind == "water":
            kind = "splash"
        if kind not in valid:
            raise ValueError(f"Unknown degradation kind: {kind}")

        ops.append({"kind": kind, "severity": sev_i})
    return ops


def default_from_env() -> List[Dict[str, Any]]:
    spec = os.environ.get("LIBERO_IMAGE_DEGRADATION", "")
    try:
        return parse_spec(spec)
    except Exception:
        return []


_EPISODE_SEED_ENV = "LIBERO_IMAGE_DEGRADATION_EPISODE_SEED"

def _episode_seed_from_env() -> int | None:
    s = os.environ.get(_EPISODE_SEED_ENV, "").strip()
    if not s:
        return None
    try:
        return int(s)
    except Exception:
        return None


def _seed_from_env() -> int | None:
    s = os.environ.get("LIBERO_IMAGE_DEGRADATION_SEED", "").strip()
    if not s:
        return None
    try:
        return int(s)
    except Exception:
        return None


def _target_keys(obs: Dict[str, Any]) -> List[str]:
    keys = os.environ.get("LIBERO_IMAGE_DEGRADATION_APPLY_TO", "").strip()
    if keys:
        wanted = [k.strip() for k in keys.split(",") if k.strip()]
        return [k for k in wanted if k in obs]
    return [k for k in obs.keys() if _IMG_KEY_RE.match(k)]

# =========================
# Episode-level probability control
# =========================
_VIEW_PROBS_ENV = "LIBERO_IMAGE_DEGRADATION_VIEW_PROBS"          # e.g. "full=0.6,wrist=0.6"
_OP_PROBS_ENV   = "LIBERO_IMAGE_DEGRADATION_OP_PROBS"            # e.g. "blur=0.8,spot=0.3"
_VIEW_DEF_ENV   = "LIBERO_IMAGE_DEGRADATION_VIEW_DEFAULT_PROB"   # optional, default=1.0
_OP_DEF_ENV     = "LIBERO_IMAGE_DEGRADATION_OP_DEFAULT_PROB"     # optional, default=1.0

_FULL_VIEW_KEYS  = {"agentview_image", "frontview_image", "render"}
_WRIST_VIEW_KEYS = {"robot0_eye_in_hand_image", "eye_in_hand_image"}

_DEBUG_ENV = "LIBERO_IMAGE_DEGRADATION_DEBUG"
_DEBUG_LAST_TOKEN = None
# =========================
# Canonical severity tables
# =========================
MOTION_BLUR_LEVELS = {
    1: {"length": (5, 7),   "angle_jitter": 4},
    2: {"length": (9, 13),  "angle_jitter": 6},
    3: {"length": (13, 19), "angle_jitter": 8},
    4: {"length": (19, 27), "angle_jitter": 10},
    5: {"length": (27, 35), "angle_jitter": 12},
}

COMPRESSION_LEVELS = {
    1: {"jpeg_quality": (55, 70), "downsample": 0.95},
    2: {"jpeg_quality": (35, 50), "downsample": 0.85},
    3: {"jpeg_quality": (18, 28), "downsample": 0.70},
    4: {"jpeg_quality": (10, 18), "downsample": 0.55},
    5: {"jpeg_quality": (5, 10),  "downsample": 0.40},
}

FRAME_DROP_LEVELS = {
    1: {"event_prob": 0.02, "freeze_len": (1, 1)},
    2: {"event_prob": 0.04, "freeze_len": (1, 2)},
    3: {"event_prob": 0.06, "freeze_len": (2, 3)},
    4: {"event_prob": 0.08, "freeze_len": (2, 4)},
    5: {"event_prob": 0.12, "freeze_len": (3, 5)},
}

def _u01(*parts) -> float:
    # stable float in [0,1)
    return (_stable_u32(*parts) & 0xFFFFFFFF) / 4294967296.0

def _parse_prob_kv(s: str) -> dict:
    """
    Parse "k=0.6,k2=0.3" -> {k:0.6, k2:0.3}
    Ignore malformed items; clamp to [0,1].
    """
    out = {}
    if not s:
        return out
    for item in s.split(","):
        item = item.strip()
        if not item or "=" not in item:
            continue
        k, v = item.split("=", 1)
        k = k.strip()
        try:
            p = float(v.strip())
        except Exception:
            continue
        if p < 0.0: p = 0.0
        if p > 1.0: p = 1.0
        out[k] = p
    return out

def _get_view_prob(key: str, view_map: dict, default_p: float) -> float:
    # direct key override
    if key in view_map:
        return view_map[key]
    # alias keys
    if "full" in view_map and key in _FULL_VIEW_KEYS:
        return view_map["full"]
    if "wrist" in view_map and key in _WRIST_VIEW_KEYS:
        return view_map["wrist"]
    return default_p

def _view_selected(key: str, view_map: dict, default_p: float) -> bool:
    p = _get_view_prob(key, view_map, default_p)
    return _u01("view_sel", _SPOT_BASE_SEED, _SPOT_EPISODE_TOKEN, key) < p

def _op_selected(kind: str, op_map: dict, default_p: float) -> bool:
    p = op_map.get(kind, default_p)
    return _u01("op_sel", _SPOT_BASE_SEED, _SPOT_EPISODE_TOKEN, kind) < p

def _read_float_env(name: str, default: float) -> float:
    v = os.environ.get(name, "")
    if v == "":
        return default
    try:
        x = float(v)
    except Exception:
        return default
    if x < 0.0: x = 0.0
    if x > 1.0: x = 1.0
    return x

def _filter_active_ops(ops):
    """ops: list[{"kind":..., "severity":...}] -> filtered list by OP_PROBS"""
    op_map = _parse_prob_kv(os.environ.get(_OP_PROBS_ENV, ""))
    op_def = _read_float_env(_OP_DEF_ENV, 1.0)
    active = []
    for op in ops:
        kind = op.get("kind", "")
        if not kind:
            continue
        if _op_selected(kind, op_map, op_def):
            active.append(op)
    return active

def _maybe_debug_print(selected_keys, active_ops):
    global _DEBUG_LAST_TOKEN
    if os.environ.get(_DEBUG_ENV, "0") != "1":
        return
    if _DEBUG_LAST_TOKEN == _SPOT_EPISODE_TOKEN:
        return
    _DEBUG_LAST_TOKEN = _SPOT_EPISODE_TOKEN
    print(f"[image_degradation] token={_SPOT_EPISODE_TOKEN} "
          f"views={list(selected_keys)} ops={[op.get('kind') for op in active_ops]}")


def _parse_view_probs(s: str) -> Dict[str, float]:
    """Parse per-view apply probability mapping.

    Format:
      - "agentview_image=0.6,robot0_eye_in_hand_image=0.6"
      - Aliases: full->agentview_image, wrist->robot0_eye_in_hand_image
    """
    s = (s or "").strip()
    if not s:
        return {}

    # Aliases AND expansion: different forks name the same cameras differently.
    alias_to_candidates: dict[str, list[str]] = {
        # third-person / full view
        "full": ["agentview_image", "frontview_image", "render"],
        "agentview": ["agentview_image", "frontview_image", "render"],
        # wrist / eye-in-hand view
        "wrist": ["robot0_eye_in_hand_image", "eye_in_hand_image"],
        "eye_in_hand": ["robot0_eye_in_hand_image", "eye_in_hand_image"],
        "robot0_eye_in_hand": ["robot0_eye_in_hand_image", "eye_in_hand_image"],
    }

    out: Dict[str, float] = {}
    for part in [p.strip() for p in s.split(",") if p.strip()]:
        if "=" in part:
            k, v = part.split("=", 1)
        elif ":" in part:
            k, v = part.split(":", 1)
        else:
            continue
        raw_k = k.strip()
        cand_keys = alias_to_candidates.get(raw_k, [raw_k])
        try:
            pv = float(v.strip())
        except Exception:
            continue
        pv = float(np.clip(pv, 0.0, 1.0))
        for kk in cand_keys:
            out[kk] = pv
    return out


def _parse_op_probs(s: str) -> dict[str, float]:
    s = (s or "").strip()
    if not s:
        return {}

    valid = {
        "blur",
        "motion_blur",
        "compression",
        "frame_drop",
        "spot",
        "splash",
        "fog",
    }

    out: dict[str, float] = {}
    for part in [p.strip() for p in s.split(",") if p.strip()]:
        if "=" in part:
            k, v = part.split("=", 1)
        elif ":" in part:
            k, v = part.split(":", 1)
        else:
            continue

        k = k.strip().lower()
        if k == "stain":
            k = "spot"
        if k == "water":
            k = "splash"
        if k not in valid:
            continue

        try:
            pv = float(v.strip())
        except Exception:
            continue
        out[k] = float(np.clip(pv, 0.0, 1.0))
    return out


def apply_to_obs(obs: dict, ops: list, spot_clean_keys=None, apply_keys=None) -> dict:
    """
    Apply degradations to observation dict (episode-consistent).
    Probability controlled by:
      - LIBERO_IMAGE_DEGRADATION_VIEW_PROBS: "full=0.6,wrist=0.6" (alias) or explicit keys
      - LIBERO_IMAGE_DEGRADATION_OP_PROBS:   "blur=0.8,spot=0.3"
    Optional defaults:
      - LIBERO_IMAGE_DEGRADATION_VIEW_DEFAULT_PROB (default 1.0)
      - LIBERO_IMAGE_DEGRADATION_OP_DEFAULT_PROB   (default 1.0)
    """
    if not ops:
        return obs

    # Ensure episode seed exists (normally set by wrapper.reset())
    global _SPOT_BASE_SEED, _SPOT_EPISODE_TOKEN
    if _SPOT_BASE_SEED is None or _SPOT_EPISODE_TOKEN is None:
        reset_spot_episode(seed=_seed_from_env())

    if spot_clean_keys is None:
        spot_clean_keys = set()

    keys = _target_keys(obs)
    if not keys:
        return obs

    # 1) select active ops for this episode
    active_ops = _filter_active_ops(ops)
    if not active_ops:
        # no op chosen => clean episode
        _maybe_debug_print([], [])
        return obs

    # 2) select which views(keys) to apply for this episode
    view_map = _parse_prob_kv(os.environ.get(_VIEW_PROBS_ENV, ""))
    view_def = _read_float_env(_VIEW_DEF_ENV, 1.0)

    if apply_keys is not None:
        selected_keys = [k for k in keys if k in set(apply_keys)]
    else:
        selected_keys = []
        for k in keys:
            if _view_selected(k, view_map, view_def):
                selected_keys.append(k)

    if not selected_keys:
        # no view chosen => clean episode
        _maybe_debug_print([], active_ops)
        return obs

    _maybe_debug_print(selected_keys, active_ops)

    # 3) apply active ops to selected views
    for k in selected_keys:
        frame = obs.get(k, None)
        if frame is None:
            continue

        out = frame
        for op in active_ops:
            kind = op.get("kind", "")
            severity = int(op.get("severity", 1))

            if kind == "blur":
                out = _gaussian_blur(out, severity, str(k))
            elif kind == "spot":
                # allow per-key spot masking off
                if k in spot_clean_keys:
                    continue
                out = _lens_spot(out, severity, str(k))
            elif kind == "splash":
                if k in spot_clean_keys: 
                    continue
                out = _lens_splash(out, severity, str(k))
            elif kind == "motion_blur":
                out = _motion_blur(out, severity, str(k))
            elif kind == "compression":
                out = _jpeg_compress(out, severity, str(k))
            elif kind == "fog":
                out = _lens_fog(out, severity, str(k))
            # frame_drop 不在这里做
            else:
                # unknown kind -> ignore
                continue

        obs[k] = out

    return obs

def _sample_blur_sigma(severity: int, seed: int) -> float:
    rng = np.random.default_rng(int(seed))
    severity = int(np.clip(severity, 1, 5))
    sigma_ranges = {
        1: (0.30, 0.80),
        2: (0.80, 1.40),
        3: (1.40, 2.20),
        4: (2.20, 3.20),
        5: (3.20, 4.50),
    }
    lo, hi = sigma_ranges[severity]
    return float(rng.uniform(lo, hi))

def _get_blur_sigma(severity: int, obs_key: str) -> float:
    global _SPOT_BASE_SEED
    if _SPOT_BASE_SEED is None:
        reset_spot_episode(seed=None)

    ck = ("blur", str(obs_key), int(severity), int(_SPOT_EPISODE_TOKEN))
    if ck in _SPOT_CACHE:
        return _SPOT_CACHE[ck]

    # 利用 episode_token 生成当前 episode 的稳定种子
    seed = _stable_u32(_SPOT_BASE_SEED, _SPOT_EPISODE_TOKEN, obs_key, "blur", severity)
    sigma = _sample_blur_sigma(severity, seed)
    
    _SPOT_CACHE[ck] = sigma
    
    # Check 机制：每次生成新的 sigma 时打印日志
    if os.environ.get("LIBERO_IMAGE_DEGRADATION_DEBUG", "0") == "1":
        print(f"[CHECK] New Episode {_SPOT_EPISODE_TOKEN} | {obs_key} | Blur Sigma = {sigma:.4f}")
        
    return sigma

def _gaussian_blur(img: np.ndarray, severity: int, obs_key: str) -> np.ndarray:
    # 获取当前 episode 缓存的连续 sigma 值
    sigma = _get_blur_sigma(severity, obs_key)
    
    try:
        import cv2
        # 根据 sigma 动态计算合适的奇数卷积核大小 (与 datasets.py 保持一致)
        k = int(np.ceil(3.0 * sigma) * 2 + 1)
        k = int(max(3, min(k, 31)))  # clamp to avoid huge kernels
        return cv2.GaussianBlur(img, (k, k), sigmaX=sigma, sigmaY=sigma, borderType=cv2.BORDER_REFLECT)
    except Exception:
        try:
            from PIL import Image, ImageFilter
            return np.array(
                Image.fromarray(img).filter(ImageFilter.GaussianBlur(radius=float(sigma))),
                dtype=img.dtype,
            )
        except Exception:
            return img


def _sample_motion_blur_params(severity: int, seed: int) -> dict:
    rng = np.random.default_rng(int(seed))
    severity = int(np.clip(severity, 1, 5))
    cfg = MOTION_BLUR_LEVELS[severity]
    length = int(rng.integers(cfg["length"][0], cfg["length"][1] + 1))
    if length % 2 == 0:
        length += 1
    base_dirs = [0.0, 30.0, 45.0, 90.0, 135.0]
    base_angle = float(rng.choice(base_dirs))
    base_angle += float(rng.uniform(-cfg["angle_jitter"], cfg["angle_jitter"]))
    return {"length": length, "angle": base_angle}

def _get_motion_blur_params(severity: int, obs_key: str) -> dict:
    global _SPOT_BASE_SEED
    if _SPOT_BASE_SEED is None:
        reset_spot_episode(seed=None)

    ck = ("motion_blur", str(obs_key), int(severity), int(_SPOT_EPISODE_TOKEN))
    if ck in _SPOT_CACHE:
        return _SPOT_CACHE[ck]

    seed = _stable_u32(_SPOT_BASE_SEED, _SPOT_EPISODE_TOKEN, obs_key, "motion_blur", severity)
    params = _sample_motion_blur_params(severity, seed)
    _SPOT_CACHE[ck] = params
    return params

def _build_motion_kernel(length: int, angle_deg: float) -> np.ndarray:
    try:
        import cv2
        k = np.zeros((length, length), dtype=np.float32)
        k[length // 2, :] = 1.0
        center = (length / 2 - 0.5, length / 2 - 0.5)
        M = cv2.getRotationMatrix2D(center, angle_deg, 1.0)
        k = cv2.warpAffine(k, M, (length, length))
        s = float(k.sum())
        if s <= 1e-6:
            k[length // 2, :] = 1.0
            s = float(k.sum())
        k /= s
        return k
    except Exception:
        k = np.zeros((length, length), dtype=np.float32)
        k[length // 2, :] = 1.0
        k /= max(float(k.sum()), 1e-6)
        return k

def _motion_blur(img: np.ndarray, severity: int, obs_key: str) -> np.ndarray:
    params = _get_motion_blur_params(severity, obs_key)
    length = int(params["length"])
    angle = float(params["angle"])

    # wrist 默认更重一点
    if "eye_in_hand" in str(obs_key) or "wrist" in str(obs_key):
        length = min(length + 2, 31)

    kernel = _build_motion_kernel(length, angle)
    try:
        import cv2
        out = cv2.filter2D(img, -1, kernel, borderType=cv2.BORDER_REFLECT)
        return out
    except Exception:
        return img

def apply_to_frame(frame: np.ndarray, ops: list, key: str = "render", spot_clean_keys=None) -> np.ndarray:
    if not ops:
        return frame

    global _SPOT_BASE_SEED, _SPOT_EPISODE_TOKEN
    if _SPOT_BASE_SEED is None or _SPOT_EPISODE_TOKEN is None:
        reset_spot_episode(seed=_seed_from_env())

    if spot_clean_keys is None:
        spot_clean_keys = set()

    # view gating for this single key
    view_map = _parse_prob_kv(os.environ.get(_VIEW_PROBS_ENV, ""))
    view_def = _read_float_env(_VIEW_DEF_ENV, 1.0)
    if not _view_selected(key, view_map, view_def):
        return frame

    # op gating
    active_ops = _filter_active_ops(ops)
    if not active_ops:
        return frame

    out = frame
    for op in active_ops:
        kind = op.get("kind", "")
        severity = int(op.get("severity", 1))
        if kind == "blur":
            out = _gaussian_blur(out, severity, str(key))
        elif kind == "spot":
            if key in spot_clean_keys:
                continue
            out = _lens_spot(out, severity, obs_key=str(key))
        elif kind == "splash":
            if key in spot_clean_keys: 
                continue
            out = _lens_splash(out, severity, str(key))
        elif kind == "motion_blur":
            out = _motion_blur(out, severity, str(key))
        elif kind == "compression":
            out = _jpeg_compress(out, severity, str(key))
        elif kind == "fog":
            out = _lens_fog(out, severity, str(key))
        # frame_drop 不在这里做
    return out


def _sample_compression_params(severity: int, seed: int) -> dict:
    rng = np.random.default_rng(int(seed))
    severity = int(np.clip(severity, 1, 5))
    cfg = COMPRESSION_LEVELS[severity]
    q = int(rng.integers(cfg["jpeg_quality"][0], cfg["jpeg_quality"][1] + 1))
    ds = float(rng.uniform(max(0.4, cfg["downsample"] - 0.05), min(1.0, cfg["downsample"] + 0.05)))
    return {"jpeg_quality": q, "downsample": ds}

def _get_compression_params(severity: int, obs_key: str) -> dict:
    global _SPOT_BASE_SEED
    if _SPOT_BASE_SEED is None:
        reset_spot_episode(seed=None)

    ck = ("compression", str(obs_key), int(severity), int(_SPOT_EPISODE_TOKEN))
    if ck in _SPOT_CACHE:
        return _SPOT_CACHE[ck]

    seed = _stable_u32(_SPOT_BASE_SEED, _SPOT_EPISODE_TOKEN, obs_key, "compression", severity)
    params = _sample_compression_params(severity, seed)
    _SPOT_CACHE[ck] = params
    return params

def _jpeg_compress(img: np.ndarray, severity: int, obs_key: str) -> np.ndarray:
    params = _get_compression_params(severity, obs_key)
    q = int(params["jpeg_quality"])
    ds = float(params["downsample"])

    out = img
    try:
        import cv2
        h, w = out.shape[:2]
        if ds < 0.999:
            nw = max(8, int(round(w * ds)))
            nh = max(8, int(round(h * ds)))
            out = cv2.resize(out, (nw, nh), interpolation=cv2.INTER_AREA)
            out = cv2.resize(out, (w, h), interpolation=cv2.INTER_NEAREST)

        ok, enc = cv2.imencode(".jpg", out[..., ::-1], [int(cv2.IMWRITE_JPEG_QUALITY), q])
        if ok:
            dec = cv2.imdecode(enc, cv2.IMREAD_COLOR)
            if dec is not None:
                return dec[..., ::-1]
    except Exception:
        pass

    try:
        from PIL import Image
        import io
        buf = io.BytesIO()
        Image.fromarray(out).save(buf, format="JPEG", quality=q)
        buf.seek(0)
        return np.asarray(Image.open(buf).convert("RGB"), dtype=img.dtype)
    except Exception:
        return img

class ImageDegradationWrapper:
    """Minimal wrapper to guarantee: per-episode spot + obs+render degradation.

    If you wrap your LIBERO env with this class, then:
      - Each episode boundary (reset / reset_to / set_init_state) will re-sample a *new* spot mask.
      - step()/reset() observations get degraded.
      - render() frames get degraded (so mp4 videos show the spot).

    Extra features (opt-in via env vars):
      - Multi-camera mp4 recording from observation dict (one mp4 per camera key).
      - Ensure at least one camera stays clean from "spot" (so the task isn't hopeless).

    Usage:
      ops = default_from_env()
      env = ImageDegradationWrapper(env, ops)
    """

    def __init__(self, env, ops: Sequence[Dict[str, Any]] | None = None):
        self.env = env
        self.ops = list(ops) if ops is not None else default_from_env()

        # --- multi-cam recording (optional)
        self._mc_record = os.getenv("LIBERO_MULTI_CAM_RECORD", "0").lower() in ("1", "true", "yes", "y")
        self._mc_dir = os.getenv("LIBERO_MULTI_CAM_DIR", "rollouts_multi_cam")
        self._mc_fps = int(os.getenv("LIBERO_MULTI_CAM_FPS", "30"))
        self._mc_max_frames = int(os.getenv("LIBERO_MULTI_CAM_MAX_FRAMES", "0"))  # 0 = no limit

        # --- keep some cameras clean from "spot" (optional)
        self._spot_num_clean = int(os.getenv("LIBERO_SPOT_NUM_CLEAN_VIEWS", "1"))
        self._spot_clean_keys_env = os.getenv("LIBERO_SPOT_CLEAN_KEYS", "").strip()

        # --- per-view apply probability (optional)
        # If unset, all *_image keys are degraded (backward compatible).
        self._view_p_default = float(os.getenv("LIBERO_IMAGE_DEGRADATION_VIEW_DEFAULT_PROB", "1.0"))
        self._view_p_map = _parse_view_probs(os.getenv("LIBERO_IMAGE_DEGRADATION_VIEW_PROBS", ""))

        # --- per-op apply probability (optional)
        # If unset, all ops in LIBERO_IMAGE_DEGRADATION are applied (backward compatible).
        self._op_p_default = float(os.getenv("LIBERO_IMAGE_DEGRADATION_OP_DEFAULT_PROB", "1.0"))
        self._op_p_map = _parse_op_probs(os.getenv("LIBERO_IMAGE_DEGRADATION_OP_PROBS", ""))
        self._active_ops: list[Dict[str, Any]] = []
        self._apply_keys: set[str] = set()

        # episode state
        self._episode_open = False
        self._episode_idx = 0
        self._spot_clean_keys: set[str] = set()
        self._frames: Dict[str, list[np.ndarray]] = {}
        self._record_keys: list[str] = []
        self._last_info: dict | None = None
        self._runtime_state = {
            "prev_output": {},
            "freeze_left": {},
            "step_idx": 0,
        }

    # --------------------------
    # episode lifecycle helpers
    # --------------------------
    def set_degradation_spec(
        self,
        spec: str | None = None,
        ops: Sequence[Dict[str, Any]] | None = None,
        view_probs: str | None = None,
        op_probs: str | None = None,
        view_default_prob: float | None = None,
        op_default_prob: float | None = None,
        spot_num_clean_views: int | None = None,
    ) -> None:
        """Update degradation config before starting a new episode.

        This is needed for scheduled evaluation where each episode may use
        a different degradation spec. It intentionally updates the cached
        wrapper fields instead of relying only on environment variables,
        because the wrapper is usually constructed once per task.
        """
        if ops is not None:
            self.ops = [dict(op) for op in ops]
        else:
            self.ops = parse_spec(spec or "none")

        if view_probs is not None:
            self._view_p_map = _parse_view_probs(view_probs)
        if op_probs is not None:
            self._op_p_map = _parse_op_probs(op_probs)
        if view_default_prob is not None:
            self._view_p_default = float(np.clip(float(view_default_prob), 0.0, 1.0))
        if op_default_prob is not None:
            self._op_p_default = float(np.clip(float(op_default_prob), 0.0, 1.0))
        if spot_num_clean_views is not None:
            self._spot_num_clean = int(max(0, spot_num_clean_views))

    def _has_spot(self) -> bool:
        return any(op.get("kind") == "spot" for op in self.ops)

    def _detect_image_keys(self, obs: Dict[str, Any]) -> list[str]:
        keys = []
        for k, v in obs.items():
            if not isinstance(k, str):
                continue
            if not _IMG_KEY_RE.match(k):
                continue
            if not isinstance(v, np.ndarray):
                continue
            if v.ndim != 3 or v.shape[2] < 3:
                continue
            keys.append(k)

        # respect apply-to filter if set
        apply_to = os.getenv("LIBERO_IMAGE_DEGRADATION_APPLY_TO", "").strip()
        if apply_to:
            allow = set(s.strip() for s in apply_to.split(",") if s.strip())
            keys = [k for k in keys if k in allow]

        keys.sort()
        return keys

    def _sample_apply_keys(self, image_keys: list[str]) -> set[str]:
        """Sample which image keys to apply degradations to for this episode.

        Strictly deterministic from the current episode seed/token only.
        """
        if not image_keys:
            return set()

        seed = _stable_u32(_SPOT_BASE_SEED, _SPOT_EPISODE_TOKEN, "apply_keys")
        rng = np.random.default_rng(seed)

        chosen: set[str] = set()
        for k in image_keys:
            try:
                p = float(self._view_p_map.get(k, self._view_p_default))
            except Exception:
                p = float(self._view_p_default)
            p = float(np.clip(p, 0.0, 1.0))
            if rng.random() < p:
                chosen.add(k)
        return chosen



    def _sample_active_ops(self) -> list[Dict[str, Any]]:
        """Sample which ops are enabled for this episode (independently).

        Strictly deterministic from the current episode seed/token only.
        """
        if not self.ops:
            return []

        seed = _stable_u32(_SPOT_BASE_SEED, _SPOT_EPISODE_TOKEN, "active_ops")
        rng = np.random.default_rng(seed)

        chosen: list[Dict[str, Any]] = []
        for op in self.ops:
            kind = str(op.get("kind", "")).lower()
            if kind == "stain":
                kind = "spot"
            p = self._op_p_map.get(kind, self._op_p_default)
            try:
                p = float(p)
            except Exception:
                p = self._op_p_default
            p = float(np.clip(p, 0.0, 1.0))
            if rng.random() < p:
                chosen.append(op)
        return chosen
    
    
    def _choose_clean_keys(self, image_keys: list[str]) -> set[str]:
        if (not self._has_spot()) or (len(image_keys) == 0):
            return set()

        # explicit clean keys, if provided
        if self._spot_clean_keys_env:
            explicit = [s.strip() for s in self._spot_clean_keys_env.split(",") if s.strip()]
            chosen = [k for k in explicit if k in image_keys]
            if chosen:
                return set(chosen)

        # otherwise pick K keys per episode deterministically
        k = int(self._spot_num_clean)
        if k <= 0:
            return set()
        k = min(k, len(image_keys))

        seed = _stable_u32(_SPOT_BASE_SEED, _SPOT_EPISODE_TOKEN, "clean_keys")
        rng = np.random.default_rng(seed)
        idx = rng.choice(len(image_keys), size=k, replace=False)
        return set(image_keys[i] for i in idx.tolist())

    def _reset_runtime_state(self):
        self._runtime_state = {
            "prev_output": {},
            "freeze_left": {},
            "step_idx": 0,
        }

    def _maybe_apply_frame_drop(self, frame: np.ndarray, key: str, severity: int) -> np.ndarray:
        state = self._runtime_state
        freeze_left = state["freeze_left"].get(key, 0)

        if freeze_left > 0 and key in state["prev_output"]:
            state["freeze_left"][key] = freeze_left - 1
            return state["prev_output"][key]

        cfg = FRAME_DROP_LEVELS[int(np.clip(severity, 1, 5))]
        p = float(cfg["event_prob"])

        seed = _stable_u32(
            _SPOT_BASE_SEED,
            _SPOT_EPISODE_TOKEN,
            "frame_drop",
            key,
            state["step_idx"],
        )
        rng = np.random.default_rng(seed)

        if rng.random() < p and key in state["prev_output"]:
            lo, hi = cfg["freeze_len"]
            burst = int(rng.integers(lo, hi + 1))
            state["freeze_left"][key] = max(0, burst - 1)
            return state["prev_output"][key]

        return frame

    def _apply_ops_to_key(self, frame: np.ndarray, key: str) -> np.ndarray:
        out = frame
        for op in self._active_ops:
            kind = str(op.get("kind", "")).lower()
            severity = int(op.get("severity", 1))

            if kind == "frame_drop":
                out = self._maybe_apply_frame_drop(out, key, severity)
            elif kind == "blur":
                out = _gaussian_blur(out, severity, str(key))
            elif kind == "motion_blur":
                out = _motion_blur(out, severity, str(key))
            elif kind == "compression":
                out = _jpeg_compress(out, severity, str(key))
            elif kind == "spot":
                if key not in self._spot_clean_keys:
                    out = _lens_spot(out, severity, str(key))
            elif kind == "splash":
                if key not in self._spot_clean_keys:
                    out = _lens_splash(out, severity, str(key))
            elif kind == "fog":
                out = _lens_fog(out, severity, str(key))
        self._runtime_state["prev_output"][key] = out.copy()
        return out

    def _apply_to_obs_episode(self, obs: dict) -> dict:
        if not isinstance(obs, dict):
            return obs
        if not self._active_ops:
            return obs

        for k in self._apply_keys:
            frame = obs.get(k, None)
            if frame is None or not isinstance(frame, np.ndarray):
                continue
            obs[k] = self._apply_ops_to_key(frame, k)

        self._runtime_state["step_idx"] += 1
        return obs

    def _start_episode(self, obs: Dict[str, Any] | None) -> None:
        # Flush any previous unfinished episode
        if self._episode_open:
            self._flush_videos()

        self._episode_idx += 1
        reset_spot_episode(seed=None)  # ensures a new spot per episode
        self._episode_open = True
        self._last_info = None
        self._reset_runtime_state()

        # prepare recording state / clean keys
        if isinstance(obs, dict):
            self._record_keys = self._detect_image_keys(obs)
        else:
            self._record_keys = []

        # sample which views get degraded this episode
        self._apply_keys = self._sample_apply_keys(self._record_keys)
        self._active_ops = self._sample_active_ops()

        # choose spot-clean keys among the views that are actually degraded, only when spot is enabled this episode
        if any(op.get("kind") == "spot" for op in self._active_ops):
            spot_candidates = [k for k in self._record_keys if k in self._apply_keys]
            self._spot_clean_keys = self._choose_clean_keys(spot_candidates)
        else:
            self._spot_clean_keys = set()

        if self._mc_record:
            self._frames = {k: [] for k in self._record_keys}
        else:
            self._frames = {}
        #print("[degrad]", "ep", self._episode_idx, "token", _SPOT_EPISODE_TOKEN, "apply", sorted(self._apply_keys), "ops", self._active_ops)

    def _record_frames(self, obs: Dict[str, Any]) -> None:
        if not self._mc_record:
            return
        if not self._record_keys:
            return

        for k in self._record_keys:
            v = obs.get(k, None)
            if isinstance(v, np.ndarray) and v.ndim == 3 and v.shape[2] >= 3:
                frame = v[..., :3]
                if frame.dtype != np.uint8:
                    frame = np.clip(frame, 0, 255).astype(np.uint8)
                if self._mc_max_frames > 0 and len(self._frames.get(k, [])) >= self._mc_max_frames:
                    continue
                self._frames[k].append(frame)

    def _flush_videos(self) -> None:
        if not self._mc_record:
            self._episode_open = False
            self._frames = {}
            return

        # determine success if possible
        success = None
        if isinstance(self._last_info, dict) and ("success" in self._last_info):
            try:
                success = bool(self._last_info.get("success"))
            except Exception:
                success = None
        if success is None:
            try:
                if hasattr(self.env, "_check_success"):
                    success = bool(self.env._check_success())
                elif hasattr(self.env, "check_success"):
                    success = bool(self.env.check_success())
            except Exception:
                success = None

        try:
            os.makedirs(self._mc_dir, exist_ok=True)
        except Exception:
            self._episode_open = False
            self._frames = {}
            return

        # try cv2 first, fallback to imageio
        for cam_key, frames in list(self._frames.items()):
            if not frames:
                continue

            h, w = frames[0].shape[:2]
            clean_flag = int(cam_key in self._spot_clean_keys)
            succ_str = "NA" if success is None else ("T" if success else "F")
            fname = f"episode={self._episode_idx:05d}--cam={cam_key}--clean={clean_flag}--success={succ_str}.mp4"
            fpath = os.path.join(self._mc_dir, fname)

            wrote = False
            try:
                import cv2
                fourcc = cv2.VideoWriter_fourcc(*"mp4v")
                vw = cv2.VideoWriter(fpath, fourcc, float(self._mc_fps), (w, h))
                if vw.isOpened():
                    for fr in frames:
                        vw.write(fr[..., ::-1])  # RGB->BGR
                    vw.release()
                    wrote = True
            except Exception:
                wrote = False

            if not wrote:
                try:
                    import imageio.v2 as imageio
                    with imageio.get_writer(fpath, fps=self._mc_fps) as wr:
                        for fr in frames:
                            wr.append_data(fr)
                except Exception:
                    pass

        self._episode_open = False
        self._frames = {}

    # -------------
    # gym-like API
    # -------------
    def reset(self, *args, **kwargs):
        obs = self.env.reset(*args, **kwargs)
        if isinstance(obs, dict):
            self._start_episode(obs)
            obs = self._apply_to_obs_episode(obs)
            self._record_frames(obs)
            return obs

        self._start_episode(None)
        return obs

    def reset_to(self, *args, **kwargs):
        # Some LIBERO envs expose reset_to(state); treat as a new episode.
        if hasattr(self.env, "reset_to"):
            obs = self.env.reset_to(*args, **kwargs)
            if isinstance(obs, dict):
                self._start_episode(obs)
                obs = self._apply_to_obs_episode(obs)
                self._record_frames(obs)
            else:
                self._start_episode(None)
            return obs
        raise AttributeError("Underlying env has no reset_to")

    def set_init_state(self, *args, **kwargs):
        # LIBERO evaluation often uses set_init_state(...) per episode.
        if hasattr(self.env, "set_init_state"):
            obs = self.env.set_init_state(*args, **kwargs)

            # Start a new episode on every set_init_state(...), since evaluation often uses it per episode.
            if isinstance(obs, dict):
                self._start_episode(obs)
                obs = self._apply_to_obs_episode(obs)
                self._record_frames(obs)
            else:
                self._start_episode(None)

            return obs
        raise AttributeError("Underlying env has no set_init_state")
    def step(self, action):
        out = self.env.step(action)

        if isinstance(out, tuple) and len(out) == 5:
            obs, rew, terminated, truncated, info = out
            self._last_info = info if isinstance(info, dict) else None

            if isinstance(obs, dict):
                obs = self._apply_to_obs_episode(obs)
                self._record_frames(obs)

            if bool(terminated) or bool(truncated):
                self._flush_videos()

            return obs, rew, terminated, truncated, info

        if isinstance(out, tuple) and len(out) == 4:
            obs, rew, done, info = out
            self._last_info = info if isinstance(info, dict) else None

            if isinstance(obs, dict):
                obs = self._apply_to_obs_episode(obs)
                self._record_frames(obs)

            if bool(done):
                self._flush_videos()

            return obs, rew, done, info

        return out

    def render(self, *args, **kwargs):
        frame = self.env.render(*args, **kwargs)

        # Tie render to the "full view" key if present, so view-probability controls the video too.
        render_key = "render"
        if self._episode_open:
            for k in ("agentview_image", "frontview_image"):
                if k in self._record_keys:
                    render_key = k
                    break

            # If full-view is not selected this episode, keep render clean.
            if (render_key in ("agentview_image", "frontview_image")) and (render_key not in self._apply_keys):
                return frame

        if not self._episode_open:
            return frame

        if render_key not in self._apply_keys:
            return frame

        return self._apply_ops_to_key(frame, render_key)


    def __getattr__(self, name):
        return getattr(self.env, name)
