# Thespis editor

A free video editor for Claude. Give it your raw clips and it edits your short-form video (TikTok, Reels, YouTube
Shorts) like a human editor: it cuts every pause and stumble, picks your clean takes, adds captions, a hook title,
pictures and B-roll, and follows editing rules learned from 182 viral videos.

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

## Updates
The editing rules get better as more videos are studied. In Claude Code: `/plugin marketplace update thespis`.

## Licences
- The editor: free to use for editing your own videos, including videos you make money from. No copying, sharing,
  selling, or building other products from it: see `LICENSE.md`. © 2026 Jay Andreadis (Thespis).
- TikTok Sans font: SIL Open Font License 1.1 (`assets/fonts/tiktok-sans/OFL.txt`).
- FFmpeg and whisper.cpp are installed by you from Homebrew under their own licences; the speech model (OpenAI
  Whisper large-v3-turbo, converted by whisper.cpp) is MIT.
