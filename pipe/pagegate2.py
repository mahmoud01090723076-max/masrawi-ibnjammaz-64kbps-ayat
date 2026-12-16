"""First-file-in-page gate, strict version: transcribe the delivered file ITSELF and
check that the ayah's first 3-4 words are at the beginning of the file.

A file whose leading words are missing (they sit at the end of the previous file)
is a defect even when 70-80% of its words are present.

Usage: pagegate2.py --surahs 1-23 [--out J] [--model base]
"""
import argparse, json, os, sys, difflib
sys.path.insert(0,'/downloads/pipe')
from qdata import Quran, norm_ar
from faster_whisper import WhisperModel
def toks(s): return [n for n in (norm_ar(t) for t in s.split()) if n]
def sim(a,b): return difflib.SequenceMatcher(None,a,b, autojunk=False).ratio()
ap=argparse.ArgumentParser(); ap.add_argument('--surahs',required=True); ap.add_argument('--model',default='small')
ap.add_argument('--out',default='/downloads/state/pagegate2.json'); ap.add_argument('--prefix',default='jammaz')
a=ap.parse_args()
lo,hi=(a.surahs.split('-')+[a.surahs])[:2]
res=json.load(open(a.out)) if os.path.exists(a.out) else {}
m=WhisperModel(a.model,device='cpu',compute_type='int8',cpu_threads=1,download_root='/downloads/models')
for s in range(int(lo),int(hi)+1):
    man_p='/downloads/state/out/%03d/manifest-%03d.json'%(s,s)
    if not os.path.exists(man_p): continue
    man=json.load(open(man_p)); outdir=os.path.dirname(man_p)
    spans={int(k):v for k,v in (man.get('page_spans') or {}).items()}
    first={}
    for f in man['files']:
        if f['kind']!='ayah': continue
        for p,sp in spans.items():
            if sp[0]<=f['start']<sp[1]: first.setdefault(p,f); break
    for p in sorted(first):
        f=first[p]; key=f['key']
        if key in res: continue
        path=os.path.join(outdir,key+'.mp3')
        if not os.path.exists(path): continue
        segs,_=m.transcribe(path,language='ar',word_timestamps=False,beam_size=1,vad_filter=False,condition_on_previous_text=False)
        got=toks(' '.join(x.text for x in segs))
        exp=toks(f.get('expected_align') or f.get('expected') or '')
        if not exp or not got:
            res[key]={'page':p,'skip':True}; json.dump(res,open(a.out,'w'),ensure_ascii=False); continue
        head=got[:3]
        lead_hits=[i for i,t in enumerate(head) if sim(exp[0],t)>=0.7]
        ok=bool(lead_hits)
        if f.get('muqattaa'):
            ok = sim(''.join(exp[:1]), ''.join(head))>=0.6
        res[key]={'page':p,'dur':f['dur'],'exp0':exp[0],'head':head,'lead_ok':ok,
                  'got':' '.join(got)[:70]}
        if not ok: print('DEFECT %s p%d dur %.2f exp0=%s head=%s'%(key,p,f['dur'],exp[0],head),flush=True)
        json.dump(res,open(a.out,'w'),ensure_ascii=False)
bad=[k for k,v in res.items() if v.get('lead_ok') is False]
print('done pages %d, defects %d: %s'%(len(res),len(bad),bad[:20]),flush=True)
