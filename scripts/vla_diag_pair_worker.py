"""One trusted local adapter, one episode. Binary stdio; no simulator, phase or task ID."""
from hashlib import sha256
import importlib.util
import os
from pathlib import Path
import sys


def run(adapter, chunk):
    channel = os.fdopen(os.dup(1), 'wb')
    os.dup2(2,1)
    import numpy as np
    spec = importlib.util.spec_from_file_location('agent',adapter)
    agent = importlib.util.module_from_spec(spec)
    sys.modules['agent'] = agent
    sys.path.insert(0,str(adapter.parent))
    spec.loader.exec_module(agent)
    policy = agent.Policy()
    policy.reset()

    def send(payload):
        if {'libero','robosuite','mujoco'} & set(sys.modules):
            raise RuntimeError('simulator import in policy')
        channel.write(payload)
        channel.flush()

    send(sha256(adapter.read_bytes().replace(b'\r\n',b'\n')).digest())
    size = 256*256*3
    while True:
        nonce = sys.stdin.buffer.read(16)
        if not nonce:
            return
        header = sys.stdin.buffer.read(4)
        length = int.from_bytes(header,'little')
        if len(header)!=4 or not 1 <= length <= 2048:
            raise ValueError('bad prompt size')
        body = sys.stdin.buffer.read(length+size*2+36)
        if len(body) != length+size*2+36:
            raise ValueError('incomplete observation')
        obs = {'instruction':body[:length].decode('utf8')}
        for j,name in enumerate(('agentview_image','robot0_eye_in_hand_image')):
            obs[name] = np.frombuffer(body,np.uint8,count=size,offset=length+j*size).reshape(256,256,3).copy()
        state = np.frombuffer(body[-36:],'<f4')
        obs.update(robot0_eef_pos=state[:3].copy(),robot0_eef_quat=state[3:7].copy(),robot0_gripper_qpos=state[7:].copy())
        answer = policy.predict(obs)
        if answer is None:
            response = b'S'
        elif (type(answer) is np.ndarray and answer.dtype == np.float32 and answer.shape == (chunk,7)
              and np.isfinite(answer).all() and np.abs(answer).max() <= 1):
            response = b'A'+answer.astype('<f4',copy=False).tobytes()
        else:
            raise ValueError('expected None (delegate) or normalized float32[chunk,7]')
        send(sha256(nonce+header+body).digest()+response)


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve(strict=True),int(sys.argv[2]))
