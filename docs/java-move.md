# The move to Java

Status: proposed, for the owner to edit. The decision and the reasons are in `docs/adr/0005-move-the-python-side-to-java.md`.

Each step below becomes one spec, written when its turn comes. Only the first exists: `specs/008-saved-prompts.md`. The letters are names, not the order. The table is in the order of building.

## The order

First what a person needs to play in the browser, then the pilots.

| Step | What it does | Useful by itself because | Done when |
| --- | --- | --- | --- |
| **A. Saved prompts** (spec 008, Python) | Replays saved games and compares every prompt with a committed file | Any accidental change to a prompt shows up in a diff | Two Python runs give the same text |
| **B. Java tests** | JUnit, `make verify` runs it, the spec checker knows Java tests. The first tests set up boards and check the combat math. | Pays debt 2 | Boards worked out by hand match `facts` |
| **C. Viewer app** (spec 024) | The Spring app shows finished games from `games/`, and finished games only. | Replays open without Python | Same answers as `viewer.py`, same refusals |
| **D. Start a game** (spec 031) | Starts one game from the command line, records it, shows it live. Forge's AI in both seats. | A game can be played and watched without Python running | Python's viewer can open the replay, and the other way round |
| **D2. Unpack** | The app unpacks `runtime.zip` itself, with the same checks and the same `.stamp` as `runtime.py`, so both programs can share `runtime/` | A full game with only Java | A fresh clone plays a game without Python |
| **D3. New game and Stop** | The page's buttons, and sets of games, with the same requests, answers and checks as `viewer.py`. `viewer.html` is unchanged. | Games start from the browser | Another website can neither start nor stop a game |
| **C2. Live games** | The app also shows games that another program is playing. D is done from the command line. | A game started without a viewer can be watched in the app | A game started with `play.py --no-view` can be watched, and with a person in a seat the opponent's hand never reaches the app |
| **Q. Deck builder** | Backlog item 21, first version. Paste a deck in Arena's format, check it against the format's rules, edit it, save it, start a game with it, and copy it back out. | You can try your own deck without editing a file | A deck pasted from Arena is checked, saved and played, and the copied text gives the same deck when pasted again |
| **M. Send objects too** (spec 030 is the first of four parts) | The game's process sends a `SeatView` next to the text: the public board, the seat's own hand, the question and the legal choices | The browser seat has something to read, and boards are saved in both forms | In random games (`--fuzz`), text written from the `SeatView` equals the printed text. Changing the cards in the opponent's hand changes nothing. |
| **O. Browser seat** | A person plays one seat in the browser. Forge's AI has the other. Backlog items 8 and 12, and debt 9. It works for either seat from the start, not only for Ada, because item 20, friends over a private network, builds on it. | You can play your own deck with only Java | A person finishes a game, and a test shows that the opponent's hand never reaches the browser |
| **P. A model to play against** (optional) | The app starts Python's `Seat` for the other seat, over the text channel that is still there | You can play against a local model before the pilots are ported | A person finishes a game against a model |
| **E. Talk to a model** | Finds LM Studio or Ollama, asks, reads the choice from a reply | Small, and testable against a stand-in server | The tests in `Replies`, ported |
| **F. Read the table** | Takes the printed text apart, as `Seat.parse` and `Seat.menu` do | The riskiest part, alone in one review | The menus in `*.plain.txt` match |
| **G. Play plain** | Prompt, votes, retries, Cavern of Souls, the loop | A model plays in Java with `--plain` | All of `*.plain.txt` matches |
| **H. Play with help** | `study`, `guard` and the help from spec 006 | A model plays at full strength in Java | All of `*.help.txt` matches |
| **I. Sets of games** | The menu, the command line, `me`, `--compare`, `--save`, the list of results. Replaces P. | Everything `app.py`, `play.py` and `bench.py` do | Old benchmark files list the same |
| **J. Measure, then switch** | Runs the benchmark in both languages. The `.command` files and the README then use Java. | Players no longer need Python | See "Same results" below |
| **K. Claude agents** | The `table` and `seat` commands | Agents no longer need Python | Two agents finish a game |
| **L. Remove the Python app** | Deletes the seven Python files a player runs, and their tests once each has a Java twin. Our two classes leave `runtime.zip`. | One language, and rare rebuilds | `make verify` passes without them |
| **N. Drop the text** | Pilots read the `SeatView`. The app writes the text for prompts and for Claude agents. | Pays debt 3 | The same saved prompts match |

