"""Gripper-only transport controls for normalized float32 OSC. No simulation or model inference.

Use a fixed private command tape, never feed these mutations back as normal policy output.
The direction diagnostic assumes a sign-controlled gripper, not generic hardware.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

MODES = ('sign','nearest3','reverse')


def validate(tape):
    if (type(tape) is not np.ndarray or tape.ndim!=2 or tape.shape[1]!=7 or not len(tape)
            or tape.dtype!=np.dtype('<f4') or not np.isfinite(tape).all() or np.abs(tape).max()>1):
        raise ValueError('expected finite normalized little-endian float32 [ticks,7]')


def transform(tape,mode):
    validate(tape)
    out = tape.copy(order='C')
    g = tape[:,6]
    if mode=='sign':
        out[:,6] = np.where(g<0,-1,np.where(g>0,1,0))
    elif mode=='nearest3':
        out[:,6] = np.where(g<=-.5,-1,np.where(g>=.5,1,0))
    elif mode=='reverse':
        out[:,6] = -g
    else:
        raise ValueError('unknown gripper mapping')
    return out


def commitment(x):
    return sha256(x.tobytes(order='C')).hexdigest()


def changes(mask):
    ids = np.flatnonzero(mask)
    return dict(ticks=len(ids),first=int(ids[0])+1 if len(ids) else None)


def verify(tape,delivered,mode):
    """Independently check scalar mapping including signed zero. Report one-based ticks."""
    validate(tape)
    validate(delivered)
    if mode not in MODES or tape.shape!=delivered.shape or tape[:,:6].tobytes()!=delivered[:,:6].tobytes():
        raise ValueError('arm drift, length mismatch or unknown encoding')
    before,after = tape[:,6],delivered[:,6]
    def code(x):
        if mode=='reverse':
            return -x
        if x==0 or (mode=='nearest3' and abs(x)<.5):
            return 0.
        return 1. if x>0 else -1.
    expected = np.array([code(float(v)) for v in before],dtype='<f4')
    if expected.tobytes()!=after.tobytes():
        raise ValueError('gripper drift')
    return dict(mode=mode,rows=len(tape),source=commitment(tape),commands=commitment(delivered),
                axes=commitment(delivered[:,:6]),grip=commitment(after),
                bytes_changed=changes(before.view('<u4')!=after.view('<u4')),
                numeric=changes(before!=after),direction=changes(np.sign(before)!=np.sign(after)))


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('source',type=Path,help='private .npy file, no pickles')
    cli.add_argument('mode',choices=MODES)
    cli.add_argument('--received',type=Path,help='independently recorded .npy file; otherwise preview only')
    args = cli.parse_args()
    x = np.load(args.source,allow_pickle=False)
    y = np.load(args.received,allow_pickle=False) if args.received else transform(x,args.mode)
    print(json.dumps(dict(preview=args.received is None,**verify(x,y,args.mode)),sort_keys=True))
