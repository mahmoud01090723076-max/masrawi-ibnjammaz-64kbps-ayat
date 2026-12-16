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
    return difflib.SequenceMatcher(None, ''.join(exp), ''.join(got)).ratio()

def fuzzy_recall(exp, got):
    if not exp: return 1.0
    hit=0; j=0
    for e in exp:
        best=0.0; bi=-1
        for k in range(j, min(len(got), j+6)):
            r=difflib.SequenceMatcher(None,e,got[k]).ratio()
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
    verdict='short_ok' if (rec>=0.8 or cs>=0.75) else 'block'
    shorts.append({'key':k,'ratio':r['ratio'],'recall':round(rec,3),'charsim':round(cs,3),'verdict':verdict})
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
        rec=max(rec, difflib.SequenceMatcher(None,''.join(exp),''.join(got)).ratio())
    pg.append({'page':p,'key':f['key'],'recall':round(rec,3),'charsim':round(char_sim(exp,got),3),'tok_ratio':round(len(got)/max(1,len(exp)),3)})
med=sorted(x['recall'] for x in pg)[len(pg)//2] if pg else 0
flags=[x for x in pg if (x['tok_ratio']<0.6 or x['recall']<med-0.3) and x['recall']<0.8 and x['charsim']<0.75]
blocked=[]
if g.get('missing') or g.get('extra'): blocked.append('keys')
if g.get('sim_flags'): blocked += ['sim:'+x['key'] for x in g['sim_flags']]
if g.get('bad_levels'): blocked += ['lvl:'+k for k in g['bad_levels']]
if g.get('bad_size'): blocked += ['size:'+k for k in g['bad_size']]
if not g.get('span_pass'): blocked.append('span')
blocked += ['short:'+x['key'] for x in shorts if x['verdict']=='block']
# a page-gate flag is a defect only if the master window confirms the first two
# words of the ayah are heard before the cut (parent's rule)
confirmed=[]
if flags:
    keys=','.join(x['key'] for x in flags)
    r=subprocess.run(['python3','/downloads/pipe/vwin2.py','--manifest',a.manifest,'--keys',keys],
                     capture_output=True,text=True)
    for line in (r.stdout or '').splitlines():
        parts=line.split()
        if len(parts)>=2 and parts[1]=='DEFECT': confirmed.append(parts[0])
for x in flags: x['window_confirmed']= x['key'] in confirmed
blocked += ['page:'+k for k in confirmed]
g['shorts']=shorts; g['pagegate']={'median':med,'rows':pg,'flags':flags}
g['blocked']=blocked
g['long_ratio_review']=[r['key'] for r in g['ratios'] if r['ratio']>1.55]
g['pass']=not blocked
json.dump(g,open(a.gates,'w'),ensure_ascii=False,indent=1)
print('surah %03d verdict %s | shorts=%s | pageflags=%s | blocked=%s'%(s,'PASS' if g['pass'] else 'FAIL',
      [(x['key'],x['ratio'],x['verdict']) for x in shorts],[x['key'] for x in flags],blocked[:8]))
