"""Model adapters for the multimodal LIBERO benchmark.

The benchmark intentionally does not assume one VLA repository's inference
API.  Implementations consume a small :class:`VLAObservation` object and
return a 7-D LIBERO action.  A model can be supplied as ``module:factory`` or
by using the optional HuggingFace/OpenVLA adapter.
"""

from __future__ import annotations

import dataclasses
import datetime as _datetime
import importlib
import json
import os
import sys
import types
from pathlib import Path
from types import SimpleNamespace
from dataclasses import dataclass
from typing import Any, Callable, Mapping

import numpy as np


# OpenPI 0.5.3 still references datetime.UTC, which is absent on Python 3.10.
# Install the compatibility alias before any lazy OpenPI import is attempted.
if not hasattr(_datetime, "UTC"):
    _datetime.UTC = _datetime.timezone.utc


@dataclass
class VLAObservation:
    """One environment observation in a model-neutral representation."""

    images: dict[str, np.ndarray]
    proprioception: dict[str, np.ndarray]
    language: str
    raw: Mapping[str, Any] | None = None


class VLAAdapter:
    """Minimal inference contract used by the evaluator."""

    name = "unnamed"

    def reset(self) -> None:
        """Reset any temporal/action-chunk state at an episode boundary."""

    def predict(self, observation: VLAObservation) -> np.ndarray:
        raise NotImplementedError

    def get_probe_modules(self) -> dict[str, Any] | None:
        """Optional Layer 3D-Zero hook contract returning {'C1', 'C2', 'C3'}."""
        return None

    def close(self) -> None:
        pass


def make_vla_observation(obs: Mapping[str, Any], language: str = "") -> VLAObservation:
    images: dict[str, np.ndarray] = {}
    proprio: dict[str, np.ndarray] = {}
    for key, value in obs.items():
        if not isinstance(value, np.ndarray):
            continue
        if value.ndim == 3 and value.shape[-1] >= 3 and (key.endswith("_image") or key == "render"):
            images[key] = value[..., :3]
        elif np.issubdtype(value.dtype, np.number):
            proprio[key] = value
    if not language:
        value = obs.get("language_instruction", "")
        if isinstance(value, str):
            language = value
    return VLAObservation(images=images, proprioception=proprio, language=str(language), raw=obs)


class ZeroVLAAdapter(VLAAdapter):
    """Deterministic no-op policy used for environment and logging smoke tests."""

    name = "zero"

    def predict(self, observation: VLAObservation) -> np.ndarray:
        return np.zeros(7, dtype=np.float32)


class RandomVLAAdapter(VLAAdapter):
    """Seeded random policy; useful for testing a full benchmark run."""

    name = "random"

    def __init__(self, seed: int = 0, scale: float = 0.05):
        self.rng = np.random.default_rng(int(seed))
        self.scale = float(scale)

    def predict(self, observation: VLAObservation) -> np.ndarray:
        return np.clip(self.rng.normal(0.0, self.scale, 7), -1.0, 1.0).astype(np.float32)


def _call_flexible(fn: Callable[..., Any], observation: VLAObservation) -> Any:
    """Call external adapters with common signatures."""
    attempts = (
        lambda: fn(observation),
        lambda: fn(observation.raw, observation.language),
        lambda: fn(images=observation.images, proprioception=observation.proprioception,
                   language=observation.language),
        lambda: fn(observation.images, observation.language, observation.proprioception),
    )
    last_error: Exception | None = None
    for attempt in attempts:
        try:
            return attempt()
        except (TypeError, AttributeError) as exc:
            last_error = exc
    if last_error is not None:
        raise last_error
    raise RuntimeError("external adapter call failed")


def _action_from_output(output: Any) -> np.ndarray:
    if isinstance(output, Mapping):
        for key in ("action", "actions", "pred_action", "pred_actions"):
            if key in output:
                output = output[key]
                break
    if hasattr(output, "detach"):
        output = output.detach().cpu().numpy()
    arr = np.asarray(output)
    if arr.ndim > 1:
        arr = arr.reshape(-1, arr.shape[-1])[0]
    arr = arr.reshape(-1)
    if arr.size < 7:
        raise ValueError(f"VLA adapter returned {arr.size} action values; expected at least 7")
    return np.clip(arr[:7], -1.0, 1.0).astype(np.float32)


class ModuleVLAAdapter(VLAAdapter):
    """Load an arbitrary adapter factory specified as ``module:attribute``."""

    def __init__(self, target: str, **kwargs: Any):
        if ":" not in target:
            raise ValueError("module adapter must be written as module:factory")
        module_name, attr_name = target.split(":", 1)
        module = importlib.import_module(module_name)
        factory = getattr(module, attr_name)
        self.model = factory(**kwargs) if callable(factory) else factory
        self.name = target

    def reset(self) -> None:
        if hasattr(self.model, "reset"):
            self.model.reset()

    def predict(self, observation: VLAObservation) -> np.ndarray:
        fn = getattr(self.model, "predict", None) or getattr(self.model, "predict_action", None)
        if fn is None and callable(self.model):
            fn = self.model
        if fn is None:
            raise TypeError("external model needs predict/predict_action or __call__")
        return _action_from_output(_call_flexible(fn, observation))

    def close(self) -> None:
        if hasattr(self.model, "close"):
            self.model.close()


class OpenVLAAdapter(VLAAdapter):
    """Best-effort adapter for HuggingFace/OpenVLA checkpoints.

    OpenVLA-OFT forks expose slightly different processor/model signatures;
    this adapter tries ``predict_action`` first and then a standard generate
    path. If a fork requires custom preprocessing, use ``ModuleVLAAdapter``.
    """

    def __init__(self, model_path: str, *, device: str = "cuda", unnorm_key: str | None = None,
                 torch_dtype: str = "float16", trust_remote_code: bool = True,
                 suite: str | None = None, **_: Any):
        try:
            import torch
            from transformers import AutoModelForVision2Seq, AutoProcessor
        except ImportError as exc:
            # Some benchmark environments contain a newer huggingface-hub
            # alongside the pinned Transformers release used by OpenVLA.  The
            # adapter only needs the stable Transformers APIs below, so keep a
            # process-local metadata shim (matching the OFT adapter) instead
            # of mutating the user's environment or checkpoint files.
            if "huggingface-hub" not in str(exc):
                raise ImportError("OpenVLAAdapter requires transformers and torch") from exc
            import importlib.metadata as _metadata

            original_version = _metadata.version
            _metadata.version = lambda package: (
                "0.23.4" if package == "huggingface-hub" else original_version(package)
            )
            try:
                for module_name in list(sys.modules):
                    if module_name == "transformers" or module_name.startswith("transformers."):
                        sys.modules.pop(module_name, None)
                import torch
                from transformers import AutoModelForVision2Seq, AutoProcessor
            except ImportError as retry_exc:
                raise ImportError("OpenVLAAdapter requires transformers and torch") from retry_exc
            finally:
                _metadata.version = original_version
        self.name = os.path.basename(model_path.rstrip("/")) or model_path
        self.device = device
        self.unnorm_key = unnorm_key
        dtype = getattr(torch, str(torch_dtype), torch.float16)
        self.processor = AutoProcessor.from_pretrained(model_path, trust_remote_code=trust_remote_code)
        self.model = AutoModelForVision2Seq.from_pretrained(
            model_path, torch_dtype=dtype, trust_remote_code=trust_remote_code,
        ).to(device).eval()

    def predict(self, observation: VLAObservation) -> np.ndarray:
        if not observation.images:
            raise ValueError("OpenVLA requires at least one RGB image")
        import torch
        from PIL import Image
        image = observation.images.get("agentview_image")
        if image is None:
            image = next(iter(observation.images.values()))
        # PrismaticImageProcessor follows the HuggingFace image contract and
        # calls ``.convert`` on each input.  LIBERO supplies numpy HWC arrays,
        # so make the conversion at the adapter boundary rather than changing
        # the environment observation contract.
        image = Image.fromarray(_as_uint8_rgb(image), mode="RGB")
        inputs = self.processor(images=image, text=observation.language, return_tensors="pt")
        model_dtype = next(self.model.parameters()).dtype
        inputs = {
            k: (
                v.to(self.device, dtype=model_dtype)
                if hasattr(v, "to") and getattr(v, "is_floating_point", lambda: False)()
                else (v.to(self.device) if hasattr(v, "to") else v)
            )
            for k, v in inputs.items()
        }
        with torch.no_grad():
            if hasattr(self.model, "predict_action"):
                kwargs = {"unnorm_key": self.unnorm_key} if self.unnorm_key else {}
                output = self.model.predict_action(**inputs, **kwargs)
            else:
                output = self.model.generate(**inputs, max_new_tokens=32)
        return _action_from_output(output)

    def close(self) -> None:
        del self.model


