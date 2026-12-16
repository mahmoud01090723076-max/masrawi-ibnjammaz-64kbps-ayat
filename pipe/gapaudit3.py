"""Gap audit per the parent's rule (no auto-merge).

A window between two consecutive ASR words is a candidate when next.start - prev.end > MIN_GAP
and the audio in it is louder than ENERGY_DB. It is a DEFECT only when re-transcribing the
window alone returns >=2 expected page-text words that the page transcript never produced.
Usage: gapaudit3.py A B [--min-gap 2.5] [--energy -42] [--out FILE]
"""
import argparse, json, os, subprocess, sys, difflib
sys.path.insert(0,'/downloads/pipe')
import numpy as np
from qdata import Quran, norm_ar
from pipe import align, decode, envelope
from faster_whisper import WhisperModel

ap=argparse.ArgumentParser(); ap.add_argument('a',type=int); ap.add_argument('b',type=int)
ap.add_argument('--min-gap',type=float,default=2.5); ap.add_argument('--energy',type=float,default=-42.0)
ap.add_argument('--out',default='/downloads/state/gapaudit3.json')
ap.add_argument('--merge',action='store_true')
a=ap.parse_args()
q=Quran()
res=json.load(open(a.out)) if os.path.exists(a.out) else {}
m=None
def m2(x,y): return difflib.SequenceMatcher(None,x,y, autojunk=False).ratio()>=0.7
for p in range(a.a,a.b+1):
    key=str(p)
    if key in res: continue
    f='/tmp/asr_jammaz_%03d.json'%p
    if not os.path.exists(f): continue
    d=json.load(open(f)); words=d['words']
    e0,e1=q.page_words(p); exp=[norm_ar(w) for w in q.W[e0:e1]]
    got=[w['norm'] for w in words]
    pairs=align(exp,got)
    m_={e:g for e,g in pairs}
    matched_e=sorted(m_)
    cands=[]
    for i in range(len(matched_e)-1):
        elo,ehi=matched_e[i],matched_e[i+1]
        run=[k for k in range(elo+1,ehi) if k not in m_]
        if len(run)<2: continue
        t0=words[m_[elo]]['end']; t1=words[m_[ehi]]['start']
        if t1-t0 < a.min_gap: continue
        cands.append((t0,t1,run))
    if not cands:
        res[key]=[]; continue
    env,hop=envelope(decode('/downloads/jp/jammaz_%03d.mp3'%p))
    out=[]
    for (t0,t1,run) in cands:
        i0=int(t0/hop); i1=int(t1/hop)
        seg=env[max(0,i0):min(len(env),i1)]
        edb=float(np.mean(seg)) if len(seg) else -120.0
        rec={'t0':round(t0,2),'t1':round(t1,2),'sec':round(t1-t0,2),'energy_db':round(edb,1),
             'n_missing_text':len(run),'text':' '.join(exp[k] for k in run)[:80],'defect':False}
        if edb <= a.energy:
            rec['verdict']='silence'; out.append(rec); continue
        if m is None:
            m=WhisperModel('base',device='cpu',compute_type='int8',cpu_threads=1,download_root='/downloads/models')
        tmp='/tmp/g3_%03d_%d.mp3'%(p,int(t0*10))
        subprocess.run(['ffmpeg','-v','error','-y','-ss','%.3f'%max(0,t0-0.6),'-t','%.3f'%(t1-t0+1.2),
                        '-i','/downloads/jp/jammaz_%03d.mp3'%p,'-ac','1','-ar','16000','-b:a','64k',tmp],check=True)
        segs,_=m.transcribe(tmp,language='ar',word_timestamps=False,beam_size=1,vad_filter=False,condition_on_previous_text=False)
        heard=[norm_ar(t) for s in segs for t in s.text.split()]
        heard=[h for h in heard if h]
        new=[exp[k] for k in run if not any(m2(exp[k],g) for g in got) and any(m2(exp[k],h) for h in heard)]
        rec['n_new']=len(new); rec['new_words']=' '.join(new)[:80]; rec['heard']=' '.join(heard)[:80]
        rec['defect']=len(new)>=2
        rec['verdict']='defect' if rec['defect'] else 'ok'
        if rec['defect'] and a.merge:
            inside=[w for w in words if t0-0.2<=(w['start']+w['end'])/2<=t1+0.2]
            rec['merged']=len(inside)
        out.append(rec)
        os.remove(tmp)
    res[key]=out
    json.dump(res,open(a.out,'w'),ensure_ascii=False)
json.dump(res,open(a.out,'w'),ensure_ascii=False)
defects=[(k,v) for k,v in res.items() for v in v if v.get('defect')]
print('pages audited:',len(res),'candidates:',sum(len(v) for v in res.values()),'defects:',len(defects))
for k,v in list(res.items())[:6]:
    if v: print('p',k,v[:2])
