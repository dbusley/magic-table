---
id: "043-models-in-the-java-app"
title: "Local models in the Java app, in either seat or both"
version: 1
status: draft
depends_on:
  - "000-baseline"
  - "031-start-a-game-in-java"
  - "037-new-game-in-java"
  - "042-a-pilot-of-its-own"
produces:
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Pilots.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/PilotsTest.java"
touches:
  - "viewer.html"
  - "app/build.gradle.kts"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Launcher.java"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Table.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/Duel.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/LauncherTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/SameAsPythonTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/TableTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/ViewerAppTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/WebTest.java"
  - "tests/test_gradle.py"
  - "README.md"
  - "docs/ARCHITECTURE.md"
  - "docs/java-move.md"
  - "specs/README.md"
  - "specs/031-start-a-game-in-java.md"
  - "specs/037-new-game-in-java.md"
---

# Spec 043: Local models in the Java app, in either seat or both

## 1. Purpose

This is the Java half of step P in `docs/java-move.md`. The New game menu of the app offers the local models that Python finds. A model can have either seat or both, and the page shows its reasons while it plays. It serves "start a game from the browser in under a minute and follow what is happening and why" in `INTENT.md`.

    ./gradlew -q :app:run

Spec 042 says how step P is split and has the pilot, `pilot.py`. The app starts one for each seat with a model. It never talks to a model itself (ADR 0007). Without Python it does everything it does today.

## 2. Non-goals

- A person's seat. `me` is still refused. Step O brings it, and "When a person plays" says what stays hidden then.
- Any change to prompts, help, guardrails, the pilots' menus or votes, or to any Python file.
- Models on the command line. `--deck-a` and `--deck-b` still play two of Forge's AIs.
- A model server on another computer, as with `--url` of `app.py`. See question 2.
- Installing or bringing along Python, and Windows.
- Brawl and Commander with a model. Spec 041 leaves that for later.
- Changing `runtime.zip`, `src/` or how the seat's channel works.

## 3. Interfaces

### Requests

The requests are those of spec 037. These answers change:

- `/options`: `models` has the names that `pilot.py models` gives. When models cannot play because something is missing on this computer, there is one more field, last: `nomodel`, the text for the person. Otherwise it is absent.
- `/start`: `ada` and `ben` may be `local:` and a name from `models`. `votes` and `help` now count.
- `/game`: `pilots` has the model's name for its seat, and `feed` has the reasons, from `feed` on.

### Files of a game

They are those of `play.py`: `replay.json.gz` with the feed, `summary.json` with an entry under `seats` for each model, and `decisions-Ada.txt` or `decisions-Ben.txt`. No new files.

### Classes

Package `com.dnabusleyllc.magictable.app`. `Pilots` does not import Spring.

    /** Python's side of the app: which models there are, loading one, and the pilots. */
    final class Pilots {
        /** A model as `pilot.py load` found it. */
        record Model(String name, String url) {}

        /** `url` is a model server, or null for LM Studio and Ollama on this computer. */
        Pilots(Path folder, String url)

        /** The same, looking for PYTHON and PATH in `environment` and not in that of the app. For tests. */
        Pilots(Path folder, String url, Map<String, String> environment)

        /** The Python to use, or null. `works` says whether a command ends with exit code 0 within 5 seconds. */
        static String python(Map<String, String> environment, boolean mac, Predicate<List<String>> works)

        /** Why models cannot play on this computer, for the person, or "". Looks for Python the first time. */
        String missing()

        /** The models that can be used right now. Empty if there are none, or if missing() is not "". */
        List<String> models()

        /** Finds and loads a model. It asks `stopped` every 0.1 seconds, and returns null once that is true. IOException, with the text for the person, if loading fails. */
        Model load(String name, BooleanSupplier stopped) throws IOException, InterruptedException

        /** Starts a pilot. `said` gets each `say`, on a thread of its own. */
        Pilot start(Model model, int port, String key, String seat, int votes, boolean help, Consumer<JsonNode> said) throws IOException

        /** Ends the `models` process. For the end of the app. */
        void close()

        /** One seat's process. */
        static final class Pilot {
            /** Why it cannot go on, "" if it ended well, or null while it plays. */
            String problem()

            /** Closes its stdin. It does not wait. */
            void close()

            /** Waits for the last line until `nanoTime` and then kills the process. The `end` object, or null if none came. */
            JsonNode end(long nanoTime) throws InterruptedException
        }
    }

    // Table
    /** `pilot` is "ai", or "local:" and a name. Anything else is an IllegalArgumentException, for now. */
    record Player(String name, String pilot, String deck)

    /** What the models of this game need. Called before play(). `models` has the key "local:NAME" for each. Returns this. */
    Table with(Pilots pilots, Map<String, Pilots.Model> models, int votes, boolean help)

    /** The part of the feed that the page may see, from `from` on. */
    static ArrayNode feed(ArrayNode all, int from, boolean person, boolean over)

    // Launcher. Launcher(Path folder) stays, and calls this one with new Pilots(folder, null).
    Launcher(Path folder, Pilots pilots)