def _as_uint8_rgb(image: Any) -> np.ndarray:
    """Convert an observation image to contiguous uint8 HWC RGB."""
    arr = np.asarray(image)
    if arr.ndim == 3 and arr.shape[0] in (1, 3, 4) and arr.shape[-1] not in (3, 4):
        arr = np.transpose(arr, (1, 2, 0))
    if arr.ndim != 3 or arr.shape[-1] < 3:
        raise ValueError(f"expected an HWC RGB image, got shape {arr.shape}")
    arr = arr[..., :3]
    if np.issubdtype(arr.dtype, np.floating) and float(np.nanmax(arr)) <= 1.5:
        arr = arr * 255.0
    return np.ascontiguousarray(np.clip(arr, 0, 255).astype(np.uint8))


def _quat2axisangle(quat: np.ndarray) -> np.ndarray:
    """Robosuite-compatible quaternion (xyzw) to axis-angle conversion."""
    q = np.asarray(quat, dtype=np.float64).reshape(-1).copy()
    if q.size < 4:
        return np.zeros(3, dtype=np.float32)
    q[3] = np.clip(q[3], -1.0, 1.0)
    den = np.sqrt(max(0.0, 1.0 - q[3] * q[3]))
    if den < 1e-8:
        return np.zeros(3, dtype=np.float32)
    return ((q[:3] * 2.0 * np.arccos(q[3])) / den).astype(np.float32)


def _image_from_observation(observation: VLAObservation, *, wrist: bool = False) -> np.ndarray:
    """Extract LIBERO's camera image and apply the 180-degree train-time flip."""
    names = ("robot0_eye_in_hand_image", "wrist_image") if wrist else ("agentview_image", "full_image", "image")
    image = next((observation.images[k] for k in names if k in observation.images), None)
    if image is None:
        # Keep external/module adapters useful with arbitrary camera names.
        image = next(iter(observation.images.values()))
    image = _as_uint8_rgb(image)
    raw = observation.raw or {}
    # Environment observations use the camera convention that the official
    # OpenVLA-OFT evaluator rotates by 180 degrees. Already prepared images
    # (full_image / wrist_image) must not be rotated a second time.
    if any(k in raw for k in ("agentview_image", "robot0_eye_in_hand_image")):
        image = image[::-1, ::-1]
    return image


def _libero_state(observation: VLAObservation) -> np.ndarray:
    """Build the 8-D OpenVLA/π0 LIBERO proprioceptive vector."""
    raw = observation.raw or {}
    if "robot0_proprio" in raw:
        state = np.asarray(raw["robot0_proprio"], dtype=np.float32).reshape(-1)
        if state.size >= 8:
            return np.ascontiguousarray(state[:8])
    required = ("robot0_eef_pos", "robot0_eef_quat", "robot0_gripper_qpos")
    if all(k in raw for k in required):
        state = np.concatenate(
            [
                np.asarray(raw["robot0_eef_pos"], dtype=np.float32).reshape(-1)[:3],
                _quat2axisangle(np.asarray(raw["robot0_eef_quat"])),
                np.asarray(raw["robot0_gripper_qpos"], dtype=np.float32).reshape(-1)[:2],
            ]
        ).astype(np.float32)
        return np.pad(state[:8], (0, max(0, 8 - state.size)), mode="constant")[:8]
    # Missing-proprioception is represented by the perturbation controller as
    # zero/held values in the original fields. Prefer those values when the
    # named fields are available, and only pad in a malformed external obs.
    values = []
    for key in ("robot0_eef_pos", "robot0_eef_quat", "robot0_gripper_qpos", "robot0_joint_pos"):
        if key in observation.proprioception:
            values.extend(np.asarray(observation.proprioception[key]).reshape(-1).tolist())
    return np.pad(np.asarray(values[:8], dtype=np.float32), (0, max(0, 8 - len(values))), mode="constant")[:8]


