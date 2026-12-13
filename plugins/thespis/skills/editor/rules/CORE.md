# Core rules

## Priorities
- The current video's brief and the creator's messages > an approved format preset > these defaults > reference
  inspiration. The creator's niche, platforms and goals are in the brief.
- Music, animation, B-roll and zooms are per-video choices. Their absence in the talking-head default is not a ban.
  A vague "maybe music" is a request for a proposal, not a settled choice.
- Don't impose one style on every genre. For a new format, propose a short style brief and save it only after approval.

## Always
- **Speech integrity:** keep what the creator actually says. Remove only dead air, stumbles and duplicate takes (and,
  in a long unscripted take, the sentences the creator agreed to drop: `rules/TALKING-HEAD.md`). Every
  kept sentence stays complete with its meaning intact. Never rewrite, correct, replace or remove a unique line because
  it seems inaccurate: the line stays as spoken; the doubt goes in `status.md`, and in one
  short line to the creator only if it could embarrass them once posted.
- **Lines make sense:** never stitch one sentence together from fragments of different takes. Read the output
  transcript for meaning, not only for words.
- **Captions match the recorded speech** word for word, apart from the swear-word mask. The written script is reference
  only. Flag uncertain words instead of guessing.
- **Facts:** mention a doubtful claim to the creator in one short line; don't change the video or add corrective text unless asked.
  Screenshots are genuine and never imply support they don't give. Never invent posts, numbers, receipts or
  endorsements. Keep source URLs; blur private details that aren't the point.
- **Originals stay untouched.** Output uses the standard HDR→SDR conversion (`editor/config.json` tonemap). No extra
  grading, warming or darkening unless asked. Never claim unchanged colour after a conversion.
- **Protect** the face and eyes, caption readability and the platforms' buttons. Check the real frame, not a coordinate.
- **Natural voice.** Music never covers speech, and it's the creator's own songs. Pictures can come from anywhere
  online, whatever makes the moment land (the creator's call, 26 Nov); log each one's URL in `sources.json`.
- **Check every take before using it:** look at each chosen shot for anything the creator would reject (eyes off the
  lens when the moment needs eye contact, blur, a hand or object over the face, a fumbled gesture). Never swap in a
  replacement with the same flaw. If no take is clean, ask like a person instead of rendering: which
  line and where (like 0:09), and whether to re-film it or use the best one.
- Ask before installing software, using paid services or uploading anything. Never publish.
- **Files, never the creator's screen.** Never take over their screen, apps or browser (computer use, their Chrome):
  it looks amateur and it's slow. Everything you need is in files: the video's folder, their B-roll, pictures and music
  (`editor/tools/thespis.py find "a few words"` prints the ones that fit, described, with where each is) and those folders. Web pages: `cdp_shot.py`. A
  screenshot or screen recording only the creator can make (an app of theirs, their phone): ask for it, saying what
  it should show and how long (with Thespis, also as a line in the video's `requests.txt`), and use a fitting picture
  from their library meanwhile.
- **Plain words.** Every message, and every short line you write while you work, says what's happening to the video in
  words the creator uses ("Picking the best take of each line"), never the names of tools, commands, file formats or
  measurements (zsh, DTW, ffmpeg, JSON, LUFS, dBTP, checksums). A step that fails gets fixed quietly; mention only what
  changes their video. Keep every message to a TL;DR: at most three short sentences, and ask like a person when you
  need something (SKILL.md or CLAUDE.md, How you talk).

## How we work
1. Read the brief; inspect the clips and tools.
2. If the brief asks for a plan, propose it in at most five short lines (hook, takes, pictures, audio, one
   open question) and ask "Go?".
   Otherwise make version 1.
3. Build a reproducible timeline (`edit/timeline.json`). Render each version in a staging folder outside `output/`
   (a copy of the timeline in `work/stage/`, rendered with `--version vN`, the next free number), check it, then
   `sfe.py deliver work/stage/output/vN` moves it into `output/` (it refuses a version whose checks weren't run or
   failed on dead space or flashes). Thespis shows every file that lands in `output/` as a version and measures it once.
   Never move or edit a version's files by hand.
4. Check cuts, words, fonts, colours, audio, layout and playback yourself before showing anything. Write what
   was measured and what wasn't checked in `status.md`, not in the chat. Run `sfe.py qa` on every version first: **dead space and flashes must both
   pass.** Dead space lists every silent stretch of 0.12 s or more between two words, at a cut or inside a take (also
   in `dead-space.txt`): trim it the way `rules/TALKING-HEAD.md` (No dead space) says, and render again. Flashes lists
   any shot of one or two frames (the talking head between two B-roll clips or pictures): fix that switch and render
   again. A version that fails either is never shown; if a gap can't go without cutting into a word, say which one and
   why. qa exits 1, its first line `NOT READY:`, when a must-pass check (dead space, flashes, words, the face check)
   failed or wasn't measured: that version isn't shown either (only in a video nobody speaks in may dead space and
   words stay not measured). Then go through what qa lists under words (an extra word at a cut fails: listen and start the line on its
   first word), pace (stretches of only the face) and variety (B-roll used before), and fix what applies.
5. Keep `status.md` in the video's folder current (decisions, versions, what's left), so a new chat can carry on.

## Speed (the creator waits for every version)
Video 035 took two and a half hours for three versions: 13 full renders, 10 minutes waiting on speech recognition,
and new scripts written for the video. Keep it short:
- Start the transcription first and look at the clips while it runs (in Claude's cloud, one step at a time, in the
  foreground). Run one speech job at a time (two at once slow each other down).
- Use the kit's tools and don't write new ones for a video: `take_pieces.py`, `piece_words.py`, `utterances.py` (each
  hears every piece alone, in one run), `pointing.py` (where they point), `trim_joins.py` (dead space), `anim_lib.js`
  (drawn figures, books, a calendar), `sfe.py deliver`. Change a tool only when it can't do what this video needs.
- Get version 1 right instead of fast: before its first render, place a picture on every spot `pointing.py` lists,
  read the brief and the creator's preferences against the plan once more (labels, how many pictures, which B-roll),
  and check the frames of every picture and B-roll moment with `sfe.py frames`.
- Look at frames before rendering again; collect every fix the checks and your own look turn up, apply them all, then
  render once. A one-frame change or a picture's position doesn't need a test render first.

## Learning
- Save a preference the creator states for future videos in `~/.thespis/editor/PREFERENCES.md`, with its scope, an
  example and the date. A request about one video stays in that video's brief or status.
- Keep that file in two parts, so every chat reads little: `## Always` first, at most 30 short lines, one per
  preference for every video (like `- Music only when I ask (1 Dec)`); `## Details` below, with the examples,
  preferences for one kind of video or one platform and anything longer. Each chat reads only the first 40 lines and
  searches Details when it needs them. When Always passes 30 lines, merge lines that say the same thing or move the
  narrowest to Details; never drop one. A file without `## Always` yet: read it whole once and rewrite it in this
  shape, keeping everything.
- Replace a superseded preference instead of keeping contradictory ones. Never edit the skill's own files: updates
  replace them.
- In Claude's cloud the computer doesn't last: after saving, run `thespis.py prefs save --video` with the video's folder.