The constructor of `Table` does not change here. `play()` of a game with a model and without `with` is an `IllegalStateException`.

### `viewer.html`

The sentence in `#nomodel` gets a `<span>` of its own. When `/options` has `nomodel`, the page shows that text in it, with `textContent`. Without the field it shows today's sentence. `app.py` never sends the field, so nothing changes there.

## 4. Behavior

### Finding Python

- The program is the environment variable `PYTHON` if it is set. Otherwise it is the first of `python3` and `python` on the `PATH` that is version 3.9 or newer. The app asks each for its version, and waits at most 5 seconds.
- On a Mac, `/usr/bin/python3` may be a stand-in that opens a window and offers to install Apple's developer tools. So that one is only started if `xcode-select -p` ends with exit code 0.
- The app looks once, when the page first asks for `/options`, and not again until it is started again.
- Then it starts `PYTHON FOLDER/pilot.py models` once and keeps it. Each `/options` sends it one line. The page asks every 1.5 seconds, and a new Python for each would cost more than the answer.

`missing()` is one of these:

| What is missing | Text |
| --- | --- |
| Python | `Local models need Python 3.9 or newer, and none was found. Install it from python.org and start Magic Table again. Forge's AI plays without it.` |
| `pilot.py` | `Local models need pilot.py, and it is not in FOLDER. Forge's AI plays without it.` |
| `pilot.py models` ended without an answer | `Python could not look for local models. The window that Magic Table runs in says why.` It is not started again until the app is. |

If an answer takes more than 12 seconds, the list is empty this time, the process is ended, and the next request starts a new one. No lock that Start, Stop or `/game` needs is held while the app waits for Python.

### Start

The checks and their order are those of spec 037. The one for the pilots becomes: `ada` and `ben` are each the text `ai`, or `local:` and a name that `models()` gives now. If not:

- a pilot starts with `local:` and `missing()` is not empty: that text
- otherwise: `That pilot is not available. If it is a local model, check that its server is running.`, as in `app.py`

If both are `ai`, Python is not asked. `help` is off only if it is `false`, as in `app.py`.

### A set with models

1. Before the first game, each model is loaded, Ada's first, and one that has both seats only once. `note` is `Loading NAME`. If it fails, `error` is the problem, and the set ends without a game. Stop ends the loading and the set.
2. The time limit of each game is 30 minutes for each vote if a model plays, so 150 with 5 votes. Between two of Forge's AIs it stays 30 minutes.
3. The games follow each other as in spec 037. If a game is `void` and its detail contains `server stopped`, the set ends, as in `app.py`. After any other void game it goes on.

### A game with a model

These steps are added to those of spec 031:

- **Keys.** Each seat with a model gets a key of 8 random bytes from `SecureRandom`, in hex, in the place of `AI` on the table's stdin.
- **Pilots.** When the table is ready, one is started for each such seat: `PYTHON FOLDER/pilot.py seat`, with its line on stdin, which stays open. Its stderr goes to the app's own, as `play.py` prints today.
- **Reasons.** Each `say` becomes an entry of the feed: `who`, `q`, `pick`, `why`, `at`. `who` is the seat's name and not what the pilot says. The rest is copied only if it is text. `at` is the time at which it came, as in `Recorder.say`.
- **Waiting.** The game also ends when a pilot has a problem. Then the last second of waiting follows as before, and `result.txt` is read. If it names a winner, the game counts, whatever a pilot said.
- **The end.** The app closes the stdin of both pilots, takes the last picture, and waits for their last lines until 2 seconds after the closing. Then it kills what is left. Stop skips the second of waiting, so a stopped app is done within the 5 seconds that `Launcher.close` has.
- **Saving.** The replay gets the whole feed. `decisions-NAME.txt` is the `log` of `end`, and the entry in `summary.json` is its `seat`, unchanged. Only then does `live` become false.

`pilots` is `Forge's AI` or the name that `load` gave.

### When things go wrong

| What happens | What the app does |
| --- | --- |
| A pilot has a problem | `void`, with `Ada: ` and the problem. With two, `; ` stands between them. |
| A pilot is gone without a last line, or cannot be started | `void`, `Ada: the pilot stopped` |
| Told to stop | `void`, `stopped`, whatever the pilots said |
| The time limit | `void`, `time limit of 150 minutes`, then what the pilots said |
| The game's process ends without `result.txt` | `void`, with the pilots' problems, or `the table stopped` if they have none |
| No last line came from a pilot | No decisions file and no entry under `seats` for it. The game counts if it has a winner. |
| A line of a pilot is not a JSON object | It is skipped |
| The app is gone, also after `kill -9` | The pilots end because their stdin closes, the game because of `Guard` |

Nobody plays on for a lost pilot (principle 4 of `INTENT.md`).

### Who may see what

- **Without a person**, the page shows both hands and both models' reasons while they play, as with `play.py`.
- **Keys** are in the app's memory and on the stdin of the table and of that seat's pilot. A pilot never gets the referee's key or the other seat's. None is on a command line, in the environment, in a file, in an answer or in a message.
- **Text from a model** reaches the page only as JSON, and the page shows it with `textContent`, as today.

### When a person plays

There is no person's seat in the app yet, but the rule is decided, built and tested here, in `Table.feed`:

- **While a person plays, the page gets no reasons at all**: `feed` is empty until the game is over. A reason names the cards in the model's hand, and even the number of entries would tell when it was thinking.
- **When the game is over, the page gets the whole feed**, also under `live`. The page asks from the number of entries it has, which is 0, so none is missed. `over` is true only when the files are complete.
- The replay has all of it, as today.

`Table` passes `person` as false for now. Whichever of step O and this spec is built second passes the right value, lets Start accept a person against a model, and tests that no answer of the app during such a game contains a reason. The opponent's hand and the card text that gives it away belong to step O. So does the time limit, which `play.py` does not have when a person plays.

### Where it differs from `app.py`

This replaces the rows about pilots, `models`, the time limit and "Stop before the table is ready" in the table of spec 037. The other rows stay.

| | `app.py` | This app |
| --- | --- | --- |
| Python is missing | Does not happen | `nomodel` in `/options` |
| The time limit between two of Forge's AIs | 30 minutes for each vote | 30 minutes |
| Stop while a model loads | Waits until it is loaded | Ends at once. LM Studio may finish loading. |
| Stop before the table is ready | Writes a `void` replay | Writes none |
| The detail of a stopped game | Problems of the seats, then `stopped` | `stopped` |
| Which of two models loads first | Either | Ada's |

### Tests without Forge and without a model

- The stand-in `Duel.java` learns to ask seats, one at a time, so that the feed has the same order in every run. A file with printouts for each seat tells it what to ask. It writes down the commands it gets, and which key they came with.
- The model server is a stand-in too, made with Java's own `HttpServer` on a free port. Tests give its address to `Pilots`. **No test may look for the real model servers of this computer**, so every test that makes a `Launcher` either gives it such a `Pilots`, or has no `pilot.py` in its folder.
- They prove the plumbing. AC-16 to AC-18 need a real model.

### Other files

