"""First-file-in-page gate: isolated base transcription of the first ayah file that
starts on each page of a surah; fuzzy match >=0.7; flag when tokens < 0.6 of expected
or recall < page median - 0.3. Muqatta'at judged by literal char match.
Usage: pagegate.py --manifest M [--model base] [--out J]"""
import argparse, json, os, sys, difflib
sys.path.insert(0,'/downloads/pipe')
from qdata import Quran, norm_ar
from faster_whisper import WhisperModel
def toks(s): return [n for n in (norm_ar(t) for t in s.split()) if n]
def recall(exp, got):
    if not exp: return 1.0
    hit=0; j=0
    for e in exp:
        best=0.0; bi=-1
        for k in range(j, min(len(got), j+6)):
            r=difflib.SequenceMatcher(None,e,got[k], autojunk=False).ratio()
            if r>best: best,bi=r,k
        if best>=0.7: hit+=1; j=bi+1
    return hit/len(exp)
ap=argparse.ArgumentParser(); ap.add_argument('--manifest',required=True); ap.add_argument('--model',default='base')
ap.add_argument('--out',default='')
a=ap.parse_args()
q=Quran(); man=json.load(open(a.manifest)); outdir=os.path.dirname(a.manifest)
spans={int(k):v for k,v in man['page_spans'].items()}
first={}
for f in man['files']:
    if f['kind']!='ayah': continue
    for p,sp in spans.items():
        if sp[0]<=f['start']<sp[1]:
            if p not in first: first[p]=f
            break
m=WhisperModel(a.model,device='cpu',compute_type='int8',cpu_threads=1,download_root='/downloads/models')
rows=[]
for p in sorted(first):
    f=first[p]; path=os.path.join(outdir,f['key']+'.mp3')
    if not os.path.exists(path): continue
    segs,_=m.transcribe(path,language='ar',word_timestamps=False,beam_size=1,vad_filter=False,condition_on_previous_text=False)
    got=toks(' '.join(s.text for s in segs))
    exp=toks(f.get('expected_align') or f.get('expected') or '')
    r=recall(exp,got)
    if f.get('muqattaa'): r=max(r, difflib.SequenceMatcher(None,''.join(exp),''.join(got), autojunk=False).ratio())
    rows.append({'page':p,'key':f['key'],'recall':round(r,3),'n_exp':len(exp),'n_got':len(got),
                 'tok_ratio':round(len(got)/max(1,len(exp)),3),'got':' '.join(got)[:70]})
med=sorted(x['recall'] for x in rows)[len(rows)//2] if rows else 0
for x in rows:
    x['flag']= (x['tok_ratio']<0.6) or (x['recall'] < med-0.3)
print('pagegate: %d files, median recall %.2f, flags %d'%(len(rows),med,sum(1 for x in rows if x['flag'])))
for x in rows:
    if x['flag']: print('  FLAG',x)
if a.out: json.dump({'median':med,'rows':rows},open(a.out,'w'),ensure_ascii=False,indent=1)
