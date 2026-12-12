import os
import numpy as np
import robosuite as suite
import matplotlib.cm as cm

from robosuite.utils.errors import RandomizationError

import libero.libero.envs.bddl_utils as BDDLUtils
from libero.libero.envs import *

import time
from io import BytesIO
import cv2
import ctypes
try:
    from wand.api import library as wandlibrary
    from wand.image import Image as WandImage
except (ImportError, OSError):
    # ``wand`` is used only by the historical LIBERO-Plus motion-blur knob.
    # Keep the simulator importable in model-specific environments (OpenPI in
    # particular) that do not ship the ImageMagick shared library. The current
    # multimodal benchmark has its own OpenCV/PIL implementation below.
    wandlibrary = None
    WandImage = None
from skimage.filters import gaussian
from scipy.ndimage import zoom as scizoom

# Image degradations (blur / spot) applied inside env wrapper so that both
# the policy input and the saved rollout videos reflect the degradation.
from libero.libero.envs.image_degradation import apply_to_obs as _img_deg_apply_to_obs
from libero.libero.envs.image_degradation import default_from_env as _img_deg_default_from_env
from libero.libero.envs.image_degradation import parse_spec as _img_deg_parse_spec
from libero.libero.envs.multimodal_perturbations import (
    MultimodalPerturbationController,
    PerturbationSchedule,
    parse_perturbation_spec,
)

# Tell Python about the C method when ImageMagick is available.
if wandlibrary is not None:
    wandlibrary.MagickMotionBlurImage.argtypes = (ctypes.c_void_p,  # wand
                                                  ctypes.c_double,  # radius
                                                  ctypes.c_double,  # sigma
                                                  ctypes.c_double)  # angle

    class MotionImage(WandImage):
        def motion_blur(self, radius=0.0, sigma=0.0, angle=0.0):
            wandlibrary.MagickMotionBlurImage(self.wand, radius, sigma, angle)
else:
    MotionImage = None

def motion_blur(x, severity=1):
    # c = [(10, 3), (15, 5), (15, 8), (15, 12), (20, 15)][severity - 1]
    # c = [(15, 5), (20, 8), (25, 12), (30, 15), (35, 20)][severity - 1]
    c = [
        (5, 2),
        (8, 3),
        (10, 4),
        (12, 5),
        (15, 6),
        (18, 8),
        (20, 10),
        (25, 12),
        (30, 15),
        (35, 20)
    ][severity - 1]

    if MotionImage is not None:
        output = BytesIO()
        x.save(output, format='PNG')
        x = MotionImage(blob=output.getvalue())
        x.motion_blur(radius=c[0], sigma=c[1], angle=np.random.uniform(-45, 45))
        x = cv2.imdecode(np.frombuffer(x.make_blob(), np.uint8), cv2.IMREAD_UNCHANGED)
    else:
        # Numerically simple fallback for environments without MagickWand.
        arr = np.asarray(x.convert("RGB"))
        length = max(3, int(2 * round(c[1]) + 1))
        kernel = np.zeros((length, length), dtype=np.float32)
        kernel[length // 2, :] = 1.0 / length
        angle = float(np.random.uniform(-45, 45))
        matrix = cv2.getRotationMatrix2D((length / 2 - .5, length / 2 - .5), angle, 1.0)
        kernel = cv2.warpAffine(kernel, matrix, (length, length))
        kernel /= max(float(kernel.sum()), 1e-6)
        return np.clip(cv2.filter2D(arr, -1, kernel, borderType=cv2.BORDER_REFLECT), 0, 255)

    if x.shape != (224, 224):
        return np.clip(x[..., [2, 1, 0]], 0, 255)  # BGR to RGB
    else:  # greyscale to RGB
        return np.clip(np.array([x, x, x]).transpose((1, 2, 0)), 0, 255)

def gaussian_blur(x, severity=1):
    c = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10][severity - 1]

    x = gaussian(np.array(x) / 255., sigma=c, channel_axis=-1)
    return np.clip(x, 0, 1) * 255

