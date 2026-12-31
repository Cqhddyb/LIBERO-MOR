"""Optional source-side provenance for the Open Control single-read host.

Call freeze at the actual sensor boundary, never on a later cache lookup.
Only existing proprioceptive arrays are exposed to the host. No provenance
metadata is delivered to either policy. This assumes an honest acquisition site.
"""
from hashlib import sha256
from pathlib import Path
import sys
from typing import NamedTuple

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'experiments/shared/codex-333-rua-open-control'))
import one_read333 as one
from one_read333 import oc, pin, require, valid

FIELDS = oc.INPUTS[2:]
SIZES = (3, 4, 2)
SCHEMA = 'open-control-proprio-origin-v1'


class Sample(NamedTuple):
    stamp: one.Stamp
    fields: tuple


def _validate(stamp):
    require(type(stamp) is one.Stamp and valid(stamp.episode) and valid(stamp.state)
            and type(stamp.tick) is int and 0 <= stamp.tick <= oc.TICKS, 'invalid acquisition stamp')


def freeze(stamp, values):
    """Take an immutable copy without changing the native observation precision."""
    _validate(stamp)
    require(type(values) is dict and set(values) == set(FIELDS), 'expected only proprioceptive fields')
    fields = []
    for key, n in zip(FIELDS, SIZES, strict=True):
        x = np.asarray(values[key])
        require(x.shape == (n,) and x.dtype.kind == 'f' and x.dtype.itemsize in (4,8), 'bad proprioceptive field')
        fields.append((x.dtype.str, x.tobytes()))
    sample = Sample(stamp, tuple(fields))
    accept(stamp, sample)
    return sample


def accept(expected, sample):
    """Require the original capture, even for byte-identical aliases of another session."""
    _validate(expected)
    require(type(sample) is Sample, 'original sensor stamp required')
    _validate(sample.stamp)
    require(sample.stamp == expected, 'wrong episode, tick or physical state')
    require(type(sample.fields) is tuple and len(sample.fields)==len(FIELDS), 'invalid field set')
    arrays = {}
    for name, n, field in zip(FIELDS, SIZES, sample.fields, strict=True):
        require(type(field) is tuple and len(field)==2 and field[0] in ('<f4','>f4','<f8','>f8') and
                type(field[1]) is bytes and len(field[1]) == n*int(field[0][-1]), 'wrong sample layout')
        arrays[name] = np.frombuffer(field[1], dtype=field[0])
    with np.errstate(over='ignore', invalid='ignore'):
        vector = np.concatenate(list(arrays.values())).astype('<f4')
    require(np.isfinite(vector).all() and .999 <= np.linalg.norm(vector[3:7]) <= 1.001, 'invalid pose')
    return arrays, sha256(vector.tobytes()).hexdigest()


class Guard:
    """Wrap a source with measured_proprio() -> Sample instead of a bare dictionary."""
    def __init__(self, source, episode):
        require(valid(episode), 'invalid episode')
        self.source = source
        self.episode = episode
        self._rows = []

    def position(self):
        return self.source.position()

    def capture(self):
        return self.source.capture()

    def step(self, command):
        self.source.step(command)

    def proprio(self):
        stamp = self.position()
        one._check(stamp, self.episode, len(self._rows))
        sample = self.source.measured_proprio()
        values, digest = accept(stamp, sample)
        require(self.position() == stamp, 'motion during measurement')
        self._rows.append(dict(stamp=sample.stamp._asdict(), proprio=digest))
        return values

    def receipt(self, reg, wire, record):
        evidence = dict(schema=SCHEMA, observed=pin(record),rows=list(self._rows))
        verify(reg, wire, record, self.episode, evidence, pin(evidence))
        return evidence


def verify(reg, wire, record, episode, evidence, seal):
    """Check all host samples plus the subset actually delivered to both actors."""
    one.check_arm(reg, wire, record, episode)
    require(set(evidence)=={'schema','observed','rows'} and evidence['schema']==SCHEMA and
            evidence['observed']==pin(record) and pin(evidence)==seal, 'unbound sample log')
    rows = evidence['rows']
    require(type(rows) is list and len(rows)==oc.TICKS+1, 'missing sample')
    for i, (row, state) in enumerate(zip(rows, record['states'], strict=True)):
        stamp = one.Stamp(episode,i,state)
        require(set(row)=={'stamp','proprio'} and valid(row['proprio']) and
                oc.encode(row['stamp'])==oc.encode(stamp._asdict()), 'wrong sample origin')
    observed = record['delivered']['observations']
    for q, part in zip(wire['rows'], observed, strict=True):
        require(rows[q['tick']]['proprio']==part['state'], 'measured and delivered values differ')
    return dict(measurements=len(rows), delivered_to_each=len(observed), score=None)
