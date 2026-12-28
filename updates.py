"""Wavez keeps itself current: while it's open it looks for a newer release on GitHub, downloads it and tries it out, and the
next opening puts it in place. A download that isn't exactly what GitHub says it is, or doesn't start, is thrown away."""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

import app

LATEST = "https://api.github.com/repos/taylorweeks/wavez/releases/latest"
ASSET = {"win32": "Wavez.exe", "darwin": "Wavez.dmg"}.get(sys.platform, "")
EVERY_SECONDS = 6 * 3600.0
MOST = 300_000_000
TEST = os.environ.get("WAVEZ_UPDATES", "")  # (check_update.py: a stand-in for GitHub, on this computer only)


def number() -> int:
    """This build's number (build.yml puts it in build.json; 0 when run from source)."""
    try:
        return int(json.loads(app.bundled("build.json").read_text(encoding="utf-8"))["number"])
    except (OSError, ValueError, KeyError, TypeError):
        return 0


def folder() -> Path:
    return app.base() / "update"


def program() -> Path | None:
    """The installed app this runs as (Wavez.app, or Wavez.exe): None when it isn't where apps belong."""
    if not app.frozen() or os.environ.get("WAVEZ_STAY"):
        return None
    exe = Path(sys.executable).resolve()
    if sys.platform == "win32":
        return exe if os.path.normcase(exe.parent) == os.path.normcase(app.windows_home().resolve()) else None
    bundle = app._bundle(exe)
    return bundle if bundle and bundle.parent in (Path("/Applications"), Path.home() / "Applications") else None


# ---------- getting it ----------
def allowed(url: str) -> bool:
    if TEST:
        return url.startswith("http://127.0.0.1:")
    at = urllib.parse.urlsplit(url)
    host = at.hostname or ""
    return at.scheme == "https" and (host in ("github.com", "api.github.com") or host.endswith(".githubusercontent.com"))


class _Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> Any:
        if not allowed(newurl):
            raise urllib.error.URLError("redirected elsewhere")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _open(url: str) -> Any:
    if not allowed(url):
        raise ValueError("not GitHub")
    opener = urllib.request.build_opener(urllib.request.HTTPSHandler(context=app.TLS), _Stay())
    return opener.open(urllib.request.Request(url, headers={"User-Agent": "Wavez"}), timeout=30)


def newest() -> tuple[int, str, int, str] | None:
    """The newest release: its number, where this computer's file is, its size and its SHA-256."""
    with _open(TEST or LATEST) as got:
        said = json.loads(got.read(5_000_000))
    tag = re.fullmatch(r"build-(\d+)\.\d+", str(said.get("tag_name")))
    file = next((a for a in said.get("assets") or [] if a.get("name") == ASSET), None)
    if not tag or not file:
        return None
    digest = re.fullmatch(r"sha256:([0-9a-f]{64})", str(file.get("digest")))
    size = int(file.get("size") or 0)
    if not digest or not 0 < size <= MOST:
        return None
    return int(tag[1]), str(file["browser_download_url"]), size, digest[1]


def _fetch(url: str, dest: Path, size: int, digest: str) -> None:
    seen, count = hashlib.sha256(), 0
    with _open(url) as got, dest.open("wb") as out:
        while piece := got.read(1 << 18):
            count += len(piece)
            if count > size:
                break
            seen.update(piece)
            out.write(piece)
    if count != size or seen.hexdigest() != digest:
        raise ValueError("the download isn't what GitHub says it is")


def _unpack(dmg: Path, into: Path) -> Path:
    """The app inside a Mac's download."""
    at = into / "mounted"
    at.mkdir()
    subprocess.run(["/usr/bin/hdiutil", "attach", str(dmg), "-nobrowse", "-readonly", "-noverify", "-mountpoint", str(at)],
                   check=True, capture_output=True, timeout=120)  # fmt: skip
    try:
        bundle = into / f"{app.APP}.app"
        subprocess.run(["/usr/bin/ditto", str(at / bundle.name), str(bundle)], check=True, capture_output=True, timeout=300)
        return bundle
    finally:
        subprocess.run(["/usr/bin/hdiutil", "detach", str(at), "-force"], capture_output=True, timeout=60)


