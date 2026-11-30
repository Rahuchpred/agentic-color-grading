"""Grade engine: the measured DaVinci look, rebuilt as one ffmpeg graph.

Pipeline (same order as the Resolve node tree):
  source (Apple Log, Rec.2020 matrix) -> timeline sizing -> per-clip colour table with slider
  adjustments (nodes 1-7 and 10) -> halation (per-channel curve, per-channel Gaussian, screen)
  -> spin blur (node 9, tangential arcs) -> small correction table -> Rec.709 ProRes.
Everything here was measured from Resolve renders of test charts; see README.
"""
import json, re, subprocess
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
MODEL = HERE / "model"
CACHE = HERE / "cache"
CACHE.mkdir(exist_ok=True)
W, H = 3840, 2160
HAL = json.load(open(MODEL / "halation_model.json"))
SPIN = json.load(open(MODEL / "spin_model.json"))
CLIPS = json.load(open(MODEL / "clips.json"))
DEFAULTS = dict(look=100, exposure=0, contrast=0, highlights=0, shadows=0, temp=0, tint=0, sat=0, blur=100)

# ---------- colour maths (mirrors index.html exactly) ----------
R0, RT, CC, BB, GG, BE = -0.05641088, 0.01, 47.28711236, 0.00964052, 0.08550479, 0.69336945
PT = CC * (RT - R0) ** 2
M = np.array([[1.6605, -0.5876, -0.0728], [-0.1246, 1.1329, -0.0083], [-0.0182, -0.1006, 1.1187]])
LUMA = np.array([0.2126, 0.7152, 0.0722])


def clip_id(name):
    m = re.search(r"(C\d{3})", name)
    return m.group(1) if m else name


def table_for(name):
    p = MODEL / f"{clip_id(name)}.npy"
    return np.load(p if p.exists() else MODEL / "SHARED.npy")


def neutral(x):
    p = np.clip(x, 0, 1)
    lin = np.where(p >= PT, 2 ** ((p - BE) / GG) - BB, np.sqrt(p / CC) + R0)
    v = np.maximum(0, lin @ M.T)
    v = v / (1 + v / 1.6) * 1.62
    return np.clip(v, 0, 1) ** (1 / 2.4)


def trilinear(lut, x):
    n = lut.shape[0] - 1
    x = np.clip(x, 0, 1) * n
    i0 = np.minimum(np.floor(x).astype(int), n - 1)
    f = x - i0
    out = 0
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                w = (f[..., 0] if dx else 1 - f[..., 0]) * (f[..., 1] if dy else 1 - f[..., 1]) * (f[..., 2] if dz else 1 - f[..., 2])
                out = out + w[..., None] * lut[i0[..., 0] + dx, i0[..., 1] + dy, i0[..., 2] + dz]
    return out


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def adjusted_table(base, p, n=None):
    """Slider-adjusted colour table sampled on an n^3 grid (indexed [r,g,b])."""
    n = n or base.shape[0]
    g = np.linspace(0, 1, n)
    x = np.stack(np.meshgrid(g, g, g, indexing="ij"), -1)
    ex, tp, ti, s = p["exposure"] * 0.0855, p["temp"] / 100 * 0.025, p["tint"] / 100 * 0.02, p["look"] / 100
    xi = np.clip(x + np.array([ex + tp, ex - ti, ex - tp]), 0, 1)
    L = trilinear(base, xi)
    y = neutral(xi) + (L - neutral(xi)) * s if s < 1 else L
    y = (y - 0.45) * (1 + p["contrast"] / 100 * 0.5) + 0.45
    lum = y @ LUMA
    y = y + (smooth(0.45, 1, lum) * p["highlights"] / 100 * 0.18 + (1 - smooth(0, 0.45, lum)) * p["shadows"] / 100 * 0.12)[..., None]
    lum = y @ LUMA
    return np.clip(lum[..., None] + (y - lum[..., None]) * (1 + p["sat"] / 100), 0, 1)


