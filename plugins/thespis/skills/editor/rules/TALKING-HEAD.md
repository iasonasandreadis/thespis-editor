# Default style: talking head

The video's brief can override any visual or audio default here.

## Look
- Face and voice from frame zero. A static hook title over the footage, at most two short lines. No black title screen,
  animation or B-roll during the hook.
- **Title and proof up front:** the hook title states the promise, and the proof comes within the first few seconds,
  on the line that makes the claim: the creator's own screenshot, number or result (the hits measured on 28 Nov all do
  this). Only real proof (`rules/CORE.md`, Facts). When the video makes a claim and the clips and pictures hold no proof
  of it, ask for it once in your notes, and render without it meanwhile.
- **Calm by default:** one main shot of the creator, one picture at a time shown plainly, quiet captions. No collages,
  meme stacks, charts or effects around the face, no zoom or shake for its own sake. More pictures don't make a better
  video: one creator's measured hits (1.5M to 3.8M views) changed picture only every 16 to 30 s, and his busy edits did
  far worse.
- **Contents card** for a list or levels video (several numbered items, steps or levels): the list with each item's
  time, on screen for the first 3 to 4 s ("100 views – 0:08", "1,000 views – 0:25", …), as a `cards` entry in the
  timeline (`editor/README.md`), left-aligned, inside the safe zone, never touching the hook title or the face. The
  times are the real output times of each item's first word, checked after the final cut. Only for those formats.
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

## Long, unscripted takes: cut words, not just air
- When there's no script and the talk runs long (a ramble, a story told off the cuff), or the creator asks for a
  length: propose a tighter cut before building it. Aim for about 60 seconds unless they say otherwise. List every
  sentence you'd drop with a few words on why (a tangent, a repeat, a line only there to sound smart), and wait for
  their OK. They can bring any of them back. Every kept sentence stays whole (`rules/CORE.md`, Speech integrity).
- With a script, the script decides what's in; drop nothing without asking.

## No dead space, natural flow
The rule (Jay, 2026-11-28): **no dead space between takes, and the creator's natural flow inside one.** It has to
sound like a conversation. In his words: "if I'm doing different takes, you have to remove all the dead space between
them. But if I'm talking in a phrase and having a flow, and maybe between some words I have some dead space but it's in
the flow of the same phrase, you can keep the dead space but that's a couple of milliseconds, don't overdo it."
- **Between takes** (every cut where another take starts, or where words, a false start or a long silence were taken
  out): no dead space at all. The two words meet at their edges.
- **Inside one take** (a phrase said in one go): keep the rhythm. Short pauses between words stay exactly as said (up
  to about 0.18 s); a longer one (a hesitation, a pause to think) is shortened to about 0.12 s, never removed. Cutting
  every little pause makes him sound chopped (the 032 lesson). Breaths go, whole (never half a breath). Proven viral
  talking heads do the same: measured on three with 1.5M to 3.8M views (28 Nov, the same measure as Thespis), pauses
  inside a take were mostly 0.08 s and nine in ten under about 0.2 s, with none left at the cuts.
- **Pace follows tone:** after a serious or emotional line, its natural pause inside the take stays, up to about
  0.22 s (not shortened to 0.12 s), and it gets no jump cut in the middle. After a punchline, cut hard: the next line
  starts right on the joke's last sound, even when it's the same take. Between takes, still no dead space.
- **Cut exactly at the words**, never into them. Every cut sits at the word's real edge, read on both the broadband and
  the 3.5 kHz envelope: keep each word's whole onset, final fricative or release (s, sh, f, th, t, k) and decay. Keep
  pauses that sit inside a word or before a stop consonant (b/d/g/p/t/k closures). At a cut between takes, remove
  everything else between the words, breaths and clicks included.
- Too tight cuts swallow sounds ("followers" losing its s, "Okay" losing its O, "studying" heard as "thudding"); a cut
  between takes left loose keeps 0.12–0.20 s that reads as dead space. The sweet spot is the word edge.
- **Long vowel tails:** a sentence-final open vowel ("slow", "know") can trail off for 0.1–0.2 s at −30 to −55 dB.
  End the cut once the tail is about 25 dB under the word (about −40 dB), not at the room floor.
- A short low click 30–80 ms before a line's first word (a lip smack, about −40 dB, no voice) goes too, after checking
  the word itself starts after it. Never drop a sound burst right before a line without checking it isn't the word's
  first sound.