class OpenVLAOFTAdapter(VLAAdapter):
    """Adapter for the continuous-action OpenVLA-OFT LIBERO checkpoints.

    This follows ``experiments/robot/libero/run_libero_eval.py`` from the
    OpenVLA-OFT repository: two 224px camera inputs, the 8-D EEF state,
    continuous L1 action head, and an 8-action open-loop queue. The external
    repository is imported lazily so the benchmark still works with only
    lightweight dependencies when using ``random`` / ``zero`` policies.
    """

    def __init__(
        self,
        model_path: str,
        *,
        repo_path: str | None = None,
        suite: str | None = None,
        device: str | None = None,
        num_images_in_input: int = 2,
        use_proprio: bool = True,
        num_open_loop_steps: int = 8,
        center_crop: bool = True,
        lora_rank: int = 32,
        load_in_8bit: bool = False,
        load_in_4bit: bool = False,
        use_film: bool = False,
        use_l1_regression: bool = True,
        use_diffusion: bool = False,
        unnorm_key: str | None = None,
        **_: Any,
    ):
        self.name = os.path.basename(str(model_path).rstrip("/")) or str(model_path)
        self.num_open_loop_steps = max(1, int(num_open_loop_steps))
        self._actions: list[np.ndarray] = []

        candidate_roots = [repo_path, os.getenv("OPENVLA_OFT_ROOT"), str(Path(__file__).resolve().parents[3] / "third_party/openvla-oft")]
        for root in candidate_roots:
            if root:
                root = str(Path(root).expanduser())
                if os.path.isdir(root) and root not in sys.path:
                    sys.path.insert(0, root)
                # ``experiments`` is a namespace package in the upstream repo;
                # adding its parent is sufficient and avoids changing cwd.
                if os.path.isdir(os.path.join(root, "experiments")):
                    break
        import importlib.machinery
        import types
        import transformers as _preload_tf_check  # noqa: F401

        class _OptionalTrainStub(type):
            def __getattr__(cls, _name: str) -> "_OptionalTrainStub":
                return cls

            def __call__(cls, *_a: Any, **_kw: Any) -> "_OptionalTrainStub":
                return cls

            def __getitem__(cls, _key: Any) -> "_OptionalTrainStub":
                return cls

            def __iter__(cls):
                return iter(())

        class _OptionalStubType(metaclass=_OptionalTrainStub):
            pass

        _stub_singleton = _OptionalStubType
        for _stub_mod in (
            "dlimp",
            "dlimp.dataset",
            "tensorflow",
            "tensorflow_datasets",
            "tensorflow_graphics",
            "tensorflow_graphics.geometry",
            "tensorflow_graphics.geometry.transformation",
            "tensorflow_graphics.geometry.transformation.rotation_matrix_3d",
            "wandb",
        ):
            if _stub_mod not in sys.modules:
                _m = types.ModuleType(_stub_mod)
                _m.__file__ = "/stub/" + _stub_mod.replace(".", "/") + ".py"
                _m.__spec__ = importlib.machinery.ModuleSpec(_stub_mod, None)
                _m.__getattr__ = lambda name, _s=_stub_singleton: (
                    (_ for _ in ()).throw(AttributeError(name)) if name.startswith("__") else _s
                )
                sys.modules[_stub_mod] = _m
        try:
            import experiments.robot.openvla_utils as _oft_utils
            from experiments.robot.robot_utils import get_action as _get_action
            from experiments.robot.robot_utils import invert_gripper_action, normalize_gripper_action
        except ImportError as exc:
            # Some prebuilt OpenVLA environments pair a recent
            # ``huggingface-hub`` with an older Transformers release. The
            # latter performs a conservative import-time version check even
            # though the APIs used by OFT remain compatible. Retry once with a
            # process-local metadata shim; no package files are modified.
            if "huggingface-hub" not in str(exc):
                raise ImportError(
                    "OpenVLAOFTAdapter requires the OpenVLA-OFT repository and compatible dependencies "
                    "(set repo_path or OPENVLA_OFT_ROOT)."
                ) from exc
            import importlib.metadata as _metadata
            original_version = _metadata.version
            _metadata.version = lambda package: "0.23.4" if package == "huggingface-hub" else original_version(package)
            try:
                for module_name in list(sys.modules):
                    if module_name == "transformers" or module_name.startswith("transformers."):
                        sys.modules.pop(module_name, None)
                import experiments.robot.openvla_utils as _oft_utils
                from experiments.robot.robot_utils import get_action as _get_action
                from experiments.robot.robot_utils import invert_gripper_action, normalize_gripper_action
            finally:
                _metadata.version = original_version

        # Keep imports as attributes; this makes the adapter robust to upstream
        # utility changes and avoids importing heavyweight VLA code for smoke
        # policies.
        self._get_action = _get_action
        self._normalize_gripper_action = normalize_gripper_action
        self._invert_gripper_action = invert_gripper_action

        if isinstance(sys.modules.get("tensorflow"), types.ModuleType) and str(
            getattr(sys.modules.get("tensorflow"), "__file__", "")
        ).startswith("/stub/"):
            from io import BytesIO
            from PIL import Image as _PILImage

            def _pil_resize_image_for_policy(img: np.ndarray, resize_size: int | tuple[int, int]) -> np.ndarray:
                if isinstance(resize_size, int):
                    resize_size = (resize_size, resize_size)
                arr = _as_uint8_rgb(img)
                buf = BytesIO()
                _PILImage.fromarray(arr, mode="RGB").save(buf, format="JPEG", quality=95)
                buf.seek(0)
                dec = _PILImage.open(buf).convert("RGB").resize(
                    (int(resize_size[1]), int(resize_size[0])), _PILImage.Resampling.LANCZOS
                )
                return np.asarray(dec, dtype=np.uint8)

            def _pil_center_crop_image(image: Any) -> Any:
                pil_im = image.convert("RGB") if hasattr(image, "convert") else _PILImage.fromarray(_as_uint8_rgb(image), mode="RGB")
                w, h = pil_im.size
                scale = float(np.sqrt(0.9))
                nw, nh = max(1, int(round(w * scale))), max(1, int(round(h * scale)))
                left = (w - nw) // 2
                top = (h - nh) // 2
                target_sz = int(getattr(_oft_utils, "OPENVLA_IMAGE_SIZE", 224))
                return pil_im.crop((left, top, left + nw, top + nh)).resize(
                    (target_sz, target_sz), _PILImage.Resampling.BILINEAR
                )

            _oft_utils.resize_image_for_policy = _pil_resize_image_for_policy
            _oft_utils.center_crop_image = _pil_center_crop_image

        import torch

        if device is None:
            device = "cuda:0" if torch.cuda.is_available() else "cpu"
        self.device = str(device)
        _oft_utils.DEVICE = torch.device(self.device)
        cfg = SimpleNamespace(
            model_family="openvla",
            pretrained_checkpoint=str(model_path),
            use_l1_regression=bool(use_l1_regression),
            use_diffusion=bool(use_diffusion),
            num_diffusion_steps_train=50,
            num_diffusion_steps_inference=50,
            use_film=bool(use_film),
            num_images_in_input=int(num_images_in_input),
            use_proprio=bool(use_proprio),
            center_crop=bool(center_crop),
            num_open_loop_steps=self.num_open_loop_steps,
            lora_rank=int(lora_rank),
            load_in_8bit=bool(load_in_8bit),
            load_in_4bit=bool(load_in_4bit),
        )
        self.cfg = cfg
        # Do not call upstream ``get_vla`` here: that helper intentionally
        # synchronizes Python files and rewrites ``config.json`` inside a local
        # checkpoint. Benchmark evaluation must be read-only with respect to
        # user weights, so we perform the equivalent registration/loading
        # steps directly.
        from transformers import AutoConfig, AutoImageProcessor, AutoModelForVision2Seq, AutoProcessor
        from prismatic.extern.hf.configuration_prismatic import OpenVLAConfig
        from prismatic.extern.hf.modeling_prismatic import OpenVLAForActionPrediction
        from prismatic.extern.hf.processing_prismatic import PrismaticImageProcessor, PrismaticProcessor
        from prismatic.models.action_heads import DiffusionActionHead, L1RegressionActionHead
        from prismatic.models.projectors import NoisyActionProjector, ProprioProjector
        from prismatic.vla.constants import ACTION_DIM

        AutoConfig.register("openvla", OpenVLAConfig)
        AutoImageProcessor.register(OpenVLAConfig, PrismaticImageProcessor)
        AutoProcessor.register(OpenVLAConfig, PrismaticProcessor)
        AutoModelForVision2Seq.register(OpenVLAConfig, OpenVLAForActionPrediction)
        import torch

        self.model = AutoModelForVision2Seq.from_pretrained(
            str(model_path), torch_dtype=torch.bfloat16, load_in_8bit=bool(load_in_8bit),
            load_in_4bit=bool(load_in_4bit), low_cpu_mem_usage=True, trust_remote_code=True,
        )
        try:
            self.model.vision_backbone.set_num_images_in_input(int(num_images_in_input))
        except Exception:
            pass
        self.model.eval()
        if not load_in_8bit and not load_in_4bit:
            self.model = self.model.to(self.device)
        stats_path = os.path.join(str(model_path), "dataset_statistics.json")
        if os.path.isfile(stats_path):
            import json
            self.model.norm_stats = json.loads(Path(stats_path).read_text())
        else:
            self.model.norm_stats = {}

        def _load_component(pattern: str) -> dict[str, Any]:
            paths = [os.path.join(str(model_path), name) for name in os.listdir(str(model_path)) if pattern in name and "checkpoint" in name]
            if len(paths) != 1:
                raise ValueError(f"expected one {pattern} checkpoint under {model_path}, found {paths}")
            state = torch.load(paths[0], map_location="cpu", weights_only=True)
            return {str(k).removeprefix("module."): v for k, v in state.items()}

        self.action_head = None
        if use_l1_regression:
            self.action_head = L1RegressionActionHead(
                input_dim=self.model.llm_dim, hidden_dim=self.model.llm_dim, action_dim=ACTION_DIM
            ).to(self.device, dtype=torch.bfloat16).eval()
            self.action_head.load_state_dict(_load_component("action_head"))
        elif use_diffusion:
            self.action_head = DiffusionActionHead(
                input_dim=self.model.llm_dim, hidden_dim=self.model.llm_dim, action_dim=ACTION_DIM,
                num_diffusion_steps_train=50,
            ).to(self.device, dtype=torch.bfloat16).eval()
            self.action_head.load_state_dict(_load_component("action_head"))

        self.proprio_projector = None
        if use_proprio:
            self.proprio_projector = ProprioProjector(llm_dim=self.model.llm_dim, proprio_dim=8).to(
                self.device, dtype=torch.bfloat16
            ).eval()
            self.proprio_projector.load_state_dict(_load_component("proprio_projector"))
        self.noisy_action_projector = None
        self.processor = _oft_utils.get_processor(cfg)

        available = list(getattr(self.model, "norm_stats", {}).keys())
        candidates = [str(unnorm_key)] if unnorm_key else []
        if suite:
            candidates.extend([str(suite), f"{suite}_no_noops"])
        candidates.extend(["libero_10_no_noops", "libero_10", "libero_spatial_no_noops"])
        candidates.extend(available)
        self.unnorm_key = next((key for key in candidates if key and key in available), None)
        if self.unnorm_key is None:
            raise ValueError(f"No LIBERO action normalization key found in checkpoint; available={available}")
        cfg.unnorm_key = self.unnorm_key
        # Imported above for compatibility with older OFT versions; keeping a
        # reference documents that proprio normalization happens upstream in
        # get_action rather than in this adapter.
        self._normalize_proprio = _oft_utils.normalize_proprio
        tok = getattr(getattr(self, "processor", None), "tokenizer", None)
        tok_max = int(getattr(tok, "model_max_length", 256) or 256)
        if tok_max > 100_000:
            tok_max = 2048
        self._tokenizer_max_length = tok_max
        self.last_diagnostics: dict[str, Any] = {
            "replan_horizon": self.num_open_loop_steps,
            "tokenizer_max_length": self._tokenizer_max_length,
            "norm_stats_ref": str(getattr(self, "unnorm_key", "")),
            "uses_proprio": bool(self.cfg.use_proprio),
        }

    def get_probe_modules(self) -> dict[str, Any] | None:
        if getattr(self, "model", None) is None:
            return None
        mods: dict[str, Any] = {}
        if hasattr(self.model, "vision_backbone"):
            mods["C1"] = self.model.vision_backbone
        lm = getattr(self.model, "language_model", None)
        lm_inner = getattr(lm, "model", lm)
        if lm_inner is not None and hasattr(lm_inner, "norm"):
            mods["C2"] = lm_inner.norm
        if getattr(self, "action_head", None) is not None:
            mods["C3"] = self.action_head
        return mods or None

    def reset(self) -> None:
        self._actions.clear()

    def predict(self, observation: VLAObservation) -> np.ndarray:
        tok = getattr(getattr(self, "processor", None), "tokenizer", None)
        if tok is not None:
            prompt = f"In: What action should the robot take to {str(observation.language).lower()}?\nOut:"
            try:
                tok_ids = tok(prompt, add_special_tokens=True, truncation=False)["input_ids"]
                self.last_diagnostics["prompt_token_len"] = int(len(tok_ids))
                self.last_diagnostics["tokenizer_truncated"] = bool(len(tok_ids) > self._tokenizer_max_length)
            except Exception:
                pass
        if not self._actions:
            policy_obs = {
                "full_image": _image_from_observation(observation, wrist=False),
                "wrist_image": _image_from_observation(observation, wrist=True),
                "state": _libero_state(observation),
            }
            actions = self._get_action(
                self.cfg,
                self.model,
                policy_obs,
                observation.language,
                processor=self.processor,
                action_head=self.action_head,
                proprio_projector=self.proprio_projector,
                noisy_action_projector=self.noisy_action_projector,
                use_film=self.cfg.use_film,
            )
            for action in list(actions)[: self.num_open_loop_steps]:
                if hasattr(action, "detach"):
                    action = action.detach().cpu().numpy()
                arr = np.asarray(action, dtype=np.float32).reshape(-1)
                if arr.size < 7:
                    raise ValueError(f"OpenVLA-OFT returned malformed action shape {arr.shape}")
                arr = arr[:7]
                # Official OFT evaluation converts gripper [0, 1] to [-1, 1]
                # and flips its sign for the LIBERO controller convention.
                arr = self._normalize_gripper_action(arr, binarize=True)
                arr = self._invert_gripper_action(arr)
                self._actions.append(np.clip(arr, -1.0, 1.0).astype(np.float32))
            if not self._actions:
                raise ValueError("OpenVLA-OFT returned an empty action chunk")
        return self._actions.pop(0)

    def close(self) -> None:
        self._actions.clear()
        for attr in ("model", "action_head", "proprio_projector", "processor"):
            if hasattr(self, attr):
                setattr(self, attr, None)


