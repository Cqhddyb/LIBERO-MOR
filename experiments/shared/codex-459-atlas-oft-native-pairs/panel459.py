"""Offline OFT roster for the published native pair kit. No dispatch, reset or policy load."""
import argparse
from hashlib import sha256
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
S = HERE.parent
ROOT = S.parents[1]
SCRIPTS = ROOT/'scripts'
OFT = S/'codex-449-atlas-oft-transfer'
FIXED = S/'codex-455-rua-fixed-motor-parity'
LIFT = S/'codex-456-rua-physical-motor'
PREV = S/'codex-258-atlas-smolvla-matched'
sys.path[:0] = [str(HERE),str(SCRIPTS),str(PREV)]
import vla_diag_atlas_entry as entry
import vla_diag_atlas_receipts as receipts
import schedule258 as prior
import refusal257 as refusal
from vla_diag_atlas_receipts import require, pin, load, digest, trial_key

KIT = entry.FULL
PILOT = entry.PILOT
SLOTS = (0,1,84,85,174,175,260,261,330,331,334,335)
H, N = 8, 560
MACHINE = '6671380cb748a91ec002586db35bbf89da98450c7700837bee822475287d685d'
COMMISSION = 'a0793b5c8118da5463247eda4e8ba438e40013cfdd431a625d6e192469357fbd'
PROOF = '1b21e10766432d4e40cdc27dfa648c8d0aba22fb7569bb95895ee95d915a69d8'
OTHER = '2046cf28040f7774ff473191d34c25252b831f7e44a604943c401da5eef296b9'
CLOSED = ('3cc2f52c96c8caacd864bc18e90f6db8aa32c56579f2c16343281404e7501fbc',
          '3e591db4fae985481a42e30b04bc23995f09c704afd70eed29d302f4e46293b0')


def source(path):
    return sha256(path.read_bytes().replace(b'\r\n',b'\n')).hexdigest()


def verified(path, expected):
    obj = load(path.read_bytes())
    require(pin(obj)==expected, 'changed '+path.name)
    return obj


def identity():
    fixed = verified(FIXED/'commission.json',COMMISSION)
    proof = verified(FIXED/'oft.json',PROOF)
    export = verified(OFT/'exports.json',fixed['receipts']['exports'])
    other = verified(LIFT/'plan.json',OTHER)
    profile = fixed['profile']
    actor = profile['actor']
    require(actor==other['actor']==export['identity'] and actor['reset_seed']==60500 and
            actor['adapter']==source(OFT/'external449.py') and profile['normalization']=='libero_object_no_noops'
            and profile['dtype']=='bfloat16' and fixed['plan']['width']==H and proof['synthetic_sensors'] is True,
            'changed transfer profile')
    require(all(source(ROOT/p)==expected for p,expected in fixed['sources'].items()), 'implementation drift')
    prior_keys = [pin([actor,b['typed']]) for b in fixed['plan']['blocks']]
    lifts = [j['key'] for j in other['jobs']]
    require(prior_keys==fixed['keys'] and len(set(prior_keys))==proof['native_calls']==35 and
            pin(['fixed-native-motor',actor,prior_keys])==CLOSED[0]==proof['service'] and
            len(set(lifts))==4 and pin(['native-physical-episode-service',actor,lifts])==CLOSED[1],
            'wrong service history')
    # Reserve the entire old lift cohort here even though its process stopped before reset.
    return profile, export['prior_five'], set(prior_keys+list(CLOSED)+lifts+[pin(['reset',k]) for k in lifts])


