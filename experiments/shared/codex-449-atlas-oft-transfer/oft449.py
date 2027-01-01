"""Single-statistic OFT transfer boundary. No loader, authorization, simulator or task selector."""
import ast
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
STATS = 'libero_object_no_noops'
RESET_SEED = 60500
H = 8
REFERENCE = '5372e56e62cb0065191703665140ba7d6d66de10282a74d14032428a8abec6ea'
ADAPTER = '128f5263cc31704e64943bae00862d5e7a59d1e6b54172e1ef5417da35ab2605'
FIELDS = {'agentview_image': (256, 256, 3), 'robot0_eye_in_hand_image': (256, 256, 3),
          'robot0_eef_pos': (3,), 'robot0_eef_quat': (4,), 'robot0_gripper_qpos': (2,)}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(b):
    return hashlib.sha256(b).hexdigest()


def reference():
    # Read only the literal commitments. Never start a historical worker or import its package.
    path = ROOT/'experiments/shared/codex-007/oft.py'
    entry, = [node for node in ast.parse(path.read_text('utf8')).body if isinstance(node, ast.Assign)
              and isinstance(node.targets[0], ast.Name) and node.targets[0].id == 'FILES']
    files = ast.literal_eval(entry.value)
    require(len(files) == 8 and digest(json.dumps(files, sort_keys=True, separators=(',', ':')).encode()) == REFERENCE,
            'old checkpoint commitment drift')
    return files


def check_files(ckpt):
    """Check the eight historical files, not a complete tokenizer/runtime attestation."""
    require(ckpt.is_dir() and not ckpt.is_symlink(), 'expected a fixed local directory')
    for name, expected in reference().items():
        path = ckpt/name
        require(path.is_file() and not path.is_symlink(), 'missing or linked: '+name)
        if name == 'dataset_statistics.json':
            data = path.read_bytes()
            require(digest(data) == expected and STATS in json.loads(data), 'wrong statistics or missing key')
        else:
            with path.open('rb') as stream:
                h = hashlib.sha256()
                for part in iter(lambda: stream.read(8 << 20), b''):
                    h.update(part)
            require(h.hexdigest() == expected, 'wrong bytes: '+name)


def helper():
    # The original module uses only standalone imports. Importing its parent package would load LIBERO.
    path = ROOT/'libero/libero/benchmark/vla_adapters.py'
    raw = path.read_bytes().replace(b'\r\n', b'\n')
    require(digest(raw) == ADAPTER, 'adapter drift')
    spec = importlib.util.spec_from_file_location('atlas_oft449_helpers', path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    exec(compile(raw, str(path), 'exec'), mod.__dict__)
    return mod


def prepare(api, obs):
    require(set(obs) == {'instruction', *FIELDS}, 'only two RGB views, state and language')
    text = obs['instruction']
    require(type(text) is str and text.strip() and len(text.encode('utf8')) <= 2048, 'bad instruction')
    raw = {}
    for k, shape in FIELDS.items():
        x = obs[k]
        require(type(x) is np.ndarray and x.shape == shape and x.dtype == (np.uint8 if len(shape) == 3 else np.float32)
                and np.isfinite(x).all(), 'bad '+k)
        raw[k] = x.copy()
    require(.999 <= np.linalg.norm(raw['robot0_eef_quat']) <= 1.001, 'invalid xyzw')
    packet = api.make_vla_observation(raw, text)
    return dict(full_image=api._image_from_observation(packet),
                wrist_image=api._image_from_observation(packet, wrist=True), state=api._libero_state(packet)), text


def check(a):
    c = a.cfg
    require(a.unnorm_key == c.unnorm_key == STATS and STATS in a.model.norm_stats, 'normalization fallback')
    require(a.num_open_loop_steps == c.num_open_loop_steps == H and c.num_images_in_input == 2 and
            c.use_proprio and c.center_crop and c.use_l1_regression and not c.use_film and not c.use_diffusion
            and not c.load_in_4bit and not c.load_in_8bit and a.action_head is not None and
            a.proprio_projector is not None and a.noisy_action_projector is None, 'wrong OFT configuration')


def predict(api, a, obs):
    """One clean Atlas request to an already authenticated and reset backend in inference mode."""
    check(a)
    x, text = prepare(api, obs)
    out = list(a._get_action(a.cfg, a.model, x, text, processor=a.processor, action_head=a.action_head,
                             proprio_projector=a.proprio_projector, noisy_action_projector=None, use_film=False))
    check(a)
    require(len(out) == H, 'wrong native horizon')
    rows = []
    for action in out:
        if hasattr(action, 'detach'):
            action = action.detach().cpu().numpy()
        y = np.asarray(action, dtype=np.float32).copy()
        require(y.shape == (7,) and np.isfinite(y).all(), 'invalid raw action')
        cmd = a._invert_gripper_action(a._normalize_gripper_action(y, binarize=True))
        require(cmd.shape == (7,) and np.isfinite(cmd).all(), 'invalid command')
        rows.append(np.clip(cmd, -1., 1.).astype(np.float32))
    return np.stack(rows)
