---
id: "031-start-a-game-in-java"
title: "Start a game from the Java app and watch it live"
version: 1
status: draft
depends_on:
  - "000-baseline"
  - "011-lost-connection"
  - "016-java-tests"
  - "024-finished-games-in-java"
produces:
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Engine.java"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Table.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/EngineTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/TableTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/Duel.java"
touches:
  - "app/build.gradle.kts"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/ViewerApp.java"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Web.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/SameAsPythonTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/ViewerAppTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/WebTest.java"
  - "tests/test_gradle.py"
  - "tools/jobs.py"
  - "tests/test_jobs.py"
  - "README.md"
  - "CLAUDE.md"
  - "docs/ARCHITECTURE.md"
  - "docs/java-move.md"
  - "specs/README.md"
  - "specs/021-job-queue.md"
  - "specs/024-finished-games-in-java.md"
---

# Spec 031: Start a game from the Java app and watch it live

## 1. Purpose

This is the first part of step D of `docs/java-move.md`. One command starts a game between two of Forge's AIs, and the page shows it live. The game is saved like any other, so both viewers can replay it. It serves "follow what is happening" in `INTENT.md`, and principle 6. Starting a game from the browser comes with D3.

    ./gradlew -q :app:run --args="--deck-a=red --deck-b=auras"

It is useful by itself: it is the first way to play and watch a game without Python running. It holds the riskiest part of step D, the game's process and its recording, in one review.

### What is split off

Step D as a whole is about 650 lines of code: about 440 measured on a trial that did everything but the buttons and sets of games, and about 200 estimated for those. The limit is about 300. So it becomes three steps, each with its own spec:

| Step | What it does | What its spec must keep |
| --- | --- | --- |
| **D**, this spec | Starts one game from the command line, records it, shows it live | |
| **D2** | The app unpacks `runtime.zip` itself | The same checks as `runtime.py`. The same `.stamp`, and the same way of unpacking next to the folder and renaming, so that both programs can share `runtime/`. |
| **D3** | The page's New game and Stop buttons, and sets of games | The same requests and answers as `app.py`, and `viewer.html` unchanged. Every check in `do_POST` of `viewer.py`: `Host`, `X-Magic-Table`, `Origin`, `Sec-Fetch-Site`, the size and the JSON. Tests that another website can neither start nor stop a game. |

**Until D2, Python has to unpack the card data**, once and again whenever `runtime.zip` changes. Anyone who has played a game since the last change has it already.

## 2. Non-goals

- Unpacking or changing `runtime/`, and any change to `runtime.zip`, `Duel.java`, `ClaudeController.java` or the patch.
- `POST`. It is refused as before, and `/options` still says `{"launch": false}`, so the page shows no menu.
- More than one game for each start of the app.
- A model or a person in a seat. There is no option for a pilot, no code that hides a hand, and no feed. "Room for later" in section 4 says what has to stay possible.
- Games that another program is playing. That is step C2.
- Any change to `viewer.html`, `viewer.py`, `play.py`, `app.py` or `runtime.py`.
- New libraries, and Windows.

## 3. Interfaces

### Command

These options are added to those of spec 024:

| Option | Meaning |
| --- | --- |
| `--deck-a=NAME` | Ada's deck: a file in `decks/`, without `.txt` |
| `--deck-b=NAME` | Ben's deck |

With neither, the app does exactly what it does today. With both, it prints:

    Watch it here: http://127.0.0.1:8777/
    Press Ctrl+C to stop.
    Game 1: Ada, turn 9 (Ada life 20 | Ben life -2)

The last line comes when the game is over. It has the winner, or `draw` or `void`, then the turn and the detail from `summary.json`. The app stays open, so the game can be replayed.

### The game's process

    JAVA -Xmx3g -Dstdout.encoding=UTF-8 -Dport=PORT -Ddir=OUT -Dres=RUNTIME/res -Dempty=RUNTIME/empty
         -Dlinger=5 -cp PATH com.dnabusleyllc.magictable.app.Engine$Guard com.dnabusleyllc.magictable.Duel

