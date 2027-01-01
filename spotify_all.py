"""Every song of a long Spotify playlist. The page Spotify offers to other sites stops at 100, but its own page for a public
playlist has them all, drawn a screenful at a time as you scroll. So that page is opened out of sight, signed in to
nothing, and read from top to bottom."""

from __future__ import annotations

import contextlib
import json
import sys
import threading
import time
from collections.abc import Callable
from typing import Any

import webview

PAGE = "https://open.spotify.com/playlist/"
FIRST_SONGS_SECONDS = 30.0  # the page not showing a song this long after it was opened: given up on
STUCK_SECONDS = 10.0  # nor a new one this long: opened again, to go on from there
AGAIN = 3  # as many times in a row, then given up on
AWAY_SECONDS = 300.0  # but this long while the app itself is out of sight, as the page may stand still until it's back

# Reads the songs now drawn, then scrolls to the first one not read yet. Its answer: how many rows there are, how many were
# read, and the songs new since last time, each by its row.
READ = """(() => {
  const w = window.wavezRead ??= {seen: {}, sent: {}, tries: 0, at: 0, from: FROM};
  const grid = document.querySelector('[data-testid="playlist-tracklist"]') || document.querySelector('[role=grid][aria-rowcount]');
  if (!grid) return JSON.stringify({rows: 0, read: 0, songs: []});
  const total = Math.max(0, (+grid.getAttribute('aria-rowcount') || 0) - 1);
  let tall = 56, first = null;
  for (const row of grid.querySelectorAll('[data-testid="tracklist-row"]')) {
    const n = +(row.closest('[role=row]')?.getAttribute('aria-rowindex')) - 1; if (!(n > 0)) continue;
    const name = row.querySelector('a[href*="/track/"]')?.textContent?.trim() || '';
    const by = [...new Set([...row.querySelectorAll('a[href*="/artist/"]')].map(a => a.textContent.trim()))].join(', ');
    tall = row.getBoundingClientRect().height || tall; first ??= [row, n];
    if (name || !w.seen[n]) w.seen[n] = [name.slice(0, 300), by.slice(0, 300)];
  }
  let next = w.from + 1; while (w.seen[next]) next++;
  const beyond = Object.keys(w.seen).some(n => +n > next);   // (only a row the page has gone past may be given up on)
  if (next === w.at && ++w.tries > 20 && beyond) { w.seen[next] = ['', '']; w.tries = 0; }
  const on = next !== w.at; if (on) { w.at = next; w.tries = 0; }
  // (then it's left alone: the page fetches the next songs only once it has stood still. After 3 seconds, a nudge)
  if (first && next <= total && (on || w.tries % 15 === 0)) {
    let box = grid.parentElement;
    while (box && !(box.scrollHeight > box.clientHeight + 60 && /auto|scroll/.test(getComputedStyle(box).overflowY))) box = box.parentElement;
    box ||= document.scrollingElement;
    const top = first[0].getBoundingClientRect().top - box.getBoundingClientRect().top + (next - first[1]) * tall;
    box.scrollBy(0, top - 120 - (w.tries % 30 ? 400 : 0));
    box.dispatchEvent(new Event('scroll'));   // (a window that isn't shown may not send its own)
  }
  const songs = Object.entries(w.seen).filter(([n]) => !w.sent[n]); for (const [n] of songs) w.sent[n] = 1;
  return JSON.stringify({rows: total, read: next - 1, songs, drawn: grid.querySelectorAll('[data-testid="tracklist-row"]').length, tall: innerHeight, unseen: document.hidden});
})()"""


class InWindow:
    """The page in a window of its own, off the screen. (Not hidden: then nothing is drawn, and so nothing can be read.)"""

    def __init__(self, url: str) -> None:
        self.window: Any = webview.create_window("Reading the playlist", url, width=1100, height=1000, focus=False, x=-12000, y=0)

    def run(self, script: str) -> Any:
        return self.window.run_js(script)

    def close(self) -> None:
        self.window.destroy()