def _starts(new: Path, wanted: int) -> bool:
    """Whether the new build runs on this computer and is the one it should be (it says its number: hello)."""
    exe = new if sys.platform == "win32" else new / "Contents" / "MacOS" / app.APP
    said = folder() / "hello.json"
    subprocess.run([str(exe), "--hello", str(said)], env=app._fresh_env(), timeout=90, capture_output=True,
                   creationflags=app.NO_WINDOW if sys.platform == "win32" else 0)  # fmt: skip
    return said.exists() and json.loads(said.read_text(encoding="utf-8")) == {"number": wanted}


def hello(out: Path) -> None:
    app.page()  # (all its parts are there)
    out.write_text(json.dumps({"number": number()}), encoding="utf-8")


def look() -> bool:
    """Gets a newer build ready to be put in place. True when one is."""
    if program() is None or not number():
        return False
    found = newest()
    if found is None or found[0] <= number():
        return False
    newer, url, size, digest = found
    if ready() == newer:
        return True
    shutil.rmtree(folder(), ignore_errors=True)
    folder().mkdir(parents=True)
    file = folder() / ASSET
    _fetch(url, file, size, digest)
    new = file
    if sys.platform == "darwin":
        new = _unpack(file, folder())
        file.unlink()
    if not _starts(new, newer):
        shutil.rmtree(folder(), ignore_errors=True)
        raise RuntimeError(f"build {newer} doesn't start here")
    (folder() / "ready.json").write_text(json.dumps({"number": newer}), encoding="utf-8")
    return True


def ready() -> int:
    """The number of the build waiting to be put in place (0: none)."""
    try:
        return int(json.loads((folder() / "ready.json").read_text(encoding="utf-8"))["number"])
    except (OSError, ValueError, KeyError, TypeError):
        return 0


def keep_current(tell: Callable[[], None]) -> None:
    """Looks now and every few hours. What goes wrong is no one's to fix: it's tried again later."""
    while True:
        try:
            if look():
                return tell()
        except Exception as exc:
            print(f"No update: {exc!r}", file=sys.stderr)
        time.sleep(EVERY_SECONDS)


# ---------- putting it in place, as the app opens ----------
def put_in_place() -> bool:
    """A waiting build takes this one's place and opens. True: it's opening, so this one closes."""
    here = program()
    if here is None:
        return False
    old = here.with_name(f"{app.APP}.old.exe") if sys.platform == "win32" else here.with_name(f".{here.name}.old")
    if ready() <= number():
        with contextlib.suppress(OSError):  # (what the last one left)
            shutil.rmtree(old) if old.is_dir() else old.unlink()
        if folder().exists():
            shutil.rmtree(folder(), ignore_errors=True)
        return False
    try:
        if sys.platform == "win32":
            new = folder() / ASSET
            with contextlib.suppress(OSError):
                old.unlink()
            os.replace(here, old)  # (Windows lets a program that's running be renamed, not replaced)
            try:
                os.replace(new, here)
            except OSError:
                os.replace(old, here)
                raise
        elif app._place_mac(folder() / f"{app.APP}.app", (here.parent,)) is None:
            raise OSError("couldn't replace the app")
    except OSError as exc:
        print(f"Not updated: {exc!r}", file=sys.stderr)
        shutil.rmtree(folder(), ignore_errors=True)
        return False
    shutil.rmtree(folder(), ignore_errors=True)
    start(here)
    return True


def start(here: Path) -> None:
    if sys.platform == "win32":
        subprocess.Popen([str(here)], env=app._fresh_env(), creationflags=app.DETACHED, close_fds=True)
    else:
        subprocess.Popen(["/usr/bin/open", "-n", str(here)], env=app._fresh_env())
