# Output and caption defaults

A video's brief can override style choices.

- **Captions and titles:** TikTok Sans 36pt Medium (`assets/fonts/tiktok-sans`, TikTok's open font, SIL OFL 1.1), white
  with a black outline whose corners are rounded, drawn by libass (`editor/config.json` `style: capcut`, `fonts`).
  Hand-built title images use the same font in SVG with `stroke-linejoin: round`. No silent font substitution. No boxes
  or caption animation.
- **Caption chunks:** usually 2–3 words, at most 3 words / 20 characters (`editor/config.json` `caption_style`). A
  caption starts about 0.04 s before its first word. Check readability and timing on the real frame.
- **Numbers on screen** in full and easy to read: titles, cards and labels say "$11,500", "100,000 views", "3 days", not
  "11.5K", "100k" or "three days". Captions write numbers as digits too ("$11,500" for "eleven thousand five
  hundred"), but keep the creator's own short form when that's what they said ("eleven point five K" → "11.5K").
- **Swear-word masks (captions only):** fuck → f\*ck; fucking → f\*cking; fucked → f\*cked; shit → sh\*t; bitch → b\*tch;
  ass → a\*s. The audio is never beeped, muted or changed unless asked; the raw transcript stays as spoken.
- **Safe zone:** nothing above y 320 or important below y 1536; 120–140 px clear on the right in the lower half
  (`editor/config.json` `layout`).
- **Output:** 1080×1920, 30 fps, H.264 SDR BT.709, AAC. HDR sources (iPhone HLG, PQ) go through the standard ffmpeg route
  (zscale to linear light at npl=100, Hable, BT.709). If the conversion isn't possible, say so rather than mislabel HDR as
  SDR. Verify the file's metadata.
- **Fit:** the creator's own talking footage fills 9:16 (scaled and centre-cropped; flag clipped content and propose a
  reframe). Horizontal B-roll is shown whole, with bars above and below (`"fit": "contain"`, the default for a
  horizontal B-roll clip), never zoomed in to fill the frame (Jay, 035: "too zoomed in").
