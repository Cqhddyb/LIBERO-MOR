"""Offline receipt recount and optional three-point action-channel check. No actuator access."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import independent252 as standalone

CARD = '31659a6b799f94fb4f992769747dc3edb931a93fb7a59049f308968c56502bb5'


def verify():
    table = standalone.complete(HERE)
    if not (standalone.fingerprint(table)==CARD==standalone.fingerprint(standalone.parse((HERE/'card.json').read_bytes()))):
        raise ValueError('reference card mismatch')
    output = {}
    for name,group in table['by_source'].items():
        modes = group['by_mode']
        changes = group['vs_original']
        output[name] = {m:dict(final_strict=modes[m]['counts']['strict'],denominator=modes[m]['n'],
                               strict_pairs=changes[m]['paired']['strict'] if m in changes else None,
                               lost_after_pass=modes[m]['lost_after_pass']) for m in standalone.MODES}
    return dict(card=CARD,paired_starts=table['paired_starts'],reference=output,external_measurement=None)


def code():
    directory = HERE if (HERE/'checksums.json').exists() else HERE.parents[2]/'scripts'
    sys.path.insert(0,str(directory))
    import vla_diag_rua_suffix_codec as codec
    return codec


def difference(expected,observed):
    import numpy as np
    diff = expected.view('<u4')!=observed.view('<u4')
    points = np.argwhere(diff)
    first = None if not len(points) else dict(tick=int(points[0,0])+1,channel=int(points[0,1])+1)
    return dict(first=first,changed_values=len(points),changed_ticks=int(diff.any(axis=1).sum()),
                signed_zero=int(np.count_nonzero(diff & (expected==observed))),
                prefix_changes=int(diff[:120].sum()),gripper_changes=int(diff[:,6].sum()))


def measure(mode,requested,decoded,applied):
    codec = code()
    for x in requested,decoded,applied:
        codec.validate(x)
    if mode=='f32':
        expected = requested
    else:
        expected = codec.transform(requested,mode)
        codec.verify(requested,expected,mode)
    tests = dict(expected_to_decoded=difference(expected,decoded),decoded_to_applied=difference(decoded,applied),
                 expected_to_applied=difference(expected,applied))
    return dict(mode=mode,format='280x7-f32le-osc',codec_matches=all(v['first'] is None for v in tests.values()),
                checks=tests,requested_to_decoded=difference(requested,decoded),
                requested_to_applied=difference(requested,applied),physical_score=None)


def local(mode,paths):
    import numpy as np
    arrays = []
    for j,p in enumerate(paths):
        if (not p.is_file() or p.is_symlink() or p.suffix.lower()!='.npy' or p.stat().st_size>32768 or
                any(p.samefile(q) for q in paths[:j])):
            raise ValueError('missing, aliased or invalid log')
        with p.open('rb') as stream:
            if stream.read(6)!=b'\x93NUMPY':
                raise ValueError('expected NumPy array')
            stream.seek(0)
            a = np.load(stream,allow_pickle=False)
            if stream.read(1):
                raise ValueError('trailing data')
            arrays.append(a)
    return measure(mode,*arrays)


def package():
    manifest = HERE/'checksums.json'
    if not manifest.exists():
        if not (HERE/'audit252.py').is_file():
            raise ValueError('missing kit manifest')
        return
    hashes = standalone.parse(manifest.read_bytes())
    names = {'plan.json','tapes.json','card.json','independent252.py','control.json.gz','pilot.json.gz',
             'check_transport.py','README.md','vla_diag_rua_suffix_codec.py','vla_diag_rua_command_codec.py',
             *(f'shard{i}.json.gz' for i in range(6))}
    if set(hashes)!=names or not all((HERE/k).is_file() and not (HERE/k).is_symlink() and
                                     sha256((HERE/k).read_bytes()).hexdigest()==v for k,v in hashes.items()):
        raise ValueError('kit mismatch')


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest='action')
    sub.add_parser('verify')
    command = sub.add_parser('measure')
    command.add_argument('--mode',choices=standalone.MODES,required=True)
    for name in ('requested','decoded','applied'):
        command.add_argument('--'+name,type=Path,required=True)
    args = cli.parse_args()
    try:
        package()
        if args.action=='measure':
            audit = local(args.mode,[args.requested,args.decoded,args.applied])
            print(json.dumps(dict(external_measurement=audit,reference=None),sort_keys=True))
            return 0 if audit['codec_matches'] else 1
        print(json.dumps(verify(),sort_keys=True))
        return 0
    except ImportError:
        print('NumPy is required for measure; use verify for the standard-library recount.',file=sys.stderr)
    except (KeyError,TypeError,ValueError,OSError,EOFError,OverflowError):
        print('Invalid or missing kit, receipt or command evidence. No measurement accepted.',file=sys.stderr)
    return 2


if __name__=='__main__':
    sys.exit(main())
