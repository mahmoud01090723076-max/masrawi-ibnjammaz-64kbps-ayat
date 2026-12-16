"""Surah verdict: gates + short-ratio resolution + first-file-in-page gate.

Writes back into gates-NNN.json: pass, shorts[], pagegate[], blocked[].
Rule (parent): an ayah whose duration/word ratio is < 0.65 is blocked until an
isolated/page transcription shows the text is complete (short-but-complete);
> 1.55 is a review signal only. Muqatta'at and 001001 are exempt.
"""
import argparse, json, os, subprocess, sys, difflib
sys.path.insert(0,'/downloads/pipe')
from qdata import Quran, norm_ar
q=Quran()
def toks(s): return [n for n in (norm_ar(t) for t in s.split()) if n]
def char_sim(exp, got):
    return difflib.SequenceMatcher(None, ''.join(exp), ''.join(got), autojunk=False).ratio()

def fuzzy_recall(exp, got):
    if not exp: return 1.0
    hit=0; j=0
    for e in exp:
        best=0.0; bi=-1
        for k in range(j, min(len(got), j+6)):
            r=difflib.SequenceMatcher(None,e,got[k], autojunk=False).ratio()
            if r>best: best,bi=r,k
        if best>=0.7: hit+=1; j=bi+1
    return hit/len(exp)
ap=argparse.ArgumentParser(); ap.add_argument('--manifest',required=True); ap.add_argument('--gates',required=True)
ap.add_argument('--prefix',default='jammaz'); ap.add_argument('--asr-dir',default='/tmp')
a=ap.parse_args()
man=json.load(open(a.manifest)); g=json.load(open(a.gates)); s=man['surah']
files={f['key']:f for f in man['files']}
# page words on the global timeline
words=[]; off=0.0
for p in man['pages']:
    d=json.load(open('%s/asr_%s_%03d.json'%(a.asr_dir,a.prefix,p)))
    ov=(man.get('page_overlaps') or {}).get(str(p),0.0)
    for w in d['words']:
        words.append({'s':w['start']-ov+off,'e':w['end']-ov+off,'n':w['norm']})
    off+=d['duration']-ov
def got_in(t0,t1): return [w['n'] for w in words if t0-0.15<=(w['s']+w['e'])/2<t1+0.15]
shorts=[]
for r in g['ratios']:
    k=r['key']; f=files.get(k)
    if not f or f.get('muqattaa') or k=='001001': continue
    if r['ratio']>=0.65: continue
    exp=toks(f.get('expected') or '')
    gw=got_in(f['start'],f['end'])
    rec=fuzzy_recall(exp, gw); cs=char_sim(exp, gw)
    # the first expected word must be heard inside the file: a leading word that
    # sits in the previous file is a boundary defect, not a fast reading
    lead_ok=True
    if exp:
        lead_ok=any(difflib.SequenceMatcher(None,exp[0],g, autojunk=False).ratio()>=0.7 for g in gw)
    verdict='short_ok' if ((rec>=0.8 or cs>=0.75) and lead_ok) else 'block'
    shorts.append({'key':k,'ratio':r['ratio'],'recall':round(rec,3),'charsim':round(cs,3),'lead_ok':lead_ok,'verdict':verdict})
# page gate: first ayah file starting on each page
pg=[]
spans={int(k):v for k,v in (man.get('page_spans') or {}).items()}
first={}
for f in man['files']:
    if f['kind']!='ayah': continue
    for p,sp in spans.items():
        if sp[0]<=f['start']<sp[1]:
            first.setdefault(p,f); break
for p in sorted(first):
    f=first[p]; exp=toks(f.get('expected_align') or f.get('expected') or '')
    got=got_in(f['start'],f['end'])
    rec=fuzzy_recall(exp,got)
    if f.get('muqattaa'):
        rec=max(rec, difflib.SequenceMatcher(None,''.join(exp),''.join(got), autojunk=False).ratio())
    pg.append({'page':p,'key':f['key'],'recall':round(rec,3),'charsim':round(char_sim(exp,got),3),'tok_ratio':round(len(got)/max(1,len(exp)),3)})
