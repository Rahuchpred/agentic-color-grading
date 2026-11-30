# Caveats

What the skill does well, where it stops, and what the methodology is for. Everything here comes from testing, not guessing.

## What the skill can do

- **Apply the exact grade.** The two grade files hold all 10 nodes. In a brand new DaVinci project they reproduce my renders within 2/255, which is the same picture.
- **Work on free DaVinci Resolve.** By script, or by importing the file into the gallery by hand. Both were tested.
- **Get a new clip close on its own.** A fresh Claude with only the skill graded five clips with no help. Four landed within 8 to 15/255 of my own renders.

## Where it stops

- **Per-clip adjustment is judgment.** Every clip needs its exposure set, and that is a call, not a formula. Expect to say "a bit brighter" or "less green" once or twice. My own clips took several rounds.
- **Choosing land or water can go wrong.** In the blind test, Claude picked the land file for a lighthouse shot with open ocean behind it, and the water came out green (27/255 off). The rule is clearer now, but that fix has not been retested blind.
- **It is built for iPhone Apple Log.** The color space transform in the grade expects iPhone footage. Other cameras need that node changed, and that path is untested.
- **It needs log footage.** Normal video, HDR and Rec.709 clips get a weaker result.
- **The Daylight LUT is not included.** It is a paid LUT from Gaku Lange's store. Without it the grade still applies, but the picture is about 16/255 off: less green, less rich.
- **Two nodes can't be changed by script.** The radial blur and ColorSlice only change in DaVinci's UI. If the edge blur looks too strong on a clip, lower it by hand.
- **Hazy clips stay a little milky.** The first node's exposure and contrast can't add depth that isn't in the shot.
- **One scripting pattern crashes DaVinci.** Reusing a node-graph handle after applying a grade file. The skill shows the safe way. Save your project first anyway.
- **It is one look.** Gaku Lange's, tuned on a coast shoot in daylight. Night, indoor and city footage will need more adjusting.

## What the methodology is for

The skill is a finished result. The [methodology](METHODOLOGY.md) is how to get your own.

- Use the **skill** if you want this look on iPhone footage and are fine nudging each clip.
- Use the **methodology** if you want a different creator's look, shoot on another camera, or the skill's result isn't right for your footage. It shows how to have an agent learn a grade from a tutorial, rebuild it, and tune it against the creator's finished work.

A prompt is never perfect. The method is what carries over.

## What was tested

| Test | Result |
|---|---|
| Grade files applied by script in a new project, five clips | Within 2/255 on the clips they came from |
| Grade file imported by hand through the gallery | Works, all 10 nodes |
| Fresh Claude with only the skill, five clips | No crash. Four clips within 8 to 15/255, one wrong file choice |
| No Daylight LUT | Applies, about 16/255 off |
| `fastgrade.py` from a clean install of this repo | Works, 18 seconds for two clips |
| Code-only grade app | Renders the look without DaVinci |
| Cameras other than iPhone | Not tested |
