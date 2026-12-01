#!/usr/bin/env python3
"""Split a raw take file into utterances at silences and transcribe each alone (accurate take boundaries).
Usage: python3 editor/tools/utterances.py videos/NNN/work   (expects raw16k.wav in that folder)
Writes utterances.txt / utterances.json there. Whisper on a whole long file merges/drops repeated takes; this doesn't."""
import subprocess, json, sys, os
from kitpaths import FFMPEG as F, FFPROBE, whisper_many, whisper_text
W = sys.argv[1]
wav = W + '/raw16k.wav'
dur = float(subprocess.run([FFPROBE, '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', wav], capture_output=True, text=True).stdout)
r = subprocess.run([F, '-hide_banner', '-i', wav, '-af', 'silencedetect=n=-38dB:d=0.35', '-f', 'null', '-'], capture_output=True, text=True).stderr
ev = [(l.split('silence_')[1].split(':')[0], float(l.split(': ')[1].split()[0])) for l in r.splitlines() if 'silence_start' in l or 'silence_end' in l]
spans, cur = [], 0.0
for k, v in ev:
    if k == 'start':
        if v - cur > 0.15: spans.append([max(0, cur - 0.08), v + 0.08])
    else: cur = v
if cur < dur - 0.1: spans.append([cur - 0.08, dur])
out = []
for a, b in spans:
    if out and a - out[-1][1] < 0.2: out[-1][1] = b
    else: out.append([a, b])
os.makedirs(W + '/utt', exist_ok=True); res = []
wavs = []
for i, (a, b) in enumerate(out):
    u = f'{W}/utt/{i:03d}.wav'
    subprocess.run([F, '-v', 'error', '-y', '-ss', f'{a:.3f}', '-to', f'{b:.3f}', '-i', wav, '-af', 'apad=pad_dur=0.3', u])
    wavs.append(u)
# each line alone, all in one run (editor/tools/kitpaths.py): one whisper per line took ~10 minutes on a 16-minute clip
texts = [whisper_text(j) for j in whisper_many(wavs, extra=['-sns'])]
with open(W + '/utterances.txt', 'w') as fo:
    for i, ((a, b), t) in enumerate(zip(out, texts)):
        res.append({'i': i, 't0': round(a, 3), 't1': round(b, 3), 'text': t}); fo.write(f'{i:03d} {a:7.2f}-{b:7.2f} {t}\n')
json.dump(res, open(W + '/utterances.json', 'w'), indent=1)