def previous_keys(full, pilot, expected):
    native = entry.native.source()
    catalog = entry.native.select(native,'full')
    profiles = {k:v['identity'] for k,v in native['profiles'].items()}
    profiles['smol'] = prior.prior.read('entry.json',prior.prior.ENTRY)['smol']['identity']
    more = {'cogact':verified(S/'codex-260-atlas-cogact-single-view/entry.json',
                              'a78ee0689d209ea1ed1a35717b81112c058cc06628188733e821f97dadfbad77'),
            'pi05':verified(S/'codex-302-atlas-pi05-chunk/entry.json',
                            '39e887f50f59202e4f038256d5249090170d1110ee2fb87ffd42ad26d685f1d0')}
    profiles.update({k:v['identity'] for k,v in more.items()})
    require(pin(profiles)==expected, 'previous identity set changed')
    used = set()
    for name, actor in profiles.items():
        mapping = entry.index_keys(full,actor)
        if name in catalog:
            require(all(k==catalog[name][rid][1]['key'] for rid,k in mapping.items()),'wrong native reference')
        elif name in more:
            record = more[name]
            require(pin(mapping)==record['full_keys'] and record['pilot']==PILOT and record['full']==KIT and
                    [(j['request'],j['key']) for j in record['jobs']]==[(r,mapping[r]) for r in pilot],
                    'changed candidate roster')
        require(not used.intersection(mapping.values()), 'overlapping profiles')
        used.update(mapping.values())
    require(len(used)==2050, 'missing existing profile')
    return used


def unique(keys,claimed):
    require(all(digest(k) for k in (*keys,*claimed)) and len(set(keys))==len(keys) and
            not set(keys).intersection(claimed), 'overlap with another slot, claim or uncertainty')


def build(pilot_path,full_path):
    pilot = receipts.kit_records(pilot_path,PILOT)
    full = receipts.kit_records(full_path,KIT)
    refusal_record = refusal.compare(pilot_path)
    accepted = prior.prior.verify(pilot,prior.prior.receipts())
    smol = prior.assemble(pilot,full)
    require(pin(smol)==pin(load((PREV/'plan.json').read_bytes()))==
            '9b10c5be2823feb5cd1982afd32f8a234fba0d170c11735428501dbbf1b3e58a','changed SmolVLA reservation')
    require([t['index'] for t in smol['protected']]==list(SLOTS) and [list(full)[k] for k in SLOTS]==list(pilot),
            'pilot is not the fixed subset')
    profile, five, seen = identity()
    actor = profile['actor']
    used = previous_keys(full,pilot,five)
    keys = entry.preview(full,actor,used|seen)['keys']
    pilot_keys = entry.index_keys(pilot,actor)
    require([keys[r] for r in pilot]==list(pilot_keys.values()), 'kit-dependent identity')
    jobs = []
    for i,(rid,r) in enumerate(full.items()):
        t = r['task']
        require(keys[rid]==trial_key(t,actor) and t['request_id']==rid and
                t['goal']==('ap-br','ar-bp')[i%2], 'unregistered assignment')
        if i%2:
            require(before['task']['start_id']==t['start_id'] and before['task']['instruction']!=t['instruction'] and
                    before['expected']['bddl']!=r['expected']['bddl'] and
                    all(before['expected'][k]==r['expected'][k] for k in ('trace','end','rgb','seed')),
                    'not opposing instructions at an identical start')
        before = r
        jobs.append(dict(slot=i,request=rid,key=keys[rid],kit=KIT))
    require(len(jobs)==410 and len({v['task']['start_id'] for v in full.values()})==205, 'wrong capacity')
    unique([*keys.values(),*(pin(['reset',k]) for k in keys.values())],used|seen)
    require(pin(('NVIDIA GeForce RTX 4090','595.84'))==MACHINE,'different reference renderer')
    return dict(version='oft-native-pair-preview-v1',actor=actor,profile=pin(profile),hz=20,ticks=N,reset_ticks=30,
                horizon=H,kit=KIT,pilot=PILOT,pilot_slots=list(SLOTS),starts=205,jobs=jobs,
                records=[pin(r) for r in full.values()],previous_profiles=five,
                protected_native_keys=pin(sorted(used)),smol_plan=pin(smol),
                old_services=list(CLOSED),fixed_proof=PROOF,lift_plan=OTHER,blocked_other_keys=sorted(seen),
                reference_machine=MACHINE,prior_rejection=refusal_record,prior_accepted=accepted['ledger'],
                authorized=False,score=None,policy_episodes=0)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pilot',type=Path)
    parser.add_argument('full',type=Path)
    args = parser.parse_args()
    plan = build(args.pilot,args.full)
    require(pin(load((HERE/'plan.json').read_bytes()))==pin(plan), 'preview drift')
    print('plan',pin(plan),'groups',plan['starts'],'requests',len(plan['jobs']),'authorized',plan['authorized'])