def clipped_zoom(img, zoom_factor):
    h = img.shape[0]
    # ceil crop height(= crop width)
    ch = int(np.ceil(h / float(zoom_factor)))

    top = (h - ch) // 2
    img = scizoom(img[top:top + ch, top:top + ch], (zoom_factor, zoom_factor, 1), order=1)
    # trim off any extra pixels
    trim_top = (img.shape[0] - h) // 2

    return img[trim_top:trim_top + h, trim_top:trim_top + h]

def zoom_blur(x, severity=1):
    c = [np.arange(1, 1.11, 0.01),
         np.arange(1, 1.16, 0.01),
         np.arange(1, 1.21, 0.02),
         np.arange(1, 1.26, 0.02),
         np.arange(1, 1.31, 0.03),
         np.arange(1, 1.36, 0.01),
         np.arange(1, 1.41, 0.01),
         np.arange(1, 1.46, 0.02),
         np.arange(1, 1.51, 0.02),
         np.arange(1, 1.56, 0.03)][severity - 1]

    x = (np.array(x) / 255.).astype(np.float32)
    out = np.zeros_like(x)
    for zoom_factor in c:
        out += clipped_zoom(x, zoom_factor)

    x = (x + out) / (len(c) + 1)
    return np.clip(x, 0, 1) * 255

