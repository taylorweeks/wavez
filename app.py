"""Wavez as an app: one window showing page.html in the computer's own web view (Edge's on Windows, Safari's on a
Mac), so no browser is bundled. This file asks Deezer for playlists and previews on the page's behalf, keeps what's
saved, and puts the app where apps belong. PyInstaller builds it into Wavez.exe and Wavez.dmg (build.yml).
The installing parts follow mirage-app's."""

from __future__ import annotations

import base64
import contextlib
import functools
import hashlib
import http.cookiejar
import json
import os
import plistlib
import re
import shutil
import ssl
import subprocess
import sys
import threading
import urllib.parse
import webbrowser
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

import certifi
import webview

if TYPE_CHECKING:
    import requests

APP = "Wavez"
MAC_ID = "com.taylorweeks.wavez"  # (build.yml: --osx-bundle-identifier)
NO_WINDOW, DETACHED = 0x08000000, 0x00000008  # Windows: a helper without a console; one that outlives the app
LISTED = rf"HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\{APP}"  # its entry in Installed apps
WEBVIEW2 = "https://go.microsoft.com/fwlink/p/?LinkId=2124703"


def base() -> Path:
    """The app's own folder: what's saved, its log, the web view's cache."""
    if sys.platform == "win32":
        root = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    elif sys.platform == "darwin":
        root = Path.home() / "Library" / "Application Support"
    else:
        root = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    folder = root / APP
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def bundled(name: str) -> Path:
    return Path(getattr(sys, "_MEIPASS", Path(__file__).parent)) / name


def write(file: Path, text: str) -> None:
    """Written beside, then swapped in, so it's never left half written."""
    fresh = file.with_name(f"{file.name}.{threading.get_ident()}.new")
    fresh.write_text(text, encoding="utf-8")
    os.replace(fresh, file)


# ---------- the web ----------
TLS = ssl.create_default_context()  # the computer's own certificates, and certifi's (Python on a Mac comes with none)
TLS.load_verify_locations(certifi.where())


@functools.cache
def _web() -> requests.Session:
    """One for all requests: connections are kept open for the next. No cookies, and none of the computer's saved logins."""
    import requests
    from requests.adapters import HTTPAdapter, Retry

    class Trusting(HTTPAdapter):
        def init_poolmanager(self, *args: Any, **kwargs: Any) -> None:
            super().init_poolmanager(*args, ssl_context=TLS, **kwargs)

        def proxy_manager_for(self, *args: Any, **kwargs: Any) -> Any:
            return super().proxy_manager_for(*args, ssl_context=TLS, **kwargs)

    web = requests.Session()
    web.auth = lambda asked: asked
    web.cookies.set_policy(http.cookiejar.DefaultCookiePolicy(allowed_domains=[]))
    web.mount("https://", Trusting(max_retries=Retry(connect=1, read=1, redirect=0, status=0)))
    return web


def visit(url: str, allowed: Callable[[str], bool], agent: str = f"{APP}/1.0", timeout: float = 20) -> requests.Response:
    """Opens an address; `allowed` says where else it may lead. To be closed after (with)."""
    for _ in range(10):
        got = _web().get(url, headers={"User-Agent": agent, "Accept-Language": "en"}, timeout=timeout, stream=True, allow_redirects=False)
        if not got.is_redirect:
            got.raise_for_status()
            return got
        got.close()
        url = urllib.parse.urljoin(url, got.headers["location"])
        if not allowed(url):
            raise OSError("redirected elsewhere")
    raise OSError("redirected in circles")


def body(got: requests.Response, most: int) -> bytes:
    """All of an answer, as long as it's no more than that."""
    read = bytearray()
    for piece in got.iter_content(1 << 16):
        read += piece
        if len(read) > most:
            raise OSError("too large")
    return bytes(read)


# ---------- Deezer ----------
PATHS = re.compile(r"playlist/\d+(/tracks)?|track/(\d+|isrc:[A-Z0-9]{12})|search")