med=sorted(x['recall'] for x in pg)[len(pg)//2] if pg else 0
flags=[x for x in pg if (x['tok_ratio']<0.6 or x['recall']<med-0.3) and x['recall']<0.8
       and x['charsim']<0.75 and not (files.get(x['key']) or {}).get('muqattaa')]
blocked=[]
def heard(tok, t0, t1):
    return any(difflib.SequenceMatcher(None,tok,w['n'], autojunk=False).ratio()>=0.7
               for w in words if t0<=(w['s']+w['e'])/2<t1)
shifts=[]
for i,f in enumerate(man['files']):
    if f['kind']!='ayah': continue
    exp=toks(f.get('expected') or '')
    if not exp: continue
    prev=man['files'][i-1] if i>0 else None
    nxt=man['files'][i+1] if i+1<len(man['files']) else None
    own=got_in(f['start'],f['end'])
    rec=fuzzy_recall(exp, own)
    if rec >= 0.8: continue          # text complete inside the file: no shift
    if not heard(exp[0], f['start']-0.1, f['end']+0.1) and prev is not None:
        tail3=[w['n'] for w in words if prev['start']<=(w['s']+w['e'])/2<f['start']][-3:]
        if any(difflib.SequenceMatcher(None,exp[0],t, autojunk=False).ratio()>=0.7 for t in tail3):
            shifts.append(('lead',f['key']))
    if not heard(exp[-1], f['start']-0.1, f['end']+0.1) and nxt is not None:
        head3=[w['n'] for w in words if f['end']<=(w['s']+w['e'])/2<nxt['end']][:3]
        if any(difflib.SequenceMatcher(None,exp[-1],t, autojunk=False).ratio()>=0.7 for t in head3):
            shifts.append(('tail',f['key']))
g['shifts']=shifts      # review signal only: word timing is unreliable, the file's own
                        # text (self-similarity + ratio band) is the judge
if g.get('missing') or g.get('extra'): blocked.append('keys')
simflags=list(g.get('sim_flags') or [])
if simflags:
    keys=','.join(x['key'] for x in simflags)
    r=subprocess.run(['python3','/downloads/pipe/vfile.py','--manifest',a.manifest,'--keys',keys,'--model','small'],
                     capture_output=True,text=True)
    judged={}
    for line in (r.stdout or '').splitlines():
        pp=line.split()
        if len(pp)>=2 and pp[1].startswith('recall='):
            try: judged[pp[0]]=float(pp[1].split('=')[1])
            except Exception: pass
    for x in simflags:
        x['isolated_recall']=judged.get(x['key'])
        if judged.get(x['key']) is not None and judged[x['key']]>=0.6: x['flag']=False; x['note']='isolated small OK'
    blocked += ['sim:'+x['key'] for x in simflags if x.get('flag')]
if g.get('bad_levels'): blocked += ['lvl:'+k for k in g['bad_levels']]
if g.get('bad_size'): blocked += ['size:'+k for k in g['bad_size']]
if not g.get('span_pass'): blocked.append('span')
for h in (g.get('holes') or []): blocked.append('hole:'+h['after']+'-'+h['before'])
for o in (g.get('overlaps') or []): blocked.append('overlap:'+o['after']+'-'+o['before'])
shortblock=[x for x in shorts if x['verdict']=='block']
if shortblock:
    r=subprocess.run(['python3','/downloads/pipe/leadwin.py','--manifest',a.manifest,'--keys',','.join(x['key'] for x in shortblock)],
                     capture_output=True,text=True)
    ok=set()
    for line in (r.stdout or '').splitlines():
        p_=line.split()
        if len(p_)>=2 and p_[1]=='OK': ok.add(p_[0])
    for x in shortblock:
        if x['key'] in ok: x['verdict']='short_ok'; x['master_note']='first word not before the cut'
    rest=[x for x in shortblock if x['verdict']=='block']
    if rest:
        r2=subprocess.run(['python3','/downloads/pipe/vfile.py','--manifest',a.manifest,
                           '--keys',','.join(x['key'] for x in rest),'--model','small'],capture_output=True,text=True)
        iso={}
        for line in (r2.stdout or '').splitlines():
            pp=line.split()
            if len(pp)>=3 and pp[1].startswith('recall='):
                try: iso[pp[0]]=(float(pp[1].split('=')[1]), float(pp[2].split('=')[1]))
                except Exception: pass
        for x in rest:
            v=iso.get(x['key']); x['iso']=v
            if v and v[1]>=0.75: x['verdict']='short_ok'; x['master_note']='isolated small charsim %.2f'%v[1]
blocked += ['short:'+x['key'] for x in shorts if x['verdict']=='block']
# a page-gate flag is a defect only if the master window confirms the first two
# words of the ayah are heard before the cut (parent's rule)
# the master audio decides: is the ayah's FIRST word heard before the cut?
confirmed=[]
if flags:
    keys=','.join(x['key'] for x in flags)
    r=subprocess.run(['python3','/downloads/pipe/leadwin.py','--manifest',a.manifest,'--keys',keys],
                     capture_output=True,text=True)
    for line in (r.stdout or '').splitlines():
        parts=line.split()
        if len(parts)>=2 and parts[1]=='DEFECT': confirmed.append(parts[0])
for x in flags: x['window_note']= x['key'] in confirmed
# text wins over the master window (whisper merges short words, so window timing is unreliable)
blocked += ['page:'+k for k in confirmed]
g['shorts']=shorts; g['pagegate']={'median':med,'rows':pg,'flags':flags}
g['blocked']=blocked
g['long_ratio_review']=[r['key'] for r in g['ratios'] if r['ratio']>1.55]
cand=[r['key'] for r in g['ratios'] if r['ratio']>2.0 and r['words']>=4
      and not (files.get(r['key']) or {}).get('muqattaa')]
g['long_ratio_block']=[]
if cand:
    r=subprocess.run(['python3','/downloads/pipe/vfile.py','--manifest',a.manifest,'--keys',','.join(cand),'--model','small'],
                     capture_output=True,text=True)
    judged={}
    for line in (r.stdout or '').splitlines():
        pp=line.split()
        if len(pp)>=2 and pp[1].startswith('recall='):
            try: judged[pp[0]]=float(pp[1].split('=')[1])
            except Exception: pass
    for k in cand:
        if judged.get(k) is not None and judged[k]>=0.6: g['long_ratio_review'].append(k)
        else: g['long_ratio_block'].append(k)
blocked += ['long:'+k for k in g['long_ratio_block']]
g['pass']=not blocked
json.dump(g,open(a.gates,'w'),ensure_ascii=False,indent=1)
print('surah %03d verdict %s | shorts=%s | pageflags=%s | blocked=%s'%(s,'PASS' if g['pass'] else 'FAIL',
      [(x['key'],x['ratio'],x['verdict']) for x in shorts],[x['key'] for x in flags],blocked[:8]))
