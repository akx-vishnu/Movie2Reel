"""Local web interface. Listens on 127.0.0.1 only; it has no user accounts,
so it must not be exposed to a network."""
import json
import os
import re
import secrets
import shutil
import threading
import webbrowser
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit

from src.movie2reel import (DEFAULT_FONT_PATH, Options, ReelError, clean_text, parse_resolution,
                            parse_time, safe_name, split_video)

PAGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "index.html")
EXTENSIONS = {".mp4", ".mkv", ".avi", ".mov", ".webm", ".m4v", ".ts", ".mpg", ".mpeg", ".flv", ".wmv"}
MAX_UPLOAD = 20 * 1024 ** 3
CHUNK = 1024 * 1024


def group_reels(title, names, size):
    """Splits reels into batch folders of `size`. Size 0 means one flat list."""
    if not size:
        return [{"name": "", "files": names}]
    slug = safe_name(clean_text(title))
    return [{"name": f"{slug}_batch_{i // size + 1}", "files": names[i:i + size]}
            for i in range(0, len(names), size)]


def create_server(output_dir, port):
    root = os.path.join(os.path.abspath(output_dir), "web")
    token = secrets.token_urlsafe(24)
    jobs = {}
    busy = threading.Lock()

    def run_job(job_id, options, batch):
        job = jobs[job_id]

        def progress(done, total):
            job.update(done=done, total=total)

        try:
            created, failures = split_video(options, on_progress=progress)
            job["files"] = created
            job["groups"] = group_reels(options.title, created, batch)
            if created:
                with zipfile.ZipFile(os.path.join(options.output_dir, "reels.zip"), "w") as archive:
                    for group in job["groups"]:
                        for name in group["files"]:
                            archive.write(os.path.join(options.output_dir, name),
                                          "/".join(filter(None, (group["name"], name))))
            if failures:
                job["error"] = f"{len(failures)} part(s) failed: {failures[0][1][-500:]}"
            job["state"] = "failed" if not created else "done"
        except Exception as error:  # the page must always get a final state
            job.update(state="failed", error=str(error))
        finally:
            if os.path.exists(options.input_file):
                os.remove(options.input_file)
            busy.release()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send_body(self, status, body, content_type):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Content-Security-Policy",
                             "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
                             "connect-src 'self'; font-src 'self'; img-src data:; media-src blob:")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def send_json(self, status, data):
            self.send_body(status, json.dumps(data).encode(), "application/json")

        def local_host(self):
            # Rejects DNS rebinding: another site's name pointed at 127.0.0.1.
            port_number = self.server.server_address[1]
            return self.headers.get("Host") in (f"127.0.0.1:{port_number}", f"localhost:{port_number}")

        def do_GET(self):
            if not self.local_host():
                return self.send_json(403, {"error": "Forbidden"})
            path = unquote(urlsplit(self.path).path)
            if path == "/":
                with open(PAGE, encoding="utf-8") as handle:
                    page = handle.read().replace("__TOKEN__", token)
                return self.send_body(200, page.encode(), "text/html; charset=utf-8")
            if path == "/font.ttf":
                with open(DEFAULT_FONT_PATH, "rb") as handle:
                    return self.send_body(200, handle.read(), "font/ttf")
            match = re.fullmatch(r"/api/jobs/([0-9a-f]+)", path)
            if match and match.group(1) in jobs:
                return self.send_json(200, jobs[match.group(1)])
            match = re.fullmatch(r"/files/([0-9a-f]+)/([^/]+)", path)
            if match and match.group(1) in jobs:
                return self.send_file(*match.groups())
            self.send_json(404, {"error": "Not found"})

        def send_file(self, job_id, name):
            # Only names this job produced can be downloaded.
            if name not in jobs[job_id]["files"] + ["reels.zip"]:
                return self.send_json(404, {"error": "Not found"})
            path = os.path.join(root, job_id, name)
            if not os.path.isfile(path):
                return self.send_json(404, {"error": "Not found"})
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(os.path.getsize(path)))
            self.send_header("Content-Disposition", "attachment")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            with open(path, "rb") as handle:
                shutil.copyfileobj(handle, self.wfile, CHUNK)

        def do_POST(self):
            url = urlsplit(self.path)
            # A custom header cannot be sent cross-site without permission we never give.
            sent = self.headers.get("X-Token", "")
            if not self.local_host() or not secrets.compare_digest(sent.encode(), token.encode()):
                return self.reject(403, "Forbidden. Reload the page.")
            if url.path != "/api/jobs":
                return self.reject(404, "Not found")

            query = {key: values[0] for key, values in parse_qs(url.query).items()}
            extension = os.path.splitext(query.get("filename", ""))[1].lower()
            try:
                size = int(self.headers.get("Content-Length", "0"))
                duration = int(query.get("duration") or 59)
                batch = int(query.get("batch") or 0)
                if extension not in EXTENSIONS:
                    raise ReelError("Choose a video file (mp4, mkv, mov, avi, webm...).")
                if not 0 < size <= MAX_UPLOAD:
                    raise ReelError("The file is empty or larger than 20 GB.")
                if not query.get("title", "").strip():
                    raise ReelError("A title is required.")
                if duration <= 0:
                    raise ReelError("Duration must be greater than 0.")
                if batch < 0:
                    raise ReelError("Reels per folder cannot be negative.")
                parse_resolution(query.get("resolution") or "1080x1920")
                parse_time(query.get("start"))
                parse_time(query.get("end"))
            except (ValueError, ReelError) as error:
                return self.reject(400, str(error))

            if not busy.acquire(blocking=False):
                return self.reject(409, "Another video is being processed. Wait for it to finish.")

            job_id = secrets.token_hex(8)
            folder = os.path.join(root, job_id)
            upload = os.path.join(folder, "upload" + extension)
            started = False
            try:
                os.makedirs(folder)
                if shutil.disk_usage(folder).free < size * 2:
                    return self.reject(507, "Not enough free disk space.")
                with open(upload, "wb") as handle:
                    remaining = size
                    while remaining:
                        chunk = self.rfile.read(min(CHUNK, remaining))
                        if not chunk:
                            raise ConnectionError("Upload was interrupted.")
                        handle.write(chunk)
                        remaining -= len(chunk)

                options = Options(
                    input_file=upload, output_dir=folder, title=query["title"],
                    watermark=query.get("watermark", ""), duration=duration,
                    resolution=query.get("resolution") or "1080x1920",
                    background=query.get("background") or "blur",
                    start=query.get("start", ""), end=query.get("end", ""),
                )
                jobs[job_id] = {"state": "running", "done": 0, "total": 0, "files": [], "groups": [], "error": ""}
                threading.Thread(target=run_job, args=(job_id, options, batch), daemon=True).start()
                started = True
                self.send_json(202, {"id": job_id})
            finally:
                if not started:
                    shutil.rmtree(folder, ignore_errors=True)
                    busy.release()

        def reject(self, status, message):
            # Drain a small body so the browser can read the reply.
            remaining = min(int(self.headers.get("Content-Length") or 0), 64 * CHUNK)
            while remaining > 0:
                chunk = self.rfile.read(min(CHUNK, remaining))
                if not chunk:
                    break
                remaining -= len(chunk)
            self.close_connection = True
            self.send_json(status, {"error": message})

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.token = token
    return server


def serve(output_dir, port, open_browser=True):
    server = create_server(output_dir, port)
    address = f"http://127.0.0.1:{server.server_address[1]}"
    print(f"🌐 Movie2Reel is running at {address}  (Ctrl+C to stop)")
    if open_browser:
        webbrowser.open(address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()
