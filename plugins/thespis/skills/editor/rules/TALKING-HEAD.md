# Default style: talking head

The video's brief can override any visual or audio default here.

## Look
- Face and voice from frame zero. A static hook title over the footage, at most two short lines. No black title screen,
  animation or B-roll during the hook.
- **Title and proof up front:** the hook title states the promise, and the proof comes within the first few seconds,
  on the line that makes the claim: the creator's own screenshot, number or result (the hits measured on 28 Nov all do
  this, and Martin Wang's, @martinwang.mp4, 1 Dec, show it in the first frame: two of his videos' views side by side,
  a viral video next to his own version of it). Only real proof (`rules/CORE.md`, Facts). When the video makes a claim
  and the clips and pictures hold no proof of it, ask for it once, like a person ("Got a screenshot of that payout? It
  goes at 0:04."), and render without it meanwhile.
- **Plain, not busy:** one main shot of the creator, pictures shown plainly, quiet captions. No collages, meme stacks,
  charts or effects around the face, no zoom or shake for its own sake.
- **Pace is the creator's:** how often something new appears differs by creator. One creator's measured hits (1.5M to
  3.8M views) changed picture only every 16 to 30 s; Jay swipes off after 2 to 3 s of just his face (034, 035: "the
  second biggest problem is the lack of engagement"). Their preferences say which; `sfe.py qa` (pace) lists every
  stretch of face alone longer than their `face_alone_max` (default 6 s). Fill each with what's said (a picture,
  B-roll, a punch-in), or say why it stays on the face (the hook line, an emotional line, the call to action).
- **A fast grower, measured (Martin Wang, @martinwang.mp4, 1 Dec; 10 hits of 0.7M to 4M views, 50 to 280 times his
  usual):** in his 8 talking hits something changes about every 2 to 4 s (a cut between lines, a picture popping in,
  the next item), where he uses pictures the face is alone about 3 to 6 s between them and never past 8 s, and the
  first word starts within 0.12 s. None zooms or punches in: the changes come from what's said, not from the camera.
- **Show, don't label:** never a text label naming a type of person or a category ("the aspiring founder"), and no
  contents card unless the creator asks for one (Jay, 035: "Why did you use it? This is really stupid"). Show the
  thing: a real picture, or for types of people simple drawn figures (white with a round black outline, drawn in,
  `editor/tools/scenes.py`), from the least to the most as the list goes (035: a phone, a shipped box, a crown and a
  money bag). Words on screen are fine where they are the content: in a list video, each item's number and name pops
  up on its word ("1. Quality time", in the caption look, with its picture; Jay, 1 Dec, the way Martin Wang does it),
  and a word the creator points at (the subjects of a degree).
- **Many, not one:** a line naming a kind of thing (books, apps, courses, tools, cities) shows several real ones,
  5 to 10 popping in one after another, never a single one (035: one book cover; "put more books, like five or ten
  books, so it seems more appealing").
- Captions and titles as in `rules/OUTPUT-DEFAULTS.md`: TikTok Sans 36pt Medium, white, black outline with rounded
  corners. Titles use the same font (size per video).
- Colours: source footage unchanged; HDR is converted with the standard route only. Compare the SDR output by eye.
- No zooms, camera effects, sound effects or music by default. They're per-video choices (sound effects: `## Sound`).
- Zooms, when asked: punch in on a beat (a key word, a reveal) and come back out. Never zoomed in for the whole video,
  and never so close that the creator's hands leave the frame when they point or gesture (Jay, 24 Nov: "too zoomed in,
  and you can't even see me pointing").

## Takes
- When a line is said several times, use the **last complete take**: later takes are usually the better ones. Fall
  back to an earlier one only if the last is broken (stumble, cut off, wrong words, cough, looking away) and say so.
- Speech recognition merges and drops repeated phrases, so a "take" can still hold a restart ("and you get, and you get
  addicted"). Split every kept take at its pauses and transcribe each piece alone (`editor/tools/take_pieces.py`);
  keep only the last complete version of the line.
- Check every kept take for background sounds (a ringtone or notification shows as stepped horizontal tones in a
  spectrogram) and switch to another take of that line.
- A line starts on its first word: a word or half word from another take just before it goes (035: a quiet "what"
  before "But if you trust your gut" was "really weird"). `sfe.py qa` (words) flags an extra word at a cut.

## Long, unscripted takes: cut words, not just air
- When there's no script and the talk runs long (a ramble, a story told off the cuff), or the creator asks for a
  length: propose a tighter cut before building it. Aim for about 60 seconds unless they say otherwise. Send the
  sentences you'd drop as a numbered list, one line each: its first words and why in two or three words (tangent,
  repeat, filler); then ask with AskUserQuestion: Cut them all / Let me pick / Keep everything. They can bring any of them back. Every kept sentence stays whole (`rules/CORE.md`, Speech integrity).
- With a script, the script decides what's in; drop nothing without asking.

## No dead space
The rule (Jay, 2026-12-01, video 035 v3 approved; it replaces the 28 Nov "natural flow" numbers): no dead space
between takes, and only short pauses inside one. 035 v1 kept the pauses inside a take up to 0.18 s and trimmed the
cuts to a quiet line 25 dB under the voice; it passed the old check and he found it "full of dead space… it messes up
the whole flow of the video and makes it boring". He hears the quiet word tails, breaths and lip clicks at a cut and
the little pauses inside a take. What he approved:
- **Between takes:** the two words meet at their edges. Quiet tails, breaths and clicks go; keep each word's own low
  start (an f, h, th: up to about 0.07 s) and its low ending (up to about 0.12 s, and the whole t/k/p release).
- **Inside one take:** a pause over 0.10 s is shortened to about 0.06 s; shorter ones stay as said (cutting every
  50 ms run made him sound chopped on 032). Breaths go, whole.
- **Pace follows tone:** after a punchline, cut hard: the next line starts right on the joke's last sound.
- **Cut exactly at the words**, never into them. Keep each word's whole onset, final fricative or release
  (s, sh, f, th, t, k) and decay; keep pauses inside a word or before a stop consonant (b/d/g/p/t/k closures). Too
  tight swallows sounds ("followers" losing its s, "studying" heard as "thudding", the -ing of "working" on 035).
- **Recipe:** line-level timeline → `editor/tools/widen_edges.py` → `editor/tools/flow_cut.py --preset snappy` →
  `editor/tools/release_fix.py` → `editor/tools/trim_joins.py` (every cut trimmed to the words, pauses inside a take
  shortened; on 035 it gives the approved v3 cut) → check edges with `editor/tools/edge_audit.py`, and re-transcribe
  every cut in short pieces (`editor/tools/take_pieces.py`) to hear that no word was clipped. Then word times from the
  kept pieces (`editor/tools/piece_words.py`) and captions (`editor/tools/handcaps.py`). The creator's own room or
  mic can need other levels (their preferences say so).
- **The last word of the video:** speech recognition invents final words on short fragments, so never trust it for the
  final out-point. Read the 20 ms envelope for 0.6 s after every out-point; a burst above about −45 dB is speech until
  proven otherwise. The video ends once the last word has decayed to the room floor plus 30–50 ms.
- `sfe.py qa` measures every version the way Thespis does: on the voice alone, silence is 20 dB under the voice with
  no hiss above 3.5 kHz (an s, f, th or a release there is the word), and any silent run of 0.12 s or more between two
  words is dead space, at a cut or inside a take (035: v1 had 11, the approved v3 none). It writes them to
  `dead-space.txt` next to the render. Fix each before showing the version; Thespis measures it again when it lands.
- Copying a one-take original with separate takes: don't recreate its pauses; keep only pauses the creator actually
  made inside a take where they help the line, and ask first.

## Pictures, plainly
- Every picture, screenshot, X post or photo goes on as it is, in the highest quality there is: no rounded corners,
  shadows, borders, outlines, cards behind it, glow, highlights or re-typesetting unless the creator asks.
- Show as much of the original as possible; crop only what makes it unreadable at its size (a status bar, empty
  margins) and say so. Use the original file at native resolution, only scaled down; if the only copy is small or
  blurry, say so instead of upscaling it.
- As large as fits inside the safe zone, eyes and captions clear, centred above the head by default, and exactly where
  the creator points when they point (below).
- **Find the picture yourself:** when a line names something viewers could see (a person, a product, an app, a place,
  a headline, a result) and the creator gave no picture, search the web for a real one, the official source first, in
  the best quality there is, and log its URL in `sources.json`. Ask only when nothing real fits.
- Sources viewers recognise: X posts, official pages, well-known outlets, the creator's own screens. Never a blurry
  crop of a phone filming a screen: ask for a real screenshot instead.
- **Another creator's video as an example** (where an idea comes from, or theirs next to the creator's own version):
  it plays small, above the head or centred on black, with their @name under it, and with its views when the point is
  how well it did (Martin Wang, @martinwang.mp4, 1 Dec: example reels with the @name under each; three viral videos,
  each next to his own version, above his head as he points at each). Log each one in `sources.json`.
- X posts: capture with `editor/tools/cdp_shot.py` (a fresh, empty Chrome profile; never the creator's own), dark by
  default; keep the post whole and verbatim, with its URL recorded.
- "This is my X" → show X's real content (the work itself), not just its header.
- **Pointing:** wherever the creator points (up above their head, to a side, at one spot per item of a list), the
  picture goes exactly there, just above the fingertip, small (about 300 px), and appears when the finger gets there.
  Run `editor/tools/pointing.py` on the timeline once the cut is final, before placing anything: it lists every spot
  with its time, place and words, and a box for its picture. Every spot gets its picture. Spots one after another (a
  run) are a list: each item on its own spot, in the order he points, appearing as the finger reaches it, all staying
  until the list's line ends (035: "uni" top right and "startup" top left; three founders right to left; three
  subjects; v1 put them all in the middle, v2 drew the founders only later, on "person one/two/three", and both were
  wrong). Don't cut away to full screen. Keep them inside the safe zone, the eyes clear, left of x 950.
- **Proof of money:** payout or bank screenshots go in as they are, with only each payment's date and time blurred
  (amounts and payer names stay). When a line claims a sum, show all the payouts that back it together, small, above
  the head, from the number's word to the end of the line, not one screenshot flashed full screen. Note any mismatch
  between the screenshots and the spoken claim.
- **Account screenshots look like the real app:** use the creator's own phone screenshot when they send one, otherwise
  capture the phone layout (`cdp_shot.py URL out.png --mobile --width 390 --height 844 --scale 3`). Never rebuild it
  into a designed card.
- **Jokes:** a funny real image found online (credit it, log the URL in `sources.json`), or a generated one when the
  creator set up image generation (`editor/tools/gen_image.py`, see `editor/README.md`). A generated image is never
  presented as a real screenshot or photo.
- A picture appears on the first word of the clause it shows (list items on each item's word), frame-exact: the old
  one ends on frame N, the new one starts on frame N+1, never two at once and never a gap.

## B-roll and visual pace
- Back-to-back B-roll clips switch on one frame: the next clip starts on the frame the last one ends, never a frame
  of the talking head between them. `sfe.py qa` (flashes) catches a one- or two-frame shot; fix it before showing.
- B-roll shows literally what is being said at that moment. No visual puns or loose metaphors: a running clip on "I've
  been running a 90-day posting challenge" or a gym clip on "I've stayed consistent" reads as confusing; a notebook on
  "spend time on what actually matters" works.
- No long talking stretches with nothing on screen, above all just after the hook and in the middle (6 s after the
  hook or 12 s in the middle with only the face reads as boring). Fill them with relevant B-roll, real pictures or a
  lean animation; keep the face alone for the hook line, emotional lines and the call to action.
- The hook shows its promise: when it names a stake you can picture ("I'd shave my head publicly"), that picture is on
  screen during the hook, not only at the end. A short sound effect on that reveal only when the creator asks.
- Everything the creator points at or names gets its picture there: every spot `editor/tools/pointing.py` lists, not
  only the brief's notes. For an app on this Mac, take a native window screenshot (`screencapture -x -o -l<window id>`).
- **Horizontal B-roll is shown whole**, with bars above and below (`"fit": "contain"`, the default for a horizontal
  clip), never zoomed in to fill the frame (Jay, 035 v2: "you're too zoomed in in my b-roll"). A sped-up clip (it jumps
  and flickers): only its calm stretches.
- **Variety:** never a moment the creator's other videos already used, never the same clip twice in one video, and not
  a place (a folder: Desk, Kitchen) that's in several of their recent videos when another clip fits (035: his desk
  clips were in 6 of his last 10 videos, "used countless times"). `sfe.py qa` (variety) lists them. When nothing else
  fits, use it and add the fresh shot to film to the video's shots list.
- B-roll clips back to back switch on one exact frame, with no frame of the face between them.

## Copying a video
- The original is the spec, not inspiration: copy its structure, timing, shots, framing and transitions, its frame (a
  horizontal original stays horizontal, with black bars above and below), its pauses (a deliberate "is that… they…
  didn't" keeps its silences), and its captions' look (font, size, colour, position, words at a time). The house rules
  don't apply here except the export format (Jay, 19 Nov: "copying the format meant copying the format").
- Check whether the original's clips are sped up: time the key actions in its shots and speed the creator's clips to
  match.
- Study it before building: contact sheets at one frame a second, where its text sits, when its pictures change against
  its words. Compare your frames with it side by side before showing a version.
- Keep titles and pictures inside the safe zone even when the original goes outside it: fit them in (scale or move) or
  ask first. Every QA layout fail gets fixed, never explained away.
- **Levels format:** a persistent lowercase title and a "level N" label at the top (in this format they sit just above
  the y 320 line, approved as is), small lowercase captions under the chin, one hard-cut square picture per phrase
  (about 432 px) under the captions, switching on the keyword's first sound, no motion graphics, two or three soft
  sound effects at most.

## Layout
- Safe zone: nothing above y 320 or important below y 1536, and 120–140 px clear on the right in the lower half.
- Captions never touch a picture on screen at the same time: at least 16 px clear (QA fails on it). Move the captions
  rather than shrinking the picture.
- **Captions just under the chin:** in Martin Wang's talking hits (@martinwang.mp4, 1 Dec) 2 or 3 words on one line
  (one at a time in his slowest) sit about 150 to 300 px below the middle of his face wherever the framing puts it: y
  about 1320 to 1360 in a close selfie, 810 to 1200 when he sits back from the camera. When the creator sits back and
  the face is high in the frame, move the captions up under it (`captions.style.y_center` in the timeline) instead of
  leaving them at 1340, still clear of the face, the hands where they point and every picture.
- Check every frame yourself before showing a version; the creator should never be the one who spots a collision.

## Sound
- Delivery loudness: every version leaves at −14 LUFS integrated, at most −1 dBTP. `sfe.py render` does it itself
  (picture copied untouched); a quiet take (the mic far from the mouth) is raised by it, never handed over quiet.
  A render already within 1 LU of −14 (music supplied "as it is", say) is left alone.
- **Sound effects,** only when the creator asks or their preferences say so: subtle one-shots from the library in
  `assets/sfx` (`assets/sfx/SOUNDS.md` lists each one, what it is and when it fits): `pop.wav` when a picture or card
  appears, `tick.wav` on a list item, a shutter on a screenshot, a click on a button pressed in a screen recording,
  the coin or the register on money shown. Every file is at the same level, so the default `gain_db` of −24 keeps each
  one the same quiet step under the voice (`sfx` in the timeline, `editor/README.md`); two or three in a short video,
  never more than one every few seconds, on the frame the thing happens, never over a word's first syllable. No
  whooshes, swipes, risers or hits unless the creator asks for them or the video being copied uses them: things
  appear, they don't fly in. The creator's own sound files come first when they give some.
- **A sound the library doesn't have** (nothing in it fits, or the creator asks for one): make it with Earshot, under
  the same rules. `python3 editor/tools/make_sound.py find "paper rustle"` lists what it has, best first;
  `python3 editor/tools/make_sound.py "a soft paper rustle" ~/.thespis/editor/sfx/paper-rustle.flac` writes one at the
  library's level (`--sound ID` picks one from the list, `--seed 2` another take). Put the full path it prints in the
  timeline. Keep what you make in `~/.thespis/editor/sfx/` and look there before making another. The first time,
  Earshot isn't installed: ask the creator once whether to add it (a one-time download of about 350 MB), and on their
  yes run `python3 editor/tools/make_sound.py setup`.
- Music, when asked: one of the creator's own songs (their library in Thespis, or the song they name), never one you
  compose or synthesize, never one with lyrics under speech (check by transcribing the track in chunks), about 10 dB
  under the voice, no ducking under continuous speech, energetic only when asked. Never covering words. Not by default.
- The music never stops dead: fade it out over the last second or so, and check the final seconds by ear. When the
  creator names a moment for the drop (a button press, a reveal), the beat drop lands exactly on it (Jay, 21 Nov: "the
  sound cuts like on the last seconds… the beat drop has to be exactly when I press the button").

## Animation (only when asked)
- 60 fps for any motion. Minimal black and white, no glow, particles or gradients. Animate only where the motion
  explains what's being said; everything else is the face or a static picture.
- Plan it before building. Anything that looks cheap, flat or like an outline cartoon is rejected; a few polished
  visuals on key beats beat many plain ones. Motion is smooth (a soft blur-in, no hard pops).
- Lean: a handful on key beats, not one per line, and no dark background behind every one (Jay, 17 Nov: "you've done
  too much with the animations… make them leaner, without this dark background all the time").
