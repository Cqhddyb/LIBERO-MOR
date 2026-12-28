"""Validate and compare learned worker handoffs without simulating or invoking a worker."""
from __future__ import annotations

import plan188 as p
from plan188 import live, need, encode, sha, ref
from vla_diag_atlas_components import checked_result, events, item, valid_hash, terminal_readout


def check(i,doc):
    j = p.locked()[0][i]
    need(set(doc)=={'ticket','exclusive_at_end','physical','replay','clock','wire','prefix'} and
         doc['exclusive_at_end'] is True and encode(doc['ticket'])==encode(p.ticket(i)),'wrong trial or device')
    trial,limit,proof,_,key = ref.branch(j['source'])
    x = doc['physical']
    meta = item(trial.scene_id,trial.init,trial.goal,proof['handover'])
    # Use the underlying trial for the physical rubric, not for the new condition's identity.
    r = dict(key=key,goal=trial.goal,condition='clean',physical=x,replay=doc['replay'],effect=None,
             online=dict(clock=doc['clock']))
    flags = checked_result(meta,r,limit,ref.locked()[0]['identity'])
    flags.update(events(trial,r))
    codes = x['endpoint']['window']
    need(len(codes)==4 and all(len(c)==10 and set(c)<=set('0123') for c in codes) and
         x['endpoint']==terminal_readout([list(map(int,c)) for c in zip(*codes,strict=True)],None),'endpoint')
    need(set(doc['prefix'])=={'commands140','commands145','states140','states145'} and
         all(valid_hash(v) for v in doc['prefix'].values()),'prefix')
    wire,path,cut = doc['wire'],j['path'],j['cut']
    schedule = live.blocks(path,cut)
    n = len(live.grants(schedule))
    need(set(wire)=={'path','cut','ticks','chunk','queries','returned','actionable','acknowledged',
                     'elapsed_ns','commands','until_cut'} and wire['path']==path and wire['cut']==cut and
         wire['ticks']==wire['acknowledged']==limit and wire['chunk']==10 and wire['returned']==wire['actionable']==n
         and type(wire['elapsed_ns']) is int and 0<wire['elapsed_ns']<live.WALL_NS and
         wire['commands']==x['commands_sha256'] and wire['until_cut']==doc['prefix'][f'commands{cut}'],'wire')
    clock = doc['clock']['full']
    need(len(wire['queries'])==len(schedule)==clock['complete_calls'] and clock['inflight_calls']==0 and
         0<clock['request_sum_s']==clock['request_union_s']==clock['blocked_s']<=wire['elapsed_ns']/1e9,'clock')
    for q,(t,c,w) in zip(wire['queries'],schedule,strict=True):
        need(set(q)=={'frame','count','writer','packet','output','sent'} and (q['frame'],q['count'],q['writer'])==(t,c,w)
             and all(valid_hash(q[k]) for k in ('packet','output','sent')) and (c<10 or q['output']==q['sent']),
             'changed scheduler, truncated or missing action')
    return flags


def pairs(group,docs):
    need(len(docs)==4 and type(group) is int and 0<=group<32,'incomplete group')
    lookup = {}
    for k,d in enumerate(docs,4*group):
        check(k,d)
        w = d['wire']
        lookup[w['path'],w['cut']] = d
    def matching(a,b,field,n=None):
        def values(d):
            return [q[field] for q in d['wire']['queries'][:n]]
        return values(a)==values(b)
    out = {}
    for cut in (140,145):
        a,b = lookup['DD',cut],lookup['SD',cut]
        out[str(cut)] = dict(**{f:matching(a,b,f) for f in ('packet','output','sent')},
                             physical=a['replay']==b['replay'],prefix=a['prefix']==b['prefix'])
    for path in ('DD','SD'):
        a,b = lookup[path,140],lookup[path,145]
        out[path] = dict(native=a['replay']==p.native()[group][1]['replay'],prefix=a['prefix']==b['prefix'],
                         first15_packets=matching(a,b,'packet',15),first15_outputs=matching(a,b,'output',15))
    return out


def matched(group,docs):
    return all(all(v.values()) for v in pairs(group,docs).values())