- **Recipe:** line-level timeline → `editor/tools/widen_edges.py` → `editor/tools/flow_cut.py --preset natural` →
  `editor/tools/release_fix.py` → check edges with `editor/tools/edge_audit.py`. Then word times from the kept pieces
  (`editor/tools/piece_words.py`) and captions (`editor/tools/handcaps.py`). The natural preset cuts the joins between
  takes like `tight` and keeps each take's own pauses (marked `pause_ok`, so the checks hold only the joins to zero). A
  timeline cut too tight before is cut again from its lines (flow_cut reads them from the timeline's history).
- **The last word of the video:** speech recognition invents final words on short fragments, so never trust it for the
  final out-point. Read the 20 ms envelope for 0.6 s after every out-point; a burst above about −45 dB is speech until
  proven otherwise. The video ends once the last word has decayed to the room floor plus 30–50 ms.
- `sfe.py qa` measures every version the way Thespis does (the voice alone, silence = 25 dB under the voice): at a
  cut between takes every gap from 0.06 s counts, inside a take only a pause of 0.25 s or more (the cuts come from
  `render_meta.json`: a piece marked `pause_ok` continues its take). It writes them to `dead-space.txt` next to the
  render. Fix each the way it says before showing the version. Thespis measures it again when it lands. Soft word sounds
  (an f, h or t release, a glottal stop between words) belong to the words and stay.
- Copying a one-take original with separate takes: don't recreate its pauses; keep only pauses the creator actually
  made inside a take where they help the line, and ask first.

## Pictures, plainly
- Every picture, screenshot, X post or photo goes on as it is, in the highest quality there is: no rounded corners,
  shadows, borders, outlines, cards behind it, glow, highlights or re-typesetting unless the creator asks.
- Show as much of the original as possible; crop only what makes it unreadable at its size (a status bar, empty
  margins) and say so. Use the original file at native resolution, only scaled down; if the only copy is small or
  blurry, say so instead of upscaling it.
- As large as fits inside the safe zone, eyes and captions clear, centred above the head by default.
- **Find the picture yourself:** when a line names something viewers could see (a person, a product, an app, a place,
  a headline, a result) and the creator gave no picture, search the web for a real one, the official source first, in
  the best quality there is, and log its URL in `sources.json`. Ask only when nothing real fits.
- Sources viewers recognise: X posts, official pages, well-known outlets, the creator's own screens. Never a blurry
  crop of a phone filming a screen: ask for a real screenshot instead.
- X posts: capture with `editor/tools/cdp_shot.py` (a fresh, empty Chrome profile; never the creator's own), dark by
  default; keep the post whole and verbatim, with its URL recorded.
- "This is my X" → show X's real content (the work itself), not just its header.
- **Pointing:** when the creator points while naming things ("this one's dead… while this one…"), put each picture
  small (about 370 px wide) on the side they point to, side by side while they talk about them. Don't cut away to full
  screen. Find the side from the frames at the word. Keep them below the chin, above the captions (at least 16 px) and
  left of x 950 (the like and comment buttons).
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
- Everything the creator points at or names gets its picture there: scan the whole cut for pointing gestures, not only
  the brief's notes. For an app on this Mac, take a native window screenshot (`screencapture -x -o -l<window id>`).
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
- Check every frame yourself before showing a version; the creator should never be the one who spots a collision.

## Sound
- Delivery loudness: every version leaves at −14 LUFS integrated, at most −1 dBTP. `sfe.py render` does it itself
  (picture copied untouched); a quiet take (the mic far from the mouth) is raised by it, never handed over quiet.
  A render already within 1 LU of −14 (music supplied "as it is", say) is left alone.
- **Sound effects,** only when the creator asks or their preferences say so: subtle one-shots from `assets/sfx`
  (`pop.wav` when a picture or card appears, `tick.wav` on a list item), about 24 dB under the voice (`sfx` in the
  timeline, `editor/README.md`), two or three in a short video, never more than one every few seconds. No whooshes,
  swipes or risers: things appear, they don't fly in. The creator's own sound files come first when they give some.
- Music, when asked: one of the creator's own songs (their library in Thespis, or the song they name), never one with
  lyrics under speech (check by transcribing the track in chunks), about 10 dB under the voice, no ducking under
  continuous speech, energetic only when asked. Never covering words. Not by default.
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
