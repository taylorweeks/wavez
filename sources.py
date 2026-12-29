"""Reads the songs of a playlist link from other services: names only, never their audio (that's Deezer's previews).
None has an open door for this, so it goes by their public pages. When YouTube or SoundCloud changes, a newer yt-dlp or
ytmusicapi (requirements.txt) fixes it; Apple Music and Spotify are read here."""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterator
from typing import Any

MOST = 5000  # songs read from one link
AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0 Safari/537.36"


class LinkError(Exception):
    """Why a link gave no songs, in words for the person who pasted it."""


CLOSED = "That playlist is private or doesn’t exist. Set it to public or unlisted, then try again."

NOISE = re.compile(
    r"\s*[(\[【][^)\]】]*\b(official|video|audio|lyrics?|visuali[sz]er|hd|hq|4k|mv|m/v|premiere|free (dl|download)|out now|"
    r"color coded|clip)\b[^)\]】]*[)\]】]|\s*\|\s*(official|lyrics?|audio|video|hd|hq|4k)\b.*$|"
    r"\s+[-–]?\s*official (music |lyric |hd )?(video|audio|visuali[sz]er)\s*$",
    re.I,
)


def upload(title: str, by: str) -> dict[str, str]:
    """A song from something someone uploaded, whose title is often "Artist - Song (Official Video)". `raw`: both names
    are only a guess, so the page goes by everything that's known (searchTrack)."""
    name = NOISE.sub("", title).strip() or title.strip()
    by = re.sub(r"(\s+-\s+Topic|\s*VEVO)$", "", by or "").strip()
    raw = f"{name} {by}".strip()
    if len(parts := re.split(r"\s+[-–—]\s+", name, maxsplit=1)) == 2:
        return {"title": parts[1], "artist": parts[0], "raw": raw}
    return {"title": name, "artist": by, "raw": raw}


# ---------- YouTube and YouTube Music ----------
def youtube(link: urllib.parse.SplitResult) -> dict[str, Any]:
    listed = urllib.parse.parse_qs(link.query).get("list", [""])[0]
    if not listed and (at := re.fullmatch(r"/browse/VL([\w-]+)", link.path)):
        listed = at[1]
    if not listed:
        raise LinkError("That’s a link to one video, not a playlist. Open the playlist and copy its link.")
    if listed in ("LM", "LL", "WL"):
        raise LinkError("Liked songs and Watch later are private to you. Copy them into a normal playlist, then paste its link.")
    if listed.startswith("RD") and not listed.startswith("RDCLAK"):
        raise LinkError("That’s an endless mix, which has no fixed songs. Paste a playlist link instead.")
    if not re.fullmatch(r"[\w-]{2,80}", listed):
        raise LinkError("That link doesn’t look right. Copy it again from the playlist’s Share button.")
    try:
        from ytmusicapi import YTMusic

        got = YTMusic().get_playlist(listed, limit=MOST)
        songs = []
        for t in got.get("tracks") or []:
            title, by = t.get("title") or "", ", ".join(a["name"] for a in t.get("artists") or [] if a.get("name"))
            if title and t.get("videoType") == "MUSIC_VIDEO_TYPE_ATV":  # (the label's own: its names are right)
                songs.append({"title": title, "artist": by})
            elif title and title not in ("[Deleted video]", "[Private video]"):
                songs.append(upload(title, by))
        if songs:
            return {"title": got.get("title") or "YouTube playlist", "songs": songs}
    except Exception as exc:  # (it fails in many ways; the other way in is tried)
        print(f"ytmusicapi: {exc!r}")
    got = _ydl().extract_info(f"https://www.youtube.com/playlist?list={listed}", download=False)
    songs = [upload(e["title"], e.get("channel") or e.get("uploader") or "") for e in (got or {}).get("entries") or []
             if e and e.get("title") and e["title"] not in ("[Deleted video]", "[Private video]")]  # fmt: skip
    return {"title": (got or {}).get("title") or "YouTube playlist", "songs": songs}


class _Quiet:
    def debug(self, _: str) -> None: ...
    def warning(self, _: str) -> None: ...
    def error(self, text: str) -> None:
        print(f"yt-dlp: {text}")


def _ydl() -> Any:
    from yt_dlp import YoutubeDL

    return YoutubeDL({"extract_flat": True, "skip_download": True, "playlistend": MOST, "logger": _Quiet(),
                      "cachedir": False, "socket_timeout": 20, "noplaylist": False})  # type: ignore[arg-type]  # fmt: skip


