---
id: "011-lost-connection"
title: "Say when the viewer loses its server, and when a set ends"
version: 1
status: draft
depends_on:
  - "000-baseline"
  - "007-readable-viewer"
produces: []
touches:
  - "viewer.html"
  - "viewer.py"
  - "app.py"
  - "play.py"
  - "README.md"
---

# Spec 011: Say when the viewer loses its server, and when a set ends

## 1. Purpose

When the server stops, the page keeps the last position on screen and says nothing, so a dead game looks like a slow one. When a set of games ends, the page shows only the last game's result. This serves "follow what is happening and why" in `INTENT.md`.

## 2. Non-goals

- Finding a server that came back on another port.
- Showing games recorded by another process. That belongs to the viewer step in `docs/java-move.md`.
- Resuming a game that died with its server.
- A new address on the server, or any change to the replay format or `summary.json`.

## 3. Interfaces

`viewer.py`:

    def final(wins, games):
        """The sentence that ends a set, or '' if no game was finished."""

`wins` has the shape `play.py` uses: `{arm: {'Ada': n, 'Ben': n, 'draw': n, 'void': n}}`. The arm is `''` when there is only one. `games` is the number planned, over all arms. The number played is the sum of all counts.

    Finished: 20 of 20 games. Final score: Ada 13, Ben 7.
    Stopped early: 5 of 20 games. Final score: Ada 2, Ben 1, draws 1, not counted 1.
    Finished: 10 of 10 games. Final score: plain: Ada 1, Ben 4; with help: Ada 2, Ben 3.

"Stopped early" is used when fewer games were played than planned. Draws and games not counted are left out when they are 0.

`Show` gets the attribute `over`, a string that starts as `''`. The answer to `/game` for the game in `Show.live` gets the field `over`, next to `record`. Replays from disk do not have it.

`viewer.html`, inside the pure block:

    // The message to show, or ''. All arguments are strings except the booleans lost and idle.
    // since: the time of the last answer, or '' if no position was ever received.
    function notice(lost, idle, since, over)

The first row that fits decides:

| Case | Text |
| --- | --- |
| `lost` and `over` | `OVER The viewer's server has stopped. Trying to reconnect.` where `OVER` is the value of `over` |
| `lost` and `since` | `Not live: lost the connection to the server. This is the last position received, at SINCE. Trying to reconnect.` |
| `lost` | `Cannot reach the server. Trying to reconnect.` |
| `over` | the value of `over` |
| `idle` and `since` | `Not live: the server is back, but no game is playing. This is the last position received, at SINCE.` |
| otherwise | `''` |

New id in the page: `#notice`, with `role="status"`.

## 4. Behavior

### 4.1 Losing the server

- The page asks for `/game` every half second, as now. A try fails when there is no answer within 10 seconds, the status is not 200, or the answer is not JSON. Without the time limit, a server that hangs would block every later try.
- After two failed tries in a row the page is `lost`. One failure alone shows nothing.
- An error while drawing is not a failed try. Today one `catch` covers both.
- While lost, the notice is shown, the board is dimmed, and the Live button is disabled and not lit. The person can still step through what was received.
- This applies whenever the page needs the server: following the current game, or loading a replay. A replay that has loaded is complete and never claimed to be live, so it shows no notice.

### 4.2 Coming back

- The page keeps trying at the same pace, with no limit and no reload. The first good answer ends `lost`.
- **Same game:** it goes on from the frames it has. If the person was following live, it jumps to the newest. The Live button works again even if the answer holds nothing new.
- **Another game:** the page switches to it, as it does now between games.
- **No game:** the page is `idle`. It keeps the old position and says it is not live, until a game starts.
- Someone who paused or stepped back stays paused at the same step, unless the game is a different one.

### 4.3 The end of a set

