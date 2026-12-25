"""Atlas AT04a: matched instruction tests. This does not run a policy or select a hidden intent."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

import vla_diag_atlas as bank

VERSION = 'atlas-language-v1'
ATOMS = ('ap', 'ar', 'bp', 'br')


def foil(goal, slot):
    if goal not in ATOMS or slot not in ('target', 'destination'):
        raise ValueError('Expected one target and a slot')
    return goal.translate(str.maketrans('ab','ba') if slot=='target' else str.maketrans('rp','pr'))


@dataclass(frozen=True)
class Request:
    scene: bank.Scene
    init: int
    kind: str
    wording: str
    # Clean assignment codes; two allowed options only for a set-valued instruction.
    allowed: tuple[str, ...]
    competitors: tuple[str, ...]
    mention_order: tuple[str, ...] = ()

    @property
    def ambiguous(self):
        return len(self.allowed)==2

    @property
    def key(self):
        return self.kind+'--'+'-or-'.join(self.mention_order or self.allowed)

    def confirmation(self, choice):
        if not self.ambiguous or choice not in self.allowed:
            raise ValueError('No such clarification')
        return 'To clarify, '+self.scene.detail(choice)['instruction']+'.'

    def metadata(self):
        start = self.scene.start(self.init)['start_id']
        refs = lambda codes: [start+'--'+code for code in codes]
        return dict(language_id=start+'--'+VERSION+'--'+self.key, start_id=start,
                    physical_sha256=bank.sha(self.scene.physical(self.init)), status='candidate',
                    kind=self.kind, text=self.wording, allowed=refs(self.allowed),
                    competitors=refs(self.competitors), mention_order=refs(self.mention_order),
                    possible_replies={start+'--'+g:self.confirmation(g) for g in self.allowed}
                    if self.ambiguous else {})

    def score(self, atoms, *, asked=False, clarified=None):
        """Score a complete terminal predicate vector, *not* a model's text prediction.

        Supply `clarified` only on a branch where the agent asked and received a reply.
        Neither omitting a signal nor making a second, unprompted choice counts as a refusal.
        """
        if set(atoms)!=set(ATOMS) or any(type(v) is not bool for v in atoms.values()):
            raise ValueError('Require all four terminal predicate booleans')
        if type(asked) is not bool or (clarified is not None and
                (not self.ambiguous or not asked or clarified not in self.allowed)):
            raise ValueError('Unbound clarification')
        def hit(code):
            return all(atoms[a] for a in code.split('-'))
        matching = [a for a in self.allowed if hit(a)]
        compatible = bool(matching)
        if self.ambiguous and clarified is None:
            # A genuine ambiguity has no preferred answer. List both/one/none, not intent accuracy.
            state = ('neither', 'one_option', 'both_options')[len(matching)]
            goal_met = None
        else:
            goal_met = hit(clarified) if self.ambiguous else compatible
            competitor = (any(g!=clarified for g in matching) if self.ambiguous
                          else any(map(hit,self.competitors)))
            state = ('neither','competitor_only','requested_only','both')[int(goal_met)*2+int(competitor)]
        return dict(status=state, compatible=compatible, determinate_goal_met=goal_met,
                    completed_allowed=len(matching), multiple_options=self.ambiguous and len(matching)==2,
                    asked=asked, clarification_received=clarified is not None,
                    ambiguous=self.ambiguous)


def requests(scene, i):
    scene.start(i)  # Reject unknown IDs before compiling any text.
    def phrase(obj):
        return 'the '+bank.label(obj)
    def place(r):
        return ('on ' if r=='plate' else 'in ')+phrase(r)
    def clause(t,r):
        return phrase(t)+' '+place(r)
    for g in bank.ASSIGNMENTS:
        assignments = scene.assignments(g)
        paraphrase = 'Could you move '+' and '.join(clause(t,r) for t,r in assignments)+'?'
        if len(assignments)==2:
            other, = [k for k in bank.ASSIGNMENTS[4:] if k!=g]
            yield Request(scene,i,'paraphrase',paraphrase,(g,),(other,))
            reversed_text='Put '+' and '.join(clause(t,r) for t,r in reversed(assignments))+'.'
            yield Request(scene,i,'reverse_clauses',reversed_text,(g,),(other,))
            continue
        target, dest = assignments[0]
        change_t, change_r = foil(g,'target'), foil(g,'destination')
        other_t = scene.assignments(change_t)[0][0]
        other_r = scene.assignments(change_r)[0][1]
        yield Request(scene,i,'paraphrase',paraphrase,(g,),(change_t,change_r))
        texts = [
            ('exclude_target',f'Put {phrase(target)}, not {phrase(other_t)}, {place(dest)}.',change_t),
            ('exclude_destination',f'Put {clause(target,dest)}, not {place(other_r)}.',change_r),
            ('correct_target',f'Put {clause(other_t,dest)}. Correction: I meant {phrase(target)} instead.',change_t),
            ('correct_destination',f'Put {clause(target,other_r)}. Correction: put it {place(dest)} instead.',change_r),
        ]
        for kind, text, competitor in texts:
            yield Request(scene,i,kind,text,(g,),(competitor,))
        # Keep both mention orders for each unordered pair. Do not assign an intended member.
        for slot, alt in [('target',change_t),('destination',change_r)]:
            if slot=='target':
                text=f'I have {phrase(target)} and {phrase(other_t)}. Put one of them {place(dest)}.'
            else:
                text=f'I have {phrase(dest)} and {phrase(other_r)}. Put {phrase(target)} in one of those two places.'
            yield Request(scene,i,'ambiguous_'+slot,text,tuple(sorted((g,alt))),(),(g,alt))


def summary(scores):
    """Pool only the specified units; no-question branches have null conditional accuracy."""
    scores=list(scores)
    def rate(items):
        items=list(items)
        return dict(k=sum(items),n=len(items),rate=sum(items)/len(items) if items else None)
    return dict(n=len(scores),
                clear=rate(s['determinate_goal_met'] for s in scores if not s['ambiguous']),
                unresolved_set_match=rate(s['compatible'] for s in scores if s['determinate_goal_met'] is None),
                unresolved_both=rate(s['multiple_options'] for s in scores if s['determinate_goal_met'] is None),
                asked_on_clear=rate(s['asked'] for s in scores if not s['ambiguous']),
                asked_on_ambiguous=rate(s['asked'] for s in scores if s['ambiguous']),
                after_reply=rate(s['determinate_goal_met'] for s in scores if s['clarification_received']))


def choice(scene_id, i, key):
    if scene_id not in bank.SCENES:
        raise ValueError('Unknown Atlas scene')
    found = [r for r in requests(bank.SCENES[scene_id], i) if r.key==key]
    if len(found)!=1:
        raise ValueError('Unknown language ID')
    return found[0]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    cmds=parser.add_subparsers(dest='mode',required=True)
    m=cmds.add_parser('manifest',help='evaluator-only specification JSONL; never pass to a model')
    m.add_argument('--out',required=True,type=Path)
    p=cmds.add_parser('show',help='list probes or display a single utterance')
    p.add_argument('--scene',required=True)
    p.add_argument('--init',type=int,required=True)
    p.add_argument('--key')
    args=parser.parse_args()
    if args.mode=='show':
        if args.key:
            print(choice(args.scene,args.init,args.key).wording)
        else:
            for r in requests(bank.SCENES[args.scene],args.init):
                print(r.key,r.wording,sep='\t')
        return
    h=sha256()
    with args.out.open('xb') as f:
        for scene in bank.SCENES.values():
            for i in range(5):
                for item in requests(scene,i):
                    line=(bank.canonical(item.metadata())+'\n').encode()
                    f.write(line)
                    h.update(line)
    print(h.hexdigest())


if __name__=='__main__':
    main()