- `JAVA` is the environment variable `JAVA`, or else the Java that runs the app.
- `PATH` is `RUNTIME/app`, the jars in `RUNTIME/lib` in the order of their names, and last the place the app's own classes were loaded from. None of Spring's jars is on it.
- Its stdin gets what `one_game` writes, and then **stays open** until the game is over:

      Ada AI /path/decks/red.txt
      Ben AI /path/decks/auras.txt
      REFEREE-KEY

- The referee key is 8 random bytes from `SecureRandom`, in hex.

### Classes

Package `com.dnabusleyllc.magictable.app`. None of these imports Spring.

    /** The unpacked engine, and the process that a game runs in. */
    final class Engine {
        /** The runtime folder, if it matches runtime.zip, or if there is no runtime.zip and runtime/app exists. IllegalStateException, with the text for the person, if not. */
        static Path ready(Path folder)

        /** Starts the table. `lines` go in on stdin, which stays open. Output goes to out.txt and err.txt in `out`. */
        static Process start(Path runtime, Path out, int port, String lines) throws IOException

        /** Runs in the game's process: hands the first three lines to the class named in args[0], and ends the process when stdin closes. */
        public static final class Guard {
            public static void main(String[] args) throws Exception
        }
    }

    /** One game, from its process to the files it leaves. */
    final class Table {
        /** `pilot` is "ai". Anything else is an IllegalArgumentException, for now. */
        record Player(String name, String pilot, String deck) {}

        /** The names of the decks in folder/decks, sorted. */
        static List<String> decks(Path folder)

        /** Checks the decks and calls Engine.ready. IllegalStateException, with the text for the person. It makes no file and starts nothing. */
        Table(Path folder, int number, Player ada, Player ben, Duration limit)

        /** Plays the game to its end. Returns what is in summary.json. IOException, with the text for the person, if the table does not start. */
        ObjectNode play() throws IOException, InterruptedException

        /** Asks play() to end the game. It does not wait. */
        void stop()

        /** What the page may see of this game, or null if `id` does not mean this game. */
        ObjectNode shown(String id, int from, int feed)
    }

`Web` gets the table, or null, in its constructor. `ViewerApp` gets a second `start`:

    static ConfigurableApplicationContext start(Path folder, Table table, int first, int last, String... args)

The one from spec 024 stays, and calls it with null.

### `/game` while the app has a game

`id=live`, or no `id`, answers with the app's game, also after it has ended. Its own id does too, until it has ended. After that its own id means the saved file, as for every other game.

The answer has the same fields as that of `viewer.py`, in the same order: `label`, `decks`, `pilots`, `result`, `id`, `live`, `frames` from `from` on, `feed` from `feed` on, `cards`, `record`, `over`. `feed` is empty, because Forge's AI gives no reasons.

## 4. Behavior

### Starting

These checks come before anything listens. The first that fails is printed on stderr, and the app ends with exit code 1.

1. Only one of the two options, or a name that is not in `Table.decks`: `Pick a deck for both players, with --deck-a=NAME and --deck-b=NAME. There are: auras, azorius, control.` with the names that are there. A name is only compared with that list, so `../x` never becomes a path.
2. `Engine.ready`. The folder is good if `runtime/.stamp` holds the SHA-256 of `runtime.zip`. Without a `runtime.zip` it is good if `runtime/app` exists, as in `runtime.py`. If not: `The card data is not unpacked, or does not match runtime.zip. In FOLDER, run: python3 -c "import runtime; runtime.ready()"`. The app never writes to `runtime/`.
3. The address and `viewer.html`, as in spec 024.
4. A free port, as in spec 024.

`main` makes the `Table` first, which does checks 1 and 2, and then calls `start`, which does 3 and 4. With two decks, a folder without finished games is no error. Then the app prints the address, opens the browser and starts the game. The address has no `#`, so the page follows the live game.

### Playing

It does what `one_game` does with `ai` in both seats, in this order:

1. Take a free port on 127.0.0.1. Make the folder `games/YYYYMMDD-HHMMSS-1-PORT`, in local time.
2. Start the process and write the three lines.
3. Wait until `out.txt` contains `ready`.
4. Take a picture every 0.2 seconds, until `result.txt` is there, the process has ended, the app is told to stop, or 30 minutes have passed since `ready`. That is the limit `play.py` has for one vote.
5. Unless it was told to stop, wait a second, so that Java can finish its files. Take a last picture.
6. End the process, and write `replay.json.gz` and `summary.json`.

