"""Verify the two code-only OFT exports. No installs, upstream imports, credentials or trial keys."""
import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parents[2]/'scripts')]
from code449 import checkout, need, pinned, pin, sha, OFT, TRANSFORMERS
import vla_diag_atlas_joint_coverage as joint

CANDIDATE = dict(policy='caef5df5a94f1473f13b4a67549d43779dc63472a085b47cb411c813c2476369',
                 adapter='f1a2ea283d7690578868a2dd3d392ae05a557d13000440828b31b4ebeff34745',reset_seed=60500)


def policies():
    existing = {k:v['identity'] for k,v in joint.source()['profiles'].items()}
    def entry(folder):
        return json.loads((HERE.parent/folder/'entry.json').read_bytes())
    old = entry('codex-257-atlas-policy-entry')
    need(old['models']['openvla_oft']['reason']=='suite_unnormalization','different transfer review')
    existing['smol'] = old['smol']['identity']
    existing['cogact'] = entry('codex-260-atlas-cogact-single-view')['identity']
    existing['pi05'] = entry('codex-302-atlas-pi05-chunk')['identity']
    need(set(existing)=={'smol','tbd','molmo','cogact','pi05'} and
         len({pin(item) for item in [*existing.values(),CANDIDATE]})==6,'policy identities overlap')
    need(sha((HERE/'external449.py').read_bytes().replace(b'\r\n',b'\n'))==CANDIDATE['adapter'], 'changed adapter')
    return pin(existing)


def check(roots):
    info = pinned()
    need(set(roots)==set(info) and roots[TRANSFORMERS].name=='transformers','wrong roots')
    result = {}
    for key,target in roots.items():
        target = target.absolute()
        checkout(target,info[key])
        result[key] = dict(files=info[key]['count'],inventory=info[key]['manifest'],
                           bytes=sum(p.stat().st_size for p in target.rglob('*') if p.is_file()))
    return dict(sources=result,identity=CANDIDATE,prior_five=policies(),
                runtime_verified=False,issued=0,score=None)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('oft',type=Path)
    parser.add_argument('transformers',type=Path)
    parser.add_argument('--write',action='store_true',help='write an initial receipt; never overwrite')
    args = parser.parse_args()
    evidence = check({OFT:args.oft,TRANSFORMERS:args.transformers})
    target = HERE/'exports.json'
    if args.write:
        with target.open('xb') as handle:
            handle.write(json.dumps(evidence,sort_keys=True,indent=2).encode()+b'\n')
    need(pin(evidence)==pin(json.loads(target.read_bytes())), 'unexpected receipt')
    print(pin(evidence), 'sources only; no model run')
