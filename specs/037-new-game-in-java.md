---
id: "037-new-game-in-java"
title: "New game, Stop and sets of games in the Java app"
version: 1
status: draft
depends_on:
  - "000-baseline"
  - "011-lost-connection"
  - "024-finished-games-in-java"
  - "031-start-a-game-in-java"
produces:
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Launcher.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/LauncherTest.java"
touches:
  - "app/build.gradle.kts"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Table.java"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/ViewerApp.java"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Web.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/SameAsPythonTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/ViewerAppTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/WebTest.java"
  - "tests/test_gradle.py"
  - "README.md"
  - "CLAUDE.md"
  - "docs/ARCHITECTURE.md"
  - "docs/java-move.md"
  - "specs/README.md"
  - "specs/024-finished-games-in-java.md"
  - "specs/031-start-a-game-in-java.md"
---

# Spec 037: New game, Stop and sets of games in the Java app

## 1. Purpose

This is step D3 of `docs/java-move.md`. The page's New game and Stop buttons work in the Java app, and one press of Start can play up to 100 games in a row. It serves "You can start a game from the browser in under a minute" in `INTENT.md`, and principle 6.

    ./gradlew -q :app:run

The page is the same `viewer.html`. It gets the same answers as from `app.py`, and `viewer.py`'s checks decide who may ask. Forge's AI has both seats for now. Another website can neither start nor stop a game.

## 2. Non-goals

- Any change to `viewer.html`, `viewer.py`, `app.py`, `play.py` or `runtime.py`.
- A model or a person in a seat, and looking for model servers. Any pilot but Forge's AI is refused.
- Unpacking `runtime.zip`. That is step D2, which can be built before or after this.
- Two sets at once, a queue, or going on with a set that was stopped.
- A new page, new addresses, new command-line options, or new libraries.
- Changing what `--deck-a` and `--deck-b` do. A game started that way has no menu, as today.
- Changing `mirror-test.command` and the other `.command` files. They stay on Python until step J.

## 3. Interfaces

### Command

There are no new options. Without decks, `./gradlew -q :app:run` now serves the menu. It prints:

    Watch it here: http://127.0.0.1:8777/
    Press Ctrl+C to stop.
    Game 1: Ben, turn 13 (Ada life -1 | Ben life 13)

The first two lines come at the start. The address has no `#`. Then comes one line for each game, in the form of spec 031, when the game is over. A game that ends after Stop was pressed has no line, as in `app.py`.

### Requests

These are added to those of spec 024. They work only when the app was started without decks.

| Request | Answer |
| --- | --- |
| `GET /options` | `{"launch": true, "running", "note", "error", "decks", "models"}`, in this order |
| `POST /start` | `{"error": ""}`, or the reason why nothing was started |
| `POST /stop` | `{"error": ""}`, always |

- `decks` is a list of `{"id", "name"}`: `Table.decks` with `Table.title`. `models` is always `[]`.
- `running`, `note` and `error` are described in section 4.

The body of `/start` is what the page sends:

    {"deck_a": "red", "deck_b": "auras", "ada": "ai", "ben": "ai", "games": 3, "votes": 5, "help": true}

The body of `/stop` is read and checked as JSON, and then ignored.

`GET /game` for `live` is that of spec 031. `record` and `over` are those of the set.

With decks on the command line, `/options` stays `{"launch": false}` and every `POST` gets 403, as in spec 031.

### Classes

Package `com.dnabusleyllc.magictable.app`. `Launcher` does not import Spring.

    /** Runs one set of games at a time, as asked by the page's menu. */
    final class Launcher {
        Launcher(Path folder)

        /** What /options answers. */
        ObjectNode options()

        /** Checks every value and starts a set. Returns the reason why not, for the person, or "". */
        String start(JsonNode asked)

        /** Asks the set to end. It does not wait. Always returns "". */
        String stop()

        /** For the end of the app: stops the set and waits up to 5 seconds for its files, then kills the game's process. */
        void close() throws InterruptedException

        /** What the page may see of the set's newest game, or null if `id` does not mean it. */
        ObjectNode shown(String id, int from, int feed)

        /** The sentence that ends a set, as viewer.final has it, or "" if no game was finished. `wins` has the keys Ada, Ben, draw and void. A missing one is 0. */
        static String over(Map<String, Integer> wins, int games)
    }

    // Web: at most one of table and launcher is not null.
    Web(Path folder, Table table, Launcher launcher)

    // ViewerApp
    /** Starts the server with the menu of `launcher`. */
    static ConfigurableApplicationContext start(Path folder, Launcher launcher, int first, int last, String... args)

