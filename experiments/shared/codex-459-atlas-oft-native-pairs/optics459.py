"""Cross-check all *previous* render stack witnesses at the twelve native pilot positions."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import panel459 as p
from panel459 import pin, require, verified
sys.path.insert(0,str(p.S/'codex-302-atlas-pi05-chunk'))
import optical302 as optics

OPTICAL = '7b12a071c3c7db5497c3128959c19cecbb0d45e490c72b386801ada950b8a09f'


def audit(pilot):
    catalog = p.receipts.kit_records(pilot,p.PILOT)
    a = p.refusal.compare(pilot)
    b = p.prior.prior.receipts()
    measured = p.prior.prior.verify(catalog,b)
    c = verified(optics.HERE/'optical.json',OPTICAL)
    views = optics.report(catalog,c)
    require(views['ledger']==OPTICAL and views['policy_calls']==0, 'not the camera-only control')
    for (rid,ref),x,y in zip(catalog.items(),b,c,strict=True):
        require(rid==x['ticket']['request']==y['request'] and pin(x['actual'])==pin(y['actual'])==pin(ref['expected'])
                and x['transport']['wire_views']==y['before']['rgb']==y['first']['rgb']==ref['expected']['rgb'],
                'unmatched admission or first frame')
    return dict(kit=p.PILOT,old_incomplete_renderer=a,smol_pilot=measured['ledger'],camera_only=OPTICAL,
                aligned_resets=len(c),aligned_views=views['raw_views'],starts=views['opposite_pairs'],
                oft_first_observations=0,oft_episodes=0,score=None)


if __name__=='__main__':
    require(len(sys.argv)==2, 'provide the pilot kit root')
    result = audit(Path(sys.argv[1]))
    require(pin(result)==pin(p.load((HERE/'optics.json').read_bytes())), 'renderer audit drift')
    print(p.entry.gate.encode(result).decode())
