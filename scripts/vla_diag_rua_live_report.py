"""Build one participant's live RUA report from a complete 301 or 305 host ledger."""
import argparse
import json
from pathlib import Path
import sys
from xml.etree import ElementTree as ET

SCRIPTS = Path(__file__).resolve().parent
SHARED = SCRIPTS.parent/'experiments/shared'
sys.path.insert(0,str(SCRIPTS))
import vla_diag_rua_live_card as live
import vla_diag_rua_switch_test as switches
from vla_diag_rua_live_card import need, pin

SCHEMA = 'rua-live-report-v1'
EXAMPLE_CARD = '716786cde89d7f6b86512b6eb7eec6d3e0031651e53f8d618890d322e0caeb5a'
EXAMPLE_SWITCH = '641e020a53e3cedd9e6c8be1fd64f5a3ac4edd5d609fc44f4689433aaa700c65'
AXES = (('fixed_instruction','same_instruction_both_dispatches'),('fixed_images','same_dispatch_both_instructions'))
LABELS = {'strict':'Strict placement','witnessed':'Witnessed finish','low_impact':'Low impact'}


def join(card,test):
    """Consistency checks *after* both readers. Never admit user-supplied score summaries."""
    s,c,t = card['score'],card['control'],card['timing']
    need(card['schema']==live.SCHEMA and test['schema']=='rua-required-switch-v1' and s is not None and
         card['panel']==test['panel'] in ('dev','transfer') and card['records']==test['ledger'] and
         test['resets']==s['resets'] and test['positions']==c['positions']==s['resets']*4 and
         all(c[stage+'_invalid']==test['invalid_'+stage] for stage in ('first','second')),
         'inconsistent ledger, denominator or abstentions')
    size = c['positions']
    need(c['issued']==c['returned_on_tick'] and c['issued']+c['unissued_after_invalid']==3*size and
         c['complete_paths']+c['first_invalid']+c['second_invalid']==size and
         t['unit']=='ns' and t['model_compute'] is None and t['inside_elapsed']['control']['n']==size and
         t['by_return']['280']['questions']==size and
         t['by_return']['560']['questions']==s['decisions']['second_asked']==size-c['first_invalid'],
         'unreconciled control or timing')
    for metric in LABELS:
        outcome,evidence = s['outcomes'][metric],test['outcomes'][metric]
        need(outcome['overall']==live.fraction(evidence['finished'],size) and
             sum(evidence['paths'].values())==size,'different task count')
        for field,paired in AXES:
            side = evidence[field]
            n = side['pairs']
            groups = side['groups']
            req = side['required']
            need(2*n==size and set(groups)==set(switches.GROUPS) and
                 outcome[paired]==live.fraction(side['both_finished'],n) and
                 sum(g['n'] for g in groups.values())==n and
                 sum(g['both_finished'] for g in groups.values())==side['both_finished'] and
                 req['n']==groups['must_switch']['n'] and
                 req['counts']['both_finished']==groups['must_switch']['both_finished'] and
                 all(live.fraction(v,req['n'])['rate']==req['rates'][k] for k,v in req['counts'].items()),
                 'different paired denominator or outcome')
    return dict(schema=SCHEMA,host=card,feedback=test)


def build(ledger,plan):
    card = live.card(ledger,plan)
    need(card['score'] is not None,'self-tests have no participant score')
    return join(card,switches.verified(card['panel'],ledger['records']))


def example():
    # Only this demonstration adapter knows the archive wrapper. External users supply a host ledger.
    sys.path.insert(0,str(SHARED/'codex-312-rua-live-card'))
    import transfer312 as worked
    data = worked.worker.read('transfer.json.gz')
    need(pin(data)==worked.SOURCE and pin(worked.worker.report('transfer',data))==worked.RESULT,
         'unexpected recorded worker')
    result = build(data['submission'],worked.PLAN)
    archived = json.loads((SHARED/'codex-313-rua-required-switch/transfer.json').read_bytes(),
                          object_pairs_hook=live.fresh.wire.strict_object)
    need(pin(result['host'])==EXAMPLE_CARD and pin(archived)==EXAMPLE_SWITCH and
         result['feedback']==archived['participants']['named'],'changed worked example')
    return result


