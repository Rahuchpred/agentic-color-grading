"""Grade: a tiny local colour grading app.

Preview runs in the browser (WebGL). Export bakes the exact same colour table the
browser built into a .cube file and renders the original clip with ffmpeg, so what
you see is what you export.

Run:  python3 server.py   then open http://localhost:8765
"""
import json, os, re, subprocess, threading, time, uuid
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
import engine

HERE = Path(__file__).resolve().parent
SRC = Path(os.environ.get("GRADE_SRC", str(Path.home() / "Downloads/iphone")))
OUT = Path(os.environ.get("GRADE_OUT", str(Path.home() / "Desktop/Graded")))
CACHE = HERE / "cache"
CACHE.mkdir(exist_ok=True)
PORT = int(os.environ.get("PORT", "8765"))
JOBS = {}


def clips():
    out = []
    for p in sorted(SRC.glob("*.mov")):
        m = re.search(r"(C\d{3})", p.name)
        out.append({"id": p.name, "name": m.group(1) if m else p.stem})
    return out


def duration(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                       capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def proxy(name):
    """Small log-encoded preview. Converted so the browser decodes the same code values ffmpeg sees."""
    src = SRC / name
    dst = CACHE / (Path(name).stem + "_v4.mp4")
    lock = CACHE / (Path(name).stem + ".lock")
    if dst.exists():
        return dst
    while lock.exists():
        time.sleep(0.2)
        if dst.exists():
            return dst
    lock.touch()
    try:
        tmp = dst.with_suffix(".tmp.mp4")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src),
                        "-vf", engine.proxy_filter(name),
                        "-c:v", "hevc_videotoolbox", "-profile:v", "main10", "-b:v", "20M", "-tag:v", "hvc1", "-g", "12",
                        "-color_primaries", "bt709", "-color_trc", "iec61966-2-1", "-colorspace", "bt709",
                        "-an", "-movflags", "+faststart", str(tmp)], check=True)
        tmp.rename(dst)
    finally:
        lock.unlink(missing_ok=True)
    return dst


def run_export(job, name, params):
    try:
        OUT.mkdir(parents=True, exist_ok=True)
        src = SRC / name
        dst = OUT / f"{engine.clip_id(name)} {time.strftime('%Y-%m-%d %H.%M.%S')}.mov"
        total = duration(src)
        cmd = engine.build_command(src, name, params, dst)
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        for line in p.stdout:
            if line.startswith("out_time_us=") and total > 0:
                try:
                    JOBS[job]["progress"] = min(0.99, int(line.split("=")[1]) / 1e6 / total)
                except ValueError:
                    pass
        err = p.stderr.read()
        if p.wait() != 0:
            raise RuntimeError(err.strip()[-400:] or "ffmpeg failed")
        JOBS[job].update(state="done", progress=1.0, file=str(dst))
    except Exception as e:
        JOBS[job].update(state="error", error=str(e))


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send_json(self, obj, code=200):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def send_file(self, path, ctype):
        size = path.stat().st_size
        rng = self.headers.get("Range")
        start, end = 0, size - 1
        if rng:
            m = re.match(r"bytes=(\d*)-(\d*)", rng)
            if m:
                if m.group(1):
                    start = int(m.group(1))
                    if m.group(2):
                        end = min(int(m.group(2)), size - 1)
                elif m.group(2):
                    start = max(0, size - int(m.group(2)))
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        else:
            self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        self.end_headers()
        with open(path, "rb") as f:
            f.seek(start)
            left = end - start + 1
            while left > 0:
                chunk = f.read(min(1 << 20, left))
                if not chunk:
                    break
                try:
                    self.wfile.write(chunk)
                except (BrokenPipeError, ConnectionResetError):
                    return
                left -= len(chunk)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/":
            return self.send_file(HERE / "index.html", "text/html; charset=utf-8")
        if path == "/api/look":
            from urllib.parse import parse_qs, urlparse
            name = os.path.basename(parse_qs(urlparse(self.path).query).get("clip", [""])[0])
            return self.send_json(engine.preview_data(name))
        if path == "/api/clips":
            return self.send_json(clips())
        if path.startswith("/proxy/"):
            name = os.path.basename(path[len("/proxy/"):]).replace("%20", " ")
            if not (SRC / name).exists():
                return self.send_json({"error": "not found"}, 404)
            try:
                return self.send_file(proxy(name), "video/mp4")
            except Exception as e:
                return self.send_json({"error": str(e)}, 500)
        if path == "/calib.mp4":   # calibration clip for the preview decoder (see index.html)
            return self.send_file(CACHE / "calib_v4.mp4", "video/mp4")
        if path.startswith("/api/job/"):
            return self.send_json(JOBS.get(path.rsplit("/", 1)[1], {"state": "missing"}))
        self.send_json({"error": "not found"}, 404)

    def do_POST(self):
        if self.path == "/api/export":
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            name = os.path.basename(body.get("clip", ""))
            params = {k: float(v) for k, v in (body.get("params") or {}).items() if k in engine.DEFAULTS}
            if not (SRC / name).exists():
                return self.send_json({"error": "bad request"}, 400)
            job = uuid.uuid4().hex[:8]
            JOBS[job] = {"state": "running", "progress": 0.0}
            threading.Thread(target=run_export, args=(job, name, params), daemon=True).start()
            return self.send_json({"job": job})
        if self.path == "/api/reveal":
            f = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0)))).get("file", "")
            if f and Path(f).exists() and str(Path(f).resolve()).startswith(str(OUT.resolve())):
                subprocess.run(["open", "-R", f])
            return self.send_json({"ok": True})
        self.send_json({"error": "not found"}, 404)


if __name__ == "__main__":
    print(f"Grade running at http://localhost:{PORT}  (clips from {SRC})")
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