The two `start` methods that exist stay. `start(Path folder, int first, int last, String... args)` makes a `Launcher` and calls the new one. `Table` keeps its methods. It takes its own `over` from `Launcher.over`, so that the sentence is in one place.

## 4. Behavior

### Opening the app

Without decks, the app no longer needs a finished game and no longer opens the newest one. The page opens its New game menu by itself, because no game is on. Finished games are in its list after Cancel, as with `app.py`. The checks of the address, `viewer.html` and the port stay as they are.

If the card data is not unpacked, the app still starts, so that finished games can be watched. Start then says what is wrong.

### Who may start and stop

These checks replace the third row of the table in spec 024, for the app with the menu. They are those of `do_POST` in `viewer.py`, in the same order. The checks of the method and of `Host` come before them and stay.

| Check | Answer |
| --- | --- |
| `X-Magic-Table` is not exactly `1` | 403 |
| `Origin` is there and is not exactly `http://` followed by the `Host` header | 403 |
| `Sec-Fetch-Site` is there and is not `same-origin` | 403 |
| `Content-Length` is missing or not a decimal number, or is above 4096 | 413, `Too large.` |
| The body is not JSON. An empty body counts as `{}`. | 400, `Bad request.` |
| The path is not `/start` or `/stop` | 404 |

A request that is refused with 403 or 413 has no effect, and its body is not read by our code. Every answer has the six headers of spec 024, and none has an `Access-Control-` header. The question a browser asks first, `OPTIONS`, gets 501, so another website never gets permission to send `X-Magic-Table`.

This also covers a page on another port of this computer: its `Origin` has another port. A website that points its own name at 127.0.0.1 fails on `Host`.

### Start

The values are checked in this order. The first that fails gives its message, and nothing is started.

| Value | Message |
| --- | --- |
| `deck_a` and `deck_b` are texts in `Table.decks`. A body that is not an object fails here. | `Pick a deck for both players.` |
| `ada` and `ben` are the text `ai` | `Only Forge's AI can play in the Java app so far. For a local model, start Magic Table with python3 app.py.` |
| `games` is a whole number from 1 to 100. `1.0`, `"1"` and `true` are not. | `Choose between 1 and 100 games.` |
| `votes` is the whole number 1, 3 or 5 | `Choose 1, 3 or 5 votes.` |
| `Engine.ready` | its own message |
| No set is running | `A game is already running. Stop it first.` |

A deck name is only compared with the list, so `../x` never becomes a path.

`votes` and `help` change nothing. The page itself says that they only affect local models, and it sends 5 votes unless the person changes it. So they are accepted and not refused. `help` is not checked, as in `app.py`.

Two requests at the same moment start one set. The other gets the last message. Then `record`, `over` and `error` become empty, `note` becomes `Getting ready`, and the set runs in a daemon thread of its own. The answer does not wait for it.

### A set

The games are played one after the other, each by a `Table` with its number and a time limit of 30 minutes. Each has a folder of its own in `games/`, as in spec 031.

- **`running`** is true from the answer to Start until the last game's files are written and the final score is there.
- **`note`** is `Game 2 of 3` while that game is prepared and played, `Stopping` after Stop, and empty when nothing runs.
- **`record`** is `Ada 1, Ben 0`, and changes after each game. It is empty until the first game of the set is over.
- **`over`** is empty until the set ends, and then `Launcher.over`: `Finished: 3 of 3 games. Final score: Ada 1, Ben 0, draws 1, not counted 1.` or `Stopped early: 1 of 3 games. Final score: Ada 1, Ben 0.` It is empty if no game was finished.
- **`error`** is empty, or what went wrong last. It stays until the next Start.

**`/game` for `live`** is the newest game that has begun. While the next one is prepared, the page goes on showing the one before, with `live` false. The change of `id` tells the page that a new game is on. A set that follows another behaves the same. At most two games are kept in memory.