def is_deezer_audio(url: str) -> bool:
    try:
        at = urllib.parse.urlsplit(url)
        return at.scheme == "https" and (at.hostname or "").endswith(".dzcdn.net")
    except ValueError:
        return False


def fetch(url: str, most: int) -> bytes:
    with visit(url, lambda to: is_deezer_audio(to) or to.startswith("https://api.deezer.com/"), timeout=15) as got:
        return body(got, most)


# What the page can call (window.pywebview.api): only deezer, preview, read_link, restart and save.
def deezer(path: str, query: str) -> str | None:
    """Deezer's answer as it came (JSON); None when it can't be reached."""
    if not PATHS.fullmatch(path):
        raise ValueError("not a Deezer request this app makes")
    try:
        text = fetch(f"https://api.deezer.com/{path}" + (f"?{query}" if query else ""), 20_000_000).decode("utf-8")
        json.loads(text)
        return text
    except (OSError, ValueError) as exc:
        print(f"Deezer {path}: {exc!r}", file=sys.stderr)
        return None


def preview(url: str) -> str | None:
    """A 30-second preview, in base64; None when it can't be had. Kept in memory only, never on disk."""
    if not is_deezer_audio(url):
        return None
    try:
        return base64.b64encode(fetch(url, 5_000_000)).decode("ascii")
    except OSError as exc:
        print(f"Preview: {exc!r}", file=sys.stderr)
        return None


REMEMBERED = 40  # playlists


def _remembered(url: str) -> Path:
    import sources

    folder = base() / "playlists"
    folder.mkdir(exist_ok=True)
    return folder / (hashlib.sha256(sources.place(url).encode()).hexdigest()[:24] + ".json")


def _remember(url: str, got: dict[str, Any]) -> None:
    """Keeps a playlist that was read whole; the ones not read for longest are dropped."""
    if not got.get("songs") or "part" in got or "error" in got:
        return
    with contextlib.suppress(OSError):
        file = _remembered(url)
        write(file, json.dumps(got))
        for old in sorted(file.parent.glob("*.json"), key=lambda f: f.stat().st_mtime, reverse=True)[REMEMBERED:]:
            old.unlink()


def read_link(url: str, kept: bool = False) -> str:
    """The songs of a playlist on another service (sources.py), as JSON. kept: as they were when it was last read, or null."""
    import sources

    if kept:
        try:
            got = json.loads(_remembered(url).read_text(encoding="utf-8"))
            return json.dumps(got if isinstance(got, dict) and got.get("songs") else None)
        except (OSError, ValueError):
            return "null"

    def tell(done: int, of: int) -> None:
        with contextlib.suppress(Exception):
            webview.windows[0].evaluate_js(f"window.linkProgress && linkProgress({done}, {of})")

    sources.tell = tell
    got = sources.songs_from(url)
    _remember(url, got)
    return json.dumps(got)


def restart() -> None:
    """Opens the app again, which puts a waiting update in place (updates.py), and closes this one."""
    import updates

    if (here := updates.program()) and updates.ready():
        updates.start(here)
        webview.windows[0].destroy()


_saving = threading.Lock()


def save(text: str) -> None:
    """Streak, volume and recent playlists."""
    if not isinstance(json.loads(text), dict):
        raise ValueError("not a save")
    with _saving:
        write(base() / "saved.json", text)


def saved() -> dict[str, Any]:
    try:
        got = json.loads((base() / "saved.json").read_text(encoding="utf-8"))
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


# ---------- the window ----------
def page() -> str:
    """page.html with its fonts inside it and what was saved."""
    faces = "".join(
        f'@font-face{{font-family:"Rethink Sans";font-weight:{weight};src:url(data:font/woff2;base64,'
        f"{base64.b64encode(bundled(f'fonts/rethink-sans-{weight}.woff2').read_bytes()).decode()})}}"
        for weight in (400, 600, 800)
    )
    state = json.dumps({"saved": saved()}).replace("<", "\\u003c")
    peer = bundled("peerjs.min.js").read_text(encoding="utf-8").replace("</script", "<\\/script")
    head = f"<style>{faces}</style><script>window.WAVEZ={state};WAVEZ.errors=[];addEventListener('error',e=>WAVEZ.errors.push(e.message))</script><script>{peer}</script>"
    html = bundled("page.html").read_text(encoding="utf-8")
    html, found = re.subn(r"<!--app:.*?<!--/app-->", lambda _: head, html, flags=re.S)
    if found != 1:
        raise RuntimeError("page.html has no place for the app's part")
    return html


