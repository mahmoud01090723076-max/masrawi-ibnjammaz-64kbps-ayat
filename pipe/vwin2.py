"""Confirm a boundary defect by transcribing a window of the master around the cut.
Checks the ayah's FIRST TWO expected words: a defect when either is heard before the cut
(lead > 0.3 s). Usage: vwin2.py --manifest M --keys k1,k2 [--pre 14] [--post 1]"""
import argparse, json, os, subprocess, sys, difflib
sys.path.insert(0,'/downloads/pipe')
from qdata import Quran, norm_ar
from faster_whisper import WhisperModel
def toks(s): return [n for n in (norm_ar(t) for t in s.split()) if n]
ap=argparse.ArgumentParser()
ap.add_argument('--manifest',required=True); ap.add_argument('--keys',required=True)
ap.add_argument('--pre',type=float,default=14.0); ap.add_argument('--post',type=float,default=1.0)
ap.add_argument('--model',default='base')
a=ap.parse_args()
q=Quran(); man=json.load(open(a.manifest)); files={f['key']:f for f in man['files']}
spans={int(k):v for k,v in man['page_spans'].items()}; pages=man['pages']
m=WhisperModel(a.model,device='cpu',compute_type='int8',cpu_threads=1,download_root='/downloads/models')
for k in [x for x in a.keys.split(',') if x]:
    f=files.get(k)
    if not f: print(k,'NO_KEY'); continue
    cut=f['start']; pg=None
    for p in pages:
        s,e=spans[p]
        if s<=cut<e: pg=p; break
    if pg is None: print(k,'NO_PAGE'); continue
    local=cut-spans[pg][0]
    t0=max(0.0,local-a.pre); dur=min(local+a.post,spans[pg][1]-spans[pg][0])-t0
    src='/downloads/jp/jammaz_%03d.mp3'%pg
    tmp='/tmp/win2_%s.mp3'%k
    subprocess.run(['ffmpeg','-v','error','-y','-ss','%.3f'%t0,'-t','%.3f'%dur,'-i',src,'-ac','1','-ar','16000','-b:a','64k',tmp],check=True)
    segs,_=m.transcribe(tmp,language='ar',word_timestamps=True,beam_size=1,vad_filter=False,condition_on_previous_text=False)
    ws=[(w.start+t0, norm_ar(w.word)) for s in segs for w in (s.words or [])]
    exp=toks(f.get('expected_align') or f.get('expected') or '')
    if not exp: print(k,'NO_EXP'); continue
    bad=[]
    for tok in exp[:2]:
        hits=[(t,w) for t,w in ws if difflib.SequenceMatcher(None,tok,w, autojunk=False).ratio()>=0.7]
        before=[h for h in hits if local-4.0<=h[0]<local-0.3]
        if before: bad.append((tok,before[-1][0],local-before[-1][0]))
    verdict='OK' if not bad else 'DEFECT '+' '.join('%s@%.2f(lead %.2f)'%(t,x,l) for t,x,l in bad)
    print('%-8s %-58s | %s'%(k,verdict,' '.join(w for _,w in ws[-8:])))
