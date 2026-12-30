"""Separate raw observation and normalized command checks. No simulator, policy or task data."""
import numpy as np

STATE = ('x', 'y', 'z', 'qx', 'qy', 'qz', 'qw', 'finger0', 'finger1')
ACTION = ('dx', 'dy', 'dz', 'rx', 'ry', 'rz', 'gripper')


def fixture(k):
    """Vanilla arrays independent of the worker decoder, including an antipodal rotation pair."""
    if type(k) is not int or k not in range(3):
        raise ValueError('unknown fixture')
    text = ('Pick up A, not B.', '移到左边 → A', '移到左边 → A')[k]
    y, x, c = np.ogrid[:256, :256, :3]
    phase = 31 if k else 0
    front = ((7*y + 3*x + 43*c + phase) % 256).astype(np.uint8)
    wrist = ((x + 11*y + 61*c + 103 + phase) % 256).astype(np.uint8)
    pose = np.array([0.125, -0.25, 0.875, 0., 0., 0., 1., 0.014, -0.023], dtype='<f4')
    if k:
        pose[:3] = [-0.375, 0.0625, 0.75]
        pose[3:7] = np.array([1, -2, 4, 8], dtype=np.float64) / np.sqrt(85.)
        if k == 2:
            pose[3:7] *= -1
    return text, front, wrist, pose


def commands(k):
    # Independent of fixture(): this is injected at the policy-output boundary, not inferred.
    if type(k) is not int or k not in range(3):
        raise ValueError('unknown fixture')
    grid = np.arange(70).reshape(10, 7)
    block = (((grid * 19 + 37*k) % 251 - 125) / 128).astype('<f4')
    block[0, 0:2] = [1, -1]
    block[3, 2:4] = [-0., +0.]
    block[:, -1] = [-1, 1, -0.25, 0.25, 0., -0., -0.001, 0.001, 0.75, -0.75]
    return block


def reading(obs):
    """Transparent example. Supply your real raw-input hook in its place."""
    return (obs.text, *obs.arrays())


def writing(block):
    """Transparent example. Supply your real normalized-command hook in its place."""
    return block.copy()


def _well_formed(x, ref):
    return type(x) is np.ndarray and x.shape == ref.shape and x.dtype == ref.dtype and np.isfinite(x).all()


def _input(k, packet, read):
    text, front, wrist, state = fixture(k)
    try:
        answer = read(packet)
    except Exception:
        return dict(differences=['hook_error'], same_rotation=None)
    if type(answer) is not tuple or len(answer) != 4:
        return dict(differences=['schema'], same_rotation=None)
    message, f, w, pose = answer
    bad = []
    if type(message) is not str or message != text:
        bad.append('instruction')
    for name, item, expected in [('front', f, front), ('wrist', w, wrist)]:
        if not _well_formed(item, expected) or not np.array_equal(item, expected):
            bad.append(name)
    if not _well_formed(pose, state):
        return dict(differences=bad+['state_schema'], same_rotation=None)
    bad.extend(STATE[i] for i in np.flatnonzero(pose.view('<u4') != state.view('<u4')))
    q, ref = pose[3:7].astype(np.float64), state[3:7].astype(np.float64)
    # q and -q encode the same physical rotation but not the same model input.
    same = bool(min(np.linalg.norm(q-ref), np.linalg.norm(q+ref)) <= 1e-6)
    return dict(differences=bad, same_rotation=same)


def _first(mask):
    hits = np.argwhere(mask)
    if not len(hits):
        return None
    tick, channel = map(int, hits[0])
    return dict(tick0=tick, channel=ACTION[channel])


def _output(k, write):
    ref = commands(k)
    # A callback cannot corrupt its own reference or make it writable again.
    probe = np.frombuffer(ref.tobytes(), '<f4').reshape(10, 7)
    try:
        actual = write(probe)
    except Exception:
        return dict(error='hook_error')
    if not _well_formed(actual, ref) or np.abs(actual).max() > 1:
        return dict(error='command_schema')
    bits = actual.view('<u4') != ref.view('<u4')
    numeric = actual != ref
    return dict(error=None, first_bits=_first(bits), first_numeric=_first(numeric),
                differing_values={name: int(numeric[:, j].sum()) for j, name in enumerate(ACTION)})


def check(packets, *, read=None, write=None):
    """Three fresh observations in fixture order. Neither hook is inferred from the other."""
    packets = tuple(packets)
    if len(packets) != 3:
        raise ValueError('three synthetic packets required')
    if any(fn is not None and not callable(fn) for fn in (read, write)):
        raise ValueError('a hook must be callable or absent')
    inputs = None if read is None else [_input(i, obs, read) for i, obs in enumerate(packets)]
    outputs = None if write is None else [_output(i, write) for i in range(3)]
    read_ok = None if inputs is None else all(not r['differences'] for r in inputs)
    write_ok = None if outputs is None else all(not r['error'] and r['first_bits'] is None for r in outputs)
    status = ('mismatch' if False in (read_ok, write_ok) else
              'incomplete' if None in (read_ok, write_ok) else 'match')
    return dict(schema='rua-raw-adapter-check-v1', status=status, read_exact=read_ok, write_exact=write_ok,
                inputs=inputs, outputs=outputs, task_score=None)
