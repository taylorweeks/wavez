"""The app's own code, without its window or the internet: addresses it may open, what it saves, links, and updates."""

import hashlib
import http.server
import json
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

sys.path.insert(0, str(Path(__file__).parents[1]))
os.environ.update(no_proxy="127.0.0.1")
import app
import sources
import updates

BIG = b"x" * 100_000
SPOTIFY = "https://open.spotify.com/playlist/" + "A" * 22


class Stand(http.server.BaseHTTPRequestHandler):
    """A website on this computer. /to?<address> leads there."""

    def do_GET(self) -> None:
        path, _, rest = self.path.partition("?")
        self.send_response({"/to": 302, "/gone": 404, "/broken": 500}.get(path, 200))
        if path == "/to":
            self.send_header("Location", rest)
        self.end_headers()
        self.wfile.write(BIG if path == "/big" else json.dumps(self.server.latest).encode() if path == "/latest" else b"hello")  # type: ignore[attr-defined]

    def log_message(self, *_: object) -> None: ...


class AppTest(unittest.TestCase):
    site: str
    server: http.server.ThreadingHTTPServer

    @classmethod
    def setUpClass(cls) -> None:
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Stand)
        cls.site = f"http://127.0.0.1:{cls.server.server_address[1]}"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.enterContext(mock.patch.object(app, "base", lambda: self.folder))
        self.enterContext(mock.patch("sys.stderr"))
        self.enterContext(mock.patch("builtins.print"))

    # ---------- opening addresses ----------
    def test_redirects_only_where_allowed(self) -> None:
        with app.visit(f"{self.site}/to?/there", lambda to: to == f"{self.site}/there") as got:
            self.assertEqual(got.read(), b"hello")
        with self.assertRaises(OSError):
            app.visit(f"{self.site}/to?/there", lambda to: False)

    def test_too_much_is_refused(self) -> None:
        self.assertEqual(app.fetch(f"{self.site}/big", len(BIG)), BIG)
        with self.assertRaises(OSError):
            app.fetch(f"{self.site}/big", len(BIG) - 1)

    def test_sound_only_from_deezer(self) -> None:
        self.assertTrue(app.is_deezer_audio("https://cdnt-preview.dzcdn.net/a.mp3"))
        for url in (
            "http://a.dzcdn.net/a",
            "https://dzcdn.net.evil.com/a",
            "https://evildzcdn.net/a",
            "https://evil.com/.dzcdn.net/",
            "file:///etc/passwd",
            "https://[",
            "",
        ):
            self.assertFalse(app.is_deezer_audio(url), url)
            self.assertIsNone(app.preview(url))

    def test_only_the_requests_it_makes(self) -> None:
        for path in ("user/me", "search/playlist", "playlist/1/../../user", "track/isrc:x", "playlist/1?x", "search\n"):
            with self.assertRaises(ValueError, msg=path):
                app.deezer(path, "")
        for answer in (OSError("offline"), [b"not json"]):
            with mock.patch.object(app, "fetch", side_effect=answer):
                self.assertIsNone(app.deezer("track/1", ""))

    # ---------- what it saves ----------
    def test_saves_and_survives_a_broken_file(self) -> None:
        self.assertEqual(app.saved(), {})
        app.save('{"streak": 3, "name": "</script>Zoe"}')
        self.assertEqual(app.saved()["streak"], 3)
        self.assertEqual([f.name for f in self.folder.iterdir()], ["saved.json"])
        self.assertNotIn("</script>Zoe", app.page())
        for wrong in ("[1]", "{half"):
            with self.assertRaises(ValueError):
                app.save(wrong)
        self.assertEqual(app.saved()["streak"], 3)
        (self.folder / "saved.json").write_text("{half")
        self.assertEqual(app.saved(), {})

    def test_remembers_whole_playlists_only(self) -> None:
        whole = {"title": "Kept ∞", "songs": [{"title": "a", "artist": "b"}, {"title": "c", "artist": "d"}]}
        self.assertEqual(app.read_link(SPOTIFY, True), "null")
        for got in (whole, {**whole, "songs": whole["songs"][:1], "part": 9}, {"error": "no"}, {"deezer": "1"}):
            with mock.patch.object(sources, "songs_from", return_value=got):
                self.assertEqual(json.loads(app.read_link(SPOTIFY + "?si=abc")), got)
        self.assertEqual(json.loads(app.read_link("spotify:playlist:" + "A" * 22, True)), whole)
        next((self.folder / "playlists").iterdir()).write_text("{half")
        self.assertEqual(app.read_link(SPOTIFY, True), "null")

    def test_forgets_the_oldest(self) -> None:
        with mock.patch.object(app, "REMEMBERED", 3), mock.patch.object(sources, "songs_from", return_value={"songs": [1]}):
            for i in range(5):
                app.read_link(f"https://soundcloud.com/a/sets/{i}")
                os.utime(app._remembered(f"https://soundcloud.com/a/sets/{i}"), (i, i))
        self.assertEqual([app.read_link(f"https://soundcloud.com/a/sets/{i}", True) != "null" for i in range(5)], [False, False, True, True, True])

    # ---------- links ----------
    def test_same_playlist_by_any_link(self) -> None:
        same = [
            ("https://www.youtube.com/playlist?list=PL1&si=x", "youtube.com/playlist?list=PL1"),
            ("http://music.apple.com/us/playlist/x/pl.1/", "https://music.apple.com/us/playlist/x/pl.1?l=en"),
        ]
        for a, b in same:
            self.assertEqual(sources.place(a), sources.place(b))
        self.assertNotEqual(sources.place("https://youtube.com/playlist?list=PL1"), sources.place("https://youtube.com/playlist?list=PL2"))

    def test_wrong_links_say_why(self) -> None:
        for link, said in {
            "https://evil.com/playlist/1": "isn’t a playlist link", "https://youtube.com.evil.com/playlist?list=PL1": "isn’t a playlist link",
            "https://youtu.be/abc": "one video", "https://youtube.com/playlist?list=WL": "private to you", "https://youtube.com/watch?list=RDabc": "endless mix",
            "https://soundcloud.com/a/likes": "/sets/", "https://music.apple.com/us/artist/1": "Apple Music playlist", "https://open.spotify.com/track/1": "Spotify playlist",
        }.items():  # fmt: skip
            self.assertIn(said, sources.songs_from(link)["error"], link)

    def test_when_a_site_fails(self) -> None:
        for path, said in {"/gone": "private or doesn’t exist", "/broken": "didn’t answer", "/to?https://evil.com/": "leads somewhere else"}.items():
            with mock.patch.object(sources, "HOSTS", (("a.test", lambda _, path=path: sources.read(self.site + path, "a.test")),)):
                self.assertIn(said, sources.songs_from("https://a.test/")["error"])

    def test_song_names_from_uploads(self) -> None:
        for title, by, song in [
            ("Night Bus - Glass Elevator (Official Video) [HD]", "x", ("Glass Elevator", "Night Bus")), ("Cold Coffee", "Night Bus - Topic", ("Cold Coffee", "Night Bus")),
            ("Tyre Swing | Official Audio", "OdaReyesVEVO", ("Tyre Swing", "OdaReyes")), ("Song (Live at Home)", "A", ("Song (Live at Home)", "A")), ("(Official Video)", "A", ("(Official Video)", "A")),
        ]:  # fmt: skip
            got = sources.upload(title, by)
            self.assertEqual((got["title"], got["artist"]), song)

    def test_reads_the_services_pages(self) -> None:
        tracks = [{"uri": "spotify:track:1", "title": "Ünder", "subtitle": "A,\u00a0B"}, {"uri": "spotify:track:2", "title": "", "subtitle": "C"}]
        page = f'<script id="__NEXT_DATA__" type="x">{json.dumps({"p": {"name": "Mix", "trackList": tracks}})}</script>'
        self.assertEqual(sources.spotify_page(page), {"title": "Mix", "songs": [{"title": "Ünder", "artist": "A, B"}], "listed": 2})
        songs = [{"title": "One", "artistName": "A"}, {"title": "One", "artistName": "A"}, {"title": "Two", "artistName": "B"}, {"title": "No artist"}]
        page = f'<meta property="og:title" content="Hits &amp; more on Apple Music"><script id="serialized-server-data">{json.dumps(songs)}</script>'
        self.assertEqual(sources.apple_page(page), {"title": "Hits & more", "songs": [{"title": "One", "artist": "A"}, {"title": "Two", "artist": "B"}]})
        self.assertEqual((sources.spotify_page("")["songs"], sources.apple_page("")["songs"]), ([], []))

    # ---------- updates ----------
    def test_updates_only_from_github(self) -> None:
        for url in ("https://github.com/a", "https://api.github.com/a", "https://objects.githubusercontent.com/a"):
            self.assertTrue(updates.allowed(url), url)
        for url in (
            "http://github.com/a",
            "https://github.com.evil.com/a",
            "https://evilgithubusercontent.com/a",
            "https://gist.github.com/a",
            "http://127.0.0.1:1/",
        ):
            self.assertFalse(updates.allowed(url), url)

    def test_a_download_has_to_be_exactly_right(self) -> None:
        right, file = hashlib.sha256(BIG).hexdigest(), self.folder / "new"
        with mock.patch.object(updates, "TEST", self.site):
            updates._fetch(f"{self.site}/big", file, len(BIG), right)
            self.assertEqual(file.read_bytes(), BIG)
            for size, digest in ((len(BIG), "0" * 64), (len(BIG) - 1, right), (len(BIG) + 1, right)):
                with self.assertRaises(ValueError):
                    updates._fetch(f"{self.site}/big", file, size, digest)

    def test_the_newest_release(self) -> None:
        file = {"name": "Wavez.exe", "size": 5, "digest": "sha256:" + "a" * 64, "browser_download_url": "u"}
        good = {"tag_name": "build-20.3", "assets": [{"name": "other"}, file]}
        with mock.patch.object(updates, "TEST", f"{self.site}/latest"), mock.patch.object(updates, "ASSET", "Wavez.exe"):
            self.server.latest = good  # type: ignore[attr-defined]
            self.assertEqual(updates.newest(), (20, "u", 5, "a" * 64))
            wrong: Any
            for wrong in (
                {"tag_name": "v1"},
                {"assets": []},
                {"assets": [{**file, "digest": None}]},
                {"assets": [{**file, "size": updates.MOST + 1}]},
                {"assets": None},
            ):
                self.server.latest = {**good, **wrong}  # type: ignore[attr-defined]
                self.assertIsNone(updates.newest(), wrong)

    def test_numbers(self) -> None:
        self.assertEqual(updates.ready(), 0)
        (self.folder / "update").mkdir()
        for text, number in (('{"number": 7}', 7), ("{half", 0), ("[]", 0), ('{"number": null}', 0)):
            (self.folder / "update" / "ready.json").write_text(text)
            self.assertEqual(updates.ready(), number)


if __name__ == "__main__":
    unittest.main()
