"""Recorded event sampling audit. No capture, IPC, simulation or policy invocation."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from check491 import verify,r,digest,require


def example():
    base = verify()
    require(base==r.read(r.HERE/'summary.json') and digest(base)=='e2f56ead749283c0ccc691bd2a6e4e6b9b2fc7259aef3d6c01048bb1a93a9903',
            'earlier results changed')
    plans,rows,_ = r.inputs()
    for kind,plan in plans.items():
        extra = r.api.extended(plan,digest(plan),rows[kind])
        require({k:v for k,v in extra.items() if k!='duration_by_order'}==base[kind],'panel drift')
        base[kind] = extra
    return base


def text_card(doc):
    lines = [doc['notice'], 'Each side: 616 blocks of 10 ticks after hand-back; 22 of them end the episode.',
             'Mode | signal | affected blocks | missed at block end | both ends clear | missed runs / all runs']
    for key in ('active','hold'):
        summary = doc[key]['by_order']['all']
        for name in r.api.SIGNALS:
            v = summary[name]
            missed = v['sampled']['10']['missed_runs']
            count = f"{missed} / {v['runs']}" if v['runs'] else 'n/a (no events)'
            lines.append(f"{key} | {name} | {v['affected_blocks']} | {v['hidden']} | {v['both_ends_clear']} | {count}")
    inv = doc['active']['by_order']['all']['invalid']
    lines.append('Missed invalid runs at 1/2/5/10-tick sampling: '+
                 '/'.join(str(inv['sampled'][str(h)]['missed_runs']) for h in r.api.SPACING))
    d = doc['active']['duration_by_order']['all']
    lines.append('Duration: missed / all, first visible only at terminal return')
    for label in ('one','two','three_to_nine','ten_or_more'):
        v = d['signals']['invalid'][label]
        lines.append(f"  {label}: {v['missed']} / {v['runs']}, {v['first_seen_at_end']}")
    lines.append(f"Lossless local events: {d['payload_bytes']} bytes per side before metadata. Not a camera or policy input.")
    return '\n'.join(lines)


if __name__=='__main__':
    x = example()
    print(text_card(x))
    print(digest(x))
