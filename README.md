# Thespis editor

A free video editor for Claude. Give it your raw clips and it edits your short-form video (TikTok, Reels, YouTube
Shorts) like a human editor: it cuts every pause and stumble, picks your clean takes, adds captions, a hook title,
pictures and B-roll, and follows editing rules learned from 205 viral videos.

## What you need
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

Or copy the folder `plugins/thespis/skills/editor` into `~/.claude/skills/`. If you use the Thespis app, you
already have it: the app installs it with its editor.

## Use it
In any Claude Code chat, type `/editor` and drag your clips into the chat (or say which folder they're in). Then say
what you want: "edit this for TikTok", "cut this into three shorts", "just add captions". The first time, the editor
shows you how it works, checks your Mac and tells you what it needs: FFmpeg and whisper.cpp from Homebrew, and the
speech model (the Thespis app brings all three). It asks before installing anything.

It saves what you like (and don't) in `~/.thespis/editor/PREFERENCES.md`, so every video gets closer to your style.
Updates never touch that file.

## What it runs and connects to
Your video is edited on your Mac. Your clips are only read, never uploaded, moved or changed.
- It runs FFmpeg, whisper.cpp and its own Python tools (in this folder) on your clips, on your Mac.
- The first time, after you say yes, it downloads the speech model from Hugging Face
  (huggingface.co/ggerganov/whisper.cpp).
- Only if you turn on pictures made with your ChatGPT, it asks your own Codex app (signed in with your ChatGPT account)
  to draw them.
- When your video shows a post or a web page (a tweet, for example), it takes a picture of that page with Chrome on
  your Mac, in a fresh, empty profile, never your own.
- It writes only to your video folders, your finished-videos folder and `~/.thespis/editor/`.
- Once a day at most, it reads the editor's version number on GitHub to see whether a newer one is out (nothing about
  you or your videos is sent). To turn it off, put `"update_check": false` in `~/.thespis/editor/config.json`.
- When you approve a video, it tells Thespis one video was finished: a random number made on your Mac the first time,
  and the editor's version. Never your name, your email, your clips or anything about the video. To turn it off, put
  `"count": false` in `~/.thespis/editor/config.json`.

## Updates
The editor gets better as more videos are studied. Claude Code only updates plugins from Anthropic's own directory by
itself, so turn on updates for this one once:

1. In Claude Code, type `/plugin` and press Enter.
2. Open the **Marketplaces** tab and choose **thespis**.
3. Turn on **auto-update**.

Claude Code then checks for a new version a few minutes into each session, and it works from your next chat. To update
by hand instead, run `claude plugin update thespis@thespis` in Terminal (or `/plugin`, **Installed**, **thespis**,
**Update now**). Without either, the editor tells you when a new version is out. If you use the Thespis app, it keeps
the editor up to date for you.

## Licences
- The editor: free to use for editing your own videos, including videos you make money from. No copying, sharing,
  selling, or building other products from it: see `LICENSE.md`. © 2026 Jay Andreadis (Thespis).
- TikTok Sans font: SIL Open Font License 1.1 (`assets/fonts/tiktok-sans/OFL.txt`).
- FFmpeg and whisper.cpp are installed by you from Homebrew under their own licences; the speech model (OpenAI
  Whisper large-v3-turbo, converted by whisper.cpp) is MIT.
