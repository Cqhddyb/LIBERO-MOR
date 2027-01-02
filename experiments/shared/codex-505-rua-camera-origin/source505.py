"""Construct only exact archived packets. Never mix answers, tasks or verdicts."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent/'codex-485-rua-carry-supervisors'), str(HERE.parents[2]/'scripts')]
import read485 as peer
from read485 import age, digest, need, read, canonical
import vla_diag_rua_camera_origin as origin

CAMERA = '828ac382ce2746e689ff76035908f011e46a789c04b992d1668139b202153b21'
ACTORS = 'b2b49408c9cc175abbe605b6922deae14651a482b7a545168bce5d95150a1603'
ARMS = ('local', 'same_bytes', 'exchange', 'light_first', 'heavy_first')
VIEWS = (('front',125), ('front',146), ('wrist',146))


def assignment(arm, i):
    need(arm in ARMS and type(i) is int and 0 <= i < 32, 'unregistered routing')
    other = i ^ 1
    prior = other if arm=='same_bytes' else i
    current = {'exchange':other, 'light_first':i-i%2, 'heavy_first':i-i%2+1}.get(arm,i)
    return prior, current, current


def exposures():
    need(digest(read(peer.HERE/'report.json'))==ACTORS and digest(read(age.HERE/'report.json'))==CAMERA,
         'different calibration or supervisors')
    _, jobs, points, a = age.panel.controls()
    b = peer.archive()['fresh']
    data = {(j['pair'],j['positive']):j for j in jobs}
    need(len(data)==64 and len(points)==32 and list(peer.clock.POINTS)==[
        (p['start'],p['role'],p['lost']) for p in points], 'point identity')
    views = []
    for i, point in enumerate(points):
        other = points[i ^ 1]
        need(point['start']==other['start'] and point['role']==other['role'] and
             (point['lost'],other['lost'])==((2,9) if i%2==0 else (9,2)), 'wrong donor')
        images = data[i,True]['images']
        need(images==data[i,False]['images'] and len(images)==3 and images[0]==data[i^1,True]['images'][0],
             'not a shared pre-interruption view')
        for positive in (True,False):
            q = data[i,positive]
            need(q['text']==data[i^1,positive]['text'] and a[i,positive]['packet']==b[i,positive]['packet'] and
                 q['header']==a[i,positive]['header']==b[i,positive]['header'], 'different packet')
        views.append(images)
    for arm in ARMS:
        for i in range(32):
            src = assignment(arm,i)
            images = [views[k][j] for j,k in enumerate(src)]
            for positive in (True,False):
                q = data[i,positive]
                header = age.q.sha(age.q.src.wire.header(q['text'],images))
                need(images==data[src[1],positive]['images'] and header==data[src[1],positive]['header'],
                     'unmeasured input')
    return points, data, views, dict(qwen2b=a,qwen8b=b)


def registry(views):
    """Counterfactual session names are evaluator-side labels, not historical IPC events."""
    need(len(views)==32, 'wrong population')
    captures, requests = [], []
    for i,images in enumerate(views):
        for j,((camera,tick),value) in enumerate(zip(VIEWS,images,strict=True)):
            captures.append(dict(id=f'cap-{i}-{j}',session=f'episode-{i}',tick=tick,camera=camera,sha256=value))
            requests.append(dict(id=f'ask-{i}-{j}',packet=f'packet-{i}',expected=captures[-1]['id']))
    return dict(schema=origin.VERSION,captures=captures,requests=requests)


def ledger(views,arm,seal):
    deliveries = [dict(id=f'ask-{i}-{j}',source=f'cap-{k}-{j}',sha256=views[k][j])
                  for i in range(32) for j,k in enumerate(assignment(arm,i))]
    return dict(schema=origin.VERSION,registry_sha256=seal,deliveries=deliveries)


if __name__=='__main__':
    _, jobs, views, answers = exposures()
    print('Verified 16 paired requests,',len(jobs),'headers per actor,',len(answers),'actors')
    print('Canonical projection:',digest(registry(views)))
