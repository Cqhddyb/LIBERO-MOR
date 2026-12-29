"""Use as check_host.py in the extracted kit. Offline checks only; no actions sent."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys


def unique(items):
    if len(dict(items))!=len(items):
        raise ValueError('duplicate JSON field')
    return dict(items)


def verify(root,synthetic,measurements):
    files = json.loads((root/'checksums.json').read_bytes(),object_pairs_hook=unique)
    if not files or 'check_host.py' not in files:
        raise ValueError('missing item index')
    for name,digest in files.items():
        path = root/name
        if (not path.is_relative_to(root) or path.resolve(strict=True)!=path or
                not path.is_file() or sha256(path.read_bytes()).hexdigest()!=digest):
            raise ValueError('file differs: '+name)
    shared = root/'experiments/shared'
    evidence = shared/'codex-248-rua-camera-conformance'
    sys.path[:0] = [str(evidence),str(root)]
    import fairness248 as history
    verified = history.checked()
    result = dict(schema='atlas-rua-host-preflight-v1',files_checked=len(files),
                  measured_camera_pairs={},hypothetical_role_errors={},reference_services=None,
                  supplied_writer_measurements=None,external_host_test=None,model_score=None)
    for card,example in verified:
        split = card['split']
        result['measured_camera_pairs'][split] = dict(paired=card['overall'],per_arm=card['totals'],
                                                    ledger=card['ledger'],policy_queries=card['policy_queries'])
        result['hypothetical_role_errors'][split] = dict(counts=example['totals'],observed_leak_rate=None)
    if synthetic:
        from scripts.vla_diag_rua_camera_check import check_factory, Frames, RoleFrames
        from scripts.vla_diag_rua_interleaved import check_interleaved
        path = shared/'codex-249-rua-interleaved-hosts'/'reference.json'
        ref = json.loads(path.read_bytes(),object_pairs_hook=unique)
        def digest(items):
            return sha256(json.dumps(items,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
        expected = 'a262d1056142498d4fc46ab103880a4e63c72958f347de92978c0cf5d5a6ee05'
        if digest(ref)!=expected:
            raise ValueError('unexpected session reference')
        services = [(Frames,'separate'),(RoleFrames,'fanout')]
        single = [check_factory(f,mode) for f,mode in services]
        sessions = [check_interleaved(f,mode) for f,mode in services]
        if digest(sessions)!=expected:
            raise ValueError('session images, motion or accounting changed')
        result['reference_services'] = dict(camera=single,interleaved=sessions)
    if measurements is not None:
        from scripts.vla_diag_rua_gripper import inspect
        result['supplied_writer_measurements'] = inspect(json.loads(measurements.read_bytes(),object_pairs_hook=unique))
    return result


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--synthetic',action='store_true',help='exercise the two included reference services with NumPy')
    ap.add_argument('--measurements',type=Path,help='optional measured writer packets; never sends a command')
    args = ap.parse_args()
    report = verify(Path(__file__).resolve().parent,args.synthetic,args.measurements)
    print(json.dumps(report,sort_keys=True,indent=2,allow_nan=False))
    if args.measurements and not report['supplied_writer_measurements']['passed']:
        raise SystemExit(1)
