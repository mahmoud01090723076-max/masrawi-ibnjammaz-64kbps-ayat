"""Scan EVERY unit boundary for a file that starts late.

Rule (semantic, 3-word sequence):
 - take the ordered first 3 expected tokens of the ayah;
 - look in the page transcript within +/-3 s of the boundary for a run of 3 tokens that
   matches them in order (fuzzy >= 0.7 each);
 - the run must start after the previous unit's end - 0.5 s (a match that starts earlier is
   an earlier occurrence of the same words, not a boundary defect);
 - if that run ends before the cut, and the same 3-word sequence is NOT matched inside the
   file's own first 10 s, the file starts late -> DEFECT.

Usage: edgescan.py --surahs 1-114 [--out J]
"""
import argparse, json, os, sys, difflib
sys.path.insert(0,'/downloads/pipe')
from qdata import norm_ar
def toks(t): return [n for n in (norm_ar(x) for x in t.split()) if n]
def sim(a,b): return difflib.SequenceMatcher(None,a,b, autojunk=False).ratio()
ap=argparse.ArgumentParser(); ap.add_argument('--surahs',default='1-114')
ap.add_argument('--out',default='/downloads/state/edgescan.json'); ap.add_argument('--win',type=float,default=3.0)
ap.add_argument('--min3',type=int,default=3)
a=ap.parse_args()
lo,hi=(a.surahs.split('-')+[a.surahs])[:2]
res=json.load(open(a.out)) if os.path.exists(a.out) else {}
def find_run(seq, toks_, times, t_from, t_to):
    """ordered match of seq inside tokens whose midpoint lies in [t_from,t_to]; returns (t0,t1) or None"""
    idx=[i for i,t in enumerate(times) if t_from<=t<=t_to]
    for s0 in idx:
        k=0; last=None
        for j in range(s0, len(times)):
            if times[j]>t_to+3.0: break
            if k<len(seq) and sim(seq[k], toks_[j])>=0.7:
                k+=1; last=times[j]
                if k==len(seq): return (times[s0], last)
    return None
for s in range(int(lo),int(hi)+1):
    mp='/downloads/state/out/%03d/manifest-%03d.json'%(s,s)
    if not os.path.exists(mp): continue
    man=json.load(open(mp)); off=0.0; words=[]
    for p in man['pages']:
        d=json.load(open('/tmp/asr_jammaz_%03d.json'%p)); ov=(man.get('page_overlaps') or {}).get(str(p),0.0)
        for w in d['words']: words.append({'s':w['start']-ov+off,'e':w['end']-ov+off,'n':w['norm']})
        off+=d['duration']-ov
    fs=man['files']
    for i in range(1,len(fs)):
        prev=fs[i-1]; f=fs[i]; key=f['key']
        if key in res or f['kind']!='ayah': continue
        exp=toks(f.get('expected_align') or f.get('expected') or '')
        if len(exp)<2: res[key]={'skip':'short_exp'}; continue
        seq=exp[:3]
        cut=f['start']
        near=[(w['s']+w['e'])/2 for w in words]
        toks_=[w['n'] for w in words]
        run=find_run(seq, toks_, near, cut-a.win, cut-0.05)
        if not run: res[key]={'ok':True}; continue
        if run[0] < prev['end']-0.5:
            res[key]={'ok':True,'note':'earlier_occurrence'}; continue
        inside=find_run(seq, toks_, near, cut, min(cut+10.0, f['end']))
        if inside and inside[0] < cut+0.6:
            res[key]={'ok':True,'note':'present_inside'}; continue
        res[key]={'defect':True,'prev':prev['key'],'run':[round(run[0],2),round(run[1],2)],'cut':round(cut,2),
                  'seq':' '.join(seq)}
        print('DEFECT %s cut=%.2f seq=%s at %.2f-%.2f (prev %s)'%(key,cut,' '.join(seq),run[0],run[1],prev['key']),flush=True)
    json.dump(res,open(a.out,'w'),ensure_ascii=False)
d=[k for k,v in res.items() if v.get('defect')]
print('boundaries scanned %d, defects %d'%(len(res),len(d)),flush=True)
print(d[:30],flush=True)