**The recording is that of `Recorder` in `viewer.py`**: which pictures are kept, which lines of the log, `at`, the card texts, and the fields and their order. The display names of the decks are those of `viewer.title`. `summary.json` has the fields of `one_game`, with `"seats": {}`. AC-1 compares both programs.

`record` and `over` are those of `play.py` for a set of one game: empty until it ends, then `Ada 1, Ben 0` and the sentence of `viewer.final`.

### Ending the process, always

The game's process must never outlive the app. There are two layers:

- **The app ends it** in every way out of `play`, an error included. On Ctrl+C, a closed window or `SIGTERM`, a shutdown hook calls `stop()` and waits up to 5 seconds for `play` to write its files. Spring's own shutdown runs beside it.
- **`Guard` ends it when the app cannot.** The app holds the other end of the process's stdin. When the app is gone, for whatever reason, the system closes it. `Guard` waits for that in a daemon thread and calls `Runtime.halt`. `kill -9` and a crash of the app are covered this way, and no shutdown hook could do that.

Killing only Gradle does not close the app. The app and its game then go on, and end together when the app is ended.

`Guard` reads exactly three lines, puts them back as `System.in`, starts its thread, and calls `main` of the class named in its first argument. It ends at once if stdin closes before the third line. It names that class only as text, so the app still has no `forge.` class in its code or on its classpath (ADR 0005, part 2).

### When things go wrong

| What happens | What the app does |
| --- | --- |
| Java cannot be started | `Could not start Java: JAVA`, with the program that was tried, exit code 1. The folder stays, empty or with an empty `out.txt` and `err.txt`. |
| The process ends before `ready` | `The table did not start:` and the last 1500 characters of `err.txt`, exit code 1. No replay and no summary, as with `play.py`. |
| Told to stop before `ready` | The process ends. No replay and no summary. |
| Told to stop during the game | `void`, with the detail `stopped`, also if Ctrl+C reached the game's process first |
| 30 minutes have passed | `void`, `time limit of 30 minutes` |
| The process ends without `result.txt` | `void`, `the table stopped` |
| `result.txt` names no winner | `void`, with its first 200 characters |
| `result.txt` names a winner, whatever else happened | The game counts |
| A picture fails, or is not JSON | It is skipped. The next one will do. |
| The files cannot be written | The process ends, `Something went wrong: ` and the reason, exit code 1 |

A replay of a void game says `Game not finished`, as today. `live` turns false only when the replay is complete on disk.

After `kill -9` of the app, the folder has no replay and no summary, so no viewer lists it.

### Who may see what

- Both seats are Forge's AI, so the page may show both hands, as `viewer.py` does.
- The live answer goes through the checks of spec 024, unchanged and in the same order. Another website cannot read it.
- The referee key is in the app's memory and on the process's stdin. It is never on a command line, in the environment, in a file, in an answer or in a message.

### Room for later

Only these, and nothing more is built for it:

- A seat is a `Player` with a `pilot`, so a model or a person becomes another value.
- The page gets a live game only through `Table.shown`. Today that is what is saved. Steps O and P make it differ from the saved file when a person plays, in this one place.
- `Table` has the game's number, so several can be played in a row. `record` and `over` are for a set of one game. D3 passes in the score of the set.

### Until step L

A change to what `one_game` or `Recorder` saves for two AI seats is also made here. AC-1 fails until it is.

### Tests without Forge

`app/src/test/java/com/dnabusleyllc/magictable/Duel.java` is a stand-in with the name of the real class. It reads the three lines, prints `ready`, and answers `spectate` with prepared pictures, one further for each question, and the last one again after that. Then it writes `result.txt`. Files in its folder of decks tell it to wait at a picture, play on forever, crash or say nothing. The tests copy its compiled class into a `runtime/app` of their own, next to a small `runtime.zip` and a matching `.stamp`.

`play.py` can run on the same folder, so both programs record the same game. A stand-in proves the plumbing and not that Forge works with it. AC-14 does that by hand.

The tests start a few processes, and should add about 10 seconds to the gate when something changed. The limit of 30 seconds stays, and going over it is reported to the owner.

### Other files