def plasma_fractal(mapsize=256, wibbledecay=3):
    """
    Generate a heightmap using diamond-square algorithm.
    Return square 2d array, side length 'mapsize', of floats in range 0-255.
    'mapsize' must be a power of two.
    """
    assert (mapsize & (mapsize - 1) == 0)
    maparray = np.empty((mapsize, mapsize), dtype=np.float_)
    maparray[0, 0] = 0
    stepsize = mapsize
    wibble = 100

    def wibbledmean(array):
        return array / 4 + wibble * np.random.uniform(-wibble, wibble, array.shape)

    def fillsquares():
        """For each square of points stepsize apart,
           calculate middle value as mean of points + wibble"""
        cornerref = maparray[0:mapsize:stepsize, 0:mapsize:stepsize]
        squareaccum = cornerref + np.roll(cornerref, shift=-1, axis=0)
        squareaccum += np.roll(squareaccum, shift=-1, axis=1)
        maparray[stepsize // 2:mapsize:stepsize,
        stepsize // 2:mapsize:stepsize] = wibbledmean(squareaccum)

    def filldiamonds():
        """For each diamond of points stepsize apart,
           calculate middle value as mean of points + wibble"""
        mapsize = maparray.shape[0]
        drgrid = maparray[stepsize // 2:mapsize:stepsize, stepsize // 2:mapsize:stepsize]
        ulgrid = maparray[0:mapsize:stepsize, 0:mapsize:stepsize]
        ldrsum = drgrid + np.roll(drgrid, 1, axis=0)
        lulsum = ulgrid + np.roll(ulgrid, -1, axis=1)
        ltsum = ldrsum + lulsum
        maparray[0:mapsize:stepsize, stepsize // 2:mapsize:stepsize] = wibbledmean(ltsum)
        tdrsum = drgrid + np.roll(drgrid, 1, axis=1)
        tulsum = ulgrid + np.roll(ulgrid, -1, axis=0)
        ttsum = tdrsum + tulsum
        maparray[stepsize // 2:mapsize:stepsize, 0:mapsize:stepsize] = wibbledmean(ttsum)

    while stepsize >= 2:
        fillsquares()
        filldiamonds()
        stepsize //= 2
        wibble /= wibbledecay

    maparray -= maparray.min()
    return maparray / maparray.max()

def fog(x, severity=1):
    # c = [(1.5, 2), (2., 2), (2.5, 1.7), (2.5, 1.5), (3., 1.4)][severity - 1]
    c = [(0.5, 3), (1.0, 2.8), (1.5, 2.5), (2.0, 2.2), (2.5, 2.0), (3.0, 1.8), (3.5, 1.6), (4.0, 1.5), (4.5, 1.4), (5.0, 1.3)][severity - 1]

    x = np.array(x) / 255.
    max_val = x.max()
    height_x, weight_x = x.shape[0], x.shape[1]
    x += c[0] * plasma_fractal(wibbledecay=c[1])[:height_x, :weight_x][..., np.newaxis]
    return np.clip(x * max_val / (max_val + c[0]), 0, 1) * 255

def glass_blur(x, severity=1):
    # sigma, max_delta, iterations
    # c = [(0.7, 1, 2), (0.9, 2, 1), (1, 2, 3), (1.1, 3, 2), (1.5, 4, 2)][severity - 1]
    c = [(0.5, 1, 3), (0.7, 1, 3), (0.9, 2, 3), (1.0, 2, 2), (1.1, 3, 2), (1.3, 3, 2), (1.5, 4, 2), (1.8, 4, 2), (2.2, 5, 1), (2.5, 5, 1)][severity - 1]

    x = np.uint8(gaussian(np.array(x) / 255., sigma=c[0], channel_axis=-1) * 255)

    height_x, weight_x = x.shape[0], x.shape[1]

    # locally shuffle pixels
    for i in range(c[2]):
        for h in range(height_x - c[1], c[1], -1):
            for w in range(weight_x - c[1], c[1], -1):
                dx, dy = np.random.randint(-c[1], c[1], size=(2,))
                h_prime, w_prime = h + dy, w + dx
                # swap
                x[h, w], x[h_prime, w_prime] = x[h_prime, w_prime], x[h, w]

    return np.clip(gaussian(x / 255., sigma=c[0], channel_axis=-1), 0, 1) * 255

class ControlEnv:
    def __init__(
        self,
        bddl_file_name,
        robots=["Panda"],
        controller="OSC_POSE",
        gripper_types="default",
        initialization_noise=None,
        use_camera_obs=True,
        has_renderer=False,
        has_offscreen_renderer=True,
        render_camera="frontview",
        render_collision_mesh=False,
        render_visual_mesh=True,
        render_gpu_device_id=-1,
        control_freq=20,
        horizon=1000,
        ignore_done=False,
        hard_reset=True,
        camera_names=[
            "agentview",
            "robot0_eye_in_hand",
        ],
        camera_heights=128,
        camera_widths=128,
        camera_depths=False,
        camera_segmentations=None,
        renderer="mujoco",
        renderer_config=None,
        **kwargs,
    ):
        bddl_file_name = str(bddl_file_name)
        # Benchmark perturbations are kept separate from the historical
        # LIBERO-plus image degradation knob.  Pop these options before
        # forwarding kwargs to robosuite so older environments remain happy.
        multimodal_spec = kwargs.pop("multimodal_perturbation", kwargs.pop("multimodal_perturbations", None))
        multimodal_schedule = kwargs.pop("multimodal_schedule", None)
        multimodal_seed = kwargs.pop("multimodal_seed", None)
        multimodal_episode_offset = int(kwargs.pop("multimodal_episode_offset", 0))
        multimodal_episode_stride = int(max(1, kwargs.pop("multimodal_episode_stride", 1)))
        # Gate 0.1: NEVER infer distractor pool from substring matching (which
        # previously matched "distractor_instruction" and injected 5 buried
        # MuJoCo boxes). Only honor an explicit benchmark_distractor_pool > 0.
        distractor_pool = kwargs.get("benchmark_distractor_pool", 0)
        kwargs["benchmark_distractor_pool"] = int(max(0, 0 if distractor_pool is None else int(distractor_pool)))
        if "_view_" in bddl_file_name and "_initstate_" in bddl_file_name:
            bddl_file_name, angle_view_initstate = bddl_file_name.split("_view_")
            bddl_file_name = bddl_file_name + ".bddl"
            angle_view, init_state = angle_view_initstate.split("_initstate_")
            init_state = init_state.split(".")[0]
            if "_noise_" in init_state:
                init_state, noise = init_state.split("_noise_")
                noise = int(noise)
            else:
                noise = 0
            horizon_view, vertical_view, scale_factor, end_point_rot, end_point_vertical = angle_view.split("_")
            scale_factor = float(int(scale_factor)/100)
            if int(init_state) != 0:
                robots = [robots[0]+str(init_state)]
            # print("horizon_view, vertical_view, scale_factor, end_point_rot, end_point_vertical, robots", bddl_file_name, horizon_view, vertical_view, scale_factor, end_point_rot, end_point_vertical, robots)
        else:
            horizon_view = 0
            vertical_view = 0
            scale_factor = 1.0
            end_point_rot = 0
            end_point_vertical = 0
            init_state = 0
            noise = 0
            if int(init_state) != 0:
                robots = [robots[0]+str(init_state)]
                
        self.noise = noise

        # Optional: image degradation configuration (independent from self.noise).
        # Priority:
        #   1) explicit kwarg: image_degradation=...
        #   2) env var: LIBERO_IMAGE_DEGRADATION="blur:3" / "spot:2" / "blur:2,spot:3" / "none"
        img_deg_cfg = kwargs.pop("image_degradation", None)
        if img_deg_cfg is None:
            self._image_degradation = _img_deg_default_from_env()
        elif isinstance(img_deg_cfg, str):
            self._image_degradation = _img_deg_parse_spec(img_deg_cfg)
        else:
            # allow passing list[dict] directly
            self._image_degradation = img_deg_cfg

        assert os.path.exists(
            bddl_file_name
        ), f"[error] {bddl_file_name} does not exist!"
        self.bddl_file_name = bddl_file_name

        controller_configs = suite.load_controller_config(default_controller=controller)

        problem_info = BDDLUtils.get_problem_info(bddl_file_name)
        # Check if we're using a multi-armed environment and use env_configuration argument if so

        # Create environment
        self.problem_name = problem_info["problem_name"]
        self.domain_name = problem_info["domain_name"]
        self.language_instruction = problem_info["language_instruction"]
        self.env = TASK_MAPPING[self.problem_name](
            bddl_file_name,
            horizon_view = horizon_view,
            vertical_view = vertical_view,
            scale_factor = scale_factor,
            end_point_rot = end_point_rot,
            end_point_vertical=end_point_vertical,
            init_state = init_state,
            robots=robots,
            controller_configs=controller_configs,
            gripper_types=gripper_types,
            initialization_noise=initialization_noise,
            use_camera_obs=use_camera_obs,
            has_renderer=has_renderer,
            has_offscreen_renderer=has_offscreen_renderer,
            render_camera=render_camera,
            render_collision_mesh=render_collision_mesh,
            render_visual_mesh=render_visual_mesh,
            render_gpu_device_id=render_gpu_device_id,
            control_freq=control_freq,
            horizon=horizon,
            ignore_done=ignore_done,
            hard_reset=hard_reset,
            camera_names=camera_names,
            camera_heights=camera_heights,
            camera_widths=camera_widths,
            camera_depths=camera_depths,
            camera_segmentations=camera_segmentations,
            renderer=renderer,
            renderer_config=renderer_config,
            **kwargs,
        )

        self._multimodal_episode_local_idx = -1
        self._multimodal_episode_offset = multimodal_episode_offset
        self._multimodal_episode_stride = multimodal_episode_stride
        self._multimodal_episode_idx = multimodal_episode_offset - multimodal_episode_stride
        self._multimodal_reset_pending = False
        self._multimodal = MultimodalPerturbationController(
            self,
            spec=multimodal_spec,
            schedule=multimodal_schedule,
            seed=multimodal_seed,
            episode_index=self._multimodal_episode_idx,
        )

    @property
    def obj_of_interest(self):
        return self.env.obj_of_interest

    def set_wait_phase(self, active: bool):
        """Gate 0.1: suspend action/observation perturbations during settling steps."""
        self._multimodal.set_wait_phase(active)

    def on_wait_complete(self, settled_obs):
        """Gate 0.1: finalize settling phase and produce step-0 policy observation."""
        return self._multimodal.on_wait_complete(settled_obs)

    def step(self, action):
        # print("=====STEP=====", self.noise)
        self._multimodal.update_dynamic_scene()
        action = self._multimodal.process_action(action)
        obs = self.env.step(action)
        # The underlying robosuite env returns (obs, reward, done, info).
        # Keep this tuple intact while perturbing only its observation dict.
        if isinstance(obs, (tuple, list)) and len(obs) > 0 and isinstance(obs[0], dict):
            obs_values = list(obs)
            obs_values[0] = self._multimodal.process_observation(obs_values[0])
            obs = tuple(obs_values)
            if len(obs) in (4, 5):
                info_index = 4 if len(obs) == 5 else 3
                info = dict(obs[info_index]) if isinstance(obs[info_index], dict) else {}
                info["multimodal"] = self._multimodal.metadata()
                obs_values[info_index] = info
                obs = tuple(obs_values)
        elif isinstance(obs, dict):
            obs = self._multimodal.process_observation(obs)
        if self.noise != 0:
            from PIL import Image
            obs_dict = obs[0] if isinstance(obs, (tuple, list)) else obs
            img_array = obs_dict["agentview_image"]
            if img_array.dtype != np.uint8:
                img_array = (img_array * 255).astype(np.uint8)
            pil_image = Image.fromarray(img_array)
            if self.noise <= 10:
                blurred_array = motion_blur(pil_image, severity=self.noise)
            elif self.noise <= 20:
                blurred_array = gaussian_blur(pil_image, severity=self.noise-10)
                blurred_array = blurred_array.astype(np.uint8)
            elif self.noise <= 30:
                blurred_array = zoom_blur(pil_image, severity=self.noise-20)
                blurred_array = blurred_array.astype(np.uint8)
            elif self.noise <= 40:
                blurred_array = fog(pil_image, severity=self.noise-30)
                blurred_array = blurred_array.astype(np.uint8)
            elif self.noise <= 50:
                blurred_array = glass_blur(pil_image, severity=self.noise-40)
                blurred_array = blurred_array.astype(np.uint8)
            obs_dict["agentview_image"] = blurred_array

        # Apply degradations to all image observations (also visible in rollout videos).
        if getattr(self, "_image_degradation", None):
            try:
                if isinstance(obs, (tuple, list)) and len(obs) > 0 and isinstance(obs[0], dict):
                    _img_deg_apply_to_obs(obs[0], self._image_degradation)
                elif isinstance(obs, dict):
                    _img_deg_apply_to_obs(obs, self._image_degradation)
            except Exception:
                pass
        return obs

    def reset(self, multimodal_episode_index=None):
        success = False
        while not success:
            try:
                obs = self.env.reset()
                success = True
            except RandomizationError:
                pass
            finally:
                continue

        if self.noise != 0:
            if "agentview_image" in obs:
                from PIL import Image
                img_array = obs["agentview_image"]
                if img_array.dtype != np.uint8:
                    img_array = (img_array * 255).astype(np.uint8)
                pil_image = Image.fromarray(img_array)

                if self.noise <= 10:
                    blurred_array = motion_blur(pil_image, severity=self.noise)
                elif self.noise <= 20:
                    blurred_array = gaussian_blur(pil_image, severity=self.noise-10)
                    blurred_array = blurred_array.astype(np.uint8)
                elif self.noise <= 30:
                    blurred_array = zoom_blur(pil_image, severity=self.noise-20)
                    blurred_array = blurred_array.astype(np.uint8)
                elif self.noise <= 40:
                    blurred_array = fog(pil_image, severity=self.noise-30)
                    blurred_array = blurred_array.astype(np.uint8)
                elif self.noise <= 50:
                    blurred_array = glass_blur(pil_image, severity=self.noise-40)
                    blurred_array = blurred_array.astype(np.uint8)
                    

                obs["agentview_image"] = blurred_array


        # Start a deterministic multimodal episode before observations are
        # exposed to the policy.  The subsequent set_init_state() used by
        # LIBERO evaluation reuses this same episode index.
        if multimodal_episode_index is None:
            self._multimodal_episode_local_idx += 1
            self._multimodal_episode_idx = (
                self._multimodal_episode_offset
                + self._multimodal_episode_local_idx * self._multimodal_episode_stride
            )
        else:
            # Episode manifests use a stable global id so a newly constructed
            # environment for each task does not restart the perturbation
            # schedule at zero. This is also what makes different models and
            # distributed shards strictly paired.
            self._multimodal_episode_idx = int(multimodal_episode_index)
        self._multimodal.begin_episode(self._multimodal_episode_idx)
        self._multimodal_reset_pending = True
        # Camera extrinsics and distractor visibility live on the MuJoCo
        # model, so refresh camera observations after applying them.
        try:
            self.env.sim.forward()
            self.env._update_observables(force=True)
            obs = self.env._get_observations()
        except Exception:
            pass
        obs = self._multimodal.process_observation(obs)

        # Apply degradations to all image observations (also visible in rollout videos).
        if getattr(self, "_image_degradation", None):
            try:
                _img_deg_apply_to_obs(obs, self._image_degradation)
            except Exception:
                pass
        return obs

    def check_success(self):
        return self.env._check_success()

    def check_success_union(self, valid_goals):
        """Gate 0.2: evaluate union over valid BDDL goal-state specifications."""
        if self.check_success():
            return True
        if not valid_goals:
            return False
        eval_pred = getattr(self.env, "_eval_predicate", None)
        if not callable(eval_pred):
            return False
        for goal in valid_goals:
            if isinstance(goal, dict):
                preds = goal.get("goal_state") or goal.get("predicates") or []
            elif isinstance(goal, (list, tuple)) and goal and isinstance(goal[0], str):
                preds = [list(goal)]
            elif isinstance(goal, (list, tuple)):
                preds = list(goal)
            else:
                continue
            if preds and all(bool(eval_pred(pred)) for pred in preds):
                return True
        return False

    @property
    def _visualizations(self):
        return self.env._visualizations

    @property
    def robots(self):
        return self.env.robots

    @property
    def sim(self):
        return self.env.sim

    def get_sim_state(self):
        return self.env.sim.get_state().flatten()

    def _post_process(self):
        return self.env._post_process()

    def _update_observables(self, force=False):
        self.env._update_observables(force=force)

    def _pad_state_for_benchmark_distractors(self, mujoco_state):
        """Insert the added distractor free-joint state into a legacy state.

        ``*.pruned_init`` files are recorded before the optional benchmark
        distractor pool is compiled, so their flattened state has fewer qpos /
        qvel entries than the current MuJoCo model.  Preserve the positions
        sampled by the reset/placement initializer for the new bodies and
        insert those entries at their actual joint addresses.  States for
        environments without a pool are returned untouched.
        """
        sim = self.env.sim
        model = getattr(sim, "model", None)
        arr = np.asarray(mujoco_state).reshape(-1)
        if model is None or arr.size == 1 + int(model.nq) + int(model.nv):
            return arr
        names = list(getattr(self.env, "benchmark_distractor_names", []))
        if not names:
            return arr

        nq, nv = int(model.nq), int(model.nv)
        extra_qpos: set[int] = set()
        extra_qvel: set[int] = set()
        for name in names:
            obj = getattr(self.env, "objects_dict", {}).get(name)
            for joint_name in list(getattr(obj, "joints", []) or []):
                try:
                    jid = int(model.joint_name2id(joint_name))
                    qadr = int(model.jnt_qposadr[jid])
                    vadr = int(model.jnt_dofadr[jid])
                    # The benchmark pool uses free joints. Keep this explicit
                    # instead of assuming all future distractors have the same
                    # joint layout.
                    extra_qpos.update(range(qadr, min(nq, qadr + 7)))
                    extra_qvel.update(range(vadr, min(nv, vadr + 6)))
                except Exception:
                    continue

        # Gate 0.1: fail loudly instead of silently slicing state suffixes.
        if not extra_qpos or not extra_qvel:
            raise RuntimeError(
                "Gate 0.1: could not resolve MuJoCo joint addresses for compiled benchmark_distractor_names"
            )

        base_nq, base_nv = nq - len(extra_qpos), nv - len(extra_qvel)
        expected_legacy = 1 + base_nq + base_nv
        if arr.size != expected_legacy:
            raise RuntimeError(
                f"Gate 0.1: legacy init_state length {arr.size} != expected {expected_legacy} "
                f"(nq={nq}, nv={nv}, distractors={len(names)})"
            )
        old_qpos = arr[1 : 1 + base_nq]
        old_qvel = arr[1 + base_nq :]
        current_qpos = np.asarray(sim.data.qpos)
        current_qvel = np.asarray(sim.data.qvel)
        qpos = np.empty(nq, dtype=arr.dtype)
        qvel = np.empty(nv, dtype=arr.dtype)
        src = 0
        for index in range(nq):
            if index in extra_qpos:
                qpos[index] = current_qpos[index]
            else:
                qpos[index] = old_qpos[src]
                src += 1
        src = 0
        for index in range(nv):
            if index in extra_qvel:
                qvel[index] = current_qvel[index]
            else:
                qvel[index] = old_qvel[src]
                src += 1
        return np.concatenate((arr[:1], qpos, qvel))

    def set_state(self, mujoco_state):
        self.env.sim.set_state_from_flattened(self._pad_state_for_benchmark_distractors(mujoco_state))

    def reset_from_xml_string(self, xml_string):
        self.env.reset_from_xml_string(xml_string)

    def seed(self, seed):
        self.env.seed(seed)
        # Keep the benchmark RNG aligned with the user's requested run seed.
        # An explicit schedule still owns its per-episode seeds.
        try:
            self._multimodal.seed = int(seed)
            if self._multimodal_reset_pending:
                self._multimodal.begin_episode(self._multimodal_episode_idx)
        except Exception:
            pass

    def set_init_state(self, init_state):
        if self._multimodal_reset_pending:
            self._multimodal_reset_pending = False
            self._multimodal.prepare_paired_init_state()
        else:
            self._multimodal_episode_local_idx += 1
            self._multimodal_episode_idx = (
                self._multimodal_episode_offset
                + self._multimodal_episode_local_idx * self._multimodal_episode_stride
            )
            self._multimodal.begin_episode(self._multimodal_episode_idx)
        return self.regenerate_obs_from_state(init_state)

    def regenerate_obs_from_state(self, mujoco_state):
        self.set_state(mujoco_state)
        self.env.sim.forward()
        # Gate 0.1: place physical distractors AFTER pruned_init state is restored
        # (collision-free w.r.t. restored task objects; fail-loud on failure).
        self._multimodal.place_distractors_post_init()
        # State-level variants (initial_pose_shift) mutate initial robot qpos
        # before the first observation is generated.
        self._multimodal._apply_state_variant()
        self.env.sim.forward()
        self.check_success()
        self._post_process()
        self._update_observables(force=True)
        raw_obs = self.env._get_observations()
        self._multimodal.snapshot_clean_obs(raw_obs)
        obs = self._multimodal.process_observation(raw_obs)
        if getattr(self, "_image_degradation", None):
            try:
                _img_deg_apply_to_obs(obs, self._image_degradation)
            except Exception:
                pass
        return obs

    def close(self):
        self.env.close()
        del self.env

    def render(self, *args, **kwargs):
        """Render and apply the active vision perturbation to video frames."""
        frame = self.env.render(*args, **kwargs)
        if isinstance(frame, np.ndarray) and frame.ndim == 3 and frame.shape[-1] >= 3:
            for op in self._multimodal.ops:
                kind = op.get("kind", "")
                if kind in ("gaussian_noise", "motion_blur", "defocus_blur", "compression",
                            "splash", "occlusion"):
                    from libero.libero.envs.multimodal_perturbations import apply_image_perturbation
                    frame = apply_image_perturbation(
                        frame, kind, int(op.get("severity", 1)), self._multimodal.episode_seed,
                        frame_index=self._multimodal.step_index, cache=self._multimodal._image_cache,
                        view_key="render", parameters=op.get("parameters", {}),
                    )
                elif kind == "distractor_object":
                    frame = self._multimodal._draw_distractors(frame, int(op.get("severity", 1)), "render")
        return frame

    def get_perturbation_metadata(self):
        """Return the schedule entry and counters for logging benchmark runs."""
        return self._multimodal.metadata()

    def get_task_variant(self):
        """Return the active serializable TaskVariant, if an episode started."""
        variant = getattr(self._multimodal, "variant", None)
        return None if variant is None else variant.as_dict()

    def set_multimodal_perturbation(self, spec=None, schedule=None, seed=None):
        """Update multimodal settings; takes effect at the next episode."""
        if spec is not None:
            self._multimodal.static_ops = parse_perturbation_spec(spec)
        if schedule is not None:
            if isinstance(schedule, (str, os.PathLike)):
                schedule = PerturbationSchedule.from_json(schedule)
            self._multimodal.schedule = schedule
        if seed is not None:
            self._multimodal.seed = int(seed)


class OffScreenRenderEnv(ControlEnv):
    """
    For visualization and evaluation.
    """

    def __init__(self, **kwargs):
        # This shouldn't be customized
        kwargs["has_renderer"] = False
        kwargs["has_offscreen_renderer"] = True
        super().__init__(**kwargs)


class SegmentationRenderEnv(OffScreenRenderEnv):
    """
    This wrapper will additionally generate the segmentation mask of objects,
    which is useful for comparing attention.
    """

    def __init__(
        self,
        camera_segmentations="instance",
        camera_heights=128,
        camera_widths=128,
        **kwargs,
    ):
        assert camera_segmentations is not None
        kwargs["camera_segmentations"] = camera_segmentations
        kwargs["camera_heights"] = camera_heights
        kwargs["camera_widths"] = camera_widths
        self.segmentation_id_mapping = {}
        self.instance_to_id = {}
        self.segmentation_robot_id = None
        super().__init__(**kwargs)

    def step(self, action):
        return self.env.step(action)

    def reset(self):
        obs = self.env.reset()
        self.segmentation_id_mapping = {}

        for i, instance_name in enumerate(list(self.env.model.instances_to_ids.keys())):
            if instance_name == "Panda0":
                self.segmentation_robot_id = i

        for i, instance_name in enumerate(list(self.env.model.instances_to_ids.keys())):
            if instance_name not in ["Panda0", "RethinkMount0", "PandaGripper0"]:
                self.segmentation_id_mapping[i] = instance_name

        self.instance_to_id = {
            v: k + 1 for k, v in self.segmentation_id_mapping.items()
        }
        return obs

    def get_segmentation_instances(self, segmentation_image):
        # get all instances' segmentation separately
        seg_img_dict = {}
        segmentation_image[segmentation_image > self.segmentation_robot_id] = (
            self.segmentation_robot_id + 1
        )
        seg_img_dict["robot"] = segmentation_image * (
            segmentation_image == self.segmentation_robot_id + 1
        )

        for seg_id, instance_name in self.segmentation_id_mapping.items():
            seg_img_dict[instance_name] = segmentation_image * (
                segmentation_image == seg_id + 1
            )
        return seg_img_dict

    def get_segmentation_of_interest(self, segmentation_image):
        # get the combined segmentation of obj of interest
        # 1 for obj_of_interest
        # -1.0 for robot
        # 0 for other things
        ret_seg = np.zeros_like(segmentation_image)
        for obj in self.obj_of_interest:
            ret_seg[segmentation_image == self.instance_to_id[obj]] = 1.0
        # ret_seg[segmentation_image == self.segmentation_robot_id+1] = -1.0
        ret_seg[segmentation_image == 0] = -1.0
        return ret_seg

    def segmentation_to_rgb(self, seg_im, random_colors=False):
        """
        Helper function to visualize segmentations as RGB frames.
        NOTE: assumes that geom IDs go up to 255 at most - if not,
        multiple geoms might be assigned to the same color.
        """
        # ensure all values lie within [0, 255]
        seg_im = np.mod(seg_im, 256)

        if random_colors:
            colors = randomize_colors(N=256, bright=True)
            return (255.0 * colors[seg_im]).astype(np.uint8)
        else:
            # deterministic shuffling of values to map each geom ID to a random int in [0, 255]
            rstate = np.random.RandomState(seed=2)
            inds = np.arange(256)
            rstate.shuffle(inds)
            seg_img = (
                np.array(255.0 * cm.rainbow(inds[seg_im], 10))
                .astype(np.uint8)[..., :3]
                .astype(np.uint8)
                .squeeze(-2)
            )
            print(seg_img.shape)
            cv2.imshow("Seg Image", seg_img[::-1])
            cv2.waitKey(1)
            # use @inds to map each geom ID to a color
            return seg_img


class DemoRenderEnv(ControlEnv):
    """
    For visualization and evaluation.
    """

    def __init__(self, **kwargs):
        # This shouldn't be customized
        kwargs["has_renderer"] = False
        kwargs["has_offscreen_renderer"] = True
        kwargs["render_camera"] = "frontview"

        super().__init__(**kwargs)

    def _get_observations(self):
        return self.env._get_observations()