class _LocalPaliGemmaTokenizer:
    """Small offline tokenizer shim for the LeRobot π0 runtime."""

    def __init__(self, path: Path):
        import sentencepiece

        self._processor = sentencepiece.SentencePieceProcessor(model_file=str(path))

    def __call__(self, texts: Any, *, max_length: int, return_tensors: str, **_: Any) -> dict[str, Any]:
        import torch

        rows: list[list[int]] = []
        masks: list[list[int]] = []
        for text in texts:
            token_ids = self._processor.encode(str(text), add_bos=True)[: int(max_length)]
            padding = int(max_length) - len(token_ids)
            rows.append(token_ids + [0] * padding)
            masks.append([1] * len(token_ids) + [0] * padding)
        if return_tensors != "pt":
            raise ValueError(f"LeRobot π0 tokenizer requires return_tensors='pt', got {return_tensors!r}")
        return {
            "input_ids": torch.tensor(rows, dtype=torch.long),
            "attention_mask": torch.tensor(masks, dtype=torch.long),
        }


def _lerobot_pi0_checkpoint(path: str | os.PathLike[str]) -> bool:
    """Return whether a directory is a self-contained LeRobot π0 export."""

    root = Path(path).expanduser()
    config_path = root / "config.json"
    if not config_path.is_file() or not (root / "model.safetensors").is_file():
        return False
    try:
        config = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    return str(config.get("type", "")).lower() == "pi0" and bool(config.get("input_features"))