- `app/build.gradle.kts`: `play.py`, `bench.py` and `runtime.py` become inputs of the tests, next to the four files that are there. Its first comment no longer says that the app only shows finished games.
- `README.md`: the command under "The viewer", that both seats are Forge's AI, and that the card data has to be unpacked first.
- `CLAUDE.md`: the command. "finished games only" goes.
- `docs/ARCHITECTURE.md`: the two classes, and under "One game" that the Java app does the same for two AI seats and how `Guard` ends the process.
- `docs/java-move.md`: row D becomes the three rows of section 1. Row C2 says that D is done from the command line.
- `specs/README.md`: backlog item 16 names this spec.
- `specs/024-finished-games-in-java.md`, one version up: what it says about a folder without finished games, about the address with the newest game after the `#`, and about `/game` for `live` and for a game that is still being played holds when no deck is given. Its other promises stay.
- `specs/021-job-queue.md`, one version up: see open question 3. If `tools/jobs.py` exists by then, `games` and its test change with it.

Expect about 330 lines of code without blank lines, comments and imports, in five files: `Engine`, `Table`, `ViewerApp`, `Web` and `app/build.gradle.kts`. The trial had 192 for the game and its recording and 39 for the guard. If `tools/jobs.py` exists by then, one line there makes a sixth file. That is over the limit of five, and open question 3 asks the owner to accept it.

## 5. Acceptance criteria

**The same as Python**

- **AC-1** `play.py`'s `one_game` and `Table` play the same stand-in game. Their `replay.json.gz` and `summary.json` are equal after parsing, with the order of the fields, except for `id`, `folder` and the values of `at`. The pictures include one without a change, one where only the log changed, more than 40 new lines of log, `Phase:` and `Mana:` lines, an answer that is not JSON, an answer without `players`, and a card name with an accent. It is done for a win, a draw and a crash.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/SameAsPythonTest.java::sameRecording
- **AC-2** `viewer.py` and the app give the same `/games` and `/game` for a game made by `Table` and for one made by `one_game`, compared as in spec 024.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/SameAsPythonTest.java::eachOpensTheOthersGame
- **AC-3** While the stand-in waits at a picture, and again after the end, `/game?id=live` has the same fields in the same order, and the same values except `id` and `at`, as `viewer.py` gives for its own live game. `from` in the middle and past the end cuts the same.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/SameAsPythonTest.java::sameLiveGame

**The process**

- **AC-4** The referee key is not in the process's command line or environment, in any file in the game's folder, in an answer of the app, or in what the app prints.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/TableTest.java::keyStaysSecret
- **AC-5** After `SIGTERM` to the app during a game, its process is gone when the app is. The summary says `void` and `stopped`, and the replay can be read.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/ViewerAppTest.java::stoppedAppEndsTheGame
- **AC-6** After `SIGKILL` to the app during a game, its process is gone within 5 seconds.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/ViewerAppTest.java::killedAppEndsTheGame
- **AC-7** `Guard` passes on the three lines unchanged, a deck path with a space and an accent included. It ends the process when stdin closes, before and after the third line. The process's classpath has no Spring jar, and the class it starts is the first argument.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/EngineTest.java::guard
- **AC-8** Each row of "When things go wrong" gives its detail or message, and no process is left after any of them. The time limit is tested with a short one, and the source is checked for 30 minutes.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/TableTest.java::whenThingsGoWrong

**Starting**

- **AC-9** One deck option alone, an unknown name, `../decks/red` and an empty name give the message with the list of decks, and nothing listens.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/ViewerAppTest.java::unknownDecks
- **AC-10** A missing `runtime/`, and one whose stamp does not match, give the message. A missing `runtime.zip` with `runtime/app` in place is accepted. No file in `runtime/` is changed, made or removed.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/EngineTest.java::runtimeMustMatch
- **AC-11** With both decks and no finished games, the app starts, prints the three lines of section 3 and stays open.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/ViewerAppTest.java::playsAGame

**Safety**

- **AC-12** During a game, `POST /start` and `POST /stop` get 403, also with every header the page sends, and the game goes on. `/game?id=live` gets 403 with `Sec-Fetch-Site: cross-site` and with another `Host`. `/options` is `{"launch": false}`.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/WebTest.java::liveGameIsGuarded
- **AC-13** `app/build.gradle.kts` names the same libraries as before, and the seven files are inputs of its tests.
  Check: tests/test_gradle.py::App.test_libraries_and_inputs