- `app/build.gradle.kts`: `pilot.py` becomes an input of the tests. The first comment says that models can play.
- `README.md`: the app's menu has local models, what Python is needed for, `PYTHON`, and that `python3 app.py` is still needed for a server on another computer.
- `docs/ARCHITECTURE.md`: a row for `Pilots`, those of `app/`, `Table` and `Launcher`, the app in the picture and under "One game", and the keys under "Trust boundaries".
- `docs/java-move.md`: row P and "A model in a seat" name the two specs. Row O says what it has to put together with them. "What L waits for" also names a model server on another computer. `viewer.html` was edited before step O.
- `specs/README.md`: backlog item 16 names this spec.
- `specs/031-start-a-game-in-java.md`, one version up: `Player` takes a model, and the feed is empty only without one.
- `specs/037-new-game-in-java.md`, one version up: its non-goal about models, `models`, the message for a pilot, votes and help, and AC-7 hold until this spec.

Expect about 240 lines of code in five files: about 125 in `Pilots`, 75 in `Table`, 35 in `Launcher`, and a few in `viewer.html` and `app/build.gradle.kts`. That is an estimate. If it grows past 300, stop and follow rule 8.

## 5. Acceptance criteria

**The same as Python**

- **AC-1** `play.py`'s `one_game` and `Table` play the same stand-in game with a model in Ada's seat, in Ben's, and in both, with 1 vote and with 5. `replay.json.gz`, `summary.json` and the decisions files are equal after parsing, with the order of the fields, except for `id`, `folder`, `at` and `seconds`. The commands that each seat sent to the table are the same.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/SameAsPythonTest.java::sameGameWithModels
- **AC-2** `app.py` and this app, with the same stand-in for the model server, give the same answers to `/options` and to a `/start` with a model that is there, one that is not, `local:` alone and `me`.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/SameAsPythonTest.java::sameMenuWithModels

**Watching**

- **AC-3** While two models play, `/game` for `live` has both names in `pilots`, and each reason soon after the model gave it. `feed` from the middle and past the end cuts the list as `viewer.py` does.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/TableTest.java::reasonsShowLive
- **AC-4** `Table.feed` with a person gives an empty list until the game is over, for every `from`, and then the whole list. Without a person it gives the same before and after.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/TableTest.java::reasonsStayHiddenFromAPerson

**A set**

- **AC-5** A set of two games with one model in both seats loads it once, before the first game, with `Loading NAME` as the `note`. Two models are loaded one after the other, Ada's first. The time limit given to `Table` is 30 minutes for each vote, and 30 minutes without a model.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/LauncherTest.java::loadsEachModelOnce
- **AC-6** When loading fails, `error` has the problem and no folder is made. Stop during loading ends the set within 2 seconds. The next Start works after both.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/LauncherTest.java::loadingFailsOrIsStopped
- **AC-7** When the model server goes away in the first of three games, the game is `void`, `error` names the seat, and no second game starts. After another problem of a pilot the set goes on.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/LauncherTest.java::lostServerEndsTheSet

**Ending**

- **AC-8** Each row of "When things go wrong" but the last gives its detail and its files. No process of the table or a pilot is left after any of them.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/TableTest.java::whenPilotsGoWrong
- **AC-9** After `SIGTERM` during a game with two models that hold back their replies, the app is gone within 6 seconds, with both pilots and the table. The summary says `stopped` and has both seats, and both decisions files are there.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/ViewerAppTest.java::stoppedAppEndsThePilots
- **AC-10** After `SIGKILL`, the pilots, the table and the `models` process are gone within 5 seconds.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/ViewerAppTest.java::killedAppEndsThePilots

**Without Python**

- **AC-11** With no Python, one that is too old, and no `pilot.py`, `/options` has an empty `models` and the text in `nomodel`. A game between two of Forge's AIs is played to its end. A `/start` with a model gives the text.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/LauncherTest.java::playsWithoutPython
- **AC-12** Python is looked for once, however often `/options` is asked. `PYTHON` comes first. `/usr/bin/python3` on a Mac is not started if `xcode-select -p` fails.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/PilotsTest.java::findsPython
- **AC-13** Twenty requests for `/options` use one `models` process. One that hangs is ended after the time limit and replaced, and one that ends without an answer is not started again. Stop and `/game` answer while it hangs.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/PilotsTest.java::oneProcessForTheList