# ---------- SoundCloud ----------
def soundcloud(link: urllib.parse.SplitResult) -> dict[str, Any]:
    if link.hostname == "on.soundcloud.com":
        link = urllib.parse.urlsplit(landing(link.geturl(), "soundcloud.com"))
    if not re.match(r"/[\w-]+/sets/[\w:-]+", link.path):
        raise LinkError("Paste a link to a SoundCloud playlist, which has /sets/ in it. Single tracks and likes don’t work.")
    ie = _ydl().get_info_extractor("SoundcloudSet")
    kept: dict[str, Any] = {}

    def keep(playlist: dict[str, Any], token: str | None = None) -> Any:
        kept.update(playlist, token=token)
        return ie.playlist_result([], str(playlist["id"]), playlist.get("title"))

    ie._extract_set = keep
    ie.extract(f"https://soundcloud.com{link.path}")
    tracks = (kept.get("tracks") or [])[:MOST]
    # A set comes with only its first few tracks whole; the rest are asked for by number
    missing = [str(t["id"]) for t in tracks if not t.get("title") and t.get("id")]
    whole = {str(t.get("id")): t for t in tracks if t.get("title")}
    for i in range(0, len(missing), 50):
        query = {"ids": ",".join(missing[i : i + 50])}
        if kept.get("token"):
            query |= {"playlistId": str(kept["id"]), "playlistSecretToken": kept["token"]}
        for t in ie._call_api(ie._API_V2_BASE + "tracks", str(kept["id"]), "tracks", query=query, headers=ie._HEADERS):
            whole[str(t.get("id"))] = t
    songs = [soundcloud_song(whole[str(t["id"])]) for t in tracks if str(t.get("id")) in whole]
    return {"title": kept.get("title") or "SoundCloud playlist", "songs": songs}


def soundcloud_song(t: dict[str, Any]) -> dict[str, str]:
    said = t.get("publisher_metadata") or {}
    song = upload(t.get("title") or "", said.get("artist") or (t.get("user") or {}).get("username") or "")
    isrc = re.sub(r"[^A-Z0-9]", "", (said.get("isrc") or "").upper())
    if re.fullmatch(r"[A-Z]{2}[A-Z0-9]{3}\d{7}", isrc):
        song["isrc"] = isrc
    return song


# ---------- Apple Music ----------
def apple(link: urllib.parse.SplitResult) -> dict[str, Any]:
    if not re.search(r"/(playlist|album)/", link.path):
        raise LinkError("Paste a link to an Apple Music playlist or album. Use Share, then Copy Link.")
    return apple_page(read(f"https://music.apple.com{link.path}", "music.apple.com"))


def _dicts(node: Any) -> Iterator[dict[str, Any]]:
    if isinstance(node, dict):
        yield node
        for v in node.values():
            yield from _dicts(v)
    elif isinstance(node, list):
        for v in node:
            yield from _dicts(v)


def apple_page(html: str) -> dict[str, Any]:
    """The page carries what it shows as JSON; a song there is anything with its own title and artist."""
    import html as h

    name = re.search(r'<meta\s+(?:property|name)="(?:og|apple):title"\s+content="([^"]*)"', html)
    title = re.sub(r"\s+(on|by .* on) Apple Music$", "", h.unescape(name[1])).strip() if name else ""
    data = re.search(r'<script[^>]*id="serialized-server-data"[^>]*>(.*?)</script>', html, re.S)
    songs, seen = [], set()
    for d in _dicts(json.loads(data[1])) if data else ():
        t, a = d.get("title"), d.get("artistName")
        if isinstance(t, str) and isinstance(a, str) and t and a and (t, a) not in seen:
            seen.add((t, a))
            songs.append({"title": t, "artist": a})
    return {"title": title or "Apple Music playlist", "songs": songs[:MOST]}


# ---------- Spotify ----------
def tell(done: int, of: int) -> None:
    """How far a long read has got (read_link puts this in the window)."""


def spotify(link: urllib.parse.SplitResult) -> dict[str, Any]:
    """From the page Spotify offers for showing a playlist on other sites; the rest of a long one from its own (spotify_all.py).
    Public ones only."""
    if link.hostname in ("spotify.link", "spotify.app.link"):
        link = urllib.parse.urlsplit(landing(link.geturl(), "spotify.link", "spotify.app.link", "open.spotify.com"))
    if not (at := re.search(r"/(playlist|album)/([A-Za-z0-9]{22})(?![A-Za-z0-9])", link.path)):
        raise LinkError("Paste a link to a Spotify playlist or album. Liked Songs has no link: copy them into a playlist first.")
    got = spotify_page(read(f"https://open.spotify.com/embed/{at[1]}/{at[2]}", "open.spotify.com"))
    # That page shows 50 or 100 at most, counting any that can't be played: so with that many there may be more
    if got.pop("listed") >= 50 and at[1] == "playlist":
        from spotify_all import every_song

        try:
            songs, missed = every_song(at[2], MOST, tell)
        except Exception as exc:
            print(f"Spotify's page: {exc!r}")
            songs, missed = [], -1
        if len(songs) >= len(got["songs"]) or not missed:
            got["songs"] = songs
        if missed:  # (never played as if it were the whole playlist: the page asks)
            got["part"] = max(missed, 0)
    return got