class LeRobotPi0Adapter(VLAAdapter):
    """Native inference adapter for ``lerobot/pi0_libero_base`` exports.

    The checkpoint uses LeRobot's post-0.4 split between the 50-step model
    chunk and the shorter execution queue. LeRobot 0.1 incorrectly uses
    ``n_action_steps`` as both quantities, which changes the action-token
    attention context and produces invalid rollouts for this checkpoint.
    Therefore this adapter requires the isolated LeRobot 0.4 runtime and
    applies the legacy checkpoint's embedded normalization statistics at the
    processor boundary.
    """

    def __init__(
        self,
        checkpoint_path: str,
        *,
        device: str | None = None,
        tokenizer_path: str | None = None,
        repo_path: str | None = None,
        num_open_loop_steps: int | None = None,
        empty_cameras_override: int | None = None,
        dtype_override: str | None = None,
        apply_extra_delta_transform: bool = False,
        **_: Any,
    ) -> None:
        import torch
        from safetensors import safe_open
        from safetensors.torch import load_model

        runtime_root = Path(repo_path).expanduser().resolve() if repo_path else (
            Path(__file__).resolve().parents[3] / "benchmarkCode" / "lerobot_044"
        )
        if not (runtime_root / "lerobot" / "policies" / "pi0" / "modeling_pi0.py").is_file():
            raise FileNotFoundError(f"LeRobot 0.4 runtime not found: {runtime_root}")
        existing = sys.modules.get("lerobot")
        if existing is not None:
            existing_path = Path(str(getattr(existing, "__file__", ""))).resolve()
            if runtime_root not in existing_path.parents:
                raise RuntimeError(
                    f"LeRobot was imported from incompatible runtime {existing_path}; "
                    f"expected {runtime_root}"
                )
        if str(runtime_root) not in sys.path:
            sys.path.insert(0, str(runtime_root))

        try:
            import lerobot
            from lerobot.configs.policies import PreTrainedConfig
            from lerobot.policies.pi0.configuration_pi0 import PI0Config
            from lerobot.policies.pi0.modeling_pi0 import PI0Policy
        except ImportError as exc:
            raise ImportError(
                f"LeRobotPi0Adapter requires the isolated LeRobot 0.4 runtime at {runtime_root}"
            ) from exc
        version = str(getattr(lerobot, "__version__", ""))
        if not version.startswith("0.4."):
            raise RuntimeError(f"pi0_libero_base requires LeRobot 0.4.x, loaded {version!r}")

        root = Path(checkpoint_path).expanduser()
        if not _lerobot_pi0_checkpoint(root):
            raise ValueError(f"not a LeRobot π0 checkpoint: {root}")
        self.name = root.name
        self.device = str(device or ("cuda" if torch.cuda.is_available() else "cpu"))
        # This LeRobot export's embedded action statistics and postprocessor
        # describe raw LIBERO delta actions.  Do not infer OpenPI's historical
        # ``extra_delta_transform`` from the model family name: adding the
        # absolute EEF pose at this boundary saturates the relative controller.
        # Keep the switch explicit for auditing other converted checkpoints.
        self.apply_extra_delta_transform = bool(apply_extra_delta_transform)
        config = PreTrainedConfig.from_pretrained(root, local_files_only=True)
        if not isinstance(config, PI0Config):
            raise TypeError(f"expected PI0Config, loaded {type(config).__name__}")
        config.device = self.device
        if int(config.chunk_size) != 50 or int(config.n_action_steps) != 10:
            raise ValueError(
                "unexpected pi0_libero_base chunk contract: "
                f"chunk_size={config.chunk_size}, n_action_steps={config.n_action_steps}"
            )
        if num_open_loop_steps is not None:
            requested_steps = int(num_open_loop_steps)
            if not 1 <= requested_steps <= int(config.chunk_size):
                raise ValueError(
                    "num_open_loop_steps must be between 1 and "
                    f"chunk_size={config.chunk_size}, got {requested_steps}"
                )
            config.n_action_steps = requested_steps
        if empty_cameras_override is not None:
            requested_cameras = int(empty_cameras_override)
            if requested_cameras < 0:
                raise ValueError(
                    f"empty_cameras_override must be non-negative, got {requested_cameras}"
            )
            config.empty_cameras = requested_cameras
        if dtype_override is not None:
            requested_dtype = str(dtype_override).lower()
            if requested_dtype not in {"bfloat16", "float32"}:
                raise ValueError(
                    "dtype_override must be one of: bfloat16, float32; "
                    f"got {dtype_override!r}"
                )
            config.dtype = requested_dtype

        tokenizer_file = Path(tokenizer_path).expanduser() if tokenizer_path else (
            Path.home() / ".cache" / "openpi" / "big_vision" / "paligemma_tokenizer.model"
        )
        if not tokenizer_file.is_file():
            raise FileNotFoundError(
                f"offline PaliGemma tokenizer not found: {tokenizer_file}; pass tokenizer_path explicitly"
            )
        self._tokenizer = _LocalPaliGemmaTokenizer(tokenizer_file)

        weights_path = root / "model.safetensors"
        stats_keys = {
            "state_mean": "normalize_inputs.buffer_observation_state.mean",
            "state_std": "normalize_inputs.buffer_observation_state.std",
            "action_mean": "unnormalize_outputs.buffer_action.mean",
            "action_std": "unnormalize_outputs.buffer_action.std",
        }
        with safe_open(str(weights_path), framework="pt", device="cpu") as checkpoint:
            missing_stats = [key for key in stats_keys.values() if key not in checkpoint.keys()]
            if missing_stats:
                raise ValueError(f"pi0 checkpoint is missing normalization statistics: {missing_stats}")
            stats = {
                name: checkpoint.get_tensor(key).float().numpy().copy()
                for name, key in stats_keys.items()
            }
            target_mean = checkpoint.get_tensor("normalize_targets.buffer_action.mean").float().numpy()
            target_std = checkpoint.get_tensor("normalize_targets.buffer_action.std").float().numpy()
        if not np.allclose(stats["action_mean"], target_mean) or not np.allclose(
            stats["action_std"], target_std
        ):
            raise ValueError("pi0 checkpoint action normalization buffers disagree")
        self._state_mean = stats["state_mean"]
        self._state_std = stats["state_std"]
        self._action_mean = stats["action_mean"]
        self._action_std = stats["action_std"]
        self.last_diagnostics: dict[str, Any] = {}

        self.policy = PI0Policy(config)
        missing, unexpected = load_model(
            self.policy,
            str(weights_path),
            strict=False,
            device=self.device,
        )
        allowed_unexpected = {
            "normalize_inputs.buffer_observation_state.mean",
            "normalize_inputs.buffer_observation_state.std",
            "normalize_targets.buffer_action.mean",
            "normalize_targets.buffer_action.std",
            "unnormalize_outputs.buffer_action.mean",
            "unnormalize_outputs.buffer_action.std",
        }
        if set(unexpected) != allowed_unexpected or missing:
            raise RuntimeError(
                "pi0 checkpoint/runtime mismatch: "
                f"missing={sorted(missing)}, unexpected={sorted(unexpected)}"
            )
        self.policy.to(self.device).eval()

    def reset(self) -> None:
        self.policy.reset()
        self.last_diagnostics = {}

    def _image_tensor(self, observation: VLAObservation, *, wrist: bool) -> Any:
        import torch

        image = _as_uint8_rgb(_image_from_observation(observation, wrist=wrist))
        tensor = torch.from_numpy(image).permute(2, 0, 1).to(
            device=self.device, dtype=torch.float32
        )
        return tensor.unsqueeze(0).div_(255.0)

    def predict(self, observation: VLAObservation) -> np.ndarray:
        import torch

        raw_state = _libero_state(observation)
        normalized_state = (raw_state - self._state_mean) / (self._state_std + 1e-8)
        action_queue = getattr(self.policy, "_action_queue", ())
        queue_length_before = len(action_queue)
        batch = {
            "observation.images.image": self._image_tensor(observation, wrist=False),
            "observation.images.image2": self._image_tensor(observation, wrist=True),
            "observation.state": torch.from_numpy(
                normalized_state
            ).to(
                device=self.device, dtype=torch.float32
            ).unsqueeze(0),
        }
        language = str(observation.language)
        if not language.endswith("\n"):
            language += "\n"
        tokens = self._tokenizer(
            [language],
            max_length=int(self.policy.config.tokenizer_max_length),
            return_tensors="pt",
        )
        batch["observation.language.tokens"] = tokens["input_ids"].to(self.device)
        batch["observation.language.attention_mask"] = tokens["attention_mask"].to(
            device=self.device, dtype=torch.bool
        )
        with torch.inference_mode():
            output = self.policy.select_action(batch)
        action = np.asarray(output.detach().cpu(), dtype=np.float32).reshape(-1)
        if action.size < 7 or not np.all(np.isfinite(action[:7])):
            raise ValueError(f"LeRobot π0 returned malformed action {action}")
        normalized_action = action[:7].copy()
        unnormalized_action = normalized_action * self._action_std + self._action_mean
        controller_action = unnormalized_action.copy()
        if self.apply_extra_delta_transform:
            controller_action[:6] += raw_state[:6]
        clipped_action = np.clip(controller_action, -1.0, 1.0).astype(np.float32)
        self.last_diagnostics = {
            "new_action_chunk": queue_length_before == 0,
            "queue_length_before": queue_length_before,
            "raw_state": raw_state.tolist(),
            "normalized_state": normalized_state.tolist(),
            "normalized_action": normalized_action.tolist(),
            "unnormalized_action": unnormalized_action.tolist(),
            "extra_delta_transform": self.apply_extra_delta_transform,
            "controller_action_before_clip": controller_action.tolist(),
            "clipped_action": clipped_action.tolist(),
        }
        return clipped_action

    def close(self) -> None:
        self.policy = None


