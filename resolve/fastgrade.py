#!/usr/bin/env python3
"""fastgrade: grade and export a folder of Apple Log clips in DaVinci Resolve in one command.

  fastgrade.py <folder or clips...> [--name NAME] [--out DIR] [--ref C009]
               [--stops N] [--p90 0.78] [--no-render] [--no-hevc]

What it does, with no clicks (needs Claude_Bridge running in Resolve, see rz):
  1. imports the clips into a new timeline and copies the saved 10-node look from the reference clip
  2. matches exposure per clip in a closed loop on real Resolve stills (highlights to --p90)
  3. renders ProRes 422 HQ masters, one file per clip
  4. makes 10-bit HEVC upload copies and a before/after contact sheet
"""
import argparse, glob, os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import importlib.machinery, importlib.util
_l = importlib.machinery.SourceFileLoader("rz", os.path.join(HERE, "rz"))
rz = importlib.util.module_from_spec(importlib.util.spec_from_loader("rz", _l)); _l.exec_module(rz)

SLOPE, POWER, SAT = 1.06, 0.95, 1.22          # the look's per-clip defaults (keeps depth when lifting)
TINT = (0.008, 0.005, -0.012)                 # warm-green bias that removes the cyan cast
STOP = 0.0855                                 # Apple Log code values per stop

def q(s): return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'
def lua(code, **kw):
    out = rz.run(code)
    if "error:" in out: sys.exit("Resolve job failed:\n" + out)
    return out
def short(path):
    stem = os.path.splitext(os.path.basename(path))[0]
    m = re.search(r"C\d{3}$", stem)
    return m.group(0) if m else stem
def cdl(stops):
    base = stops * STOP + 0.40 * (1 - SLOPE)
    off = " ".join("%.5f" % (base + t) for t in TINT)
    return '{NodeIndex="1", Slope="%s", Offset="%s", Power="%s", Saturation="%s"}' % (
        " ".join(["%.3f" % SLOPE] * 3), off, " ".join(["%.3f" % POWER] * 3), "%.3f" % SAT)
def stats(png):
    a = np.asarray(Image.open(png).convert("RGB").resize((480, 270)), dtype=float) / 255
    y = a @ [0.2126, 0.7152, 0.0722]
    return float(np.percentile(y, 90)), float(np.median(y))