Step M is four specs. Spec 030 makes the `SeatView`, proves it against the text and saves it with the game. It does not rebuild `runtime.zip`. Part 2 is split in three, as spec 038 says: 2a sends the view over the seat's channel and asks a person about optional costs and the order of triggers, 2b asks how costs are paid, and 2c asks the rest and rebuilds the archive once for all of them.

**Spec 005** is built, and the saved prompts of A start with it. **Spec 006** is built and measured in Python after A and before E. It can go on beside B to P, which hold no pilot code.

**Python's pilot is frozen when E starts**, and not before. Backlog items that change prompts or help (4, 6 and 7) go in before E or after J. In between they would have to be built twice.

B can be built at any time. Several steps are close to the limit of 300 lines. Split them when the spec is written, F, I and O first.

## The browser seat

- **No guardrails and no help.** The page offers every legal choice in the `SeatView`. In Python, `guard` already leaves a person alone, but the menu still drops duplicate actions, X values it thinks cannot be paid for, and an action tried three times, and it answers forced choices. The browser seat does none of that. The page may show equal cards as one button.
- **The person sees only their own `SeatView`.** The live board comes from the recorder, which sees both hands. So the opponent's hand, its reasons and the card text that would give it away are removed on the server and never reach the page before the game ends.
- **Some choices are still Forge's.** A person is asked about optional costs such as kicker and the order of simultaneous triggers (spec 038). For now its AI still picks how a cost is paid unless the player taps first, and the rest of debt 4. For a person that is a real gap. The page has to say so, or the spec for O has to fix it.
- **It cannot run without `runtime.zip` changes.** M changes the Java, so the archive has to be rebuilt, at about 30 MB of git history each time. Finish M and whatever O needs from the game's process before rebuilding.

**Is P cheap?** Yes, as long as the text channel stays, and it does until N. Python's `Seat` needs only a port, a key, a name and a model, so P is one small script that gets the key on stdin. It needs Python, so the menu offers it only where Python is found. A person playing does not see the model's reasons until the game ends, so P has to pass them back for the replay.

## The deck builder

- **Forge checks the deck, outside the app.** The app never has Forge on its classpath, so a separate Java process reads the card data and answers.
- **The format lists are not in `runtime.zip` yet.** It has Forge's code for formats but not the files in `forge-gui/res/formats` that say which sets are legal and which cards are banned. `tools/build_runtime.py` has to include them, and the archive has to be rebuilt. The spec for Q decides whether to rebuild for this alone or to share the rebuild with M.
- **Card search and swaps from item 19 come later**, each with its own spec.

## Proving it is the same

**Same prompts.** Step A turns transcripts from `games/` into committed files, with the prompt and menu Python makes for each decision. Java reads the same transcripts and has to write the same files. The first files already show the prompts of spec 005. Spec 006 writes them again, on purpose, and the version after it is what Java must match.

Python does not yet agree with itself. `names_in_play` sorts a set by length, so cards whose names are equally long come out in a different order each time the program starts. Replaying one saved game in two Python processes gave different prompts at 47 of its 52 decisions. The lines were the same and only their order changed. Step A fixes that first.

**Same results.** After step H, run the same benchmark in both languages, with the same model, decks and settings, and save both. Play 20 rounds in each language, plain and with help. That took about 36 minutes for the red mirror in Python.

