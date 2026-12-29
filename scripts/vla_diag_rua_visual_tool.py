"""Paired visual skill selection. The worker sees text and two RGB frames, never this registry."""
from collections import Counter
from hashlib import sha256
import json

if __package__:
    from . import vla_diag_rua_square_swap as swap
else:
    import vla_diag_rua_square_swap as swap

SIZE = 256*256*3
GRAY = sha256(bytes([127])*SIZE).hexdigest()
ALIASES = {'forward':swap.TOOLS,'reversed':swap.TOOLS[::-1]}
LETTERS = 'ABCD'


def need(ok,message):
    if not ok:
        raise ValueError(message)


def text(instruction,menu):
    need(type(instruction) is str and instruction.startswith('put the ') and instruction.isascii() and
         instruction.isprintable() and '<' not in instruction and '>' not in instruction,'invalid instruction')
    bins = {'T':'wooden tray','B':'basket'}
    choices = [f'{a}: left to {bins[x]}, right to {bins[y]}.'
               for a,(x,y) in zip(LETTERS,ALIASES[menu],strict=True)]
    return '\n'.join(['Choose a robot tool.',
                      'Image 1 is the front view. Image 2 is the wrist view.',
                      'Left and right mean the two requested objects as seen in image 1, not their order in the sentence.',
                      'Ignore other objects. Select the tool that sends BOTH requested objects to the correct containers.',
                      'User: '+instruction+'.',*choices,'Reply only A, B, C or D.'])


def question(prompt,images):
    need(len(images)==2 and all(len(k)==64 for k in images),'need two image commitments')
    return sha256(sha256(prompt.encode()).digest()+bytes.fromhex(''.join(images))).hexdigest()


def design(refs):
    """Return distinct external stimuli and the evaluator-only reference map."""
    inputs,mapping = {},{}
    need(refs and len(refs)%4==0,'whole starts required')
    for i in range(0,len(refs),4):
        group = refs[i:i+4]
        need([r['goal'] for r in group]==list(swap.square.GOALS) and
             len({json.dumps([r[k] for k in ('slot','room','order','rgb','scene')]) for r in group})==1,
             'mixed starts or goals')
        for ref in group:
            need(len(ref['rgb'])==2 and ref['rgb'][0][0]!=ref['rgb'][1][0] and
                 all(len(set(v))==2 and GRAY not in v for v in ref['rgb']),'missing exchange or camera')
            for menu in ALIASES:
                prompt = text(ref['instruction'],menu)
                for kind in ('real','gray'):
                    for layout in (0,1):
                        pair = ref['rgb'][layout] if kind=='real' else [GRAY,GRAY]
                        key = question(prompt,pair)
                        query = dict(text=prompt,images=pair)
                        need(inputs.setdefault(key,query)==query,'hash collision')
                        identity = (ref['slot'],ref['goal'],menu,kind,layout)
                        need(identity not in mapping,'duplicate reference')
                        mapping[identity] = key
    return inputs,mapping


def decode(letter,menu):
    need(letter in (*LETTERS,'INVALID'),'not a tool response')
    return 'INVALID' if letter=='INVALID' else ALIASES[menu][LETTERS.index(letter)]


def card(refs,answers):
    inputs,mapping = design(refs)
    need(set(answers)==set(inputs),'missing or extra question')
    by_menu,cases = {},{}
    for menu in ALIASES:
        by_menu[menu] = {}
        for kind in ('real','gray'):
            pairs,decisions = [],[]
            axes = {g:Counter(original=0,exchanged=0,both=0,pairs=0) for g in ('shared','split')}
            labels = Counter({v:0 for v in (*LETTERS,'INVALID')})
            for i in range(0,len(refs),4):
                calls = {}
                for r in refs[i:i+4]:
                    g = r['goal']
                    tag = 'shared' if g in swap.square.SHARED else 'split'
                    replies = [answers[mapping[r['slot'],g,menu,kind,k]] for k in (0,1)]
                    labels.update(replies)
                    calls[g] = [decode(letter,menu) for letter in replies]
                    a,b = (x==swap.route(g,y) for x,y in zip(calls[g],r['order'],strict=True))
                    axes[tag].update(original=int(a),exchanged=int(b),both=int(a and b),pairs=1)
                    for k in (0,1):
                        cases[r['slot'],g,menu,kind,k] = calls[g][k]
                pairs.append(refs[i]['order'])
                decisions.append(calls)
            total = swap.score(pairs,decisions)
            for g,c in axes.items():
                need(c['both']==total['by_goal'][g]['both'] and
                     c['original']+c['exchanged']==total['by_goal'][g]['correct'],'count mismatch')
            need(kind=='real' or axes['split']['both']==0,'text-only decisions cannot follow the swap')
            by_menu[menu][kind] = dict(total,layout=axes,letters_by_reference=labels)
    effects = {}
    for name in ('menu_reversal','gray_control'):
        rows = {}
        for tag in ('shared','split'):
            c = Counter(unchanged=0,changed=0,invalid=0,both_correct=0,first_only=0,second_only=0,neither=0)
            for r in refs:
                if (r['goal'] in swap.square.SHARED)!=(tag=='shared'):
                    continue
                for k in (0,1):
                    def action(menu,view):
                        return cases[r['slot'],r['goal'],menu,view,k]
                    x = action('forward','real')
                    y = action('reversed','real') if name=='menu_reversal' else action('forward','gray')
                    truth = swap.route(r['goal'],r['order'][k])
                    c['invalid' if 'INVALID' in (x,y) else 'unchanged' if x==y else 'changed'] += 1
                    c[{(True,True):'both_correct',(True,False):'first_only',(False,True):'second_only',
                       (False,False):'neither'}[x==truth,y==truth]] += 1
            rows[tag] = dict(c)
        effects[name] = rows
    return dict(starts=len(refs)//4,intents=len(refs),references=len(mapping),distinct=len(inputs),
                distinct_real=sum(q['images'][0]!=GRAY for q in inputs.values()),
                distinct_gray=sum(q['images'][0]==GRAY for q in inputs.values()),menus=by_menu,
                comparisons=effects,physical_success=None)
