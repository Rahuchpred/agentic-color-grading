# Agentic Color Grading

Agentic color grading with Claude Code and DaVinci Resolve. An AI agent learns a creator's color grade from a YouTube tutorial and rebuilds it as real nodes on your footage. Comes with Gaku Lange's cinematic iPhone look, plus a version that runs fully in code.

<p align="center">
  <img src="assets/c010.gif" alt="iPhone Apple Log footage on the left, the graded version on the right" width="720">
</p>

<p align="center">
  <i>iPhone Apple Log on the left, graded by Claude on the right.</i>
</p>

## Ways to use it

- **[Ask Claude](#quickstart).** Install the skill and say "grade my clips in the Gaku style". Claude builds real, editable nodes (not a LUT or a filter) in free DaVinci, adjusts every clip and exports.
- **[Grade a whole shoot at once](resolve/).** One command imports, grades, matches and exports a folder of clips. Two clips took 13 seconds.
- **[Do it by hand](gaku-look/SKILL.md).** The skill is readable on its own, with every value and where to click in DaVinci.
- **[Skip DaVinci](grade-app/).** A small local app applies the same look in code, with sliders and 4K export.
- **[Copy a different creator](METHODOLOGY.md).** How the look was learned from a YouTube tutorial and tuned against Instagram reels, so you can do the same with anyone.

## Quickstart

> [!WARNING]
> **The LUT is not included.** Node 07 uses the Daylight LUT from Gaku Lange's LUT pack, which I bought from his own store. It's a paid product, so I can't share it. If you want the full look in DaVinci, buy the pack from Gaku. Without it, Claude leaves node 07 empty, and your result will look noticeably different from the images above.
>
> The [code version](grade-app/) is different: it was measured from my finished DaVinci grade, so it reproduces the full look without the LUT file.

You need DaVinci Resolve (free is fine), [Claude Code](https://claude.com/claude-code) and footage shot in log.

> [!NOTE]
> **Built on iPhone Apple Log.** Other cameras work too. Claude checks your footage first and sets the color space transform for your camera (Sony, Canon, DJI and others), then treats the iPhone numbers as a starting point. Footage that isn't log (normal video, HDR) gets a weaker result. For a grade fully tuned to your camera, bring a tutorial made for it and follow the [methodology](METHODOLOGY.md).

Install the skill:

```bash
git clone https://github.com/Rahuchpred/agentic-color-grading.git
cp -R agentic-color-grading/gaku-look ~/.claude/skills/
```

Open your clips in DaVinci, then tell Claude:

```
Grade my clips in the Gaku style.
```

Claude builds the 10 nodes once with computer use, copies them to every clip, adjusts each one and exports ProRes 422 HQ masters.

If you'd rather not give Claude your screen, follow [`gaku-look/SKILL.md`](gaku-look/SKILL.md) yourself, or use the [grade app](grade-app/).

## Before and after

| Straight from the iPhone | Graded in DaVinci by Claude |
|---|---|
| ![Flat Apple Log frame](assets/c010-log.jpg) | ![Graded frame](assets/c010-davinci.jpg) |

The same grade in DaVinci and fully in code:

![DaVinci grade next to the code-only grade](assets/c010-davinci-vs-code.jpg)

## What's in this repo

| | |
|---|---|
| [`gaku-look/`](gaku-look/) | The Claude skill: exact settings, clicks, per-clip rules and export |
| [`METHODOLOGY.md`](METHODOLOGY.md) | How to copy any creator's look, and how this one was built |
| [`resolve/`](resolve/) | Fast mode: lets Claude control DaVinci directly and grade a folder in one command |
| [`grade-app/`](grade-app/) | The same look in code, with a local app |
| [`tools/`](tools/) | `measure_still.py`, for measuring brightness, contrast and color in a still |

## Credit

This look belongs to **Gaku Lange**. All the credit for it goes to him. This repo is only how Claude learned it from his videos, so go watch them and follow him.

- Instagram: [@gakuyen](https://www.instagram.com/gakuyen/)
- YouTube: [@GakuLange](https://www.youtube.com/@GakuLange)

The tutorials Claude learned from:

- [How to Make Your iPhone Footage look CINEMATIC](https://www.youtube.com/watch?v=spDBQzc8-88), the main tutorial and the node tree
- [The SECRET to Vibrant Color Grading](https://www.youtube.com/watch?v=7imay44H3_Q)
- [How to Shoot & Grade S-Log3 Properly](https://www.youtube.com/watch?v=0GBqqfMjPuQ)
