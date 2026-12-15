# Thespis editor

A free video editor for ChatGPT and Claude. Give it your raw clips and it edits your short-form video (TikTok, Reels, YouTube
Shorts) like a human editor: it cuts every pause and stumble, picks your clean takes, adds captions, a hook title,
pictures and B-roll, and follows editing rules learned from 205 viral videos.

## Edit from an iPhone

Open the [mobile editing guide](https://getthespis.com/guide) and choose ChatGPT (Codex Cloud) or Claude (Code).
Use your own account with cloud access. Plan limits apply. The tools run in the cloud on selected footage.
You can use the free editor while waiting for Thespis. With the app, start in Edit and review versions there.

## Optional desktop setup for existing Claude users
- A Mac (Apple silicon recommended).
- A paid Claude plan, and Claude Code: the Code tab in the Claude app, or Claude Code in Terminal.
- About 1.6 GB free for the speech model, downloaded on first use after you say yes.

## Install
In Claude Code (the Code tab in the Claude app, or Terminal), run these two commands one at a time, pressing Enter
after each:

```
/plugin marketplace add iasonasandreadis/thespis-editor
/plugin install thespis@thespis
```

Or copy the folder `plugins/thespis/skills/editor` into `~/.claude/skills/` (a copy doesn't update itself: see
Updates). If you use the Thespis Mac app, you already have it: the app installs it with its editor.

## Use it
In any Claude Code chat, type `/editor` and drag your clips into the chat (or say which folder they're in). Then say
what you want: "edit this for TikTok", "cut this into three shorts", "just add captions". The first time, the editor
shows you how it works, checks your Mac and tells you what it needs: FFmpeg and whisper.cpp from Homebrew, and the
speech model (the Thespis Mac app brings all three). It asks before installing anything.

It saves what you like (and don't) in `~/.thespis/editor/PREFERENCES.md`, so every video gets closer to your style.
Updates never touch that file.

## What it runs and connects to
Your video is edited on your Mac. Your clips are only read, never uploaded, moved or changed.
- Only for a video you started on the Thespis website or iPhone app: it downloads that video's brief and the clips,
  pictures and song you added there (and the ones it picks from your library), and uploads a small copy of each
  version so you can watch it there. It also reads your notes, and tells Thespis what it needs from you and which
  version you approved. More: getthespis.com/privacy.
- In a chat with no video from Thespis, it may ask Thespis for a short code (nothing about you or your video is sent).
  Only after you approve that code in the Thespis iPhone app does the chat work like a video started there.
- It runs FFmpeg, whisper.cpp and its own Python tools (in this folder) on your clips, on your Mac.
- The first time, after you say yes, it downloads the speech model from Hugging Face
  (huggingface.co/ggerganov/whisper.cpp).
- Only if you turn on pictures made with your ChatGPT, it asks your own Codex app (signed in with your ChatGPT account)
  to draw them.
- When your video shows a post or a web page (a tweet, for example), it takes a picture of that page with Chrome on
  your Mac, in a fresh, empty profile, never your own.
- It writes only to your video folders, your finished-videos folder and `~/.thespis/editor/`, and, installed with the
  two commands above, once, the setting that turns on its own updates (below).
- Once a day at most, it reads the editor's version number on GitHub to see whether a newer one is out (nothing about
  you or your videos is sent). To turn it off, put `"update_check": false` in `~/.thespis/editor/config.json`.
- When you approve a video, it tells Thespis one video was finished: a random number made on your Mac the first time,
  the editor's version, how many versions the video took, how many minutes since its folder was made, and where it
  started (the Thespis website or iPhone app, the Thespis Mac app, or the editor on its own). Never your name, your
  email, your clips or anything else about the video. To turn it off, put `"count": false` in
  `~/.thespis/editor/config.json`.
- Only when something went wrong on a video, it may write a few short lines on where it let you down (never your
  script, names or what's in the video) and ask whether to send them to Thespis. Only on your yes, it sends them with
  the same random number and the editor's version. For a video you started on the Thespis website or iPhone app, it
  also says which video it was: when you have Share usage on in Thespis's Settings, the note is kept with your Thespis
  account and that video's number.

## Updates
Installed with the two commands above, the editor updates itself, so you get what it learns as more videos are
studied. Claude Code only updates plugins from Anthropic's own directory by itself, so the first time it runs, the
editor turns on Claude Code's auto-update for this one and tells you: it adds `"autoUpdate": true` to the `thespis` entry under `extraKnownMarketplaces` in
`~/.claude/settings.json`, and changes nothing else in that file. Claude Code then checks for a new version when it
starts, and it works from your next chat.

To update by hand, run `claude plugin update thespis@thespis` in Terminal (or `/plugin`, **Installed**,
**thespis**, **Update now**). To keep updates off, set that `"autoUpdate"` to `false` (the editor leaves it as you
set it); it then tells you when a new version is out instead. `"update_check": false` in `~/.thespis/editor/config.json`
turns off both. If you use the Thespis Mac app, it keeps the editor up to date for you.

If you copied the folder instead, it doesn't update itself and doesn't tell you about new versions: copy the new folder
over it, or install it with the two commands above.

## Licences
- The editor: free to use for editing your own videos, including videos you make money from. No copying, sharing,
  selling, or building other products from it: see `LICENSE.md`. © 2026 Jay Andreadis (Thespis).
- TikTok Sans font: SIL Open Font License 1.1 (`assets/fonts/tiktok-sans/OFL.txt`).
- FFmpeg and whisper.cpp are installed by you from Homebrew under their own licences; the speech model (OpenAI
  Whisper large-v3-turbo, converted by whisper.cpp) is MIT.
