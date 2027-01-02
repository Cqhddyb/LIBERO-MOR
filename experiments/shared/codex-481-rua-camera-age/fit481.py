"""Leave one entire start out of the camera control. No simulator or model imports."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from camera481 import need, rgb, digest


def fit(rows, held):
    training = [r for r in rows if r['start'] != held]
    need(len(training) == 24 and len({r['start'] for r in training}) == 3, 'missing training start')
    def median2(reached):
        x = sorted(rgb.validate(r['fresh']) for r in training if r['reached'] is reached)
        need(len(x) == 12, 'class imbalance')
        return x[5] + x[6]
    high, low = median2(True), median2(False)
    return dict(train=sorted({r['start'] for r in training}), n=len(training), high2=high, low2=low,
                ordered=high>low, cut=(high+low)//4)


def validate(refs, data):
    keys = {digest(x) for x in refs}
    need(type(data) is dict and set(data) == keys, 'incomplete or extra RGB reading')
    for pair in refs:
        m = data[digest(pair)]
        need(set(m) == {'frames','value','absolute'} and m['frames'] == pair and type(m['absolute']) is int
             and 0 <= m['absolute'] <= rgb.SIZE*255 and (m['absolute'] == 0) == (pair[0] == pair[1])
             and rgb.validate(m['value']) == (m['absolute']*1000+rgb.SIZE//2)//rgb.SIZE, 'invalid RGB statistic')


def decisions(views, points, data):
    refs = {arm:[p[:2] if arm == 'fresh' else [p[0],p[0]] for p in views] for arm in ('fresh', 'old')}
    validate(refs['fresh']+refs['old'], data)
    rows = [dict(start=r['start'], reached=r['progress']['reached'],
                 **{k:data[digest(v[i])]['value'] for k,v in refs.items()}) for i,r in enumerate(points)]
    starts = sorted({r['start'] for r in rows})
    need(starts == [1,6,8,15] and len(rows) == len(views) == 32, 'missing calibration fold')
    fits = {str(i):fit(rows,i) for i in starts}
    actions = {arm:[not rgb.raised(r[arm],fits[str(r['start'])]['cut']) for r in rows] for arm in refs}
    return actions, fits