class LegacyLeRobotPi0Adapter(VLAAdapter):
    """Run ``pi0_libero_base`` through the released LeRobot 0.1 PI0 API.

    This is a compatibility probe, not the checkpoint's exact training
    runtime: repository history shows that the final weights were produced by
    the development ``pi0_openpi`` implementation in September 2025. LeRobot
    0.1 tied the model action-token horizon to the execution queue, so this
    adapter preserves the 50-token model contract and clears the policy queue
    after ``num_open_loop_steps`` actions.
    """

    def __init__(
        self,
        checkpoint_path: str,
        *,
        device: str | None = None,
        tokenizer_path: str | None = None,
        num_open_loop_steps: int = 10,
        **_: Any,
    ) -> None:
        import torch
        import transformers
        from safetensors import safe_open
        from safetensors.torch import load_model

        try:
            import lerobot
            from lerobot.common.policies.pi0.configuration_pi0 import PI0Config
            from lerobot.common.policies.pi0.modeling_pi0 import PI0Policy
            from lerobot.configs.types import FeatureType, PolicyFeature
        except ImportError as exc:
            raise ImportError(
                "LegacyLeRobotPi0Adapter requires the LeRobot 0.1 runtime"
            ) from exc
        version = str(getattr(lerobot, "__version__", ""))
        if version != "0.1.0":
            raise RuntimeError(f"legacy pi0 adapter requires LeRobot 0.1.0, loaded {version!r}")

        root = Path(checkpoint_path).expanduser()
        if not _lerobot_pi0_checkpoint(root):
            raise ValueError(f"not a LeRobot π0 checkpoint: {root}")
        self.name = root.name
        requested_device = str(device or ("cuda" if torch.cuda.is_available() else "cpu"))
        # LeRobot 0.1 validates only the generic CUDA device name. The headless
        # launcher already maps the requested physical GPU into this process.
        self.device = "cuda" if requested_device.startswith("cuda:") else requested_device
        self._execution_horizon = int(num_open_loop_steps)
        if not 1 <= self._execution_horizon <= 50:
            raise ValueError("num_open_loop_steps must be between 1 and 50")

        tokenizer_file = Path(tokenizer_path).expanduser() if tokenizer_path else (
            Path.home() / ".cache" / "openpi" / "big_vision" / "paligemma_tokenizer.model"
        )
        if not tokenizer_file.is_file():
            raise FileNotFoundError(
                f"offline PaliGemma tokenizer not found: {tokenizer_file}; pass tokenizer_path explicitly"
            )
        self._tokenizer = _LocalPaliGemmaTokenizer(tokenizer_file)

        raw_config = json.loads((root / "config.json").read_text(encoding="utf-8"))

        def policy_features(specs: Mapping[str, Any]) -> dict[str, Any]:
            return {
                str(key): PolicyFeature(
                    type=FeatureType(str(value["type"])),
                    shape=tuple(int(item) for item in value["shape"]),
                )
                for key, value in specs.items()
            }

        config = PI0Config(
            n_obs_steps=1,
            input_features=policy_features(raw_config["input_features"]),
            output_features=policy_features(raw_config["output_features"]),
            device=self.device,
            use_amp=False,
            chunk_size=50,
            # In 0.1 this controls the sampled token horizon, not just execution.
            n_action_steps=50,
            max_state_dim=int(raw_config.get("max_state_dim", 32)),
            max_action_dim=int(raw_config.get("max_action_dim", 32)),
            resize_imgs_with_padding=tuple(raw_config.get("image_resolution", (224, 224))),
            empty_cameras=0,
            tokenizer_max_length=int(raw_config.get("tokenizer_max_length", 48)),
            num_steps=int(raw_config.get("num_inference_steps", 10)),
            freeze_vision_encoder=False,
        )

        original_from_pretrained = transformers.AutoTokenizer.from_pretrained
        transformers.AutoTokenizer.from_pretrained = lambda *args, **kwargs: self._tokenizer
        try:
            self.policy = PI0Policy(config)
        finally:
            transformers.AutoTokenizer.from_pretrained = original_from_pretrained

        legacy_language_model = self.policy.model.paligemma_with_expert.paligemma.language_model
        if not hasattr(legacy_language_model, "model"):
            # Transformers 4.53 exposes GemmaModel directly, while LeRobot
            # 0.1 dereferences ``language_model.model``. Bypass nn.Module's
            # registration here so this compatibility alias cannot alter the
            # checkpoint key space or create a recursive child module.
            object.__setattr__(legacy_language_model, "model", legacy_language_model)

        def tensor_only_norm(module: Any) -> None:
            original_forward = module.forward

            def forward(_module: Any, *args: Any, **kwargs: Any) -> Any:
                value = original_forward(*args, **kwargs)
                return value[0] if isinstance(value, tuple) else value

            module.forward = types.MethodType(forward, module)

        legacy_expert = self.policy.model.paligemma_with_expert.gemma_expert.model
        for legacy_model in (legacy_language_model, legacy_expert):
            tensor_only_norm(legacy_model.norm)
            for layer in legacy_model.layers:
                tensor_only_norm(layer.input_layernorm)
                tensor_only_norm(layer.post_attention_layernorm)

        missing, unexpected = load_model(
            self.policy,
            str(root / "model.safetensors"),
            strict=False,
            device=self.device,
        )
        if missing or unexpected:
            raise RuntimeError(
                "legacy pi0 checkpoint/runtime mismatch: "
                f"missing={sorted(missing)}, unexpected={sorted(unexpected)}"
            )
        with safe_open(str(root / "model.safetensors"), framework="pt", device="cpu") as checkpoint:
            self._state_mean = checkpoint.get_tensor(
                "normalize_inputs.buffer_observation_state.mean"
            ).float().numpy()
            self._state_std = checkpoint.get_tensor(
                "normalize_inputs.buffer_observation_state.std"
            ).float().numpy()
            self._action_mean = checkpoint.get_tensor(
                "unnormalize_outputs.buffer_action.mean"
            ).float().numpy()
            self._action_std = checkpoint.get_tensor(
                "unnormalize_outputs.buffer_action.std"
            ).float().numpy()
        self.policy.to(self.device).eval()
        self.last_diagnostics: dict[str, Any] = {}
        self._actions_used = 0

    def reset(self) -> None:
        self.policy.reset()
        self._actions_used = 0
        self.last_diagnostics = {}

    def _image_tensor(self, observation: VLAObservation, *, wrist: bool) -> Any:
        import torch

        image = _as_uint8_rgb(_image_from_observation(observation, wrist=wrist))
        return torch.from_numpy(image).permute(2, 0, 1).to(
            device=self.device, dtype=torch.float32
        ).unsqueeze(0).div_(255.0)

    def predict(self, observation: VLAObservation) -> np.ndarray:
        import torch

        if self._actions_used >= self._execution_horizon:
            self.policy._action_queue.clear()
            self._actions_used = 0
        raw_state = _libero_state(observation)
        batch = {
            "observation.images.image": self._image_tensor(observation, wrist=False),
            "observation.images.image2": self._image_tensor(observation, wrist=True),
            "observation.state": torch.from_numpy(raw_state).to(
                device=self.device, dtype=torch.float32
            ).unsqueeze(0),
            "task": [str(observation.language)],
        }
        queue_length_before = len(self.policy._action_queue)
        with torch.inference_mode():
            output = self.policy.select_action(batch)
        self._actions_used += 1
        action = np.asarray(output.detach().cpu(), dtype=np.float32).reshape(-1)
        if action.size < 7 or not np.all(np.isfinite(action[:7])):
            raise ValueError(f"legacy LeRobot π0 returned malformed action {action}")
        unnormalized_action = action[:7]
        clipped_action = np.clip(unnormalized_action, -1.0, 1.0).astype(np.float32)
        normalized_state = (raw_state - self._state_mean) / (self._state_std + 1e-8)
        normalized_action = (unnormalized_action - self._action_mean) / (
            self._action_std + 1e-8
        )
        self.last_diagnostics = {
            "runtime": "lerobot-0.1.0",
            "model_action_horizon": 50,
            "execution_horizon": self._execution_horizon,
            "new_action_chunk": queue_length_before == 0,
            "queue_length_before": queue_length_before,
            "raw_state": raw_state.tolist(),
            "normalized_state": normalized_state.tolist(),
            "normalized_action": normalized_action.tolist(),
            "unnormalized_action": unnormalized_action.tolist(),
            "clipped_action": clipped_action.tolist(),
        }
        return clipped_action

    def close(self) -> None:
        self.policy = None


