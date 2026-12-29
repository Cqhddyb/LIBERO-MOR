"""Create small, entirely synthetic wiring examples. Never reads robot or model data."""
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE if (HERE/'vla_diag_rua_timing_panel.py').exists() else HERE.parents[2]/'scripts'))
import vla_diag_rua_timing_panel as panel
from vla_diag_rua_timing_panel import digest


def events(strict,active):
    # The first possible completion occurs long after either simulated switch.
    hit = 185 if strict else None
    t = dict(horizon=280,strict_first=hit,followed=strict,strict20=True if strict else None,
             any_later_strict_loss=False if strict else None,endpoint_strict_loss=False if strict else None,
             touch_first=None,grasp_first=None,goal_first=176 if strict else None,relaxed_first=hit,
             strict=strict,relaxed=strict,goal_maintained=strict,terminal_contact_steps={},terminal_disallowed=[],
             other_steps=0,other_run3=False,other_total3=False)
    bystander = dict(contact_ticks=0,max_mm=0.,max_deg=0.,within_limits=True)
    return dict(protocol='atlas-process-v1',terminal=t,stable_grips={'target':[]},targets_released=True,
                quality=dict(tolerant=strict,first_pass=False,with_regrasp=False,with_light_contact=False),
                collateral=dict(minimal_effect=True,contact_ticks=0,by_body={'other':bystander}),
                close_segments=[3] if active else [],regrasp=False,extra_close=False)


def reseal(r):
    r['replay'] = digest({k:r[k] for k in ('request','applied','states','process')})


def fixture():
    jobs,rows = [],[]
    for k,bits in enumerate(['101','110','011','000']):
        def pack(t):
            value = 0. if k==3 else .5 if t<=3 else -.5 if t<26 else -0.
            return struct.pack('<7f',.1,k/8,0.,.01,0.,0.,value)
        instructions = [pack(t) for t in range(1,281)]
        base = b''.join(instructions)
        job = dict(reset=digest(['example',k]),goal=digest('target'),commands=sha256(base).hexdigest())
        jobs.append(job)
        row = {}
        for mode,bit,t in zip(panel.ARMS,bits,[None,6,26],strict=True):
            if k==3 and t is not None:
                row[mode] = dict(reuse=row['continue']['replay'])
                continue
            grant = None
            if t is not None:
                grant = dict(skill=t,direct=280-t,opening=6,stale_refused=True,
                             event=dict(limit=280,start=0,end=t,remaining=280-t,reason='completed',returned=True,can_act=True))
            cmds = base if t is None else base[:t*28]+(bytes(24)+instructions[t-1][-4:])*(280-t)
            states = [digest([k,x,mode if t is not None and x>t else 'same']) for x in range(1,281)]
            record = dict(request=digest(job),applied=cmds.hex(),states=states,process=events(bit=='1',k!=3),host=grant)
            reseal(record)
            row[mode] = record
        rows.append(row)
    roster = dict(schema=panel.SCHEMA,ticks=280,hz=20,source='synthetic-wiring-only',rows=jobs)
    return roster,dict(plan=digest(roster),rows=rows)


if __name__=='__main__':
    dest = Path(sys.argv[1])
    roster,records = fixture()
    report = panel.check(roster,records,digest(roster))
    dest.mkdir()
    for stem,data in [('plan',roster),('records',records),('expected',report)]:
        with (dest/(stem+'.json')).open('x',encoding='utf8',newline='\n') as out:
            json.dump(data,out,sort_keys=True,indent=2)
            out.write('\n')
    print(digest(roster))
