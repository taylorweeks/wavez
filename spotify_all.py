"""Every song of a long Spotify playlist. The page Spotify offers to other sites stops at 100, but its own page for a public
playlist has them all, drawn a screenful at a time as you scroll. So that page is opened in a window of the app's that isn't
shown, signed in to nothing, and read from top to bottom."""

from __future__ import annotations

import json
import sys
import time
from collections.abc import Callable
from typing import Any

import webview

PAGE = "https://open.spotify.com/playlist/"
FIRST_SONGS_SECONDS = 30.0  # the page not showing a song this long after it was opened: given up on
STUCK_SECONDS = 12.0  # nor a new one this long

# Reads the songs now drawn, then scrolls to the first one not read yet. Its answer: how many rows there are, how many were
# read, and the songs new since last time, each by its row.
READ = """(() => {
  const w = window.wavezRead ??= {seen: {}, sent: {}, tries: 0, at: 0};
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
  let next = 1; while (w.seen[next]) next++;
  if (next === w.at && ++w.tries > 20) { w.seen[next] = ['', '']; w.tries = 0; } else if (next !== w.at) { w.at = next; w.tries = 0; }
  if (first && next <= total) {
    let box = grid.parentElement;
    while (box && !(box.scrollHeight > box.clientHeight + 60 && /auto|scroll/.test(getComputedStyle(box).overflowY))) box = box.parentElement;
    box ||= document.scrollingElement;
    const top = first[0].getBoundingClientRect().top - box.getBoundingClientRect().top + (next - first[1]) * tall;
    box.scrollBy(0, top - 120 - (w.tries % 3) * 40);
  }
  const songs = Object.entries(w.seen).filter(([n]) => !w.sent[n]); for (const [n] of songs) w.sent[n] = 1;
  return JSON.stringify({rows: total, read: next - 1, songs});
})()"""


def every_song(playlist: str, most: int, tell: Callable[[int, int], None] = lambda done, of: None) -> list[dict[str, str]]:
    """Its songs in order, or as many as could be read ([]: none)."""
    if not webview.windows:
        return []
    main = webview.windows[0]
    window: Any = webview.create_window("Reading the playlist", PAGE + playlist, hidden=True, width=1100, height=1000, focus=False)
    songs: dict[int, dict[str, str]] = {}
    began = moved = time.time()
    last = -1
    try:
        while not main.events.closed.is_set():
            time.sleep(0.2)
            try:
                got = json.loads(window.evaluate_js(READ) or "{}")
            except Exception:  # (the page isn't there yet)
                got = {}
            for n, (name, by) in got.get("songs") or []:
                if name:
                    songs[int(n)] = {"title": str(name), "artist": str(by)}
            rows, done = int(got.get("rows") or 0), int(got.get("read") or 0)
            now = time.time()
            if done != last:
                last, moved = done, now
                if rows:
                    tell(min(done, rows), rows)
            if rows and done >= min(rows, most):
                break
            if now - moved > (STUCK_SECONDS if done > 0 else FIRST_SONGS_SECONDS):
                print(f"Spotify's page stopped at {done} of {rows} after {now - began:.0f}s", file=sys.stderr)
                break
    finally:
        window.destroy()
    return [songs[n] for n in sorted(songs)][:most]
