"""Data-only worker for Open Control. Give your isolated process this file and its policy, not the host."""
from hashlib import sha256
import json
from struct import Struct
import sys
from typing import NamedTuple

import numpy as np

VERSION = b'OCP1'
REPLY = b'OCR1'
HEADER = Struct('>4s16sH')
ACK = Struct('>4s16s32sB')
SHAPE = (256, 256, 3)
IMAGE = 256*256*3
STATE = 9*4
BODY = 2*IMAGE+STATE
ACTIONS = 10*7*4
MAX_TEXT = 2048


def require(ok, message):
    if not ok:
        raise ValueError(message)


def exact(stream, length):
    data = bytearray()
    while len(data) < length:
        part = stream.read(length-len(data))
        if not part:
            raise EOFError('incomplete frame')
        data.extend(part)
    return bytes(data)


class Observation(NamedTuple):
    text: str
    front: bytes
    wrist: bytes
    state: bytes

    def arrays(self):
        return (np.frombuffer(self.front, np.uint8).reshape(SHAPE),
                np.frombuffer(self.wrist, np.uint8).reshape(SHAPE),
                np.frombuffer(self.state, '<f4').reshape(9))

    def digest(self):
        fields = [sha256(x).hexdigest() for x in (self.text.encode('utf8'), *self[1:])]
        return sha256(json.dumps(fields, separators=(',', ':')).encode('ascii')).digest()


def receive(stream):
    first = stream.read(1)
    if first == b'':
        return None
    version, nonce, size = HEADER.unpack(first+exact(stream, HEADER.size-1))
    require(version == VERSION and 0 < size <= MAX_TEXT, 'unexpected header')
    text = exact(stream, size).decode('utf8')
    require(text.strip(), 'missing instruction')
    obs = Observation(text, exact(stream, IMAGE), exact(stream, IMAGE), exact(stream, STATE))
    state = obs.arrays()[2]
    require(np.isfinite(state).all() and .999 <= np.linalg.norm(state[3:7]) <= 1.001, 'invalid state')
    return nonce, obs


def response(role, nonce, digest, answer):
    require(len(nonce) == 16 and len(digest) == 32, 'bad correlation')
    if role == 'upper':
        delegate, block = answer
        require(type(delegate) is bool, 'the upper worker must choose')
        flag = int(delegate)
    else:
        require(role == 'skill', 'unknown role')
        flag, block = 2, answer
    require(type(block) is np.ndarray and block.shape == (10, 7) and block.dtype == np.float32
            and np.isfinite(block).all() and np.abs(block).max() <= 1, 'invalid proposal')
    return ACK.pack(REPLY, nonce, digest, flag) + block.astype('<f4', copy=False).tobytes(order='C')


def serve(role, predict, *, incoming=None, outgoing=None):
    """predict(obs) -> (bool, commands) for upper, commands for skill. One process per arm."""
    source = sys.stdin.buffer if incoming is None else incoming
    dest = sys.stdout.buffer if outgoing is None else outgoing
    while True:
        event = receive(source)
        if event is None:
            return
        nonce, obs = event
        data = response(role, nonce, obs.digest(), predict(obs))
        require(dest.write(data) == len(data), 'short reply write')
        dest.flush()
