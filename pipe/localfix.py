"""Local repair of a mis-placed boundary around one ayah.

Re-aligns the ayah's own text against the master ASR words in the window
[prev file start, next file end], then moves the boundary after the last word
that actually matches the ayah's text, and re-encodes the affected files.

Usage: localfix.py --manifest M --keys 005083,005077 [--prefix jammaz]
"""
import argparse, difflib, json, os, sys
import numpy as np
sys.path.insert(0,'/downloads/pipe')
from qdata import Quran, norm_ar
from pipe import align, decode, envelope, gap_cut2, env_at
from build2 import PageAudio, encode_normalized
q=Quran()
ap=argparse.ArgumentParser()
ap.add_argument('--manifest',required=True); ap.add_argument('--keys',required=True)
ap.add_argument('--prefix',default='jammaz'); ap.add_argument('--page-dir',default='/downloads/jp')
ap.add_argument('--asr-dir',default='/tmp'); ap.add_argument('--force-start',type=float,default=None); ap.add_argument('--auto-lead',action='store_true')
a=ap.parse_args()
man=json.load(open(a.manifest)); s=man['surah']; outdir=os.path.dirname(a.manifest)
files=man['files']; idx={f['key']:i for i,f in enumerate(files)}
spans={int(k):v for k,v in man['page_spans'].items()}; pages=man['pages']
words=[]; off=0.0; ovl=man.get('page_overlaps') or {}
page_start={}
for p in pages:
    d=json.load(open('%s/asr_%s_%03d.json'%(a.asr_dir,a.prefix,p)))
    ov=float(ovl.get(str(p),0.0)); page_start[p]=off
    for w in d['words']:
        words.append({'s':w['start']-ov+off,'e':w['end']-ov+off,'n':w['norm'],'p':p})
    off+=d['duration']-ov
total=off
pa=PageAudio(a.page_dir,a.prefix)
def toks(t): return [n for n in (norm_ar(x) for x in t.split()) if n]
def encode_span(t0,t1,mp3):
    seg=[]
    for p in pages:
        gs=page_start[p]; ge=gs+ (spans[p][1]-spans[p][0])
        aa,bb=max(t0,gs),min(t1,ge)
        if bb-aa<=0: continue
        x=pa.get(p)
        i0=int(round((aa-gs)*22050)); i1=int(round((bb-gs)*22050))
        i0=max(0,min(i0,len(x))); i1=max(i0,min(i1,len(x)))
        seg.append(x[i0:i1])
    seg=np.concatenate(seg,axis=0) if seg else np.zeros((0,2),dtype=np.int16)
    m=encode_normalized(seg,mp3)
    return m, len(seg)/22050.0
def env_window(t0,t1):
    xs=[]
    for p in pages:
        gs=page_start[p]; ge=gs+(spans[p][1]-spans[p][0])
        aa,bb=max(t0,gs),min(t1,ge)
        if bb-aa<=0: continue
        x=pa.get(p); i0=int(round((aa-gs)*22050)); i1=int(round((bb-gs)*22050))
        xs.append(x[max(0,i0):max(0,min(i1,len(x)))])
    x=np.concatenate(xs,axis=0) if xs else np.zeros((0,2),dtype=np.int16)
    e,hop=envelope(x); return e,hop,t0
