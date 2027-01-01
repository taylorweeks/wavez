# Wavez

Guess the song from a tenth of a second, using a playlist you choose.

## Download

| Computer | Download |
|---|---|
| Windows | [Wavez.exe](../../releases/latest/download/Wavez.exe) |
| Mac (Apple silicon) | [Wavez.dmg](../../releases/latest/download/Wavez.dmg) |

**First open.** The app isn't signed by Microsoft or Apple, so the computer asks once:

- **Windows:** "Windows protected your PC" → **More info** → **Run anyway**.
- **Mac:** open the .dmg, then open Wavez in it. When the Mac says it can't check it, go to
  **System Settings → Privacy & Security**, scroll down, click **Open Anyway**.

The first time, the app moves itself into **Applications** on a Mac, or into your programs folder on Windows with Start
menu and desktop shortcuts, and opens from there. After that it keeps
itself current: a newer version is downloaded while it's open, and in place the next time you open it.

**Playlists.** Paste a link from Spotify, Apple Music, YouTube, YouTube Music, SoundCloud or Deezer. *Add another playlist* mixes several, also from different services. The app remembers them, so they open at once the next time, and checks them for changes. Songs play as 30-second previews from Deezer, whose
[terms](https://developers.deezer.com/termsofuse) allow private, non-commercial use only.

**Order.** Songs come in a true shuffle: every song in the playlist is as likely as any other, however popular, and none
repeats until all of them have played, even if you close the game in between.

**Rounds.** Before each game you choose how many rounds (songs) it has, from 1 to every song in the playlist, or endless. The host
starts each song. Endless games repeat a song only after the whole playlist has played.

**Guessing.** Type the title. Wavez shows the song it takes that to be, misspelled or not, and you submit again to lock it in. No list of songs is ever shown.

**Co-op.** In a solo game, *Play with friends* makes a link. Whoever opens it sees who's there and everything you do, typing included,
and hears each clip at the same moment. Only you can play and guess.

Playing alone or in co-op there's no score, only your streak.

**Duels.** Both kinds make a link for as many players as you like. The leaderboard shows after every round, and the most points win.
The host can remove a player.

- *Local*: the music plays only on the host's device, and everyone else's phone is a buzzer. *Online*: it plays on everyone's.
- *Buzzer*: you set how much of the song plays (0.1 to 10 seconds) and how long a buzz has to answer. A miss locks you out until
  everyone else has had a go, and the song carries on. A song is a point. You type it, or say it out loud to the others, then look at
  the answer and mark yourself. The game never listens.
- *Clip by clip*: everyone hears 0.1 seconds and types a guess, then 0.5, 1, 5 and 10, until everyone has it. The shorter the clip, the
  more points: 5, 4, 3, 2 or 1.
- Either can have a time limit to answer, or none. With none, the host can play the clip again for everyone. Only the host controls the song.

Nobody you invite installs anything: links open in a browser. The computers connect directly, PeerJS's free service only
introduces them, and the host's sends the others the song.

## Setting it up

Name the repository `wavez` (or change `SITE` in `page.html`). After the first build, go to **Settings → Pages** and choose
the `gh-pages` branch once: that's where duel links open.

## Development

- `page.html` is the whole game. It also works opened in a browser, where only Deezer links can start one.
- `app.py` is the window, the requests to Deezer, and installing. It uses the web view the computer already has (Edge's on
  Windows, Safari's on a Mac).
- `sources.py` reads playlist links from other services, with yt-dlp and ytmusicapi, and `spotify_all.py` long Spotify ones. When a service changes and its links stop
  working, raise their versions in `requirements.txt`.
- `updates.py` keeps the installed app current from this repository's releases; `check_update.py` checks that it does.
- `tests/` checks the game itself in a browser: `cd tests && npm install && npx playwright install chromium && npm test`.
  `tests/test_app.py` checks the app's own code: `pip install -r tests/requirements.txt`, then `python tests/test_app.py`.
- `self_test.py` plays a round in the built app. Try it with `python app.py --self-test result.json`.

Run it with `pip install -r requirements.txt`, then `python app.py`. A push to `main` builds and releases both downloads, once every test has passed.

PeerJS is under the MIT License (`LICENSE-peerjs.txt`). The font is Rethink Sans, under the SIL Open Font License (`fonts`).
