"""One live progress decision. No task identifier, condition or access to a simulator."""
from hashlib import sha256
from pathlib import Path
from time import monotonic, sleep
from direct import Policy as Motor


def packet(obs):
    text = obs['instruction'].encode('utf8')
    names = ('agentview_image','robot0_eye_in_hand_image','robot0_eef_pos',
             'robot0_eef_quat','robot0_gripper_qpos')
    return len(text).to_bytes(4,'little') + text + b''.join(obs[n].tobytes() for n in names)


def ask(root,before,now):
    end = monotonic()+90
    box = root/sha256(now).hexdigest()
    box.mkdir()
    pair = before+now
    with (box/'input').open('xb') as f:
        f.write(pair)
    tag = sha256(pair).digest()
    (box/'ready').touch(exist_ok=False)
    while not (box/'sent').exists():
        if monotonic()>=end or (root/'STOP').exists():
            raise TimeoutError('live feedback not delivered')
        sleep(.005)
    reply = (box/'reply').read_bytes()
    if reply not in (tag+b'R',tag+b'K') or monotonic()>=end:
        raise ValueError('stale or wrong feedback')
    (box/'received').touch(exist_ok=False)
    return reply[-1:]==b'R'


class Policy(Motor):
    def predict(self,obs):
        t = self.index
        block = super().predict(obs)
        if t==120:
            self.before = packet(obs)
        if t<160:
            return None
        if t==160:
            self.retry = ask(Path(__file__).parent/'spool',self.before,packet(obs))
        if self.retry:
            return self.proposal[t-40:t-20].copy()
        return None if t<200 else block