def write_cube(path, lut):
    n = lut.shape[0]
    with open(path, "w") as f:
        f.write(f"LUT_3D_SIZE {n}\n")
        for b in range(n):
            for g in range(n):
                for r in range(n):
                    f.write("%.6f %.6f %.6f\n" % tuple(np.clip(lut[r, g, b], 0, 1)))


def glow_cube(path, strength):
    """Maps a graded pixel to its halation source value, per channel (measured curve)."""
    n = 33
    g = np.linspace(0, 1, n)
    x = np.stack(np.meshgrid(g, g, g, indexing="ij"), -1)
    cx, cl = np.array(HAL["curve_x"]), np.array(HAL["curve_L"])
    out = np.zeros_like(x)
    for c in range(3):
        o = np.argsort(cx[:, c])
        out[..., c] = np.interp(x[..., c], cx[o, c], cl[o, c])
    write_cube(path, np.clip(out * strength, 0, 1))


def corr_cube(path):
    corr = np.load(MODEL / "corr17.npy")
    n = corr.shape[0]
    g = np.linspace(0, 1, n)
    x = np.stack(np.meshgrid(g, g, g, indexing="ij"), -1)
    write_cube(path, np.clip(x + corr, 0, 1))


def spin_maps(cfg, scale, taps):
    """xmap/ymap images for ffmpeg remap, one pair per tap along the tangential arc."""
    key = f"spin_{cfg}_{scale:.2f}_{taps}"
    files = [(CACHE / f"{key}_{i}_x.pgm", CACHE / f"{key}_{i}_y.pgm") for i in range(taps)]
    if all(a.exists() and b.exists() for a, b in files):
        return files
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float64)
    cy, cx = (H - 1) / 2, (W - 1) / 2
    dy, dx = yy - cy, xx - cx
    r = np.hypot(dx, dy)
    th = np.arctan2(dy, dx)
    arc = np.interp(r, SPIN[cfg]["r"], SPIN[cfg]["arc"]) * scale
    dth = np.where(r > 1, arc / np.maximum(r, 1), 0)
    for i, d in enumerate(np.linspace(-0.5, 0.5, taps)):
        t = th + d * dth
        sx = np.clip(np.rint(cx + r * np.cos(t)), 0, W - 1).astype(">u2")
        sy = np.clip(np.rint(cy + r * np.sin(t)), 0, H - 1).astype(">u2")
        for path, arr in ((files[i][0], sx), (files[i][1], sy)):
            with open(path, "wb") as f:
                f.write(f"P5\n{W} {H}\n65535\n".encode())
                f.write(arr.tobytes())
    return files


def source_filter(name):
    geo = CLIPS["geometry"].get(clip_id(name), {})
    base = f"scale={W}:{H}:flags=lanczos+accurate_rnd+full_chroma_int:in_color_matrix=bt2020:in_range=tv"
    if "zoom" in geo:
        z = geo["zoom"]
        return f"{base},crop=iw/{z}:ih/{z},scale={W}:{H}:flags=lanczos"
    if "rotate" in geo:
        return f"{base},transpose=2,crop={H}:{H}:0:{(W - H) // 2},pad={W}:{H}:{(W - H) // 2}:0"
    return base


def proxy_filter(name):
    """Preview proxy: same framing as the timeline, converted so the browser sees the log code values."""
    geo = CLIPS["geometry"].get(clip_id(name), {})
    conv = "in_color_matrix=bt2020:in_range=tv:out_color_matrix=bt709:out_range=tv"
    fl = "lanczos+accurate_rnd+full_chroma_int"
    if "zoom" in geo:
        z = geo["zoom"]
        return f"crop=iw/{z}:ih/{z},scale=1280:720:flags={fl}:{conv},format=p010le"
    if "rotate" in geo:
        return f"scale=1280:720:flags={fl}:{conv},transpose=2,crop=720:720:0:280,pad=1280:720:280:0,format=p010le"
    return f"scale=1280:720:flags={fl}:{conv},format=p010le"