The saved prompts are the proof. The benchmark looks for what they cannot show: model settings, timing, lost replies. Compare three numbers per decision: unusable replies, fallbacks and `helped`. The spec for J says how big a difference counts before any game is played. Play more games only if one of the three differs. **Never claim from this that the win rates are equal.** 20 rounds cannot show that, and overlapping ranges do not either.

**Objects against text.** Old transcripts hold only text, so they cannot test a pilot that reads objects. That is why step M sends both for the same decision and saves both. The random games of step M prove the format. Step N needs boards from games with a pilot in both forms, so save some once M is done.

**Saved files.** `games/` and `benchmarks/` keep their formats. JSON is compared after parsing, not byte by byte. `viewer.html` is not edited for the move before step O.

## Where a port goes wrong quietly

Each of these goes into the spec for its step.

- Python's `\s`, `\w`, `\d` and `\b` know all of Unicode, and Java's do not by default. Card text has long dashes and accents. Java also ends a line at more characters than Python does.
- Java's `split` drops empty parts at the end.
- Python keeps dictionaries in the order they were filled. Java needs `LinkedHashMap`.
- Python and Java round halves differently, which shows in the percentages from `bench.py`.
- A model on this computer must never be called through a proxy. Force HTTP/1.1 for local servers and test it with both LM Studio and Ollama.
- Spring listens on every interface unless told not to, and takes one port. The viewer has to stay on 127.0.0.1 and try 8777 to 8796.
- If Spring serves `viewer.html` as a static file, or shows its own error page, the headers can go missing.
- Ctrl+C and a closed window must still stop the running game.

## The harness

`make verify` stays the one gate, and stays in Python where it is Python now.

- From step B it also runs the Java tests, last, because they are slowest. It then needs a JDK 21, and a network once to fetch libraries. A missing JDK is an error with instructions, never a skipped test.
- Tests of the pilots and the viewer need no Forge. Tests of the combat math need Forge's classes and card data from `build/engine`, not `runtime/`. Both are part of `verify`. If loading the card data makes it slow, that spec decides what to do and says so.
- `speccheck.py` accepts only `tests/*.py` as the place for a test. Step B teaches it names like `app/src/test/java/.../SeatTest.java::landDropComesFirst`.
- `verify` must not write to `runtime/`, so that it cannot break a running game.
- Step L also has to deal with two things that lean on the Python app. `build.gradle.kts` unpacks `runtime.zip` through `runtime.py`. And finished specs name Python files and tests that would be gone, which `speccheck.py` reports as errors, so those specs need new versions or successors.
- After step L, Python is left in `tools/` and in the tests of those tools.

## What happens to each file

| File | Until step J | Afterwards |
| --- | --- | --- |
| `app.py`, `play.py`, `bench.py`, `viewer.py`, `runtime.py` | Keep working. The pilot in `play.py` is frozen from step E. | Removed in L |
| `table.py`, `seat.py` | Keep working | `table` and `seat` commands in K, removed in L |
| `viewer.html` | Served by both. Step O adds the seat, and the page still works from `viewer.py`. | Served by the app |
| `runtime.zip` | Rebuilt for step M | Still separate. Without our own classes from L on. |
| `tools/` | Unchanged | Stays in Python |

## Building during a benchmark

Do not switch branches, run `make java` or rebuild `runtime.zip` in this folder while games are running. Each new game reads the decks, and starts Java from `runtime/`. Use a second folder (`git worktree`) or wait.

## Settled by the owner

1. **Players get the app as a ZIP on GitHub Releases.** What is in it, how it is built and how it is updated is settled in detail before step J. A git clone is then for people who build it. Until J, a clone runs the Python app as it does today, and trying the Java app means building it.
2. **"Same results" is 20 rounds in each language**, judged as described above.
3. **The browser seat comes before the pilots**, and gives a person no guardrails.
