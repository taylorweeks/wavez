# Wavez

A guess-the-song game: you hear 0.1 seconds of a song from **a playlist you choose** and name it. Inspired by songspot.net, made
because its picks weren't random and its suggestions gave songs away.

- **Desktop app** (Mac .dmg, Windows .exe): hosts games, and reads Spotify, Apple Music, YouTube, YouTube Music, SoundCloud and Deezer
  links. It updates itself from this repository's releases.
- **Web page** (https://taylorweeks.github.io/wavez/, the `gh-pages` branch): the same `page.html`. Friends join there from an invite link
  and download nothing. By itself it can only open Deezer links, as a web page isn't allowed to read the other sites.

## Working with the owner

- Use short, plain words and lead with the outcome. Avoid jargon.
- Requests often come as screenshots and several messages in a row. Gather them all, do them all, and don't drop any.
- **Never push to `main` without a clear yes for that version.** A push to `main` releases it: every installed app updates itself.
  Work on a branch, test, say what changed, then ask.
- Say what was tested and what wasn't. If a task takes minutes, say why.
- He may be looking at the released version while newer work isn't out yet. Check which one a screenshot shows.

## Files

| File | What it is |
|---|---|
| `page.html` | The whole game: markup, styles and script. Used by both the app and the web page |
| `app.py` | The window (pywebview: the system's own web view, not Chrome), requests to Deezer, installing itself |
| `sources.py` | Playlist links from other services into song names (yt-dlp, ytmusicapi, page reading) |
| `spotify_all.py` | Every song of a long Spotify playlist, read from its public page |
| `build.py` | Builds the app with PyInstaller: `python build.py <number>` |
| `updates.py`, `check_update.py` | Self-updating, and the build's test of it |
| `self_test.py` | Plays a round in the built app (`python app.py --self-test out.json`, `--live` for real playlists) |
| `tests/` | The game tested in real browsers with a stand-in for Deezer |
| `.github/workflows/build.yml` | Builds and tests on Windows and Mac; on `main` also releases and publishes the page |

## Commands

```
pip install -r requirements.txt && python app.py      # run the app
cd tests && npm install && npx playwright install chromium && npm test    # everything, about a minute
node run.js duels coop                                # only some (inside tests/)
pip install -r tests/requirements.txt && python tests/test_app.py && ruff check && ruff format --check && mypy .    # the Python
```

Screenshots from the tests land in `tests/out/`. Look at them after changing how something looks. `run.js` runs three side by side,
each on its own port (`PEER_PORT`); a test started by itself uses 9111. `chaos.js` has players doing anything in any order, connections
dropping included, and checks that no game gets stuck and all screens agree: `SEED=5 SECS=60 node chaos.js` (`COOP=1` for co-op) plays it again.

## Releasing

1. Push a branch: GitHub builds and tests both apps, and releases nothing.
2. With a yes, fast-forward `main` to it. The release (`build-<run>.<attempt>`) and the page go out only if both systems pass, and `checks`:
   everything in `tests/`, run on Linux.
3. `[skip ci]` in the last commit's message skips the build: for documents and tests only.

GitHub is often short of Macs: a job can wait for a long time, or be cancelled after 15 minutes. `gh run rerun <id> --failed` tries again. The app
only counts as updated the next time it's opened (or with "Restart to get it").

## How the game should work (decided by the owner)

**Look**: minimal, near-black with mint green, light/dark switch at the top right. No cassette, no clutter. Things that can be pressed look
like buttons; things that aren't selected don't look selected. Descriptions are one short line: what it is, not every rule.

**Nothing jumps during a round**: each part has its own place (`place()` hides one and keeps its space). The title box is always there.

**First screen**: Solo or Duels, then "Paste playlist link" right below, always in the same place. Links only: no search, no suggested
playlists, no file import. Recents only fill in the link (or links). The number of rounds is chosen *after* Play, in the lobby, and so is your name.

**Playlists**: always load all of it before a game. If only part loads, say so and ask; never start as if it were whole.

**Remembered playlists** (the app only): one read before opens the lobby at once, as it was, and is read again meanwhile. Start waits for that,
unless *Start with these* is pressed. If it can't be checked, it says so. (`app.py` keeps them in `playlists/`, only ones read whole; `list.check`
in `page.html`.)

**Several playlists at once**, from any services: *Add another playlist* puts the link in a list and reads it right away, and Play mixes them all.
Every song counts the same, whichever playlist it's from, and one that's on two of them is in once. It never starts while one is loading, failed, or
partly loaded without a yes. A mix has its own memory of what has played (`mixed()`).

**Randomness** (the reason this exists): rounds are drawn evenly from the whole playlist, never its first songs. Nothing repeats until every
song has played, also between games and after closing. Rounds go from 1 to the number of songs, or ∞.

**Clips**: 0.1, 0.5, 1, 5 and 10 seconds, everywhere (`STAGES` in `page.html`). A skip turns its part of the bar red, like a miss.

**Guessing**: never show a list of songs, and nothing that leans towards the answer. Any song can be guessed, in the playlist or not. The match is
shown first (corrected spelling), and submitting again locks it in.

**Solo and co-op have no score**: no points anywhere, only the streak (and the best one). Points are for duels.

**Co-op** (inside Solo): anyone with the link hears each clip at the same moment and sees everything, and can't play or guess.

**Duels**: any number of players. *Local* plays the music on the host's device only and phones are buzzers; *Online* plays it on everyone's.
Both use a link. No countdown: the song starts when the host presses Play. A leaderboard shows after every round. The host has a badge, can
rename themselves, and can remove players.

- *Buzzer*: 1 point. The first buzz stops the song; a miss locks you out until everyone else has tried, and the song goes on. Type the
  answer, or say it out loud to the others (in person or on a call), then see the answer and mark yourself.
- *Clip by clip*: typing only. 5, 4, 3, 2 or 1 points by which clip you got it on. When someone gets it, the others learn only who. The song
  shows once everyone has it or the clips run out.
- Time limits can be ∞, and then the host can replay a clip, for everyone. With a limit, Play just disappears.
- **Only the host ever plays, replays or stops the song**, and everyone hears it (*Local*: from the host's device). Others don't see the button.
- **Getting it right is unmistakable**: a big *You got it!* pops up on that player's own screen (`cheer()`), and stays as the green heading.
- The list under a round shows only who got it, never misses or passes. A player's card says *passed* if they passed.

**Never use the microphone.** Saying it is people talking to each other, not to the game.

## Good to know

- **Sound** is always Deezer's 30-second previews, found by title and artist. Songs without one are skipped. The host sends the audio to the
  others, so they needn't reach Deezer.
- **Online play** is WebRTC through PeerJS's free service, with no server of ours. Everyone follows the host's clock (`hostClock`), and each
  clip is scheduled a moment ahead (`soon()`). The host decides everything; what guests send is checked and clipped.
- **In `page.html`**: `$.name` is the element with that id. `host()` lets people in by a link, for duels and co-op alike; `hearsBoth()` is what guests
  and listeners have in common. `norm` and `bare` remember what they've worked out (`once`), and `closest()` gives up early on songs that can't win:
  a guess against 5,000 songs has to stay instant. `app.visit()` is the only way the app opens an address. (Keeping its
  connections open was tried, and made requests to Deezer no faster.) `speed.js` holds the limits for what has to stay instant.
- **Three songs are got ready ahead** (`getAhead`), so skipping quickly never waits. Only the very next one may start the playlist over.
- **What has played is told by a song's names as read** (`mark`), as looking an upload up can change them.
- **Players keep their place in `G.duel.players`** for the whole game, as that index is who they are. Removed ones are marked `out`.
- **Screens stay on during a game** (`stayAwake()`). An iPhone allows it only from a tap, so it's asked for with Join. A phone that slept reconnects
  the moment it's looked at (`net.back`).
- **App and page must match**: a host's app and a friend's page can be different versions just after a release. Check for that when
  changing messages between them.
- **Spotify**: the page it offers other sites (`/embed/`) lists at most 100 songs, counting ones that can't be played, so with 50 or more
  listed `spotify_all.py` reads the full page, signed out. That page draws only what's in view, and only while it's visible. On a Mac it therefore
  sits *behind the game in the same window* (`Behind`): a second window can't be off the screen there, becomes a tab in full
  screen, and stands still when hidden. On Windows it's a window off the screen. If it stalls, it's opened again and goes on from there. Don't
  add sign-in, tokens or cookies.
- Playlist reading breaks when a site changes. First raise the versions in `requirements.txt`. The build's `--live` step tries real links,
  and only warns when one fails.
- To try something on a real Mac or Windows without releasing, push a throwaway branch with a small workflow that runs a script, and read
  its log.
- The bridge between page and app has exactly `deezer, preview, read_link, restart, save`; the self-test checks that list.
- Text from other people or sites goes into the page with `textContent`, never as HTML.

## Not tested yet

- Keeping the screen on, on a real phone (the tests use a stand-in for it).
- Duels and co-op between two different home networks. Strict work or school networks may block them.
- Once, in about 20 runs, players in a test got stuck joining a lobby. It couldn't be made to happen again.
