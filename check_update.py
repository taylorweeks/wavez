"""The installed app updating itself for real (build.yml), from a stand-in for GitHub on this computer: a tampered download is
thrown away, a good one is in place the next time the app opens. Usage: check_update.py <newer build's file> <its number>"""

import hashlib
import http.server
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

file, newer = Path(sys.argv[1]).resolve(), int(sys.argv[2])
WINDOWS = sys.platform == "win32"
if WINDOWS:
    local = Path(os.environ["LOCALAPPDATA"])
    exe, base = local / "Programs" / "Wavez" / "Wavez.exe", local / "Wavez"
else:
    exe, base = Path("/Applications/Wavez.app/Contents/MacOS/Wavez"), Path.home() / "Library/Application Support/Wavez"
digest: dict[str, str] = {"now": "0" * 64}
asked: list[str] = []


class Stand(http.server.BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        asked.append(self.path)
        if self.path == "/latest":
            body = json.dumps({"tag_name": f"build-{newer}.1", "assets": [{"name": file.name, "size": file.stat().st_size,
                               "digest": "sha256:" + digest["now"], "browser_download_url": f"http://127.0.0.1:{port}/file"}]}).encode()  # fmt: skip
        else:
            body = file.read_bytes()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_: object) -> None: ...


server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Stand)
port = server.server_address[1]
threading.Thread(target=server.serve_forever, daemon=True).start()


def until(what: str, seconds: float, check) -> None:
    end = time.time() + seconds
    while time.time() < end:
        try:
            if check():
                print(f"ok: {what} ({seconds - (end - time.time()):.0f}s)", flush=True)
                return
        except (OSError, ValueError, KeyError):
            pass
        time.sleep(0.5)
    print("FAILED:", what, asked, flush=True)
    for log in (base / "app.log",):
        if log.exists():
            print(log.read_text(encoding="utf-8", errors="replace"))
    close()
    sys.exit(1)


def opened() -> int:
    return json.loads((base / "opened.json").read_text(encoding="utf-8"))["number"]


def launch() -> None:
    (base / "opened.json").unlink(missing_ok=True)
    subprocess.Popen([str(exe)], env={**os.environ, "WAVEZ_UPDATES": f"http://127.0.0.1:{port}/latest"})


def close() -> None:
    if WINDOWS:
        subprocess.run(["taskkill", "/F", "/IM", "Wavez.exe"], capture_output=True)
    else:
        subprocess.run(["pkill", "-f", "Wavez.app/Contents/MacOS/Wavez"], capture_output=True)
    time.sleep(2)


launch()
until("the installed app opens", 60, lambda: opened() < newer)
until("a tampered download is fetched", 60, lambda: "/file" in asked)
time.sleep(8)
assert not (base / "update" / "ready.json").exists(), "it took a tampered download"
print("ok: and thrown away", flush=True)
close()
digest["now"] = hashlib.sha256(file.read_bytes()).hexdigest()
launch()
until("a good one is ready", 120, lambda: json.loads((base / "update" / "ready.json").read_text())["number"] == newer)
until("while the old one stays as it is", 60, lambda: opened() < newer)
close()
launch()
until("the next opening is the new build", 60, lambda: opened() == newer)
until("nothing's left over", 20, lambda: not (base / "update").exists())
close()
launch()
until("and it opens again", 60, lambda: opened() == newer)
close()
