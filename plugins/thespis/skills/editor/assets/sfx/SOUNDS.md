# Sound effects

The editor's library of subtle sound effects. Every file is at the same level as `pop.wav` (a 400 ms loudness peak
of about −24 LUFS, peaks under −3 dBFS), so the timeline's default `gain_db` of −24 puts any of them the same quiet
step under the voice. Mono, 48 kHz. Use them only as `rules/TALKING-HEAD.md` says (`## Sound`).

| File | Length | What it is | When it fits |
|---|---|---|---|
| `pop.wav` | 0.14 s | a small soft pop | a picture or card appears (the default) |
| `tick.wav` | 0.05 s | a tiny tick | a list item appears (the default) |
| `pops/pop-soft.flac` | 0.23 s | a soft rounded pop | a picture or card appears |
| `pops/pop-bubble.flac` | 0.25 s | a bubble popping | a playful pop-in |
| `pops/pop-pluck.flac` | 0.23 s | a soft pop with a short plucked note | a highlight or a key number appearing |
| `pops/pop-boop.flac` | 0.18 s | a small rounded interface pop | a label or a small card |
| `pops/pop-blip.flac` | 0.09 s | a tiny pop | each word of a word-by-word reveal |
| `clicks/click-soft.flac` | 0.09 s | a clean bright click | a button pressed in a screen recording |
| `clicks/click-mouse.flac` | 0.37 s | a computer mouse click | a click shown on a computer screen |
| `clicks/tick-soft.flac` | 0.04 s | a tiny dry click | a list item, a checkbox ticked |
| `clicks/tap.flac` | 0.26 s | a soft tap with a faint note | a phone screen tapped |
| `clicks/toggle.flac` | 0.33 s | a small switch click | something switched on |
| `clicks/key.flac` | 0.28 s | one mechanical key | a single key or a word typed on screen |
| `clicks/typing.flac` | 1.44 s | soft typing | text being typed on screen |
| `camera-and-phone/shutter.flac` | 0.12 s | a quick camera shutter | a screenshot or a photo appears |
| `camera-and-phone/shutter-film.flac` | 0.46 s | a film camera's shutter | a photo, an older or film look |
| `camera-and-phone/phone-buzz.flac` | 1.63 s | a phone vibrating on a table | a message or notification arrives |
| `camera-and-phone/notification.flac` | 1.75 s | a gentle two-note call | a notification shown on screen |
| `money-and-wins/coin.flac` | 0.87 s | a coin dropped on a table | a small amount of money |
| `money-and-wins/cash-register.flac` | 1.91 s | an old cash register ringing up a sale | a payment or a sale shown |
| `money-and-wins/success.flac` | 1.84 s | three quick rising notes | a win, a goal reached |
| `money-and-wins/ding.flac` | 2.34 s | a reception desk bell | the right answer, a done moment |
| `transitions/whoosh-soft.flac` | 0.37 s | a soft short whoosh | into B-roll, a scene change |
| `transitions/whoosh-sweep.flac` | 0.41 s | a gentle swish of air | a soft change of picture |
| `transitions/whoosh-airy.flac` | 0.43 s | a wide breathy whoosh | a bigger change of scene |
| `transitions/swoosh-in.flac` | 0.30 s | a whoosh that rises and stops | something arriving on screen |
| `transitions/swoosh-out.flac` | 0.63 s | a whoosh that fades away | something leaving the screen |
| `transitions/whoosh-fast.flac` | 0.22 s | a fast crisp whoosh | a quick cut between shots |
| `build-ups/rise-breath.flac` | 1.50 s | a breath of air growing to a stop | just before a reveal |
| `build-ups/rise-reverse.flac` | 1.49 s | a reversed whoosh swelling up | just before a big line |
| `build-ups/rise-air.flac` | 2.48 s | a rush of air growing to a sharp cut | a longer build into a reveal |
| `hits/hit-title.flac` | 0.50 s | a low punchy hit in a burst of air | a title or a big number landing |
| `hits/boom-deep.flac` | 0.33 s | a deep heavy thud | a hard statement landing |
| `hits/thud.flac` | 0.23 s | a short heavy thud | something dropped, a full stop |
| `extras/record-scratch.flac` | 0.55 s | a needle dragged across vinyl | a joke's "wait, what" moment |
| `extras/glitch.flac` | 0.32 s | a short digital stutter | a glitch or tech moment |
| `extras/clock-tick.flac` | 0.13 s | one tick of a clock | time passing, a countdown |
| `extras/heartbeat.flac` | 1.00 s | one low heartbeat | tension, a nervous moment |
| `extras/page-turn.flac` | 0.93 s | a page turned | a book, notes, the next chapter |

Everything but `pop.wav` and `tick.wav` was made with Earshot (MIT, github.com/Leonxlnx/earshot): what it renders is
free for any use, commercial too, without credit, and its learned sounds come from public-domain (CC0) recordings.

For a sound that isn't here, `editor/tools/make_sound.py` makes one with Earshot at this same level (see
`rules/TALKING-HEAD.md`, `## Sound`); keep it in `~/.thespis/editor/sfx/`.
