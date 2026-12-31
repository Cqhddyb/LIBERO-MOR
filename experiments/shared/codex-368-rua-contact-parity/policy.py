"""A local scripted policy for transport tests only. No simulator, file inputs or learned model."""
from hashlib import sha256
import json
import os
import struct
import sys


class BasePolicy:
    """Local minimal interface, not a third-party runtime."""
    def act(self, tick, image, instruction):
        raise NotImplementedError


class Policy(BasePolicy):
    def __init__(self, tape):
        self.tape = tape

    def act(self, tick, image, instruction):
        return list(struct.unpack_from('<7f', self.tape, tick*28)), 120 <= tick < 150


def send(value):
    sys.stdout.buffer.write(json.dumps(value, allow_nan=False, separators=(',', ':')).encode()+b'\n')
    sys.stdout.buffer.flush()


def main():
    stream = sys.stdin.buffer
    start = json.loads(stream.readline())
    who, key = start['who'], start['instance']
    tape = stream.read(280*28)
    if who not in ('brain', 'cerebellum') or len(tape) != 280*28:
        raise ValueError('invalid initialization')
    policy = Policy(tape)
    identity = dict(who=who, instance=key, pid=os.getpid())
    send(dict(identity, tape=sha256(tape).hexdigest()))
    for i in range(280):
        envelope = json.loads(stream.readline())
        rgb = stream.read(256*256*3)
        if (len(rgb) != 256*256*3 or set(envelope) != {'tick', 'instance', 'text'} or
                envelope['tick'] != i or envelope['instance'] != key):
            raise ValueError('malformed or crossed request')
        text = envelope['text']
        packet = sha256(text.encode('utf-8')+b'\x00'+rgb).hexdigest()
        command, ask = policy.act(i, rgb, text)
        send(dict(identity, tick=i, packet=packet, command=command, delegate=ask and who == 'brain'))


if __name__ == '__main__':
    main()
