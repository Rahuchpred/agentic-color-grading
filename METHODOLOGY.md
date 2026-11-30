# Methodology: copy any creator's look with Claude

How I got Claude to learn Gaku Lange's look from a YouTube tutorial, and how you can do the same with any creator. If you only want the Gaku look, use the [skill](gaku-look/SKILL.md) instead.

The idea is simple. An AI can't guess a look, but it can copy one if you give it context. The tutorial is the context, Claude does the work, and your eye makes the final call.

1. [Learn the tutorial](#1-learn-the-tutorial)
2. [Rebuild it in Resolve](#2-rebuild-it-in-resolve)
3. [Measure, compare and iterate](#3-measure-compare-and-iterate)
4. [Make it fast](#4-make-it-fast)
5. [Do it without DaVinci](#5-do-it-without-davinci)
6. [What didn't work](#what-didnt-work)

## Tools

| Tool | What for |
|---|---|
| [Claude Code](https://claude.com/claude-code) | The agent. Runs commands, writes scripts, uses the computer |
| Glasser | Paid data APIs from one key. I used it for the YouTube transcript. Any transcript provider (Apify etc.) works |
| `yt-dlp` | Downloads the tutorial in 4K, and Instagram reels |
| `ffmpeg` | Pulls frames, crops panels, makes contact sheets and exports |
| DaVinci Resolve (free) | Where the grade is built |
| Python with `numpy` and `Pillow` | Measuring stills |

## 1. Learn the tutorial

Pick a creator whose finished videos you love and a breakdown where they show their panels on screen.

**Transcript, for the why.** Ask Claude to get it through Glasser: it searches for "youtube transcript", shows the price, then runs it. The transcript explains each decision, like why HSV gain instead of saturation, or why the CST goes after the fine tuning.

**Video in 4K, for the numbers.** Small previews are useless, because you can't read 0.44 off a blurry thumbnail.

```bash
brew upgrade yt-dlp     # old versions get 403 errors
yt-dlp -f "bv*[height>=2160]+ba/b" --download-sections "*12:30-14:10" -o tutorial.mp4 "<youtube url>"
```

`--download-sections` grabs only the parts where the panels are on screen.

**Frames.** Find the shots with a contact sheet, then pull exact frames and crop each panel:

```bash
ffmpeg -i tutorial.mp4 -vf "fps=1,scale=360:-1,tile=6x3" sheet_%02d.png
ffmpeg -ss 13:05 -i tutorial.mp4 -frames:v 1 frame.png
```

Claude reads every value off the crops: wheels, curves, ColorSlice and effect settings.

**Catch the revisits.** Creators go back and change earlier nodes. Gaku returns to his Color node after Curves because the shadows went blue. A copy of only the first pass is wrong.

**Write the recipe:** every node, its values, and the reason. Use more than one video if the creator has them. For this look:

- [How to Make Your iPhone Footage look CINEMATIC](https://www.youtube.com/watch?v=spDBQzc8-88) gave the full node tree.
- [The SECRET to Vibrant Color Grading](https://www.youtube.com/watch?v=7imay44H3_Q) and [How to Shoot & Grade S-Log3 Properly](https://www.youtube.com/watch?v=0GBqqfMjPuQ) added rules: overexpose log +1.7 to +2 stops, keep the LUT gain low, and negative ColorSlice density makes colors lighter.
- His [Instagram reels](https://www.instagram.com/gakuyen/) were the target for the finished look (step 3).

## 2. Rebuild it in Resolve

Build real labeled nodes in the creator's order with the creator's exact method. Not one baked LUT, not a third-party PowerGrade.

**Free Resolve blocks external scripts,** so the Resolve MCP servers on GitHub (all built for Studio) don't connect. What works:

- **Scripts started from Resolve's own menu** (Workspace > Scripts) get the full API. Claude uses them to set LUTs and CDL, copy grades, export stills, build timelines, save projects and render.
- **Computer use** covers what the API can't reach: adding and labeling nodes, wheels, curves, ColorSlice and effect settings. The click-by-click notes are in the skill.

Save a copy of the project (`.drp`) before every experiment, like a commit, so any test can be undone in one step.

## 3. Measure, compare and iterate

Your footage isn't the creator's footage, so this is where the look becomes yours.

**Measure every change.** Export a still from Resolve and run:

```bash
python3 tools/measure_still.py before.png after.png
```

It prints brightness (median, 10th and 90th percentile), contrast, and the hue, saturation and brightness of land and water.

**Compare against the creator's finished work,** not just the tutorial. I downloaded Gaku's Instagram reels (`yt-dlp <reel url>`), pulled frames, and measured them the same way. This is what fixed my ocean shots:

| | Land hue | Land brightness | Look |
|---|---|---|---|
| Gaku's reel | 52 to 84 deg (yellow-green) | 0.45 to 0.68 | bright, clean |
| My shots before | 42 to 50 deg (orange-brown) | 0.26 to 0.40 | dark, cyan cast |
| After | 67 to 93 deg | 0.52 to 0.63 | matched |

**Then judge with your eye.** My notes and what fixed them:

| My note | Fix |
|---|---|
| "Feels pinky" | Dropped Tint and the Vintage LUT, switched to Daylight |
| "Not exactly his" | Replaced guessed values with values read off 4K frames |
| "Halation radius?" | It's the Blur palette with unlinked radii, not Glow |
| "Grass is plain" | A mid lift alone flattened it. Used contrast plus a smaller lift |
| "Too dark and bluish" | About +1 stop and a small warm-green shift, matched to his reel |
| "Blur too big" | Radial blur 0.31 down to 0.20 |

Also tested and rejected: removing his shadow pull (brighter but flatter, contrast 0.79 down to 0.67). If a change isn't measurably better, undo it.

**His tutorial vs my final values:**

| Node | Tutorial | Final |
|---|---|---|
| Exposure, Global | +0.44 | +0.65 |
| Color, Log shadow | 0.16 / -0.03 / -0.17 | 0.20 / -0.05 / -0.17 |
| LUT | creative LUT, low gain | Daylight, gain 1.0 |
| Radial blur | 0.31 | 0.20 |
| Per clip | | +0.9 stops, contrast 1.06, sat 1.22, warm-green shift |

Apple Log math used for per-clip matching: about 0.0855 per stop. In log, CDL offset is exposure. Contrast with offset compensation (`offset = stops * 0.0855 + 0.40 * (1 - slope)`) adds depth around a 0.40 pivot.

## 4. Make it fast

Computer use is slow for repeated work, so after the tree was built I moved everything else to scripts in [`resolve/`](resolve/):

- **`Claude_Bridge.lua`** is started once from Workspace > Scripts. It stays running inside Resolve and executes any Lua file Claude drops into a folder.
- **`rz`** is the client. `rz -e 'log(r:GetVersionString())'` returns in about 0.03 s. It also starts the bridge by itself, by pressing the menu item through macOS.
- **`fastgrade.py`** is one command for a whole shoot. It imports clips, copies the look from the reference clip, matches exposure per clip in a closed loop on real Resolve stills, renders ProRes 422 HQ masters, makes HEVC copies and opens a before/after sheet. Two clips took 13 seconds, import to finished files.

Setup:
1. Copy `resolve/` to `~/claude-grade/`.
2. Copy `Claude_Bridge.lua` to `~/Library/Application Support/Blackmagic Design/DaVinci Resolve/Fusion/Scripts/Utility/`.
3. Give your terminal Accessibility permission so `rz` can press the menu item.
4. Install `numpy` and `Pillow` for the Python you run it with.
5. Run `~/claude-grade/fastgrade.py <folder> --name "Shoot" --ref <name of the clip that has the look>` with the project open.

Tested from a clean install of this repo: two clips, import to finished files, in 18 seconds.

## 5. Do it without DaVinci

Once the look existed in Resolve, I had Claude rebuild it fully in code, by measuring Resolve instead of guessing:

1. **Color:** a synthetic Apple Log chart with 274,625 colors was rendered through the real grade (halation and blur off) and read back as an exact 65x65x65 color table.
2. **Halation:** flat test frames gave the glow curve per channel, and a single bright dot gave the glow width (Gaussian sigma 42 / 26 / 42 px at 4K for R / G / B). The composite is Screen.
3. **Radial blur:** a grid of dots showed it is a tangential spin blur around the center, and the arc length was measured against the radius.
4. **Correction:** a small 17x17x17 table learned from footage removes what's left, validated on clips it never saw.

The result is [`grade-app/`](grade-app/), a small local app with sliders and export. It matches Resolve within about 1/255 in color on average. It needed Resolve once, to learn from, and never again.

## What didn't work

- **Resolve MCP servers:** all need Studio, and external scripting returns nothing on free.
- **Exporting the PowerGrade as a file from a script** (`ExportStills` returns false on free). The look travels with `CopyGrades` inside a project, or as an exported `.drp`.
- **Glow instead of the Blur palette** for halation: wrong shape.
- **The Split Tone DCTL:** Studio only. A log wheel stand-in replaces it.
- **Background clicking when Resolve is on another desktop Space:** take full screen control for the click work, then hand the screen back.
