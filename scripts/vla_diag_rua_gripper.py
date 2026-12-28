"""Offline adapter calibration. Test a disconnected codec, never send these probes to a robot."""
import argparse
import json
from pathlib import Path

UNITS = ('signed_close', 'closure', 'openness')
GRIPS = (-1., -.5, 0., .5, 1.)
AXES = (0.125, -0.25, 0.375, -0.5, 0.625, -0.75)
VERSION = 'rua-direct-skill-gripper-check-v1'


def valid(g, low):
    if type(g) not in (int,float) or not low <= g <= 1:
        raise ValueError('expected a finite scalar in range')


def convert(g, units, *, decode=False):
    """Use the registered convention, never guess units from a numeric range."""
    if units not in UNITS or type(decode) is not bool:
        raise ValueError('unknown convention')
    valid(g, 0 if decode and units!='signed_close' else -1)
    if units=='signed_close':
        return float(g)
    sign = 1 if units=='closure' else -1
    return sign*(2*g-1) if decode else (1+sign*g)/2


def probes():
    return [[*AXES,g] for g in GRIPS]


def inspect(doc):
    """Check both boundaries; a doubly inverted path is not a valid interchange format."""
    if type(doc) is not dict or set(doc)!={'schema','direct','skill'} or doc['schema']!=VERSION:
        raise ValueError('expected a pair of writer records')
    report = {}
    for role in ('direct','skill'):
        item = doc[role]
        if (type(item) is not dict or set(item)!={'units','wire','backend'} or item['units'] not in UNITS or
                any(type(item[k]) is not list or len(item[k])!=len(GRIPS) for k in ('wire','backend'))):
            raise ValueError('invalid endpoints or missing probes')
        failures = []
        for g, wire, backend in zip(GRIPS,item['wire'],item['backend'],strict=True):
            for packet in (wire,backend):
                if type(packet) is not list or len(packet)!=7:
                    raise ValueError('expected exactly seven channels')
                for n in packet:
                    valid(n,-1)
            errors = []
            if tuple(wire[:6])!=AXES or tuple(backend[:6])!=AXES:
                errors.append('arm')
            if wire[6]!=convert(g,item['units']):
                errors.append('encoder')
            if backend[6]!=g:
                errors.append('backend')
            if errors:
                failures.append(dict(command=g,wire=wire[6],backend=backend[6],errors=errors))
        report[role] = failures
    return dict(passed=not any(report.values()),disagreements=report,probes_per_writer=len(GRIPS))


def unique(items):
    if len(dict(items))!=len(items):
        raise ValueError('duplicate key')
    return dict(items)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--measurements',type=Path)
    path = ap.parse_args().measurements
    if path is None:
        print(json.dumps(dict(schema=VERSION,requests=probes())))
    else:
        result = inspect(json.loads(path.read_bytes(),object_pairs_hook=unique))
        print(json.dumps(result,sort_keys=True))
        if not result['passed']:
            raise SystemExit(1)