report=[]
for key in [k for k in a.keys.split(',') if k]:
    i=idx.get(key)
    if i is None: print(key,'NO_KEY'); continue
    f=files[i]; prev=files[i-1] if i>0 else None; nxt=files[i+1] if i+1<len(files) else None
    if nxt is None: print(key,'NO_NEXT'); continue
    if f['kind']=='basmalah':
        exp1=['بسم','الله','الرحمن','الرحيم']
    else:
        exp1=toks(f.get('expected_align') or f.get('expected') or '')
    exp2=toks(nxt.get('expected_align') or nxt.get('expected') or '')
    if not exp1 or not exp2: print(key,'NO_EXP'); continue
    win=[w for w in words if f['start']-2.0<=(w['s']+w['e'])/2<=nxt['end']+2.0]
    if a.auto_lead:
        # the first word of the ayah is heard before the cut: start at the pause before it
        pre=[w for w in words if f['start']-4.5<=(w['s']+w['e'])/2<f['start']-0.3]
        cand=[]
        if len(exp1)>=2 and pre:
            joined=''.join(w['n'] for w in pre); target=exp1[0]+exp1[1]
            pos=joined.find(target); hit=pos if pos>=0 else None
            if hit is None:
                best=0.0
                for k0 in range(0,max(1,len(joined)-len(target)+2)):
                    r=difflib.SequenceMatcher(None,target,joined[k0:k0+len(target)],autojunk=False).ratio()
                    if r>best: best=r; hit=k0 if r>=0.8 else None
            if hit is not None:
                acc=0
                for w in pre:
                    if acc<=hit<acc+len(w['n']): cand.append(w); break
                    acc+=len(w['n'])
        if not cand:
            cand=[w for w in pre if difflib.SequenceMatcher(None,exp1[0],w['n'],autojunk=False).ratio()>=0.7]
        if not cand and len(exp1[0])>=2:
            cand=[w for w in pre if w['n'].startswith(exp1[0][:2])]
        if cand:
            w0=cand[-1]
            before=[w for w in words if (w['s']+w['e'])/2 < w0['s']-0.05]
            t_a=before[-1]['e'] if before else max(0.0,w0['s']-0.4)
            a.force_start=(t_a+w0['s'])/2.0
            print('%s auto-lead: first word %r at %.2f -> start %.2f'%(key,exp1[0],w0['s'],a.force_start))
        else:
            print('%s auto-lead: first word not found before the cut'%key)
    if not win: print(key,'NO_WINDOW'); continue
    exp=exp1+exp2
    pairs=align(exp,[w['n'] for w in win])
    m1=[a for e,a in pairs if e<len(exp1)]
    m2=[a for e,a in pairs if e>=len(exp1)]
    cov1=len(m1)/len(exp1); cov2=len(m2)/len(exp2)
    need1 = 0.3 if len(exp1)<=4 else 0.6
    if a.force_start is None and (not m1 or cov1<need1 or cov2<0.4):
        print(key,'WEAK_ALIGN %.2f/%.2f'%(cov1,cov2)); report.append((key,'weak',cov1,cov2)); continue
    last=max(m1); first=min(m1)
    t_start=f['start']; 
    e,hop,base=env_window(max(f['start']-2.0,0), min(nxt['start']+2.0,total))
    def gcut(t_a,t_b):
        i0=max(0,int((t_a-base)/hop)); i1=min(len(e),int(np.ceil((t_b-base)/hop)))
        return (gap_cut2(e[i0:i1],hop,t_a-base,t_b-base)+base) if i1-i0>2 else t_b-0.02
    if last+1<len(win): new_end=gcut(win[last]['e'],win[last+1]['s'])
    else: new_end=min(total,win[last]['e']+0.35)
    new_end=min(new_end, nxt['end']-0.4)
    # how many leading words of this ayah are unmatched (their audio sits in the previous file)
    matched_exp1=set(e for e,a in pairs if e<len(exp1))
    lead=0
    while lead<len(exp1) and lead not in matched_exp1: lead+=1
    new_start=t_start
    if a.force_start is not None:
        new_start=float(a.force_start); print('%s forcing start to %.2f'%(key,new_start))
    elif lead>0 or win[first]['s'] < t_start-0.2:
        k=max(1,lead)
        j=max(0,first-k)
        cand = gcut(win[j-1]['e'], win[j]['s']) if j>0 else max(0.0, win[j]['s']-0.35)
        if prev is not None and cand > prev['start']+0.4: new_start=cand
        elif prev is None and cand >= 0.0: new_start=cand
        else: new_start=t_start
    # keep a sane minimum length
    if new_end-t_start < 0.5: print(key,'TOO_SHORT_RESULT'); continue
    if new_start!=t_start and prev is not None:
        mp,durp=encode_span(prev['start'],new_start,os.path.join(outdir,prev['key']+'.mp3'))
        prev.update({'end':round(new_start,3),'dur':round(durp,3),'lufs':mp['lufs'],'tp':mp['tp'],
                     'clip':mp['clip'],'size':os.path.getsize(os.path.join(outdir,prev['key']+'.mp3')),'local_fix':True})
    m,dur=encode_span(new_start,new_end,os.path.join(outdir,key+'.mp3'))
    f.update({'start':round(new_start,3),'end':round(new_end,3),'dur':round(dur,3),'lufs':m['lufs'],'tp':m['tp'],
              'clip':m['clip'],'size':os.path.getsize(os.path.join(outdir,key+'.mp3')),
              'asr':' '.join(w['n'] for w in win[first:last+1]),'asr_coverage':[len(m1),len(exp1)],'local_fix':True})
    # the next file now starts at new_end
    m2,dur2=encode_span(new_end,nxt['end'],os.path.join(outdir,nxt['key']+'.mp3'))
    nxt.update({'start':round(new_end,3),'dur':round(dur2,3),'lufs':m2['lufs'],'tp':m2['tp'],'clip':m2['clip'],
                'size':os.path.getsize(os.path.join(outdir,nxt['key']+'.mp3')),'local_fix':True})
    print('%-8s cov %.2f/%.2f -> %.2f-%.2f (%.2fs) | next %s %.2f-%.2f'%(key,cov1,cov2,new_start,new_end,new_end-new_start,nxt['key'],new_end,nxt['end']))
    report.append((key,'fixed',cov1,cov2))
json.dump(man,open(a.manifest,'w'),ensure_ascii=False,indent=1)
with open(a.manifest.replace('.json','.jsonl'),'w') as jf:
    for f in files: jf.write(json.dumps(f,ensure_ascii=False)+'\n')
print('localfix done',report)
