> In the skill, `editor/` below is the skill's own `editor/` folder (SKILL_DIR/editor): write its whole path, in quotes. Write the video's folder in full too, in quotes, wherever `videos/001` appears below (in commands and in timeline.json), so every command works from any folder: never cd. Keep a `*` outside the quotes (inside them it's a plain character, not every clip): `"<the video's folder>/input/"*.MOV`.

# Editing pipeline (`editor/sfe.py`)

One timeline JSON per video is the source of truth. Renders are versioned (`output/v1`, `v2`, …) and reproducible from it: each version saves `render.sh`, the filter graph, captions (`.ass`, `.srt`), a cut list and a timeline snapshot. Originals in `input/` are only read.

Caption style: `capcut`, the only one (TikTok Sans 36pt Medium drawn by libass, rounded outline). Output: 1080×1920 30 fps SDR BT.709 with the standard Hable HDR→SDR conversion (`rules/OUTPUT-DEFAULTS.md`). Opt-in per video: `"output": {"color": "hlg", "fps": "source"}`.

Run from the project root. The FFmpeg in `editor/config.json` must have libass and zscale (Thespis checks this when it installs the editor); an FFmpeg without them can't draw captions or convert HDR.

## Per-video flow
One command per step, with the video's paths written out (no `V=…` names in front, no `&&` chains), so the creator
isn't asked to allow each one again.
```bash
python3 editor/sfe.py inspect videos/001/input/*.MOV --save videos/001/edit/media.json      # codec, fps, HLG/PQ/SDR, rotation, audio
python3 editor/sfe.py transcribe videos/001/input/IMG_0001.MOV --out videos/001/edit/words_A.json --lang en   # needs a whisper model
#   -> words_A.md: readable transcript with word indices for the paper edit. Phrase edges come from the audio
#      envelope; inner word times are approximate. Pass --prompt "names, jargon" to help spelling
#   write videos/001/edit/timeline.json (schema below), then make version 1 straight away (a plan first only when asked)
python3 editor/sfe.py captions videos/001/edit/timeline.json            # auto 2–3-word phrases from kept words; then hand-edit items
python3 editor/tools/pointing.py videos/001/edit/timeline.json         # once the cut is final: every spot they point at, with a picture box
python3 editor/tools/scenes.py videos/001/edit/scenes.json --out videos/001/assets/anim   # drawn figures, covers popping in, a calendar
cp videos/001/edit/timeline.json videos/001/work/stage/timeline.json           # build each version in a staging folder
python3 editor/sfe.py render videos/001/work/stage/timeline.json --version v1    # the render and its clean proxy, in one pass
python3 editor/sfe.py qa videos/001/work/stage/timeline.json videos/001/work/stage/output/v1/001_v1.mp4   # exit 0: ready; exit 1: NOT READY (a must-pass check failed or wasn't measured)
python3 editor/sfe.py deliver videos/001/work/stage/output/v1           # into output/, where Thespis shows it (checks must pass)
```
`--draft` renders with the Mac's hardware encoder (faster, larger files) for a test. A full render of a 2-minute video
with pictures, B-roll and animations takes about 1.5 minutes (035, 1 Dec; it took 4 before), the checks about 1 more.
Helpers: `fonts` (verify font files/hashes), `caption-preview --out DIR [--background frame.png] [--sizes 56 64 72]`, `frames MEDIA --times 1.2 3.4 --out DIR`, `shot URL --out FILE --video DIR` (headless Chrome, logged-out, records source), `image IN --out OUT --video DIR [--crop x,y,w,h] [--blur x,y,w,h] [--width 900] [--url URL]`.

## Timeline schema (`edit/timeline.json`)
```json
{
  "name": "001",
  "sources": {"A": "videos/001/input/IMG_0001.MOV", "B": "assets/broll/clip.mov"},
  "output": {"width": 1080, "height": 1920, "fps": 30, "color": "sdr", "fit": "cover"},
  "segments": [
    {"src": "A", "in": 3.168, "out": 5.590, "note": "take 2 of line 1"},
    {"src": "A", "in": 9.732, "out": 12.495, "jcut_ms": 50, "pause_ok": false}
  ],
  "join": {"fade_ms": 4},
  "hook": {"lines": ["Line one", "line two"], "start": 0, "end": 2.0},
  "captions": {"words": {"A": "videos/001/edit/words_A.json"}, "style": {"center_y": 1055},
               "items": [{"start": 0.0, "end": 1.4, "text": "This sh*t works", "raw_text": "This shit works"}]},
  "overlays": [{"file": "videos/001/assets/post.png", "start": 3.2, "end": 5.0, "x": "center", "y": 340, "w": 900,
                "source_url": "https://...", "crop": null, "fade_in_ms": 0,
                "about": "X post by @levelsio: made $3M from one app", "folder": "Posts and profiles"}],
  "broll": [{"src": "B", "in": 0.5, "start": 5.2, "end": 6.0}],
  "cards": [{"lines": ["100 views – 0:08", "1,000 views – 0:25"], "start": 0.0, "end": 3.5, "align": "left",
             "y_top": 700, "size": 56}],
  "sfx": [{"file": "assets/sfx/pop.wav", "at": 3.2, "gain_db": -24}],
  "music": null,
  "audio": {"normalize_lufs": null}
}
```
- `about` and `folder` on a picture overlay: one line on what the picture is and shows (the kind first, like "Screenshot of my TikTok, paused with its play button: …"), and which of the creator's picture folders it belongs in (`~/.thespis/editor/LIBRARY.md` lists them). Thespis files every picture a render shows into the creator's Pictures with these words; leave them off text cards.
- B-roll `fit`: left out, a horizontal clip is shown whole with bars above and below ("contain") and a vertical one
  fills the frame ("cover"); never zoom a horizontal clip to fill. `crop: [x, y, w, h]` frames part of a clip first.
- Times in `segments` are source seconds; everything else is output seconds. Audio cuts are sample-accurate; picture cuts land on the nearest output frame (sync within half a frame). `jcut_ms` makes this segment's audio lead its picture.
- `fps` defaults to 30 (60 fps sources drop frames; lower rates repeat frames, disclose it; no interpolation). `"source"` keeps the source rate.
- `color: sdr` (default): HLG/PQ BT.2020 sources are tone-mapped with `config.json:tonemap`; P3/other primaries, BT.2020 SDR and DV without an HLG/PQ base are refused, never relabelled. `color: hlg` keeps the earlier 10-bit HEVC HLG path; `auto` = earlier behaviour.
- Captions: `sfe captions` retimes kept words through the cuts and groups them (at most 3 words / 20 characters, `config.json:caption_style`); for the final captions, `editor/tools/handcaps.py` takes a hand-written chunk list with the masked words (sh*t), matched to the spoken words. `captions.style` keys override `caption_style` for one video; the hook uses `config.json:hook_style`.
- Yellow words: `"highlight": ["zero", "followers"]` on a caption item or the hook colours those words #FFE100. Hook `"hide": [[1.3, 2.3]]` takes the title off screen during those windows (e.g. a full-screen flash).
- `cards`: text blocks that stay on screen, like a list video's contents with times, in the title's font and outline. One line per
  item; `align` "left" (with `x`, default 140) or centred; `y_top` (default 420), `size` (default 56), optional `highlight` and
  `fade_in_ms`. QA checks them against the safe zone and the face like titles.
- `sfx`: subtle one-shots mixed under the voice (the library in `assets/sfx`, listed in `assets/sfx/SOUNDS.md`, one made with `editor/tools/make_sound.py`, or the creator's own), `at` in output seconds,
  `gain_db` (default −24). Never in the clean proxy, so the voice, joins and dead space are still checked on the voice alone.
- `music`: `{"file", "gain_db": -20, "duck": true, "fade_out": 1.0, "license": "..."}` — sidechain-ducked under voice. Only when the brief asks.
- Animation: only optional overlay `fade_in_ms`/`fade_out_ms`. Anything more is a per-brief proposal; no motion-graphics framework is installed.
- Fonts: the CapCut files are loaded by path via libass; QA fails on a hash mismatch or any glyph fallback.

## QA (`qa/report.md`, `qa/report.json`)
**dead space** (the same measure as Thespis: the voice alone, words + loudness every 10 ms, silence 20 dB under the voice with no hiss above 3.5 kHz; any silent run of 0.12 s or more between two words, at a cut between takes or inside one; written to `dead-space.txt` next to the render), **flashes** (any shot of 1–2 frames, e.g. the talking head between two B-roll clips), **words** (the voice heard back against each segment's line note or the kept source words: an extra word at a cut fails, other differences are listed to listen to), **pace** (stretches with only the face on screen longer than the creator's `face_alone_max` in `~/.thespis/editor/config.json`, default 6 s), **variety** (B-roll moments, clips and places the last 10 videos used), format/tags (30 fps, BT.709)/duration, full decode, fonts (libass selection), masked caption words (counted), speech audio untouched (envelope per segment; skipped when music/normalisation is mixed), join gaps (5 ms envelope; ≤20 ms target, >80 ms fail unless `pause_ok`), cut points inside transcribed words, loudness (−14 LUFS within 1 LU, true peak ≤ −1 dBTP), layout (exact caption, hook and image boxes vs the personal safe zone, `config.json:layout`), eye/face clearance (Apple Vision on a clean proxy, sampled 4 fps by default), colour vs the source run through the same approved conversion (bottom band, sampled), and a list of all removed source speech to compare with the approved paper edit. Join audio snippets/waveforms in `qa/joins/`, source|output stills in `qa/stills/`. It never replaces listening to joins and watching the render.

## Tests
`sh editor/tests/synth.sh` renders five synthetic cases (SDR, HLG→SDR, PQ→SDR, flat grey for frame timing, legacy CapCut/HLG/60 fps), runs QA, then `editor/tests/check_update.py` (format, timing, font/shadow, mask, audio, negative tests). Synthetic only; it proves mechanics, not quality on real footage. Join numbers never approve a cut: listen and look at `qa/joins/`.

## No dead space
Every video: the cut in `rules/TALKING-HEAD.md` (No dead space), with `widen_edges.py` -> `flow_cut.py --preset snappy` -> `release_fix.py` -> `trim_joins.py` (every cut trimmed to the words, pauses inside a take shortened) -> `edge_audit.py` (sound just outside each cut), then `piece_words.py` -> `handcaps.py` for the captions. `take_pieces.py`, `piece_words.py` and `utterances.py` hear each piece alone, all in one run of the speech model (`kitpaths.whisper_many`). Afterwards, rebuild the captions and remap overlays from source times. `cdp_shot.py --light` forces the light colour scheme; without it, headless Chrome follows the Mac's dark mode.

## Delivery loudness
`sfe.py render` brings every render to −14 LUFS / ≤ −1 dBTP itself (with `editor/tools/loudness.py`; the picture is copied untouched), so every version can be posted as it is. A render already within 1 LU of −14 is left alone. The clean proxy keeps the voice as cut: QA checks the untouched voice and the joins on it, and fails a render that isn't at delivery loudness. Never hand over a version that skipped this step (the render prints a WARNING if it did).

## Screenshots and generated pictures
- `python3 editor/tools/cdp_shot.py URL out.png` captures a page in a fresh, empty Chrome profile (never the creator's
  own). `--dark` / `--light` pick the colour scheme, `--mobile --width 390 --height 844 --scale 3` the phone layout,
  `--js "…" --js-wait 6` runs a script first (close a cookie dialog, then a login popup) and waits.
- `python3 editor/tools/gen_image.py "prompt" videos/NNN/assets/gen/name.png [--ref ref.png]`: only when the creator
  chose image generation at setup. It uses the Codex app signed in with their own ChatGPT account (about 50 s an image)
  and writes the prompt next to the image. Generated pictures are illustrations or jokes, never presented as real.

## Sound effects the library doesn't have
- `python3 editor/tools/make_sound.py "a soft paper rustle" ~/.thespis/editor/sfx/paper-rustle.flac [--sound ID]
  [--dur S] [--seed N]` makes one with Earshot (MIT; free for any use, no credit, nothing sent anywhere) at the
  library's level, mono 48 kHz, and prints its full path, what it is and the sounds that fit almost as well.
  `make_sound.py find "words"` lists Earshot's sounds for some words. `make_sound.py setup` installs Earshot once, in
  `~/.thespis/editor/earshot` (about 350 MB): only after the creator says yes.