def build_command(src, name, params, dst, taps=9, start=None, frames=None):
    p = {**DEFAULTS, **(params or {})}
    job = CACHE / f"job_{clip_id(name)}"
    write_cube(f"{job}_colour.cube", adjusted_table(table_for(name), p))
    glow_cube(f"{job}_glow.cube", p["look"] / 100)
    corr_cube(f"{job}_corr.cube")
    cfg = CLIPS["blur"].get(clip_id(name), "C009")   # "C009" = radial blur 0.20, "C012" = 0.31
    blur = p["blur"] / 100
    sig = [HAL["sigma"][c] for c in "RGB"]
    inputs = (["-ss", f"{start:.3f}"] if start is not None else []) + ["-i", str(src)]
    fc = (f"[0:v]{source_filter(name)},format=rgb48le,lut3d=file='{job}_colour.cube':interp=tetrahedral,split[base0][g0];"
          f"[g0]lut3d=file='{job}_glow.cube',format=gbrp16le,extractplanes=r+g+b[gr][gg][gb];"
          f"[gr]gblur=sigma={sig[0]}[br];[gg]gblur=sigma={sig[1]}[bg];[gb]gblur=sigma={sig[2]}[bb];"
          f"[bg][bb][br]mergeplanes=map0s=0:map0p=0:map1s=1:map1p=0:map2s=2:map2p=0:format=gbrp16le[glow];"
          f"[base0]format=gbrp16le[base];[base][glow]blend=all_mode=screen[hal]")
    if blur > 0.01:
        maps = spin_maps(cfg, blur, taps)
        for mx, my in maps:
            inputs += ["-loop", "1", "-i", str(mx), "-loop", "1", "-i", str(my)]
        fc += f";[hal]split={taps}" + "".join(f"[s{i}]" for i in range(taps)) + ";"
        for i in range(taps):
            fc += f"[{1 + 2 * i}:v]format=gray16le[mx{i}];[{2 + 2 * i}:v]format=gray16le[my{i}];[s{i}][mx{i}][my{i}]remap[r{i}];"
        fc += "".join(f"[r{i}]" for i in range(taps)) + f"mix=inputs={taps}[sp]"
        last = "sp"
    else:
        last = "hal"
    fc += (f";[{last}]format=rgb48le,lut3d=file='{job}_corr.cube',"
           "scale=out_color_matrix=bt709:out_range=tv,format=yuv422p10le,"
           "setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv")
    if "rotate" in CLIPS["geometry"].get(clip_id(name), {}):   # bars outside the picture stay pure black, as in Resolve
        x = (W - H) // 2
        fc += f",drawbox=x=0:y=0:w={x}:h={H}:color=black:t=fill,drawbox=x={W - x}:y=0:w={x}:h={H}:color=black:t=fill"
    fc += "[v]"
    out = ["-map", "[v]"]
    if frames:
        out += ["-frames:v", str(frames)]
    else:
        n = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_entries",
                            "stream=nb_read_packets", "-of", "csv=p=0", str(src)], capture_output=True, text=True).stdout.strip()
        # iPhone audio can end a little before the video: pad it so the video keeps every frame
        out += ["-map", "0:a?", "-af", "apad", "-c:a", "pcm_s16le"] + (["-frames:v", n] if n.isdigit() else []) + ["-shortest"]
    out += ["-c:v", "prores_ks", "-profile:v", "3", "-vendor", "apl0",
            "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", str(dst)]
    return ["ffmpeg", "-v", "error", "-y", "-nostats", "-progress", "pipe:1"] + inputs + ["-filter_complex", fc] + out


def preview_data(name, n=33):
    """Per-clip data the browser preview needs (33^3 table, glow curve, spin arcs)."""
    base = table_for(name)
    idx = np.round(np.linspace(0, base.shape[0] - 1, n)).astype(int)
    t = base[np.ix_(idx, idx, idx)]
    cfg = CLIPS["blur"].get(clip_id(name), "C009")
    return {"size": n, "data": [round(float(v), 5) for b in range(n) for g in range(n) for r in range(n) for v in t[r, g, b]],
            "glow": {"x": HAL["curve_x"], "L": HAL["curve_L"], "sigma": [HAL["sigma"][c] for c in "RGB"]},
            "spin": SPIN[cfg], "corr": np.load(MODEL / "corr17.npy").round(5).tolist()}
