"""Reconstruct each approved initial RGB pair once, not once per question."""
from functools import lru_cache
import argparse
import gc
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import peer393 as peer
from peer393 import HERE, ROOT, pin, enc, read, save, need, sha
import read389 as source
from read389 import VIEWS, PHASES, task

QUALIFIED = 'eaf853234d9ca4809e0bdcc5c424547356783b6dc7ae6044e61bf58ae802b413'
ANCHOR = 'a500e5cc664b72f02b57bab840a8580168cef5f8241d75ed9a9de800c5016177'


@lru_cache(maxsize=1)
def panel():
    docs,stats = source.collect()
    need(pin(stats) == QUALIFIED and stats['eligible'] == list(range(32)) and
         VIEWS == ('agentview','robot0_eye_in_hand'), 'wrong qualification source')
    screens = []
    for i,d in enumerate(docs):
        a,b = d['screens']
        need(i == d['index'] and enc(a) == enc(b),'not an identical pair')
        screens.append(a)
    return screens


def reference(i):
    screen = panel()[i]
    return dict(index=i, key=pin(['initial-rgb-pair-v1',QUALIFIED,i,screen]), screen=pin(screen),
                images=[screen['rgb'][v] for v in VIEWS])


def manifest():
    need(peer.gate() == ANCHOR,'unqualified endpoint')
    return dict(parent=QUALIFIED, gate=ANCHOR, source=sha(Path(__file__).read_bytes().replace(b'\r\n',b'\n')),
                views=list(VIEWS), phases={k:[reference(i) for i in ids] for k,ids in PHASES.items()})


def lock():
    info = manifest()
    need(enc(info) == enc(read(HERE/'cameras.json')),'changed camera enrollment')
    return pin(info)


def directory(base, phase):
    need(phase in PHASES and base.is_dir() and not base.is_relative_to(ROOT),'need private root')
    return base/('MOR-393-frames-'+phase+'-'+lock()[:12])


def permit(phase):
    return dict(plan=lock(),phase=phase,rows=manifest()['phases'][phase],
                prior=verify('pilot') if phase == 'tail' else None)


def verify(phase):
    expected = permit(phase)
    need(enc(read(HERE/(phase+'.frames.json'))) == enc(expected),'unconfirmed frames')
    return pin(expected)


def pictures(monitor, start, unit):
    import numpy as np
    import mujoco as mj
    images = {}
    with mj.Renderer(monitor.m, height=256, width=256) as renderer:
        for name in VIEWS:
            renderer.update_scene(monitor.d, camera=name)
            rgb = renderer.render().copy()
            need(rgb.shape == (256, 256, 3) and rgb.dtype == np.uint8 and rgb.std() > 1, 'invalid image')
            data = rgb.tobytes()
            with (unit/(name+'.rgb')).open('xb') as f:
                f.write(data)
            images[name] = sha(data)
            if name == 'agentview':
                renderer.enable_segmentation_rendering()
                mask = renderer.render().copy()
                renderer.disable_segmentation_rendering()
                need(mask.shape == (256, 256, 2) and mask.dtype == np.int32, 'bad segmentation')
                ids = mask[:, :, 0][mask[:, :, 1] == int(mj.mjtObj.mjOBJ_GEOM)]
                need(ids.size and min(ids) >= 0 and max(ids) < len(monitor.geom), 'invalid geometry id')
                owners = np.asarray(monitor.geom)[ids]
                pixels = [int((owners == i).sum()) for i in range(3)]
            need(monitor.state() == start['end'], 'renderer advanced physical state')
    return dict(start=start, rgb=images, pixels=pixels, mask=sha(mask.tobytes()))



def load(root,i):
    ref = reference(i)
    unit = root/ref['key']
    need(unit.resolve() == unit and {p.name for p in unit.iterdir()} ==
         {'issued.spent','task.bddl','screen.json',*(v+'.rgb' for v in VIEWS)} and
         enc(read(unit/'issued.spent')) == enc(ref) and enc(read(unit/'screen.json')) == enc(panel()[i]) and
         sha((unit/'task.bddl').read_bytes()) == task.generate(i,0)[0]['bddl'], 'missing or substituted reset')
    data = tuple((unit/(v+'.rgb')).read_bytes() for v in VIEWS)
    need([sha(b) for b in data] == ref['images'] and all(len(b) == peer.wire.SIZE for b in data), 'wrong RGB')
    return data


def guard(root,order):
    p = order['phase']
    need(not (root/'STOP').exists() and not (HERE/(p+'.frames.json')).exists() and
         not (HERE/'tail.frames.json').exists() and enc(read(HERE/(p+'.camera-release.json'))) == enc(order),
         'closed or unapproved batch')


def capture(root,order):
    import run389 as sim
    root.mkdir()
    save(root/'reserved.json',order)
    sim.initialize(root,source.lock())
    for ref in order['rows']:
        guard(root,order)
        i = ref['index']
        gc.collect()
        unit = root/ref['key']
        unit.mkdir()
        save(unit/'issued.spent',ref)
        with sim.scene(unit,i,0,panel()[i]['start']) as (m,_,initial,_):
            screen = pictures(m,initial,unit)
        save(unit/'screen.json',screen)
        load(root,i)
        print('identical',i,flush=True)
        del m
        gc.collect()
    guard(root,order)
    save(root/'complete.json',pin(order))


def collect(root,order):
    need(enc(read(root/'reserved.json')) == enc(order) and read(root/'complete.json') == pin(order) and
         {p.name for p in root.iterdir() if not p.name.startswith('worker-')} ==
         {'reserved.json','complete.json',*(r['key'] for r in order['rows'])}, 'unfinished batch')
    for r in order['rows']:
        load(root,r['index'])
    guard(root,order)
    save(HERE/(order['phase']+'.frames.json'),order)
    print('confirmed',verify(order['phase']))


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('phase',choices=PHASES,nargs='?')
    act = cli.add_mutually_exclusive_group(required=True)
    for name in ('freeze','release','verify'):
        act.add_argument('--'+name,action='store_true')
    for name in ('capture','collect'):
        act.add_argument('--'+name,type=Path)
    a = cli.parse_args()
    if a.freeze:
        save(HERE/'cameras.json',manifest())
        print('cameras',lock())
    elif a.verify:
        print('frames',verify(a.phase))
    else:
        order = permit(a.phase)
        if a.release:
            save(HERE/(a.phase+'.camera-release.json'),order)
            print('release',pin(order))
        else:
            root = directory((a.capture or a.collect).resolve(),a.phase)
            guard(root,order)
            (capture if a.capture else collect)(root,order)
