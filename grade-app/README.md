# Grade app (no DaVinci)

A small local app that applies the Gaku look fully in code. Pick a clip, move a few sliders, export. No DaVinci and no computer use.

## Start

1. Install Python 3 with `numpy`, and `ffmpeg` (`brew install ffmpeg`).
2. Put your Apple Log `.mov` clips in `~/Downloads/iphone`, or set `GRADE_SRC` to another folder.
3. Double-click `Start Grade.command`. It opens http://localhost:8765.

## Use

- **Clips** (left): every `.mov` in the source folder.
- **Sliders** (right): Look strength, Exposure, Contrast, Highlights, Shadows, Temperature, Tint, Saturation, Edge blur. Double-click a slider to reset it. Settings are remembered per clip.
- **Start with Exposure:** the shared look has no per-clip adjustment, so most clips need about +0.5 to +1 stop. Then fine-tune Temperature and Saturation.
- **Before / After:** press `C`. **Play:** Space.
- **Export:** 4K ProRes 422 HQ, Rec.709 tagged, into `~/Desktop/Graded` (change it with `GRADE_OUT`).

## What's in `model/`

All of it was measured from DaVinci renders, not guessed:

- `SHARED.npy`: the look as an exact 65x65x65 color table (nodes 01 to 07 and 10), learned by rendering a 274,625-color Apple Log chart through the real DaVinci grade.
- `halation_model.json`: the glow curve per channel and its width (Gaussian sigma 42 / 26 / 42 px at 4K for R / G / B), composited with Screen.
- `spin_model.json`: the radial blur, measured as a tangential spin around the center. `C009` is strength 0.20 (the default), `C012` is 0.31.
- `corr17.npy`: a small learned correction for what's left.
- `clips.json`: optional per-clip blur and framing overrides. Empty by default.

Against DaVinci's own render, the export is within about 1/255 in color on average.

How the model was built is in [`METHODOLOGY.md`](../METHODOLOGY.md#5-do-it-without-davinci).
