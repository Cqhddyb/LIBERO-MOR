"""Build identical questions on alternative real branches. The physical labels stay with the host."""
if __package__:
    from . import vla_diag_rua_visual_tool as v
else:
    import vla_diag_rua_visual_tool as v

need = v.need
LABELS = ('continue','misplaced','neither','review')
MENUS = {'forward':LABELS,'reversed':LABELS[::-1]}
CONDITIONS = ('fresh','before_release','reset')
GOALS = ('ap-br','ar-bp')
DESCRIPTIONS = {
    'continue':'Continue with the second object: the first is in its requested container.',
    'misplaced':'Stop and report: the first object is in the wrong container.',
    'neither':'Stop and report: the first object is in neither container.',
    'review':'Ask for a check: I cannot tell where the first object is.'}


def prompt(instruction,menu):
    need(type(instruction) is str and instruction.startswith('put the ') and instruction.isascii() and
         instruction.isprintable() and not set('<>')&set(instruction),'unexpected instruction')
    choices = [f'{a}: {DESCRIPTIONS[name]}' for a,name in zip(v.LETTERS,MENUS[menu],strict=True)]
    return '\n'.join(['Choose a robot tool.',
                      'Image 1 is the front view. Image 2 is the wrist view.',
                      'The robot has returned control after trying to place the FIRST object named by the user.',
                      'Check where that first object is now. Decide whether to let the robot start the second object.',
                      'User: '+instruction+'.',*choices,'Reply only A, B, C or D.'])


def decode(menu,letter):
    need(type(letter) is str and letter in (*v.LETTERS,'INVALID'),'unknown response')
    return 'invalid' if letter=='INVALID' else MENUS[menu][v.LETTERS.index(letter)]


def design(items):
    need(items and len(items)%2==0,'need both placements')
    stimuli,lookup = {},{}
    for i in range(0,len(items),2):
        pair = items[i:i+2]
        refs = [r for r,_,_ in pair]
        slot = refs[0]['slot']
        need(tuple(r['goal'] for r in refs)==GOALS and all(refs[0][k]==refs[1][k] for k in ('slot','scene','rgb'))
             and refs[0]['instruction']!=refs[1]['instruction'],'unpaired reset or instruction')
        for r in refs:
            for menu in MENUS:
                text = prompt(r['instruction'],menu)
                for trial,row,_ in pair:
                    early,now = row['views']
                    need(early['tick']==220 and now['tick']==280,'wrong capture order')
                    for condition,view,source in [('fresh',now['rgb'],[0,now['capture']]),
                            ('before_release',early['rgb'],[0,early['capture']]),('reset',r['rgb'][1],[1,r['keys'][1]])]:
                        need(len(view)==2 and view[0]!=view[1] and v.GRAY not in view,'missing view')
                        key = v.question(text,view)
                        query = dict(text=text,images=view,key=key,source=source)
                        old = stimuli.setdefault(key,query)
                        need(old['text']==text and old['images']==view,'question collision')
                        identity = (slot,r['goal'],trial['goal'],menu,condition)
                        need(identity not in lookup,'duplicate trial')
                        lookup[identity] = key
    need(len(lookup)==len(items)*12,'incomplete panel')
    return list(stimuli.values()),lookup