def _infer_openpi_proprio_contract(
    cfg: Any,
    config_name: str,
    policy: Any = None,
) -> dict[str, Any]:
    """Infer whether an OpenPI config/policy actually consumes proprioceptive state.

    Verified against ``openpi@215abfb``:
    - ``pi05_libero`` sets ``Pi0Config(pi05=True, discrete_state_input=False)``:
      neither ``state_proj`` (omitted when ``pi05=True``) nor discrete state
      prompt tokens (omitted when ``discrete_state_input=False``) are active,
      so proprioception consumption is 0% (Gate 0.3 Vision-Only NC).
    - ``pi0_fast_libero`` uses ``Pi0FASTConfig`` + ``TokenizeFASTInputs``
      (``FASTTokenizer``), which always discretizes 8-D state into 256-bin
      prefix tokens (``State: ...``), so ``uses_proprio=True``.
    - Standard ``pi0_libero`` (``pi05=False``) projects state via ``state_proj``,
      so ``uses_proprio=True``.
    """
    model_cfg = getattr(cfg, "model", None)
    cfg_lower = str(config_name).lower()
    model_type = str(getattr(model_cfg, "model_type", "")).lower()
    is_fast = ("fast" in model_type) or ("fast" in cfg_lower)
    if model_cfg is not None and hasattr(model_cfg, "pi05"):
        is_pi05 = bool(getattr(model_cfg, "pi05"))
    else:
        is_pi05 = ("pi05" in cfg_lower) and not is_fast

    if is_fast:
        discrete_state_input = True
    elif model_cfg is not None and hasattr(model_cfg, "discrete_state_input"):
        discrete_state_input = bool(getattr(model_cfg, "discrete_state_input"))
    else:
        discrete_state_input = False

    inner_model = getattr(policy, "_model", None) if policy is not None else None
    if inner_model is not None:
        has_state_proj = getattr(inner_model, "state_proj", None) is not None
    else:
        has_state_proj = (not is_pi05) and (not is_fast)

    if is_fast:
        uses_proprio = True
    elif is_pi05:
        uses_proprio = bool(discrete_state_input or has_state_proj)
    else:
        uses_proprio = bool(has_state_proj or discrete_state_input)

    return {
        "is_pi05": is_pi05,
        "is_fast": is_fast,
        "discrete_state_input": discrete_state_input,
        "has_state_proj": has_state_proj,
        "uses_proprio": uses_proprio,
    }


