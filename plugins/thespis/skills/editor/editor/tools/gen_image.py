#!/usr/bin/env python3
"""Optional (only when the creator chose it at setup). Generate one image with ChatGPT Images (Codex built-in image_gen, gpt-image-2) on the creator's
ChatGPT subscription — no API key, counts against the plan's Codex/image limits.

  python3 editor/tools/gen_image.py "prompt" videos/NNN/assets/gen/name.png [--ref ref.png ...]

Needs the Codex CLI (`brew install --cask codex`, signed in with ChatGPT: `codex login status`).
Generated images are illustrations/jokes only: never present one as a real screenshot or photo of a
real product/event. Log the prompt in the video's assets/sources.json (written here as <out>.prompt.txt).
"""
import argparse, glob, os, shutil, subprocess, sys, time

ap = argparse.ArgumentParser()
ap.add_argument("prompt")
ap.add_argument("out")
ap.add_argument("--ref", action="append", default=[], help="reference image(s) to show the model")
a = ap.parse_args()
if not shutil.which("codex"):
    sys.exit("Image generation isn't set up on this Mac: it needs the Codex app signed in with the creator's ChatGPT account. Ask the creator first.")

out = os.path.abspath(a.out)
os.makedirs(os.path.dirname(out), exist_ok=True)
gen_dir = os.path.expanduser("~/.codex/generated_images")
t0 = time.time()
instr = ("Use your built-in image_gen tool to generate exactly ONE image. Do not write code and do not "
         "use any CLI/API fallback. Prompt:\n\n" + a.prompt +
         "\n\nWhen done, reply with only the path of the generated file.")
cmd = ["codex", "exec", "--skip-git-repo-check", "--ephemeral", "-s", "read-only",
       "-C", os.path.dirname(out)]
for r in a.ref:
    cmd += ["-i", os.path.abspath(r)]
# prompt goes via stdin (no positional): -i is variadic and would swallow a positional prompt
r = subprocess.run(cmd, input=instr, capture_output=True, text=True)
new = [p for p in glob.glob(gen_dir + "/**/*.png", recursive=True) if os.path.getmtime(p) >= t0 - 1]
if not new:
    sys.stderr.write(r.stdout[-2000:] + r.stderr[-2000:] + "\nno image generated\n")
    sys.exit(1)
src = max(new, key=os.path.getmtime)
shutil.copy2(src, out)
with open(os.path.splitext(out)[0] + ".prompt.txt", "w") as f:
    f.write(f"tool: Codex built-in image_gen (ChatGPT Images, gpt-image-2) via ChatGPT subscription\n"
            f"date: {time.strftime('%Y-%m-%d %H:%M')}\nrefs: {a.ref}\nprompt: {a.prompt}\nsource: {src}\n")
print(out, f"({time.time() - t0:.0f}s)")