**By hand**

- **AC-14** It works with Forge.
  Check: manual: run the command of section 1. The page follows the game to its end and shows the final score. Step back and forward. Run `python3 viewer.py` in a second window: it lists the game and replays it. Play one with `python3 play.py decks/red.txt decks/auras.txt --ada ai --ben ai --no-view`, and pick it in the app's page.
- **AC-15** Nothing is left running with Forge.
  Check: manual: start a game three times and end the app during it: with Ctrl+C, by closing the terminal window, and with `kill -9` on the app. Each time `ps -axo pid,command | grep '[E]ngine\$Guard'` shows nothing within 5 seconds. After the first two, the game is in the list as `void`.
- **AC-16** The Python side and the page are unchanged.
  Check: manual: `git diff --stat main...spec/031-start-a-game-in-java` lists none of `viewer.html`, `viewer.py`, `play.py`, `app.py`, `runtime.py`, `runtime.zip` and `src/`.
- **AC-17** The gate keeps to its limit.
  Check: manual: run `make verify` twice with no benchmark running, change a comment in `Table.java`, and run it again. The last line says at most 30 s in runs 2 and 3.

## 6. Context files

- `play.py`: `one_game` and `minutes`. `viewer.py`: `Recorder`, `Show.fetch`, `title` and `final`. `runtime.py`: `ready` and `command`. This is what has to match.
- `src/main/java/com/dnabusleyllc/magictable/Duel.java`: `main`, for stdin, `ready`, `spectate` and the files it writes. Read only.
- `specs/024-finished-games-in-java.md` and the three classes it made.
- `docs/adr/0005-move-the-python-side-to-java.md`, parts 2 to 5, and `docs/java-move.md`.
- `viewer.html`: `ask` and `options`, for what the page asks. Read only.
- `ViewerAppTest.Child` starts the app in a Java of its own.

**Tried on 2026-12-26** with throwaway code on macOS, Java 21 and the real engine. Not tried on Linux.

- Two whole games were played, `red` against `auras` and `red` against `control`. `viewer.py` listed and opened them, and the void ones too.
- `kill -9` on the app: the game's process was gone in 0.5 seconds. `SIGTERM`: 0.2 seconds, with replay and summary written.
- `./gradlew -q :app:run` in a terminal, with Ctrl+C and with `SIGHUP` as when the window closes: gone in 0.8 seconds, with replay and summary written.
- A shell that starts the app with `&` makes it ignore Ctrl+C's signal. That is the shell, not the app.
- Comparing `runtime.zip` with its stamp took 0.03 seconds.
- For D2: Java unpacked `runtime.zip` in 2.7 seconds, into the same tree as `runtime.py`. Java's zip classes do not tell what kind of file an entry is, so that check has to read the archive's directory by hand, about 40 lines. `runtime.py` looks at the stamp and then renames. A second program that finishes between the two has its fresh folder moved away and deleted, perhaps under a running game. The spec for D2 has to deal with that.

## 7. Open questions

1. **Is this the right first part?** It leaves out unpacking, so Python has to unpack the card data first. Taking unpacking in as well would make it a full game with only Java, but about 450 lines, half over the limit. Suggestion: split as drafted, then D2, then D3.
2. **May a small class of ours run inside the game's process?** Only something in that process can end it after `kill -9` or a crash of the app. The other way is to change `Duel.java`, which means a new `runtime.zip` of 30 MB, and `play.py` would have to keep stdin open too. Suggestion: yes, `Guard`, with no Spring and no Forge in it. `runtime.zip` stays as it is.
3. **May this spec change the approved spec 021?** Its queue must not measure while a game runs, and it finds games by a Java that runs `com.dnabusleyllc.magictable.Duel`. A game started here runs `Engine$Guard`, with that name as its first argument. If 021 is built as written, the queue could miss it and measure on a busy computer. Suggestion: yes. 021 gets one sentence: a Java whose main class is `Engine$Guard` with `Duel` as its first argument also counts. If `tools/jobs.py` is built by then, the same line goes in there, as a sixth code file.