def open_window(**options: Any) -> Any:
    window: Any = webview.create_window(APP, html=page(), width=1180, height=780, min_size=(400, 560),
                                        background_color="#F6F9F6" if saved().get("theme") == "light" else "#0D110E", text_select=True, **options)  # fmt: skip
    window.expose(deezer, preview, read_link, restart, save)
    return window


def run_window(work: Any = None) -> None:
    webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True
    storage = base() / "window"
    storage.mkdir(exist_ok=True)
    # Windows takes the app's own icon; and only Edge's web view there (the old Internet Explorer one can't show this)
    webview.start(work, gui="edgechromium" if sys.platform == "win32" else None, private_mode=False,
                  storage_path=str(storage), icon=None if sys.platform == "win32" else str(bundled("icon.png")))  # fmt: skip


def box(text: str, buttons: int = 0) -> int:
    """A Windows message box: which button was clicked (1 OK, 2 Cancel, 4 Retry, 6 Yes, 7 No)."""
    import ctypes

    return int(ctypes.windll.user32.MessageBoxW(0, text, APP, buttons | 0x10000))  # type: ignore[attr-defined]


def tell(text: str) -> None:
    """Something said when there's no window to say it in."""
    print(text, file=sys.stderr)
    if sys.platform == "win32":
        box(text, 0x10)
    elif sys.platform == "darwin":
        script = "on run argv\ndisplay alert (item 1 of argv) message (item 2 of argv)\nend run"
        with contextlib.suppress(OSError, subprocess.SubprocessError):
            subprocess.run(["osascript", "-e", script, APP, text], check=False, capture_output=True)


# ---------- putting itself where apps belong ----------
def frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def _bundle(exe: Path) -> Path | None:
    """The Mac app (the .app folder) this program runs from."""
    return next((p for p in exe.parents if p.suffix == ".app"), None)


def windows_home() -> Path:
    """Your own programs folder (no admin needed)."""
    return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "Programs" / APP


def _fresh_env() -> dict[str, str]:
    """For the copy it opens: that one starts as itself, not as part of this one."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("_PYI", "_MEI"))}
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    return env


def ours(app: Path) -> bool:
    """Whether a Mac app is this one: another maker's app of the same name is never replaced."""
    try:
        return plistlib.loads((app / "Contents" / "Info.plist").read_bytes()).get("CFBundleIdentifier") == MAC_ID
    except (OSError, ValueError, plistlib.InvalidFileException):
        return False


def _place_mac(bundle: Path, homes: tuple[Path, ...] | None = None) -> Path | None:
    """Copies the app into Applications (yours, when the Mac's needs an admin), replacing an older one."""
    for apps in homes or (Path("/Applications"), Path.home() / "Applications"):
        place, fresh, old = apps / bundle.name, apps / f".{bundle.name}.new", apps / f".{bundle.name}.old"
        try:
            apps.mkdir(exist_ok=True)
            if place.exists() and not ours(place):
                continue
            shutil.rmtree(fresh, ignore_errors=True)
            subprocess.run(["/usr/bin/ditto", str(bundle), str(fresh)], check=True, capture_output=True, timeout=300)
            # (opened once already, so you allowed it: the copy opens without asking again)
            subprocess.run(["/usr/bin/xattr", "-dr", "com.apple.quarantine", str(fresh)], capture_output=True,
                           timeout=60)  # fmt: skip
            shutil.rmtree(old, ignore_errors=True)
            if place.exists():
                place.rename(old)
            try:
                fresh.rename(place)
            except OSError:
                if old.exists():
                    old.rename(place)
                raise
        except (OSError, subprocess.SubprocessError):
            shutil.rmtree(fresh, ignore_errors=True)
            continue
        shutil.rmtree(old, ignore_errors=True)
        return place
    return None


