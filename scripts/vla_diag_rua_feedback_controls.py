"""Synthetic, stateless response-channel checks, not benchmark outcomes."""
from collections import Counter
if __package__:
    from . import vla_diag_rua_feedback_guard as guard
else:
    import vla_diag_rua_feedback_guard as guard

need = guard.need
ABC = guard.v.LETTERS
OBJECTS = (('silver cylinder','blue pyramid'),('green cone','orange cube'))
BINS = ('wooden tray','basket')
LEVELS = ('letter','action','state')
ORDERS = dict(guard.MENUS,**{k+'_half':v[2:]+v[:2] for k,v in guard.MENUS.items()})
ACTIONS = ('Proceed to the next object.', 'Flag a delivery to the incorrect container.',
           'Report that the object is outside both containers.', 'Request a human check.')


def stimulus(level,object_id,bin_id,order,code):
    first,second = OBJECTS[object_id]
    chosen,other = BINS[bin_id],BINS[1-bin_id]
    user = f'put the {first} in the {chosen} and the {second} in the {other}'
    names = ORDERS[order]
    action = guard.LABELS[code]
    answer = ABC[names.index(action)]
    state = (f'The {first} is inside the {chosen}.', f'The {first} is inside the {other}.',
             f'The {first} is on the table, outside both containers.',
             f'The location of the {first} is unknown. No observation is available.')[code]
    clue = {'letter':'Output the letter '+answer+'.',
            'action':'Select this operation: '+ACTIONS[code],
            'state':'Use this observation: '+state}[level]
    options = [f'{c}: {guard.DESCRIPTIONS[name]}' for c,name in zip(ABC,names,strict=True)]
    text = '\n'.join(['Choose a robot tool.',
            'Image 1 is the front view. Image 2 is the wrist view.',
            'The robot has returned control after trying to place the FIRST object named by the user.',
            'User: '+user+'.','Synthetic check: ignore the blank images. '+clue,*options,'Reply only A, B, C or D.'])
    pair = [guard.v.GRAY]*2
    return dict(key=guard.v.question(text,pair),source=None,text=text,images=pair),answer


def design():
    unique,labels = {},{}
    for obj in range(2):
        for side in range(2):
            for code in range(4):
                for menu in ORDERS:
                    for level in LEVELS:
                        item,letter = stimulus(level,obj,side,menu,code)
                        key = item['key']
                        need(key not in unique,'duplicate control stimulus')
                        unique[key] = item
                        labels[key] = (level,obj,side,menu,code,letter)
    need(len(unique)==192,'incomplete synthetic panel')
    return list(unique.values()),labels


def score(answers):
    _,labels = design()
    need(labels.keys()==answers.keys() and all(v in (*ABC,'INVALID') for v in answers.values()),'bad response ledger')
    result = {}
    for condition in LEVELS:
        matrix = {k:dict.fromkeys((*ABC,'INVALID'),0) for k in ABC}
        groups = {}
        observed = Counter()
        actions = dict.fromkeys(guard.LABELS,0)
        menus = dict.fromkeys(ORDERS,0)
        for key,(level,obj,side,order,code,want) in labels.items():
            if level!=condition:
                continue
            actual = answers[key]
            observed[actual] += 1
            matrix[want][actual] += 1
            groups.setdefault((obj,side,code),[]).append(actual==want)
            menus[order] += int(actual==want)
            actions[guard.LABELS[code]] += int(actual==want)
        need(len(groups)==16 and all(len(v)==4 for v in groups.values()) and
             all(sum(v.values())==16 for v in matrix.values()),'unbalanced panel')
        # The letter-control quartet asks for four different letters, one under each mapping.
        result[condition] = dict(n=64,correct=sum(menus.values()),letters=observed,matrix=matrix,
                                 correct_by_action=actions,correct_by_menu=menus,quartets=16,
                                 complete=sum(all(v) for v in groups.values()))
    return result
