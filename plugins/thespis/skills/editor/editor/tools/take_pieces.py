# Usage: python3 editor/tools/take_pieces.py START:END ... (edit WAV path for the video) - splits a range at pauses and transcribes each piece alone, so repeats/false starts inside a take show up.
# split a source range into speech pieces at pauses (10 ms RMS < thr for >= minp), transcribe each piece alone
import subprocess, sys, json, array, math
import os
from kitpaths import FFMPEG as F, whisper_many, whisper_text
WAV=os.environ.get('WAV')
if not WAV or not os.path.isfile(WAV):
    sys.exit("set WAV=path/to/source16k.wav (the video's 16 kHz mono source audio); the old 002 default was deleted 2026-11-09")
def env(a,b):
    raw=subprocess.run([F,'-v','error','-ss',f'{a:.3f}','-to',f'{b:.3f}','-i',WAV,'-f','s16le','-ac','1','-ar','16000','-'],capture_output=True).stdout
    x=array.array('h',raw); out=[]
    for i in range(0,len(x)-160,160):
        s=sum(v*v for v in x[i:i+160])/160; out.append(10*math.log10(s/32768**2+1e-12))
    return out
def pieces(a,b,thr=float(os.environ.get("THR",-44)),minp=0.07):
    e=env(a,b); sp=[]; cur=None; q=0
    for i,v in enumerate(e):
        t=a+i*0.01
        if v>thr:
            if cur is None: cur=[t,t]
            cur[1]=t+0.01; q=0
        elif cur:
            q+=1
            if q*0.01>=minp: sp.append(cur); cur=None; q=0
    if cur: sp.append(cur)
    return [p for p in sp if p[1]-p[0]>0.06]
def asr_many(spans):
    """Each piece transcribed alone (so a repeat inside a take shows up), all in one run (editor/tools/kitpaths.py)."""
    import tempfile
    td=tempfile.mkdtemp(prefix='pieces-'); wavs=[]
    for k,(a,b) in enumerate(spans):
        w=f'{td}/p{k:04d}.wav'
        subprocess.run([F,'-v','error','-y','-ss',f'{max(0,a-0.05):.3f}','-to',f'{b+0.05:.3f}','-i',WAV,'-af','apad=pad_dur=0.4',w])
        wavs.append(w)
    res=[whisper_text(j) for j in whisper_many(wavs, extra=['-sns'])]
    subprocess.run(['rm','-rf',td])
    return res
if __name__=='__main__':
    todo=[]
    for rng in sys.argv[1:]:
        a,b=map(float,rng.split(':'))
        todo.append((a,b,pieces(a,b)))
    texts=iter(asr_many([p for _,_,ps in todo for p in ps]))
    for a,b,ps in todo:
        print(f'== {a}-{b}')
        for p in ps: print(f'   {p[0]:8.2f}-{p[1]:8.2f}  {next(texts)}')