def _powershell(script: str, **given: str) -> str:
    """What a PowerShell script printed ("" when it failed); `given` in its environment, never in the script."""
    args = ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script]
    env = {**os.environ, **{f"WAVEZ_{k.upper()}": v for k, v in given.items()}}
    try:
        return subprocess.run(args, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=60, creationflags=NO_WINDOW).stdout  # fmt: skip
    except (OSError, subprocess.SubprocessError):
        return ""


def settle(exe: Path) -> None:
    """Its Start menu and desktop shortcuts, and its entry in Installed apps (with Uninstall)."""
    _powershell(
        "$w = New-Object -ComObject WScript.Shell; "
        "foreach ($d in @([Environment]::GetFolderPath('Programs'), [Environment]::GetFolderPath('Desktop'))) { "
        "$s = $w.CreateShortcut((Join-Path $d ($env:WAVEZ_NAME + '.lnk'))); $s.TargetPath = $env:WAVEZ_EXE; "
        "$s.WorkingDirectory = (Split-Path $env:WAVEZ_EXE); $s.Save() }; "
        "New-Item -Force $env:WAVEZ_LISTED | Out-Null; $q = '\"' + $env:WAVEZ_EXE + '\"'; "
        "$e = @{DisplayName = $env:WAVEZ_NAME; Publisher = $env:WAVEZ_NAME; DisplayIcon = $env:WAVEZ_EXE; "
        "InstallLocation = (Split-Path $env:WAVEZ_EXE); UninstallString = $q + ' --uninstall'; "
        "QuietUninstallString = $q + ' --uninstall --quiet'}; "
        "foreach ($k in $e.Keys) { Set-ItemProperty $env:WAVEZ_LISTED $k $e[$k] }; "
        "foreach ($k in 'NoModify', 'NoRepair') { Set-ItemProperty $env:WAVEZ_LISTED $k 1 -Type DWord }",
        name=APP, exe=str(exe), listed=LISTED,
    )  # fmt: skip


