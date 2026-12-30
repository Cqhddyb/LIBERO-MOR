"""Compare the tabletop counter with two independent readers of recorded control data."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parent/'codex-245-atlas-native-complement')]
import independent245 as previous
import plan310 as p
import vla_diag_atlas_tabletop_policy as judge

m = p.kit.motion


def check(numpy=False):
    roster = p.released()
    rows = m.load(m.HERE/'pilot.json',m.PILOT)+m.load(m.HERE/'rest.json.gz')
    jobs = m.load(m.HERE/'plan.json.gz',m.ROSTER)['jobs']
    need = p.need
    need(len(rows)==len(jobs)==350 and m.digest(rows)==m.verify(True)['receipts'],'unsealed controls')
    if numpy:
        import vla_diag_atlas_two_bin_score as baseline
    checked = []
    for i,(job,row) in enumerate(zip(jobs,rows,strict=True)):
        scene = judge.tables.SCENES[job['scene']]
        task,_ = scene.compile(0,job['goal'])
        request = job['request']
        need(task['request_id']==request and task['bddl_sha256']==job['bddl'],'wrong physical source')
        streams = row['physical']['streams']
        flags = judge.score(task,streams)
        ref = m.count(i,job,row)
        common = {k:v for k,v in flags.items() if k!='local'}
        need(p.pin(common)==p.pin({k:ref[k] for k in common}),'267 disagreement')
        # Historical event reader accepts literal two-bin body names on any surface.
        expr = dict(scene=scene.id,arena=scene.arena,layer='sorting',goal=job['goal'],receivers=list(scene.objects[2:4]))
        need(p.pin(previous.outcome(expr,streams))==p.pin(flags),'245 disagreement')
        if numpy:
            # Only the event vocabulary is shared. The reference ID never enters a reset or ticket.
            for room in baseline.bins.TABLES:
                s = baseline.bins.SortingScene(room,scene.a,scene.b)
                need(s.id!=scene.id and s.objects==scene.objects and all(s.detail(k)==scene.detail(k) and
                     s.assignments(k)==scene.assignments(k) for k in baseline.bins.BRANCHES),'wrong vocabulary')
                need(p.pin(common)==p.pin(baseline.score(s.id,task['goal'],streams)),'historical verifier drift')
        if request in roster:
            entry = roster[request]
            need(ref['witnessed'] and entry['evidence']['replay']==row['replay'] and
                 judge.evaluate(entry,dict(request=request,streams=streams))['events']==flags,'unverified claim')
        checked.append(dict(request=request,admitted=request in roster,witness=ref['witnessed'],flags=flags))
    need([x['request'] for x in checked if x['admitted']]==list(roster),'wrong admitted controls')
    return dict(ledger=p.pin(checked),controls=len(checked),admitted=len(roster),
                strict=sum(x['flags']['strict'] for x in checked),witnessed=sum(x['witness'] for x in checked),
                policy_calls=0,score=None)


if __name__=='__main__':
    p.need(sys.argv[1:] in ([],['--numpy']),'optional --numpy only')
    print(check(bool(sys.argv[1:])))