def spotify_page(html: str) -> dict[str, Any]:
    data = re.search(r'<script[^>]*id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    title, songs, listed = "", [], 0
    for d in _dicts(json.loads(data[1])) if data else ():
        name, by = d.get("title"), d.get("subtitle")
        if isinstance(d.get("trackList"), list):
            title, listed = title or str(d.get("name") or name or ""), max(listed, len(d["trackList"]))
        if str(d.get("uri")).startswith("spotify:track:") and isinstance(name, str) and name and isinstance(by, str):
            songs.append({"title": name, "artist": re.sub(r"\s+", " ", by).strip()})
    return {"title": title or "Spotify playlist", "songs": songs[:MOST], "listed": listed}


# ---------- pages ----------
def _within(url: str, host: str) -> bool:
    at = urllib.parse.urlsplit(url)
    return at.scheme == "https" and (at.hostname == host or (at.hostname or "").endswith("." + host))


def _open(url: str, *hosts: str) -> Any:
    """A page, wherever it leads as long as that's still one of `hosts`'."""
    from app import TLS

    class Stay(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> Any:
            if not any(_within(newurl, host) for host in hosts):
                raise LinkError("That link leads somewhere else. Copy the playlist’s own link.")
            return super().redirect_request(req, fp, code, msg, headers, newurl)

    opener = urllib.request.build_opener(urllib.request.HTTPSHandler(context=TLS), Stay())
    return opener.open(urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept-Language": "en"}), timeout=20)


def read(url: str, host: str) -> str:
    with _open(url, host) as got:
        return got.read(30_000_000).decode("utf-8", "replace")


def landing(url: str, *hosts: str) -> str:
    """Where a short link leads."""
    with _open(url, *hosts) as got:
        return got.geturl()


def deezer_short(link: urllib.parse.SplitResult) -> dict[str, Any]:
    if not (at := re.search(r"/playlist/(\d+)", landing(link.geturl(), "deezer.com"))):
        raise LinkError("That Deezer link isn’t to a playlist.")
    return {"deezer": at[1]}


HOSTS: tuple[tuple[str, Callable[[urllib.parse.SplitResult], dict[str, Any]]], ...] = (
    ("youtube.com", youtube), ("youtu.be", youtube), ("soundcloud.com", soundcloud), ("music.apple.com", apple),
    ("open.spotify.com", spotify), ("spotify.link", spotify), ("spotify.app.link", spotify),
    ("link.deezer.com", deezer_short),
)  # fmt: skip


def _tidy(url: str) -> str:
    url = re.sub(r"^spotify:(playlist|album):", r"https://open.spotify.com/\1/", url.strip())
    if not re.match(r"https?://", url):
        url = "https://" + url
    return re.sub(r"^http://", "https://", url)


def place(url: str) -> str:
    """What a link points at, without the parts that differ each time it's shared."""
    link = urllib.parse.urlsplit(_tidy(url))
    listed = urllib.parse.parse_qs(link.query).get("list", [""])[0]
    return f"{(link.hostname or '').removeprefix('www.')}{link.path.rstrip('/')}" + (f"?{listed}" if listed else "")


def songs_from(url: str) -> dict[str, Any]:
    """{title, songs: [{title, artist, raw?, isrc?}]}, or {deezer: id}, or {error}."""
    url = _tidy(url)
    try:
        link = urllib.parse.urlsplit(url)
        way = next((way for host, way in HOSTS if _within(url, host)), None)
        if way is None:
            raise LinkError("That isn’t a playlist link this app can open.")
        got = way(link)
        if "deezer" not in got and len(got["songs"]) < 2:
            raise LinkError(CLOSED if not got["songs"] else "That playlist needs at least two songs.")
        return got
    except LinkError as exc:
        return {"error": str(exc)}
    except urllib.error.HTTPError as exc:
        return {"error": CLOSED if exc.code in (401, 403, 404, 410) else "That service didn’t answer. Try again in a minute."}
    except Exception as exc:
        print(f"Link: {exc!r}")
        text = str(exc)
        if re.search(r"private|not exist|unavailable|404|403|not found", text, re.I):
            return {"error": CLOSED}
        return {"error": "Couldn’t read that playlist. Check your internet connection and try again."}