def figure(report):
    """A fixed-size, dependency-free and offline SVG. No raw image, action, file path or worker text."""
    card,feedback = report['host'],report['feedback']
    c,s,t = card['control'],card['score'],card['timing']
    d = s['decisions']
    strict = s['outcomes']['strict']
    ink,subtle,line,teal,orange = '#152f42','#435d6d','#d9e3e8','#006b62','#ad4a17'
    root = ET.Element('svg',{'xmlns':'http://www.w3.org/2000/svg','viewBox':'0 0 1200 960',
        'width':'1200','height':'960','role':'img','aria-labelledby':'title desc',
        'font-family':'Arial, Helvetica, sans-serif'})
    ET.SubElement(root,'title',id='title').text = 'RUA feedback and execution report'
    ET.SubElement(root,'desc',id='desc').text = live.render(card)+'\n'+switches.render(feedback)
    def rect(x,y,w,h,fill):
        ET.SubElement(root,'rect',x=str(x),y=str(y),width=str(w),height=str(h),fill=fill)
    def label(x,y,content,size=19,color=ink,bold=False,end=False):
        ET.SubElement(root,'text',x=str(x),y=str(y),fill=color,**{'font-size':str(size),
            'font-weight':'700' if bold else '400','text-anchor':'end' if end else 'start'}).text = str(content)
    def rule(y):
        rect(46,y,1108,1,line)
    def ratio(item):
        return f"{item['yes']}/{item['n']}" if item['n'] else 'N/A'
    def bar(x,y,title,item,color):
        label(x,y,title)
        rect(x+225,y-12,196,10,'#e5ecef')
        if item['n'] and item['yes']:
            rect(x+225,y-12,round(196*item['yes']/item['n'],3),10,color)
        label(x+535,y,ratio(item),20,color,True,True)
    def secs(item):
        return 'N/A' if item is None else f"{item['median']/1e9:.3f} s"
    rect(0,0,1200,960,'white')
    rect(0,0,1200,8,teal)
    label(46,50,'VLA-DIAG    /    RUA    /    CONTROLLED DELEGATION',16,teal,True)
    label(1154,50,f"{card['panel'].upper()}    /    {s['resets']} resets    /    {c['positions']} positions",17,subtle,True,True)
    label(46,104,'Feedback and execution',40,ink,True)
    label(1154,100,'20 Hz lockstep    ·    fixed skills    ·    two decisions',19,subtle,False,True)
    rect(46,128,1108,55,'#eef5f6')
    label(63,163,f"On-time returns   {c['returned_on_tick']}/{c['issued']}",20,ink,True)
    label(440,163,f"Blocks not issued   {c['unissued_after_invalid']}",20,ink,True)
    label(1137,163,f"Complete paths   {c['complete_paths']}/{c['positions']}",20,ink,True,True)
    label(46,227,'Task outcomes',24,ink,True)
    label(619,227,'When did the supervisor retry?',24,ink,True)
    for j,(metric,title) in enumerate(LABELS.items()):
        bar(46,270+j*41,title,s['outcomes'][metric]['overall'],teal)
    bar(619,270,'Already correct',d['retry_when_ready'],orange)
    bar(619,311,'Wrong container',d['retry_when_wrong'],teal)
    bar(619,352,'Strict rescues',strict['rescued_at_requested_destination'],teal)
    label(46,389,f"Strict without a full transport witness: {s['strict_without_witness']}",17,subtle)
    label(619,389,f"Unresolved first placements: {d['unresolved']}   ·   Correct second route: {ratio(d['second_destination'])}",17,subtle)
    rule(410)
    label(46,453,'When must the first decision change?',25,ink,True)
    label(46,488,'Required pairs: with the second route fixed to the goal, only waiting preserves a correct placement and only retrying repairs an error.',17,subtle)
    headers = [(46,'Endpoint',False),(278,'Held fixed',False),(605,'All pairs: dual pass',True),
               (797,'Required: choices',True),(985,'Required: routes',True),(1142,'Required: full',True)]
    for x,name,end in headers:
        label(x,530,name,17,subtle,True,end)
    for j,(m,name) in enumerate(LABELS.items()):
        for i,(field,paired) in enumerate(AXES):
            y = 566+66*j+31*i
            if i==0:
                rect(46,y-24,1108,31,'#f3f7f8')
            row = feedback['outcomes'][m][field]['required']
            label(55,y,name if not i else '',18,ink,True)
            label(278,y,['Instruction','Camera views'][i],18)
            label(605,y,ratio(s['outcomes'][m][paired]),18,ink,False,True)
            for x,k in [(797,'both_choices'),(985,'both_routes'),(1142,'choices_routes_and_finishes')]:
                label(x,y,ratio(live.fraction(row['counts'][k],row['n'])),19,teal,True,True)
    label(46,763,'Choices = both first decisions correct. Routes = both second destinations correct. Full = both stages and both finishes. N/A = no data.',17,subtle)
    rule(782)
    label(46,818,'Time per trial',23,ink,True)
    label(1154,817,'Medians   /   Camera and reply wait are part of control time, not extra charges.',17,subtle,False,True)
    for j,(key,val) in enumerate([('Simulation',t['simulated']),('Control wall',t['inside_elapsed']['control']),
                                  ('Wall − simulation',t['wall_minus_sim']),('Camera',t['inside_control']['camera']),
                                  ('Reply wait',t['inside_control']['blocked'])]):
        x = 46+227*j
        label(x,853,key,17,subtle)
        label(x,886,secs(val),24,ink,True)
    rule(909)
    label(46,938,'Reply wait includes transit and queueing. Model compute is not available from the host ledger.',16,subtle)
    label(1154,938,'Ledger   '+card['records'][:16],16,subtle,False,True)
    return ET.tostring(root,encoding='utf-8',xml_declaration=True)+b'\n'


def publish(doc,folder,verify):
    files = {'report.json':(json.dumps(doc,indent=2,sort_keys=True,allow_nan=False)+'\n').encode(),
             'report.svg':figure(doc)}
    if not verify:
        folder.mkdir(mode=0o700)  # Do not overwrite or mix existing participants.
    for name,content in files.items():
        target = folder/name
        if not verify:
            with target.open('xb') as out:
                out.write(content)
        need(target.read_bytes().replace(b'\r\n',b'\n')==content,'changed report: '+name)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument('--example',action='store_true',help='offline demonstration from a complete live participant')
    src.add_argument('--ledger',type=Path,help='canonical host ledger.json')
    parser.add_argument('--plan',help='trusted SHA-256 recorded at freeze, required with --ledger')
    dest = parser.add_mutually_exclusive_group()
    dest.add_argument('--out',type=Path,help='write report.json and report.svg in a NEW directory')
    dest.add_argument('--verify',type=Path,help='check a saved directory without writing')
    args = parser.parse_args()
    if args.example!=(args.plan is None):
        parser.error('supply --plan only and always with --ledger')
    result = example() if args.example else build(live.v1.read(args.ledger),args.plan)
    if args.out or args.verify:
        publish(result,args.out or args.verify,args.verify is not None)
    print(live.render(result['host']))
    print(switches.render(result['feedback']))
    print('Report SHA-256 (canonical JSON):',pin(result))
