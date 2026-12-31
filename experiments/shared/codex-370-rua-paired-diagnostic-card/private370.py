"""Private archive only. No rendering, no model calls and no simulated steps."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2]/'scripts'),str(HERE.parent/'codex-369-rua-alignment-authority')]
from vla_diag_rua_authority_card import inspect_actions,need,pin,read
import read369 as parent


def verify(base):
    import numpy as np
    _,bank = parent.fit_data(base)
    checks,originals = [],[]
    for phase in parent.PHASES:
        records = parent.verify(phase)
        originals.extend(records)
        root = base/('MOR-369-'+phase+'-'+parent.lock()[:12])
        need(read(root/'complete.json')['records']==records,'not the submitted evidence')
        for r in records:
            k = r['key']
            directory = root/k
            need(read(directory/'issued.spent')==read(directory/'replay.spent')==k and
                 read(directory/'confirmed.json')==r,'issuing or replay drift')
            array = np.load(directory/'applied.npy',allow_pickle=False)
            need(array.shape==(280,7) and array.dtype==np.dtype('<f4'),'changed applied format')
            def head(h):
                return bank[7840*h:7840*(h+1)]
            actors = [r[name] for name in ('brain','skill')]
            check = inspect_actions(r['owner'],head(actors[0]['head']),head(actors[1]['head']),array.tobytes())
            need(check['proposals']==[o['commands'] for o in actors] and check['applied']==r['motion']['commands']
                 and actors[0]['packet']==actors[1]['packet'],'changed delivery')
            checks.append(dict(key=k,**check))
    print('host',pin(originals),'actions',pin(checks),'runs',len(checks),'ticks',len(checks)*280,
          'changed_runs',sum(o['changed_ticks']>0 for o in checks),'changed_ticks',sum(o['changed_ticks'] for o in checks))


if __name__=='__main__':
    verify(Path(sys.argv[1]).resolve())