def move_in() -> bool:
    """Opened from the download: moves into Applications (Mac; the .dmg then ejects) or your programs folder (Windows;
    the download is then deleted) and opens from there. True: that copy is opening, so this one closes."""
    if not frozen() or os.environ.get("WAVEZ_STAY"):
        return False
    exe = Path(sys.executable).resolve()
    if sys.platform == "darwin":
        bundle = _bundle(exe)
        if bundle is None or bundle.parent in (Path("/Applications"), Path.home() / "Applications"):
            return False
        place = _place_mac(bundle)
        if place is None:
            return False
        subprocess.Popen(["/usr/bin/open", "-n", str(place)], env=_fresh_env())
        volume = Path("/Volumes") / APP
        if bundle.is_relative_to(volume):
            tidy = ["/bin/sh", "-c", 'sleep 3; /usr/bin/hdiutil detach "$1" -quiet', "sh", str(volume)]
            subprocess.Popen(tidy, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    if sys.platform != "win32" or os.path.normcase(exe.parent) == os.path.normcase(windows_home().resolve()):
        return False
    target = windows_home() / f"{APP}.exe"
    fresh = target.with_name(target.name + ".new")
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(exe, fresh)  # (without the download's mark: you allowed it once already)
        os.replace(fresh, target)  # (refused while the one there is open: this copy then runs where it is)
    except OSError:
        with contextlib.suppress(OSError):
            fresh.unlink()
        return False
    settle(target)
    subprocess.Popen([str(target)], env=_fresh_env(), creationflags=DETACHED, close_fds=True)
    subprocess.Popen(f'cmd /c ping -n 4 127.0.0.1 >nul & del /f /q "{exe}"', creationflags=NO_WINDOW, close_fds=True)
    return True


def uninstall(quiet: bool) -> None:
    """From Windows' Installed apps: the app, its shortcuts, its entry and what it saved."""
    exe = Path(sys.executable).resolve()
    others = ("$own = $env:WAVEZ_OWN.Split(' '); @(Get-Process | Where-Object { $_.Path -eq $env:WAVEZ_EXE "
              "-and $own -notcontains $_.Id }).Count")  # fmt: skip
    while not quiet and _powershell(others, exe=str(exe), own=f"{os.getpid()} {os.getppid()}").strip() not in ("0", ""):
        if box(f"Close {APP} first, then click Retry.", 0x5 | 0x30) != 4:
            return
    if not quiet and box(f"Uninstall {APP}? Your streak and recent playlists are deleted too.", 0x4 | 0x20) != 6:
        return
    _powershell(
        "foreach ($d in @([Environment]::GetFolderPath('Programs'), [Environment]::GetFolderPath('Desktop'))) { "
        "Remove-Item (Join-Path $d ($env:WAVEZ_NAME + '.lnk')) -ErrorAction SilentlyContinue }; "
        "Remove-Item $env:WAVEZ_LISTED -Recurse -ErrorAction SilentlyContinue",
        name=APP, listed=LISTED,
    )  # fmt: skip
    sys.stdout = sys.stderr = open(os.devnull, "w")  # (lets go of its log)
    shutil.rmtree(base(), ignore_errors=True)
    if frozen() and exe.parent == windows_home().resolve():  # its own folder, once this has closed
        subprocess.Popen(f'cmd /c ping -n 4 127.0.0.1 >nul & rmdir /s /q "{exe.parent}"', close_fds=True,
                         cwd=os.environ.get("SYSTEMROOT"), creationflags=NO_WINDOW)  # fmt: skip


def main() -> None:
    if frozen() and (sys.platform == "win32" or sys.stderr is None):  # (built for Windows it has nowhere to print)
        with contextlib.suppress(OSError):
            sys.stdout = sys.stderr = (base() / "app.log").open("w", encoding="utf-8", buffering=1)
    if "--uninstall" in sys.argv:
        if sys.platform == "win32":
            uninstall("--quiet" in sys.argv)
        return
    if move_in():
        return
    import updates

    try:
        if updates.put_in_place():
            return
    except Exception as exc:  # (never in the way of opening)
        print(f"Not updated: {exc!r}", file=sys.stderr)
    window = open_window()
    shown = threading.Event()
    window.events.shown += lambda: shown.set()

    def watch() -> None:
        if not shown.wait(45):
            cannot("it took too long")
            os._exit(1)

    threading.Thread(target=watch, daemon=True).start()

    def loaded() -> None:
        with contextlib.suppress(OSError):  # (the build that last opened: check_update.py)
            (base() / "opened.json").write_text(json.dumps({"number": updates.number()}), encoding="utf-8")

    window.events.loaded += loaded

    def work() -> None:
        updates.keep_current(lambda: window.evaluate_js("window.updateReady && updateReady()"))

    try:
        run_window(lambda: threading.Thread(target=work, daemon=True).start())
    except Exception as exc:
        cannot(str(exc))
        sys.exit(1)


def cannot(why: str) -> None:
    if sys.platform == "win32":
        tell(f"{APP} couldn't open its window ({why}). Install Microsoft Edge WebView2 from the page that opens next, "
             f"then open {APP} again.")  # fmt: skip
        webbrowser.open(WEBVIEW2)
    else:
        tell(f"{APP} couldn't open its window ({why}). Try opening it again.")


if __name__ == "__main__":
    sys.modules["app"] = sys.modules["__main__"]  # (sources.py's `app` is this one)
    if len(sys.argv) > 2 and sys.argv[1] == "--hello":
        from updates import hello

        hello(Path(sys.argv[2]))
        sys.exit(0)
    if len(sys.argv) > 2 and sys.argv[1] == "--self-test":
        from self_test import self_test

        sys.exit(self_test(Path(sys.argv[2]), live="--live" in sys.argv))
    main()