**Safety**

- **AC-14** No key is in a command line, in the environment of a process, in a file of the game's folder, in an answer, or in what the app prints. Each pilot is told only its own. A `say` that claims to be the other seat is shown under its own.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/TableTest.java::pilotsKnowOnlyTheirOwnKey
- **AC-15** `app/build.gradle.kts` names the same libraries as before, and `pilot.py` is an input of its tests.
  Check: tests/test_gradle.py::App.test_libraries_and_inputs

**By hand**

- **AC-16** A model against Forge's AI works with Forge and the page.
  Check: manual: load a model in LM Studio with 16,384 tokens and run `./gradlew -q :app:run`. The menu offers it. Start 1 game with it as Ada and Forge's AI as Ben, 1 vote. Reasons show beside Ada while it plays, and "What happened" has lines marked "why". Play it to its end, then read `games/*/decisions-Ada.txt` and `summary.json`.
- **AC-17** A model in both seats works.
  Check: manual: start 2 games with the model in both seats and 1 vote. Both sides show reasons. Press Stop during the second game. The page shows `Stopped early`, and `ps -axo pid,command | grep '[p]ilot.py seat'` shows nothing within 5 seconds.
- **AC-18** A lost server ends the set.
  Check: manual: start 2 games with the model, and stop the server in LM Studio during the first. Within a minute the menu opens and says that the model server stopped answering. No second game starts.
- **AC-19** The menu says when Python is missing.
  Check: manual: run `PYTHON=/nowhere ./gradlew -q :app:run`. The menu shows the text about Python and offers only Forge's AI, and a game with it plays. Then run `python3 app.py` with no model server on: the menu shows the old sentence.
- **AC-20** The Python side is unchanged.
  Check: manual: `git diff --stat main...spec/043-models-in-the-java-app` lists no `.py` file outside `tests/`, and none of `runtime.zip` and `src/`.
- **AC-21** The gate keeps to its limit.
  Check: manual: run `make verify` twice with no benchmark running, change a comment in `Pilots.java`, and run it again. The last line says at most 30 s in runs 2 and 3.

## 6. Context files

- `specs/042-a-pilot-of-its-own.md`: what the pilot reads and says, and what was tried.
- `specs/037-new-game-in-java.md` and `Launcher.java`. `specs/031-start-a-game-in-java.md`, `Table.java` and `Engine.java`.
- `play.py`: `one_game` and `minutes`. `app.py`: `Launcher`. `viewer.py`: `Recorder.say` and `Show.fetch`. This is what has to match.
- `viewer.html`: `options`, `menu` and `poll`, for what the page asks and when.
- `docs/adr/0007-models-stay-in-python.md`, and "A model in a seat" in `docs/java-move.md`.
- `tests/prompts/`: printouts of a real table, for the stand-in to ask with.

If spec 041 is built first, the constructor of `Table` has a format as well. Nothing here depends on it.

**Not tried:** the Java side was not built. On this Mac the developer tools are installed, so how `/usr/bin/python3` and `xcode-select -p` behave without them is from memory. The builder should look it up.

## 7. Open questions

1. **May this spec edit `viewer.html`?** `docs/java-move.md` says that the page is not edited before step O, and also that the menu says when Python is missing. The page has one fixed sentence, which sends people to LM Studio even if Python is what they lack. Without an edit, only the README and the terminal could say so. Suggestion: allow this one edit, two or three lines, which changes nothing for `app.py`.
2. **Can a model server on another computer wait?** `app.py` has `--url` for that. `Pilots` can already take an address, so an option costs a few lines, but it makes a sixth code file. Suggestion: leave it out, and add it to what step L waits for, because `app.py` goes then.
3. **Should the page show the model's reasons as soon as a game against a person is over?** `viewer.py` keeps them out of the live view even then, and shows them only when the game is opened from the list. `docs/java-move.md` says that the page shows them when the game is over. Suggestion: show them at once.
