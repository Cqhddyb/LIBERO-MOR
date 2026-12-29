"""Only the ten originally scheduled requests not in the measured pair. No retries."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import pilot257 as pilot
from pilot257 import HERE, N, H, SUFFIX, cam, encode, job, need, pin, read

PAIR = '868a5a5ef39d3e9d9a3d9afb330bde11fce670291a56898f845a036fc89e5bf9'
PRIOR = 'f1dee345b5061de40367fdf6a852529305147ccabac83f28dd0b82e1eda7e3f4'
GRANT = HERE/'suffix-release.json'


def assignment(panel):
    first = read(HERE/'pair-b.json')
    need(pin(first)==PAIR and pilot.paired(panel,first)['ledger']==PAIR, 'different prior receipts')
    original = pilot.assignment(panel,read(HERE/'worker-b.json'))
    need(pin(original)==PRIOR and original['tickets']==[r['ticket'] for r in first], 'wrong prior permit')
    tasks = [job(panel,i,only_suffix=True) for i in SUFFIX]
    tickets = [task[2] for task in tasks]
    all_tickets = original['tickets'] + tickets
    need(len(panel)==len({t['key'] for t in all_tickets})==12 and
         [t['request'] for t in all_tickets]==list(panel), 'not the disjoint complement')
    starts = set()
    for a,b in zip(list(panel.values())[::2],list(panel.values())[1::2],strict=True):
        start = a['task']['start_id']
        need(start==b['task']['start_id'] and start not in starts and
             a['expected']['bddl']!=b['expected']['bddl'] and
             all(a['expected'][k]==b['expected'][k] for k in ('seed','trace','end','rgb')),
             'different start or opposite-goal pairing')
        starts.add(start)
    return dict(original,kind='reference-suffix-v1',prior=PRIOR,pair=PAIR,tickets=tickets)


def recount(panel,receipts):
    assignment(panel)
    need(type(receipts) is list and len(receipts)==len(SUFFIX), 'partial continuation')
    for i,row in zip(SUFFIX,receipts,strict=True):
        pilot.check(panel,i,row,only_suffix=True)
    whole = read(HERE/'pair-b.json') + receipts
    return dict(pair=PAIR,suffix=pin(receipts),ledger=pin(whole),requests=len(whole),
                new_requests=len(SUFFIX),starts=len(whole)//2,replayed_ticks=N*len(whole),
                policy_calls=(N//H)*len(whole),score=None)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('kit',type=Path)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check',type=Path)
    mode.add_argument('--out',type=Path)
    mode.add_argument('--replay',type=Path)
    mode.add_argument('--validate-only',action='store_true')
    p.add_argument('--gpu',type=int)
    p.add_argument('--slot',type=int,choices=SUFFIX)
    for name in ('device','dependencies','worker-python','release'):
        p.add_argument('--'+name)
    a = p.parse_args()
    a.kit = a.kit.resolve(strict=True)
    panel = cam.locked(a.kit)
    plan = assignment(panel)
    if a.validate_only:
        return dict(release=pin(plan),slots=list(SUFFIX),score=None)
    if a.check:
        return recount(panel,read(a.check))
    need(pin(plan)==a.release and encode(read(GRANT))==encode(plan),'suffix grant required')
    if a.replay:
        need(a.slot in SUFFIX and encode(read(a.replay/'assignment.json'))==encode(plan), 'wrong replay grant')
        pilot.playback(a.kit,a.replay,panel,a.slot,only_suffix=True)
        return None
    need(a.slot is None and a.gpu is not None and all((a.device,a.worker_python,a.dependencies)),
         'only the entire registered suffix can run')
    return pilot.measured(a,panel,plan,only_suffix=True,verify=recount)


if __name__ == '__main__':
    report = main()
    if report is not None:
        print(encode(report).decode())