HELPERS = r'''
local p = r:GetProjectManager():GetCurrentProject()
local function tl_named(n) for i = 1, p:GetTimelineCount() do local t = p:GetTimelineByIndex(i); if t:GetName() == n then return t end end end
local function tc(t, f) local fr = math.floor(tonumber(t:GetSetting("timelineFrameRate")) + 0.5)
  return string.format("%02d:%02d:%02d:%02d", math.floor(f/(3600*fr)), math.floor(f/(60*fr))%60, math.floor(f/fr)%60, f%fr) end
'''

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src", nargs="+"); ap.add_argument("--name"); ap.add_argument("--out")
    ap.add_argument("--ref", default="C009"); ap.add_argument("--stops", type=float)
    ap.add_argument("--p90", type=float, default=0.78); ap.add_argument("--medmax", type=float, default=0.56)
    ap.add_argument("--no-render", action="store_true"); ap.add_argument("--no-hevc", action="store_true")
    a = ap.parse_args()
    clips = []
    for s in a.src:
        s = os.path.expanduser(s)
        clips += sorted(glob.glob(os.path.join(s, "*.mov")) + glob.glob(os.path.join(s, "*.MOV")) + glob.glob(os.path.join(s, "*.mp4"))) if os.path.isdir(s) else [os.path.abspath(s)]
    if not clips: sys.exit("no clips found")
    name = a.name or "Fast " + time.strftime("%m-%d %H%M%S")
    out = os.path.expanduser(a.out or "~/Desktop/Graded/" + name)
    work = os.path.join(out, "_work"); masters = os.path.join(out, "Masters ProRes 422 HQ")
    os.makedirs(work, exist_ok=True); os.makedirs(masters, exist_ok=True)
    T0 = time.time(); lap = [T0]
    def done(label):
        print("  %-34s %5.1fs" % (label, time.time() - lap[0])); lap[0] = time.time()

    # raw "before" frames, extracted in parallel while Resolve works
    pool = ThreadPoolExecutor(8)
    def before(c):
        d = float(subprocess.check_output(["ffprobe", "-v", "0", "-show_entries", "format=duration", "-of", "csv=p=0", c]))
        subprocess.run(["ffmpeg", "-v", "0", "-y", "-ss", "%.3f" % (d / 2), "-i", c, "-frames:v", "1", "-vf", "scale=480:-2", os.path.join(work, short(c) + "_before.png")])
    befores = [pool.submit(before, c) for c in clips]

    # 1. import, timeline, look
    lua(HELPERS + '''
local mp = p:GetMediaPool()
local ref; for i = 1, p:GetTimelineCount() do for _, it in ipairs(p:GetTimelineByIndex(i):GetItemListInTrack("video", 1) or {}) do
  if not ref and it:GetName():find(%s, 1, true) and it:GetNodeGraph():GetNumNodes() >= 10 then ref = it end end end
if not ref then error("reference clip with the look not found") end
local imp = mp:ImportMedia({%s}); if not imp or #imp == 0 then error("import failed") end
local t = mp:CreateTimelineFromClips(%s, imp); if not t then error("timeline failed") end
p:SetCurrentTimeline(t); r:OpenPage("color")
if not ref:CopyGrades(t:GetItemListInTrack("video", 1)) then error("CopyGrades failed") end
''' % (q(a.ref), ", ".join(q(c) for c in clips), q(name)))
    done("import + timeline + look (%d clips)" % len(clips))

    # 2. closed-loop exposure on real stills
    stops = {short(c): (a.stops if a.stops is not None else 0.6) for c in clips}
    hist = {k: [] for k in stops}
    def probe(tag):
        tab = ", ".join('[%s]=%s' % (q(k), cdl(v)) for k, v in stops.items())
        lua(HELPERS + '''
local t = tl_named(%s); p:SetCurrentTimeline(t); r:OpenPage("color")
local C = {%s}
for _, it in ipairs(t:GetItemListInTrack("video", 1)) do
  local k = it:GetName():match("(C%%d%%d%%d)%%.%%w+$") or it:GetName():gsub("%%.%%w+$", "")
  if C[k] then
    if not it:SetCDL(C[k]) then error("SetCDL failed " .. k) end
    t:SetCurrentTimecode(tc(t, math.floor((it:GetStart() + it:GetEnd()) / 2))); bmd.wait(0.25)
    if not p:ExportCurrentFrameAsStill(%s .. k .. "_%s.png") then error("still failed " .. k) end
  end
end''' % (q(name), tab, q(work + "/"), tag))
        res = {}
        for k in stops:
            res[k] = stats(os.path.join(work, "%s_%s.png" % (k, tag))); hist[k].append((stops[k], res[k][0]))
        return res
    def score(k, r_):   # 1.0 = on target; whichever limit binds first (highlights or mids)
        return max(r_[k][0] / a.p90, r_[k][1] / a.medmax)
    res = probe("i0"); done("stills pass 1")
    for k in stops: hist[k][-1] = (stops[k], score(k, res))
    if a.stops is None:
        for it in (1, 2, 3, 4):
            if max(abs(1 - score(k, res)) for k in stops) < 0.02: break
            for k in stops:
                h = hist[k]; err = 1 - h[-1][1]
                if len(h) >= 2 and abs(h[-1][1] - h[-2][1]) > 1e-3:
                    step = (h[-1][0] - h[-2][0]) / (h[-1][1] - h[-2][1]) * err
                else:
                    step = 2.4 * np.log2(1 / max(h[-1][1], 0.05))
                if abs(err) >= 0.02: stops[k] = float(np.clip(stops[k] + np.clip(step, -1.0, 1.0), -1.0, 1.8))
            res = probe("i%d" % it); done("stills pass %d" % (it + 1))
            for k in stops: hist[k][-1] = (stops[k], score(k, res))
    final = {k: [f for f in sorted(glob.glob(os.path.join(work, k + "_i*.png")))][-1] for k in stops}

    # contact sheet
    for f in befores: f.result()
    W, H = 480, 270; sheet = Image.new("RGB", (W * 2 + 30, (H + 28) * len(stops) + 10), "white"); d = ImageDraw.Draw(sheet)
    for i, k in enumerate(stops):
        y = 10 + i * (H + 28)
        for j, f in enumerate([os.path.join(work, k + "_before.png"), final[k]]):
            sheet.paste(Image.open(f).convert("RGB").resize((W, H)), (10 + j * (W + 10), y))
        d.text((10, y + H + 4), "%s   exposure %+.2f stops   highlights %.2f   mids %.2f" % (k, stops[k], res[k][0], res[k][1]), fill="black")
    sheet_path = os.path.join(out, "before_after.jpg"); sheet.save(sheet_path, quality=92); done("contact sheet")
    for k in stops: print("    %s  %+.2f stops  p90 %.3f  med %.3f" % (k, stops[k], res[k][0], res[k][1]))

    # 3. render masters
    if not a.no_render:
        lua(HELPERS + '''
local t = tl_named(%s); p:SetCurrentTimeline(t); r:OpenPage("deliver")
p:DeleteAllRenderJobs(); p:SetCurrentRenderMode(1)
if not p:SetCurrentRenderFormatAndCodec("mov", "ProRes422HQ") then error("codec") end
for _, it in ipairs(t:GetItemListInTrack("video", 1)) do
  local k = it:GetName():match("(C%%d%%d%%d)%%.%%w+$") or it:GetName():gsub("%%.%%w+$", "")
  p:SetRenderSettings({SelectAllFrames = false, MarkIn = it:GetStart(), MarkOut = it:GetEnd() - 1, TargetDir = %s, CustomName = k, ExportVideo = true, ExportAudio = true})
  p:AddRenderJob()
end
p:StartRendering()
local n = 0; while p:IsRenderingInProgress() and n < 14400 do bmd.wait(0.25); n = n + 1 end
r:OpenPage("color"); r:GetProjectManager():SaveProject()
''' % (q(name), q(masters)))
        done("render ProRes 422 HQ masters")
        if not a.no_hevc:
            def hevc(k):
                src = os.path.join(masters, k + ".mov")
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-c:v", "hevc_videotoolbox", "-profile:v", "main10", "-pix_fmt", "p010le",
                                "-b:v", "100M", "-tag:v", "hvc1", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
                                "-c:a", "aac", "-b:a", "320k", "-movflags", "+faststart", os.path.join(out, k + ".mp4")], check=True)
            list(pool.map(hevc, stops)); done("HEVC 10-bit upload copies")
    print("total %.1fs  ->  %s" % (time.time() - T0, out))
    subprocess.run(["open", sheet_path])

if __name__ == "__main__":
    main()