class Behind:
    """On a Mac, the page behind the game in the app's own window, which covers it. (There a second window can't be off the
    screen, and becomes a tab when the app fills the screen.)"""

    # (a Mac's web view says it's no browser Spotify knows, and gets no page)
    AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.6 Safari/605.1.15"

    def __init__(self, url: str) -> None:
        self.view: Any = None
        self._on_main(lambda: self._open(url))

    @staticmethod
    def _on_main(work: Callable[[], None]) -> None:
        """Windows and pages may only be touched from the app's main thread."""
        from PyObjCTools import AppHelper

        done, failed = threading.Event(), []

        def do() -> None:
            try:
                work()
            except Exception as exc:
                failed.append(exc)
            finally:
                done.set()

        AppHelper.callAfter(do)
        if not done.wait(20):
            raise TimeoutError("the app's window doesn't answer")
        if failed:
            raise failed[0]

    def _open(self, url: str) -> None:
        import AppKit
        import WebKit

        window: Any = webview.windows[0].native
        game = window.contentView()
        config = WebKit.WKWebViewConfiguration.alloc().init()
        config.setWebsiteDataStore_(WebKit.WKWebsiteDataStore.nonPersistentDataStore())
        size = AppKit.NSMakeRect(0, 0, 1100, max(300, game.frame().size.height - 80))  # (short of the title bar, which lets what's behind it show)
        self.view = WebKit.WKWebView.alloc().initWithFrame_configuration_(size, config)
        self.view.setCustomUserAgent_(self.AGENT)
        # (so it's read on when other windows cover the app; a Mac that doesn't know this goes on once the app is seen again)
        with contextlib.suppress(Exception):
            self.view._setWindowOcclusionDetectionEnabled_(False)
        game.superview().addSubview_positioned_relativeTo_(self.view, AppKit.NSWindowBelow, game)
        self.view.loadRequest_(AppKit.NSURLRequest.requestWithURL_(AppKit.NSURL.URLWithString_(url)))

    def run(self, script: str) -> Any:
        got: list[Any] = []
        done = threading.Event()

        def answer(result: Any, _error: Any) -> None:
            got.append(result)
            done.set()

        self._on_main(lambda: self.view.evaluateJavaScript_completionHandler_(script, answer))
        done.wait(10)
        return got[0] if got else None

    def close(self) -> None:
        def remove() -> None:
            self.view.stopLoading()
            self.view.removeFromSuperview()
            self.view = None

        if self.view is not None:
            self._on_main(remove)


def every_song(playlist: str, most: int, tell: Callable[[int, int], None]) -> tuple[list[dict[str, str]], int]:
    """Its songs in order, and how many it says it has when some of them couldn't be reached (0: these are all)."""
    if not webview.windows:
        return [], -1
    main = webview.windows[0]
    out_of_sight = Behind if sys.platform == "darwin" else InWindow
    page = out_of_sight(PAGE + playlist)
    songs: dict[int, dict[str, str]] = {}
    began = moved = time.time()
    last, again, missed = -1, 0, -1
    try:
        while not main.events.closed.is_set():
            time.sleep(0.2)
            try:
                got = json.loads(page.run(READ.replace("FROM", str(max(last, 0)))) or "{}")
            except Exception:  # (the page isn't there yet)
                got = {}
            for n, (name, by) in got.get("songs") or []:
                if name:
                    songs[int(n)] = {"title": str(name), "artist": str(by)}
            rows, done = int(got.get("rows") or 0), int(got.get("read") or 0)
            now = time.time()
            if done > last:
                last, moved, again = done, now, 0
                if rows:
                    tell(min(done, rows), rows)
            if rows and done >= min(rows, most):
                missed = 0
                break
            missed = rows or missed
            if now - moved > (AWAY_SECONDS if got.get("unseen") else STUCK_SECONDS if done > 0 else FIRST_SONGS_SECONDS):
                print(f"Spotify's page stopped at {last} of {rows} after {now - began:.0f}s: {json.dumps(got)[:300]}", file=sys.stderr)
                if again == AGAIN:
                    break
                again, moved = again + 1, now
                with contextlib.suppress(Exception):
                    page.close()
                page = out_of_sight(PAGE + playlist)
    finally:
        with contextlib.suppress(Exception):
            page.close()
    return [songs[n] for n in sorted(songs)][:most], missed
