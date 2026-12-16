"""Confirm a 'file starts late' defect from the MASTER audio at the boundary.

Extract the master window [cut-6s, cut+2s] for the file, transcribe it, and check whether
the ayah's first word is heard BEFORE the cut. Presence (not timing precision) is what we
use: if the word is in the master audio before the cut, the file lost it.
Usage: leadwin.py --manifest M --keys k1,k2 [--pre 6] [--post 2]
"""
import argparse, json, os, subprocess, sys, difflib
sys.path.insert(0,'/downloads/pipe')
from qdata import norm_ar
from faster_whisper import WhisperModel
def toks(t): return [n for n in (norm_ar(x) for x in t.split()) if n]
def sim(a,b): return difflib.SequenceMatcher(None,a,b, autojunk=False).ratio()
ap=argparse.ArgumentParser(); ap.add_argument('--manifest',required=True); ap.add_argument('--keys',required=True)
ap.add_argument('--pre',type=float,default=4.5); ap.add_argument('--post',type=float,default=2.5)
ap.add_argument('--model',default='small'); ap.add_argument('--prefix',default='jammaz'); ap.add_argument('--page-dir',default='/downloads/jp')
a=ap.parse_args()
man=json.load(open(a.manifest)); fs=man['files']; idx={f['key']:i for i,f in enumerate(fs)}
spans={int(k):v for k,v in man['page_spans'].items()}
m=WhisperModel(a.model,device='cpu',compute_type='int8',cpu_threads=1,download_root='/downloads/models')
for key in [k for k in a.keys.split(',') if k]:
    i=idx.get(key)
    if i is None: print(key,'NO_KEY'); continue
    f=fs[i]; cut=f['start']; pg=None
    for p in man['pages']:
        s,e=spans[p]
        if s<=cut<e: pg=p; break
    if pg is None: print(key,'NO_PAGE'); continue
    local=cut-spans[pg][0]
    t0=max(0.0,local-a.pre); dur=min(local+a.post,spans[pg][1]-spans[pg][0])-t0
    src='%s/%s_%03d.mp3'%(a.page_dir,a.prefix,pg); tmp='/tmp/lw_%s.mp3'%key
    parts=[]
    if local < a.pre and pg>1:
        take=a.pre-local; prevsrc='%s/%s_%03d.mp3'%(a.page_dir,a.prefix,pg-1)
        prevdur=float(subprocess.run(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',prevsrc],capture_output=True,text=True).stdout.strip() or 0)
        p0=max(0.0,prevdur-take); pp='/tmp/lwprev_%s.mp3'%key
        subprocess.run(['ffmpeg','-v','error','-y','-ss','%.3f'%p0,'-i',prevsrc,'-ac','1','-ar','16000','-b:a','64k',pp],check=True)
        parts.append((pp, local-take))
    else:
        pass
    subprocess.run(['ffmpeg','-v','error','-y','-ss','%.3f'%t0,'-t','%.3f'%dur,'-i',src,'-ac','1','-ar','16000','-b:a','64k',tmp],check=True)
    parts.append((tmp, t0))
    ws=[]; segs_all=[]; base0=t0
    for part,base in parts:
        segs,_=m.transcribe(part,language='ar',word_timestamps=True,beam_size=1,vad_filter=False,condition_on_previous_text=False)
        for sg in segs:
            segs_all.append(sg)
            for w in (sg.words or []): ws.append((w.start+base, norm_ar(w.word)))
    ws.sort()
    exp=toks(f.get('expected') or '')
    first=[exp[0]]
    # parent's proven recipe: concatenate the first TWO expected words and look for that
    # string inside the joined transcript of the words that ENDED before the cut (-0.35 s)
    target=''.join(exp[:2])
    ended=[(t+0.0,w) for t,w in ws]
    joined=''.join(w for (t,w) in ws if t < local-0.35)
    best=0.0; where=-1
    L=len(target)
    for k in range(0, max(1,len(joined)-L+3)):
        for ln in (L-1,L,L+1,L+2):
            if ln<=0: continue
            seg=joined[k:k+ln]
            r=sim(target,seg)
            if r>best: best=r; where=k
    straddle=[]
    for s_ in segs_all:
        for w_ in (s_.words or []):
            a=w_.start+base0; b=w_.end+base0
            if a<local-0.15 and b>local+0.15: straddle.append((a,b,w_.word.strip()))
    confirmed = best>=0.8 or bool(straddle)
    verdict='DEFECT' if confirmed else 'OK'
    before=[(0.0,'charsim=%.2f'%best)]+[(a,'STRADDLE %s'%w) for a,b,w in straddle]
    print('%-8s %-12s cut=%.2f heard_before=%s | %s'%(key,verdict,local,[(round(t,2),w) for t,w in before[-3:]],' '.join(w for _,w in ws[-10:])))