class OpenPIAdapter(VLAAdapter):
    """Adapter for local OpenPI π0/π0.5 LIBERO checkpoints.

    OpenPI's public LIBERO policy API is used directly (no websocket server is
    needed), while retaining its 5-step replanning convention in the adapter's
    action queue. Set ``repo_path`` when OpenPI is outside the current
    ``PYTHONPATH``.
    """

    def __init__(
        self,
        checkpoint_path: str,
        *,
        repo_path: str | None = None,
        config_name: str = "pi05_libero",
        libero_compat: bool = False,
        pytorch_compile_mode: str | None = None,
        device: str | None = None,
        replan_steps: int = 5,
        resize_size: int = 224,
        norm_stats_path: str | None = None,
        **_: Any,
    ):
        self.name = os.path.basename(str(checkpoint_path).rstrip("/")) or str(checkpoint_path)
        self.replan_steps = max(1, int(replan_steps))
        self.resize_size = int(resize_size)
        self._actions: list[np.ndarray] = []
        root = repo_path or os.getenv("OPENPI_ROOT") or str(Path(__file__).resolve().parents[3] / "third_party/openpi")
        root = str(Path(root).expanduser())
        src = os.path.join(root, "src")
        client_src = os.path.join(root, "packages", "openpi-client", "src")
        for path in (root, src, client_src):
            if os.path.isdir(path) and path not in sys.path:
                sys.path.insert(0, path)
        try:
            import torch
            from openpi.policies import policy_config
            from openpi.shared import normalize as openpi_normalize
            from openpi.training import config as training_config
            from openpi_client import image_tools
        except ImportError as exc:
            raise ImportError(
                "OpenPIAdapter requires the OpenPI checkout and its dependencies "
                "(set repo_path or OPENPI_ROOT)."
            ) from exc
        self._image_tools = image_tools
        cfg = training_config.get_config(config_name)
        if libero_compat:
            # Some pinned OpenPI runtimes expose only the base Pi0.5 config.
            # Reuse that model config, but install the runtime's own LIBERO
            # simulation transforms before the PyTorch policy sees the inputs.
            from openpi.policies import sim_policy
            from openpi import transforms

            def _libero_data_transforms(model_config):
                return transforms.Group(inputs=[
                    sim_policy.SimVisionInputs(
                        model_type=model_config.model_type,
                        state_dim=8,
                    )
                ])

            data = training_config.SimpleDataConfig(
                repo_id="libero",
                base_config=training_config.DataConfig(prompt_required=True),
                data_transforms=_libero_data_transforms,
            )
            cfg = dataclasses.replace(cfg, data=data)
        if pytorch_compile_mode is not None:
            cfg = dataclasses.replace(
                cfg,
                model=dataclasses.replace(
                    cfg.model,
                    pytorch_compile_mode=pytorch_compile_mode,
                ),
            )
        if device is None:
            device = "cuda" if torch.cuda.is_available() else "cpu"
        self.device = str(device)
        checkpoint_dir = Path(checkpoint_path).expanduser()
        # Converted PyTorch checkpoints may omit OpenPI's asset directory.
        # Normalization statistics are model/config specific: pi0 and pi0.5
        # must never silently share them even though both expose 7-D LIBERO
        # actions at the adapter boundary.
        norm_stats = None
        norm_source: Path | None = None
        local_norm = checkpoint_dir / "assets" / "physical-intelligence" / "libero" / "norm_stats.json"
        if norm_stats_path:
            requested = Path(norm_stats_path).expanduser()
            norm_source = requested if requested.name == "norm_stats.json" else requested / "norm_stats.json"
        elif local_norm.exists():
            norm_source = local_norm
        elif config_name == "pi0_libero":
            norm_source = Path(__file__).resolve().parents[3] / "configs" / "assets" / "pi0_libero" / "norm_stats.json"
        elif config_name == "pi05_libero":
            norm_source = (
                Path(root)
                / "checkpoints"
                / "pi05_libero_pytorch_retry2"
                / "assets"
                / "physical-intelligence"
                / "libero"
                / "norm_stats.json"
            )
        if norm_source is not None:
            if not norm_source.is_file():
                raise FileNotFoundError(
                    f"normalization statistics for {config_name!r} not found: {norm_source}"
                )
            norm_stats = openpi_normalize.load(norm_source.parent)
        self.config_name = str(config_name)
        self.libero_compat = bool(libero_compat)
        self.pytorch_compile_mode = pytorch_compile_mode
        self.norm_stats_path = str(norm_source) if norm_source is not None else None
        self.policy = policy_config.create_trained_policy(
            cfg, str(checkpoint_path), pytorch_device=self.device, norm_stats=norm_stats
        )
        self._is_pytorch_model = bool(getattr(self.policy, "_is_pytorch_model", False))
        self.supports_torch_hooks = bool(self._is_pytorch_model)
        max_tok = int(getattr(getattr(cfg, "model", None), "max_token_len", 180 if "fast" in self.config_name else 200))
        proprio_info = _infer_openpi_proprio_contract(cfg, self.config_name, self.policy)
        self.uses_proprio = bool(proprio_info["uses_proprio"])
        self.discrete_state_input = bool(proprio_info["discrete_state_input"])
        self.has_state_proj = bool(proprio_info["has_state_proj"])
        self.last_diagnostics: dict[str, Any] = {
            "config_name": self.config_name,
            "is_pytorch": self._is_pytorch_model,
            "is_pi05": bool(proprio_info["is_pi05"]),
            "is_fast": bool(proprio_info["is_fast"]),
            "replan_horizon": self.replan_steps,
            "tokenizer_max_length": max_tok,
            "norm_stats_ref": self.norm_stats_path,
            "uses_proprio": self.uses_proprio,
            "discrete_state_input": self.discrete_state_input,
            "has_state_proj": self.has_state_proj,
        }

    def get_probe_modules(self) -> dict[str, Any] | None:
        if not self._is_pytorch_model or getattr(self, "policy", None) is None:
            return None
        model = getattr(self.policy, "_model", None)
        if model is None:
            return None
        pwe = getattr(model, "paligemma_with_expert", None)
        if pwe is None:
            return None
        mods: dict[str, Any] = {}
        pg = getattr(pwe, "paligemma", None)
        pg_model = getattr(pg, "model", pg)
        for attr in ("multi_modal_projector", "vision_tower"):
            if pg_model is not None and hasattr(pg_model, attr):
                mods["C1"] = getattr(pg_model, attr)
                break
        lm = getattr(pg_model, "language_model", None) if pg_model is not None else None
        lm_inner = getattr(lm, "model", lm)
        if lm_inner is not None and hasattr(lm_inner, "norm"):
            mods["C2"] = lm_inner.norm
        ge = getattr(pwe, "gemma_expert", None)
        ge_inner = getattr(ge, "model", ge)
        if ge_inner is not None and hasattr(ge_inner, "norm"):
            mods["C3"] = ge_inner.norm
        return mods or None

    def reset(self) -> None:
        self._actions.clear()

    def _prepare_image(self, observation: VLAObservation, *, wrist: bool) -> np.ndarray:
        image = _image_from_observation(observation, wrist=wrist)
        image = self._image_tools.resize_with_pad(image, self.resize_size, self.resize_size)
        return self._image_tools.convert_to_uint8(image)

    def predict(self, observation: VLAObservation) -> np.ndarray:
        if not self._actions:
            element = {
                "observation/image": self._prepare_image(observation, wrist=False),
                "observation/wrist_image": self._prepare_image(observation, wrist=True),
                "observation/state": _libero_state(observation),
                "prompt": str(observation.language),
            }
            result = self.policy.infer(element)
            chunk = np.asarray(result["actions"], dtype=np.float32)
            if chunk.ndim == 3:
                chunk = chunk[0]
            if chunk.ndim == 1:
                chunk = chunk[None, :]
            if chunk.ndim != 2 or chunk.shape[-1] < 7:
                raise ValueError(f"OpenPI returned malformed action chunk shape {chunk.shape}")
            for action in chunk[: self.replan_steps]:
                self._actions.append(np.clip(action[:7], -1.0, 1.0).astype(np.float32))
            if not self._actions:
                raise ValueError("OpenPI returned an empty action chunk")
        return self._actions.pop(0)

    def close(self) -> None:
        self._actions.clear()
        if hasattr(self, "policy"):
            self.policy = None


def create_adapter(name: str, **kwargs: Any) -> VLAAdapter:
    """Factory used by the CLI evaluator."""
    key = str(name).lower()
    if key in {"zero", "noop", "dummy"}:
        return ZeroVLAAdapter()
    if key == "random":
        return RandomVLAAdapter(seed=int(kwargs.pop("seed", 0)), scale=float(kwargs.pop("scale", .05)))
    if key in {"openvla", "openvla_generic"}:
        path = kwargs.pop("model_path", None) or kwargs.pop("checkpoint", None)
        if not path:
            raise ValueError("OpenVLA adapter needs model_path=/checkpoint")
        return OpenVLAAdapter(path, **kwargs)
    if key in {"openvla_oft", "oft"}:
        path = kwargs.pop("model_path", None) or kwargs.pop("checkpoint", None)
        if not path:
            raise ValueError("OpenVLA-OFT adapter needs model_path=/checkpoint")
        return OpenVLAOFTAdapter(path, **kwargs)
    if key in {
        "openpi", "pi0", "pi05", "pi0_libero", "pi05_libero",
        "pi0_fast", "pi0-fast", "pi0_fast_libero",
    }:
        path = kwargs.pop("checkpoint_path", None) or kwargs.pop("model_path", None) or kwargs.pop("checkpoint", None)
        if not path:
            raise ValueError("OpenPI adapter needs checkpoint_path=/checkpoint")
        if key in {"pi0_fast", "pi0-fast", "pi0_fast_libero"}:
            kwargs.setdefault("config_name", "pi0_fast_libero")
            kwargs.setdefault("replan_steps", 10)
        else:
            kwargs.setdefault("config_name", "pi05_libero" if key in {"pi05", "pi05_libero", "openpi"} else "pi0_libero")
        return OpenPIAdapter(path, **kwargs)
    if key in {"intact_zero", "intact-zero", "intact_zero_junhanpro"}:
        from .models.intact_zero_adapter import INTACTZeroAdapter

        path = kwargs.pop("checkpoint_path", None) or kwargs.pop("model_path", None) or kwargs.pop("checkpoint", None)
        if not path:
            raise ValueError("INTACT-zero adapter needs checkpoint_path=/checkpoint")
        return INTACTZeroAdapter(path, **kwargs)
    if ":" in name:
        return ModuleVLAAdapter(name, **kwargs)
    raise ValueError(
        f"Unknown VLA adapter '{name}'. Use random, zero, openvla_oft, openpi, or module:factory."
    )