### Stop

- The running game ends as in spec 031, and no other game of the set starts, also when Stop comes between two games. To be sure of that, making the next `Table` known and Stop use the same lock.
- A game that was cut off is written as `void` with the detail `stopped`, but does not count in `record` or `over`. A game that had its result when Stop came counts.
- If the table was not ready yet, the game leaves no replay and no summary, as in spec 031.
- Without a running set, Stop does nothing and answers the same.
- After Stop, a new set can start as soon as `running` is false.

### Ending the app

On Ctrl+C, a closed window or `SIGTERM`, a shutdown hook calls `Launcher.close()`. `Guard` of spec 031 covers `kill -9`, and a game that a last Start may begin while the app is ending.

### When things go wrong

| What happens | What the app does |
| --- | --- |
| A game ends `void`, and not by Stop | It counts as "not counted". `error` is `Game 2 was not finished: ` and the detail. The set goes on. |
| A game ends in a draw | It counts as a draw. `error` says the same as for `void`, because `app.py` does. |
| The table does not start, Java cannot be started, or the files cannot be written | `error` is the message of `Table.play`. The set ends, and `over` has the games before it. |
| The decks or the card data change during a set, so that the next `Table` is refused | The same, with the message of `Table` |
| Any other exception | The same, with `Something went wrong: ` and the exception |

The app itself goes on in every case, and the next Start works. This differs from a game started with `--deck-a` and `--deck-b`, where the app ends with exit code 1.

### Where it differs from `app.py`

These are the only differences for `/options`, `/start` and `/stop`. Those of spec 024 hold too, such as the headers and the text of refusals.

| | `app.py` | This app |
| --- | --- | --- |
| A pilot other than `ai` | Accepts a model that is there. Otherwise: `That pilot is not available. If it is a local model, check that its server is running.` | The message above. That of `app.py` would send people looking for a server that does not help. |
| `models` | The models that a server offers | `[]` |
| The card data is not unpacked | Unpacks it, with a `note` | Start gives the message of `Engine.ready`, until step D2 |
| The time limit of a game | 30 minutes for each vote, so 150 with the page's 5 votes | 30 minutes |
| `votes` is `1.0` or `true` | Accepts it as 1 | Refuses it |
| A deck or a pilot is a list or an object | Drops the connection | The message for that value |
| `NaN` in the body, or lists inside each other more than 500 deep | Reads it, up to a depth that depends on the Python version | 400 |
| Stop before the table is ready | Writes a `void` replay | Writes none |

The page sends none of rows 5 to 7.

