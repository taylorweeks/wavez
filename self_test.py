"""The built app checked on the machine that builds it (build.yml): its real window opens and a round is played in it,
start to finish, against a stand-in for Deezer. With --live, against Deezer itself."""

from __future__ import annotations

import io
import json
import math
import os
import struct
import sys
import tempfile
import time
import wave
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

# (public playlists on the other services, read with --live)
LINKS = ("https://music.youtube.com/playlist?list=PLQwVIlKxHM6qv-o99iX9R85og7IzF9YS_",
         "https://soundcloud.com/the-concept-band/sets/the-royal-concept-ep",
         "https://music.apple.com/us/playlist/todays-hits/pl.f4d106fed2bd41149aaacabb233eb5eb",
         "https://open.spotify.com/playlist/37i9dQZF1DWXRqgorJj26U")  # fmt: skip
SONGS = [("Marigold Avenue", "The Lantern Club"), ("Paper Boats", "Oda Reyes"), ("Cold Coffee", "Night Bus")]


def tone() -> bytes:
    """A second of silence, then a tone: 20 seconds in all."""
    out, rate = io.BytesIO(), 8000
    with wave.open(out, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<h", 0 if i < rate else int(12000 * math.sin(i / 3))) for i in range(rate * 20)))
    return out.getvalue()


def stand_in(url: str, most: int) -> bytes:
    at, sound = urlsplit(url), tone() if ".dzcdn.net/" in url else b""
    if sound:
        return sound
    tracks = [{"id": 11 + i, "title": t, "artist": {"name": a}, "link": "https://www.deezer.com/track/1",
               "preview": f"https://cdnt-preview.dzcdn.net/{i}.mp3", "album": {}} for i, (t, a) in enumerate(SONGS)]  # fmt: skip
    if at.path == "/playlist/1234567":
        got: Any = {"id": 1234567, "title": "Road trip", "nb_tracks": 3, "tracks": {"data": tracks}}
    elif at.path.startswith("/track/"):
        got = next(t for t in tracks if str(t["id"]) == at.path.split("/")[-1])
    else:
        got = {"error": {"code": 800, "message": "no data"}}
    return json.dumps(got).encode()


def readers() -> bool:
    """What reads other services' links is all inside the built app."""
    from yt_dlp import YoutubeDL
    from ytmusicapi import YTMusic

    return bool(YoutubeDL({"quiet": True}).get_info_extractor("SoundcloudSet") and YTMusic.get_playlist)


def remembers(app: Any) -> bool:
    """A playlist read whole is there again by any link to it; one that only partly loaded, or failed, changes nothing."""
    import sources

    real, link = sources.songs_from, "https://open.spotify.com/playlist/0000000000000000000000"
    whole = {"title": "Kept \u221e", "songs": [{"title": t, "artist": a} for t, a in SONGS]}
    try:
        before = app.read_link(link, True)
        for got in (whole, {**whole, "songs": whole["songs"][:2], "part": 9}, {"error": "no"}):
            sources.songs_from = lambda _, got=got: got
            app.read_link(link + "?si=abc")
        return before == "null" and json.loads(app.read_link("spotify:playlist:0000000000000000000000", True)) == whole
    finally:
        sources.songs_from = real


def self_test(out: Path, live: bool = False) -> int:
    folder = Path(tempfile.mkdtemp(prefix="wavez-test-"))
    os.environ.update(LOCALAPPDATA=str(folder), XDG_DATA_HOME=str(folder))
    app = sys.modules["__main__"]
    setattr(app, "base", lambda: folder)
    if not live:
        setattr(app, "fetch", stand_in)
    found: dict[str, Any] = {}
    window = app.open_window()

    def js(script: str) -> Any:
        return window.evaluate_js(script)

    def wait(script: str, seconds: float = 40) -> Any:
        end = time.time() + seconds
        while time.time() < end:
            try:
                if got := js(script):
                    return got
            except Exception as exc:  # (not ready yet)
                found["last_error"] = str(exc)[:200]
            time.sleep(0.3)
        return None

    def run() -> None:
        try:
            found["bridge"] = bool(wait("!!(window.pywebview && pywebview.api && pywebview.api.deezer)"))
            found["only_ours"] = wait("Object.keys(pywebview.api).sort().join()") == "deezer,preview,read_link,restart,save"
            found["fonts"] = bool(wait("document.fonts.check('20px \"Rethink Sans\"') && document.fonts.size >= 3"))
            found["opens_right"] = js("document.getElementById('card').hidden && document.getElementById('controls').hidden && !document.getElementById('pick').hidden")
            words = "https://www.deezer.com/playlist/" + ("3155776842" if live else "1234567")
            js(f"document.getElementById('find').value='{words}';document.querySelector('#findForm button').click();1")
            found["online"] = js("typeof window.Peer") == "function" and js("typeof RTCPeerConnection") == "function"
            found["lobby"] = bool(wait("document.getElementById('card').dataset.at==='lobby' && !document.getElementById('begin').disabled && !!document.getElementById('begin').offsetParent", 60))
            js("document.getElementById('begin').click();1")
            # (Play turns on only once a preview was fetched and decoded)
            found["song_ready"] = bool(wait("!document.getElementById('card').hidden && !!document.getElementById('count').textContent && !document.getElementById('play').disabled", 60))
            found["playlist"] = js("document.getElementById('line1').textContent")
            js("document.getElementById('skip').click();1")
            found["skips"] = bool(wait("document.getElementById('lines').children[0].className==='skip'"))
            js("document.getElementById('giveUp').click();1")
            found["reveals"] = bool(wait("!document.getElementById('result').hidden && document.getElementById('rTitle').textContent"))
            js("document.getElementById('vol').value='0.5';document.getElementById('vol').dispatchEvent(new Event('input'));1")
            end = time.time() + 10
            while time.time() < end and app.saved().get("vol") != 0.5:
                time.sleep(0.2)
            found["saves"] = app.saved().get("vol") == 0.5 and bool(app.saved().get("recent"))
            found["link_readers"] = readers()
            found["remembers"] = remembers(app)
            if live:
                found["deezer_ms"] = []  # (the first opens the connection, the others go on with it)
                for _ in range(5):
                    began = time.time()
                    app.deezer("track/3135556", "")
                    found["deezer_ms"].append(round((time.time() - began) * 1000))
                for link in LINKS:
                    got = json.loads(app.read_link(link))
                    if "part" not in got and "error" not in got and json.loads(app.read_link(link, True)) != got:
                        found["remembers"] = False
                    if "spotify" in link:  # (a playlist of 200: past the 100 its first page shows)
                        found["all_of_spotify"] = len(got.get("songs") or []) > 150
                    found[link.split("/")[2]] = got.get("error") or f"{got['title']}: {len(got['songs'])} songs, first {got['songs'][0]}"
                # two services in one game, as a person adds them
                js("document.getElementById('change').click();1")
                for link in (next(x for x in LINKS if "spotify" in x), next(x for x in LINKS if "music.youtube" in x)):
                    js(f"document.getElementById('find').value={json.dumps(link)};document.getElementById('addList').click();1")
                js("document.querySelector('#findForm .main').click();1")
                began = time.time()
                wait("document.getElementById('card').dataset.at==='lobby' && !document.getElementById('card').hidden", 90)
                found["lobby_seconds"] = round(time.time() - began, 1)  # (both were read just now, so they're remembered)
                wait("!document.getElementById('begin').disabled", 90)
                found["checked_seconds"] = round(time.time() - began, 1)
                found["checked"] = "check" not in (js("document.getElementById('setupNote').textContent") or "check")
                found["mix"] = js("[...document.querySelectorAll('#lists li>span')].map(x => x.innerText).join(' + ') + ' = ' + document.getElementById('line1').textContent + ', ' + document.getElementById('setupNote').textContent")
                js("document.getElementById('begin').click();1")
                found["mix_plays"] = bool(wait("document.getElementById('card').dataset.at==='play' && !!document.getElementById('count').textContent && !document.getElementById('play').disabled", 60))
            found["errors"] = json.loads(js("JSON.stringify(WAVEZ.errors)"))
            found["clean"] = not found["errors"]
            # (said, not checked: a build machine may have no sound)
            found["message"] = js("document.getElementById('msg').textContent + document.getElementById('findMsg').textContent")
        except Exception as exc:
            found["error"] = repr(exc)
        finally:
            out.write_text(json.dumps(found, indent=1), encoding="utf-8")
            window.destroy()

    app.run_window(run)
    print(out.read_text(encoding="utf-8") if out.exists() else "{}")
    checks = ("bridge", "lobby", "only_ours", "fonts", "song_ready", "skips", "reveals", "saves", "link_readers", "remembers", "online", "opens_right", "clean", *(["all_of_spotify", "mix_plays", "checked"] if live else []))
    return 0 if out.exists() and all(found.get(k) for k in checks) else 1