- A single game is a set of one. With `--compare`, both arms together are one set.
- `play.py` sets `show.over` when its loop ends, also after Ctrl+C and when the model server stops answering.
- `app.py` clears `show.over` when a set starts and sets it when the set ends, also after an error. It now counts draws and void games too. A game cut off by the Stop button is not counted as played.
- `show.record`, the score during a set, keeps its format.
- If no game was finished, `over` is `''`. The page already shows "Game not finished", or the menu shows the error.
- **The page needs time to hear it.** When `play.py` does not run in a terminal, it exits right after the last game and takes the server with it. If it has a viewer and no terminal, it waits 2 seconds after setting `over`. A browser may slow down a tab in the background so much that it still misses the score. That page then says it lost the connection, which is true.
- The score stays on the page after the server stops, until another game starts or the person picks another game.

### 4.4 The notice

- It is a full-width strip inside the header, below the title. `body` is a grid with three rows, so a new child of `body` would move the board.
- It stays while the person steps, pauses or drags. It does not cover the board or take focus.
- It is set with `textContent`, and only when the text changes, so a screen reader does not repeat it on each try.
- `over` holds only the score. It never names a card or a reason, so it is safe in a game with a person.
- At 360 px wide it wraps, and the page does not scroll sideways.

Expect about 60 lines of code. `README.md` ("The viewer") gets two sentences on the notice and the final score.

## 5. Acceptance criteria

- **AC-1** `notice` gives the text of each row in section 3, and the first row that fits wins.
  Check: tests/test_viewer.py::Page.test_notice
- **AC-2** `final` gives the three example sentences exactly, and `''` when no game was finished.
  Check: tests/test_viewer.py::Final.test_sentences
- **AC-3** `/game` sends `over` for the live game, and a replay from disk has no such field.
  Check: tests/test_viewer.py::Final.test_sent_with_the_live_game
- **AC-4** `play.py` sets `over` after a full set, after Ctrl+C, when the model server stops, and with `--compare`.
  Check: tests/test_play.py::EndOfSet.test_over_is_set
- **AC-5** With a viewer and no terminal, `play.py` waits 2 seconds after setting `over`. With `--no-view` it does not wait.
  Check: tests/test_play.py::EndOfSet.test_waits_for_the_page
- **AC-6** `app.py` clears `over` at the start, sets it at the end and after an error, counts draws and void games, and does not count a game cut off by Stop.
  Check: tests/test_safety.py::Menu.test_end_of_set
- **AC-7** `#notice` is in the header, has `role="status"`, and starts hidden.
  Check: tests/test_viewer.py::Source.test_notice_markup
- **AC-8** A lost server is announced, and the page recovers by itself.
  Check: manual: run `python3 app.py`, start a game, and press Ctrl+C in its window. Within about 2 seconds the page says it is not live, the board is dimmed and Live is not lit. Step back and forward. Run `python3 app.py --no-browser`: the page says the server is back but no game is playing. Start a game from another tab: the first page shows it without a reload.
- **AC-9** A server that hangs is announced, and the same game goes on afterwards.
  Check: manual: during a live game, suspend the Python process with `kill -STOP PID`. The page says it is not live in about 20 seconds. Then use `kill -CONT PID`: the notice goes and the page jumps to the newest step. Repeat while paused: it stays at the same step.
- **AC-10** The final score is shown and stays.
  Check: manual: run `python3 play.py decks/red.txt decks/red.txt --ada ai --ben ai --games 2`. After the second game the page shows the final score. Press Enter in the terminal: the score stays, and the page adds that the server has stopped.
- **AC-11** A loaded replay is left alone.
  Check: manual: open a finished game with `python3 viewer.py`, then stop it. The replay still plays and shows no notice. Pick another game from the list: the page says it cannot reach the server.

## 6. Context files

- `viewer.html`: `poll`, `draw`, `optionsQuiet`, and the timers near the end. `G.live` comes from the server, and `live` is whether the person follows it.
- `viewer.py`: `Show.fetch`, and `serve`, which takes the first free port from 8777.
- `play.py`: the loop at the end of `main`, and how it waits for Enter only in a terminal.
- `app.py`: `Launcher.start` and `Launcher.work`.
- `tests/test_viewer.py`: `RUN` lists the pure functions by name, so `notice` has to be added there.

## 7. Open questions

1. **Should a loaded replay also say that the server is gone?** Suggestion: no, as written in 4.1. It is complete without the server, and checking would need a new, cheap address to ask, because `/game` unpacks the whole replay each time.