**What the page says about models.** `models` is empty, so the menu offers only Forge's AI and shows `No local model found. Start the server in LM Studio's Developer tab, or start Ollama.` In this app that does not help. `viewer.html` stays unchanged, so the README says it.

### A bug in the page, not fixed here

When a set ended with an `error`, the menu opens with it, and opens again about 1.5 seconds after every Cancel, until a new set starts. The page keeps "already seen" on an object that the next poll replaces. It is the same with `app.py`. It was reproduced on 2026-12-27 with the page's own function in Node. This is why Start checks the card data itself: a message in the answer to Start does not have this problem. The fix is in `viewer.html`, so it becomes a backlog item.

### Until step L

A change to the menu's requests in `app.py` or `viewer.py` is also made here. AC-1 and AC-2 fail until it is.

### Other files

- `app/build.gradle.kts`: `app.py` becomes an input of the tests. The first comment says that the app plays sets of games.
- `README.md`: the command opens a menu, only Forge's AI can play there so far, votes and help change nothing, what the line about local models means, and that the card data has to be unpacked.
- `CLAUDE.md`: the comment behind `./gradlew -q :app:run`.
- `docs/ARCHITECTURE.md`: a row for `Launcher`, and the rows of `app/`, `ViewerApp` and `Web`.
- `docs/java-move.md`: row D3 names this spec.
- `specs/README.md`: backlog item 16 names this spec. A new item has the bug above.
- `specs/024-finished-games-in-java.md`, one version up: from this spec on, cases 3 and 5 of "Starting" no longer apply. The row that refuses every `POST`, and `{"launch": false}`, hold when decks are given. AC-1 compares with `viewer.py` and the launcher of `app.py`. AC-10 is only about a folder without `viewer.html`.
- `specs/031-start-a-game-in-java.md`, one version up: "With neither, the app does exactly what it does today" ends with this spec, and AC-13 has eight files.

Expect about 220 lines of code in five files: about 160 in `Launcher`, 40 in `Web`, 15 in `ViewerApp`, and a few in `Table` and `app/build.gradle.kts`.

## 5. Acceptance criteria

The tests use the stand-in for Forge of spec 031. `app.py` runs in them with `Model.available` replaced, so that a model server on the computer changes nothing.

**The same as Python**

- **AC-1** The same requests, sent to `app.py`'s server and to this app, get the same status and the same JSON, except for the rows of "Where it differs", each for the requests it names. The requests cover `/options`, every row of both tables of checks, the order of the checks, bodies of 4096 and 4097 bytes, an empty body, one with only spaces, one with text after the JSON, one that is not UTF-8, and one that is `null`, a number or a list.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/SameAsPythonTest.java::sameMenu
- **AC-2** Both play a set of two games with the stand-in. `/options` while the first game waits and after the end, and `/game` for `live` after the end, are the same except for `id` and `at`. `record` and `over` are among the fields compared.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/SameAsPythonTest.java::sameSet
- **AC-3** `Launcher.over` gives the sentence of `viewer.final` for every mix of 0 to 2 wins for each player, draws and void games, for a set that was finished and one that was not.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/SameAsPythonTest.java::sameFinalScore

**Another website**

- **AC-4** During a game, none of these stops it, and without a game none of these starts one: no `X-Magic-Table`, another value in it, an `Origin` that is another site, `null`, `https`, or another port of this computer, `Sec-Fetch-Site` that is `cross-site`, `same-site` or `none`, and another `Host` with a matching `Origin`. Each gets 403 for `/start` and `/stop`. `running` stays as it was, and no folder is made in `games/`.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/WebTest.java::otherSitesCannotStartOrStop
- **AC-5** `OPTIONS /start` with the headers of a browser's first question gets 501. No answer to it or to the requests of AC-4 has a header that starts with `Access-Control-`, and each has the six headers of spec 024.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/WebTest.java::noPermissionForOtherSites
- **AC-6** With decks on the command line, `/options` is `{"launch": false}`, and `/start` and `/stop` get 403, also with every header the page sends.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/WebTest.java::liveGameIsGuarded

**Start and sets**

- **AC-7** Each wrong value of the table under "Start" gives its message, and the first wrong one decides. So do a local model, `me`, and card data that does not match. After each, nothing runs and no folder is made.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/LauncherTest.java::wrongValues
- **AC-8** Twenty requests to start at the same moment start one set. The other 19 get `A game is already running. Stop it first.`
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/LauncherTest.java::oneSetAtATime
- **AC-9** In a set of three with a win for Ada, a draw and a crash, the summaries have the numbers 1, 2 and 3. `note`, `record`, `error` and `over` are as in section 4 during each game and at the end. A second set begins with an empty `record`, `over` and `error`.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/LauncherTest.java::setOfGames
- **AC-10** While the second game is prepared, `live` is still the first one with `live` false. When the second has begun, `live` is that one, and the first one's id means its saved file.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/LauncherTest.java::newestGameIsLive
- **AC-11** When the table of the second game does not start, the set ends with its message in `error`, `over` has the first game, and the next Start works.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/LauncherTest.java::brokenTableEndsTheSet

**Stop**

- **AC-12** Stop during the first of three games: the summary says `void` and `stopped`, no process is left, no second folder is made, `over` is empty, and the next Start works. Stop during the second game: `over` is `Stopped early: 1 of 3 games. Final score: Ada 1, Ben 0.`
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/LauncherTest.java::stopEndsTheSet
- **AC-13** Stop before the table is ready ends the set without a replay. Stop without a set changes nothing. Stop when the result is already written counts the game.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/LauncherTest.java::stopEarlyLateAndForNothing
- **AC-14** After `SIGTERM` during the first of three games that was started from the menu, the game's process is gone when the app is, its summary says `stopped`, and there is no second folder.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/ViewerAppTest.java::stoppedAppEndsTheSet

**Opening**

- **AC-15** Without decks, the app starts in a folder without finished games and in one whose card data does not match. It prints an address without `#`, and `/options` says `"launch": true`. A folder without `viewer.html` still gives its message.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/ViewerAppTest.java::opensTheMenu
- **AC-16** `app/build.gradle.kts` names the same libraries as before, and `app.py` is an input of its tests with the seven files of spec 031.
  Check: tests/test_gradle.py::App.test_libraries_and_inputs

