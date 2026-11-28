# Usage: python3 editor/tools/take_pieces.py START:END ... (edit WAV path for the video) - splits a range at pauses and transcribes each piece alone, so repeats/false starts inside a take show up.
# split a source range into speech pieces at pauses (10 ms RMS < thr for >= minp), transcribe each piece alone
import subprocess, sys, json, array, math
import os
from kitpaths import FFMPEG as F, WHISPER, MODEL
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
def asr(a,b):
    subprocess.run([F,'-v','error','-y','-ss',f'{max(0,a-0.05):.3f}','-to',f'{b+0.05:.3f}','-i',WAV,'-af','apad=pad_dur=0.4',os.path.dirname(WAV)+'/p.wav'])
    r=subprocess.run([WHISPER,'-m',MODEL,'-f',os.path.dirname(WAV)+'/p.wav','-l','en','-nt','-np','-sns'],capture_output=True,text=True)
    return ' '.join(r.stdout.split())
if __name__=='__main__':
    for rng in sys.argv[1:]:
        a,b=map(float,rng.split(':'))
        print(f'== {a}-{b}')
        for p in pieces(a,b): print(f'   {p[0]:8.2f}-{p[1]:8.2f}  {asr(*p)}')