**By hand**

- **AC-17** It works with Forge and the page.
  Check: manual: run `./gradlew -q :app:run`. The menu opens and offers only Forge's AI. Start 3 games of red against auras. The page follows game 1 and moves on to game 2 by itself, and the score at the top changes. Press Stop during game 2: the page shows `Stopped early: 1 of 3 games.` with the score. Press New game and play one to its end. Then start another and press Ctrl+C during it: within 5 seconds the prompt is back, and `ps -axo pid,command | grep '[E]ngine\$Guard'` shows nothing.
- **AC-18** A real website cannot stop a game.
  Check: manual: during a game, open another website in the same browser. In its console run `fetch('http://127.0.0.1:8777/stop', {method: 'POST', headers: {'X-Magic-Table': '1'}, body: '{}'})`, and once more without `headers`. Use the port the app printed. Both fail, and the game goes on.
- **AC-19** The Python side and the page are unchanged.
  Check: manual: `git diff --stat main...spec/037-new-game-in-java` lists none of `viewer.html`, `viewer.py`, `app.py`, `play.py`, `runtime.py`, `runtime.zip` and `src/`.
- **AC-20** The gate keeps to its limit.
  Check: manual: run `make verify` twice with no benchmark running, change a comment in `Launcher.java`, and run it again. The last line says at most 30 s in runs 2 and 3.

## 6. Context files

- `app.py`: `Launcher`. `viewer.py`: `do_POST`, `final` and `Show.fetch`. This is what has to match.
- `viewer.html`: `options`, `menu`, `send`, `ask` and the handler of `#go`, for what the page asks and does. Read only.
- `specs/031-start-a-game-in-java.md` and `Table.java`. `Table.shown` is null until the game has begun, which "the newest game that has begun" rests on.
- `specs/024-finished-games-in-java.md` and `Web.java`, for the checks that come first and the headers.
- `tests/test_safety.py`: `Menu`, the tests of the same thing in Python. `TableTest.standIn` and `Duel.java` in the app's tests, for the stand-in.

**Tried on 2026-12-27** with throwaway code on macOS, Java 21 and the real engine. Not tried on Linux or in a browser.

- 99 requests went to `app.py`'s launcher and to a trial of this app. 87 answers were the same. The other 12 were 11 that the table of differences or the next line explains, and a long list of decks that the comparison had cut off.
- Jackson reads a body of only spaces as a missing value and not as an error. It has to be refused with 400, as Python does.
- Jackson refuses text after the JSON by itself, and reads a byte order mark and UTF-16, as Python does.
- A set of three with Forge, red against auras: the page's answers moved from game 1 to game 2, a second Start was refused, and Stop during game 2 gave the final score with one game. Another set was ended with `SIGTERM`. No process was left either time, and the summaries were written.
- The trial's `Launcher` had 148 lines without blank lines, comments and imports, before formatting.

## 7. Open questions

1. **What should `./gradlew -q :app:run` open when no decks are named?** Today it opens the newest finished game, and stops with a message if there is none. The New game button could also be added to that. Suggestion: open the menu, as `app.py` does. Finished games are one click away in the list. A game started with `--deck-a` and `--deck-b` stays as it is, without a menu.
2. **How long may a game between two of Forge's AIs take?** `app.py` allows 30 minutes for each vote, so 150 minutes with the page's default of 5 votes, although nobody votes here. A game that hangs would hold up its set that long. Suggestion: always 30 minutes, as in spec 031.
3. **May the menu say "No local model found. Start the server in LM Studio's Developer tab, or start Ollama."?** The page says so whenever it gets no models, and here starting a server does not help. Avoiding it means changing `viewer.html`, or offering models and then refusing them, which would put a model that cannot play into Ada's seat by default. Suggestion: accept it until models can play in the app, and explain it in the README.
