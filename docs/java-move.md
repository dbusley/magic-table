# The move to Java

Status: proposed, for the owner to edit. The decisions and the reasons are in `docs/adr/0005-move-the-python-side-to-java.md` and `docs/adr/0007-models-stay-in-python.md`, which replaces the first in part.

**Everything about models stays in Python for good**: the pilots, their prompts and help, benchmarks, tests on saved decisions, and later win probability and training. Java gets the app, the page, the game's process, a person's seat, friends and the deck builder. The two meet at the seat's channel. Playing without a model must never need Python.

Each step below becomes one spec or more, written when its turn comes. The letters are names, not the order. Specs use them, so a dropped letter is not used again. The table is in the order of building.

## The order

First what a person needs to play in the browser, then a model in the other seat, then the Python menu and viewer go.

| Step | What it does | Useful by itself because | Done when |
| --- | --- | --- | --- |
| **A. Saved prompts** (spec 008, Python) | Replays saved games and compares every prompt with a committed file | Any accidental change to a prompt shows up in a diff | Two Python runs give the same text |
| **B. Java tests** | JUnit, `make verify` runs it, the spec checker knows Java tests. The first tests set up boards and check the combat math. | Pays debt 2 | Boards worked out by hand match `facts` |
| **C. Viewer app** (spec 024) | The Spring app shows finished games from `games/`, and finished games only. | Replays open without Python | Same answers as `viewer.py`, same refusals |
| **D. Start a game** (spec 031) | Starts one game from the command line, records it, shows it live. Forge's AI in both seats. | A game can be played and watched without Python running | Python's viewer can open the replay, and the other way round |
| **D2. Unpack** | The app unpacks `runtime.zip` itself, with the same checks and the same `.stamp` as `runtime.py`, so both programs can share `runtime/` | A full game with only Java | A fresh clone plays a game without Python |
| **D3. New game and Stop** (spec 037) | The page's buttons, and sets of games, with the same requests, answers and checks as `viewer.py`. `viewer.html` is unchanged. | Games start from the browser | Another website can neither start nor stop a game |
| **C2. Live games** | The app also shows games that another program is playing. D is done from the command line. | A game started without a viewer can be watched in the app | A game started with `play.py --no-view` can be watched, and with a person in a seat the opponent's hand never reaches the app |
| **Q. Deck builder** | Backlog item 21, first version. Paste a deck in Arena's format, check it against the format's rules, edit it, save it, start a game with it, and copy it back out. It is three specs: 059 reads and checks a deck, 060 saves it and starts games with it, and 061 is the page. All three are built. The page's way from Arena and back, and in Safari, is checked by hand (AC-10 and AC-11 of spec 061). | You can try your own deck without editing a file | A deck pasted from Arena is checked, saved and played, and the copied text gives the same deck when pasted again |
| **M. Send objects too** (spec 030 is the first of four parts) | The game's process sends a `SeatView` next to the text: the public board, the seat's own hand, the question and the legal choices | The browser seat has something to read, and boards are saved in both forms | In random games (`--fuzz`), text written from the `SeatView` equals the printed text. Changing the cards in the opponent's hand changes nothing. |
| **O. Browser seat** | A person plays one seat in the browser. Forge's AI has the other. Backlog items 8 and 12, the second part of item 14 (the browser seat in Brawl and Commander), and debt 9. It is three specs, built in this order: 044 is the server side, 045 the page, with the rebuild of `runtime.zip`, and 046 clicking the cards and following the opponent's turn. All three are built: a person plays a 60-card game in the browser, by the buttons or by the cards, and follows the opponent's moves one by one. Part 2c rebuilds the archive again. Brawl and Commander with a person are built (spec 062). With step P, a person can also play against a model: the seat is this step's, the pilot is specs 042 and 043, and the model's reasons stay hidden until the game is over. It does not wait for part 2c of step M: until then Forge's AI makes the choices that 2b and 2c would ask. It works for either seat from the start, not only for Ada, because item 20, friends over a private network, builds on it. Inviting a friend, the first of the three parts of item 20, is built: the server (spec 063), with a second port on 127.0.0.1 and a link with a secret, and the page and the setup in the README (spec 064). Reconnecting with a time limit, and a friend's own deck, are not. | You can play your own deck with only Java | A person finishes a game, and a test shows that the opponent's hand never reaches the browser |
| **P. A model in a seat** | The app starts Python's pilot for a seat, over the seat's channel. The menu lists the local models that Python finds, for either seat or both, with votes and help. It is two specs: 042 is the pilot, `pilot.py`, and 043 the app's side. A person against a model needs step O, which was built first: spec 043 puts the two together and keeps the reasons hidden until the end. | You can play against a local model, or watch one, from the app | A person finishes a game against a model, a model finishes one against Forge's AI, and without Python the app does everything else |
| **R. Read the view** (Python) | Python's `Seat` reads the `SeatView` as JSON instead of taking the printed text apart | Ends debt 3 for the models | In games saved in both forms, the menus and prompts made from the view equal those made from the text |
| **L. Remove the Python menu and viewer** | Deletes `app.py` and the web server in `viewer.py`, and their tests once each has a Java twin. `magic-table.command` and the README then use the app. Nothing else in Python goes. | One menu and one viewer to keep up | The app does all that the two did, and `make verify` passes without them |

Step M is four specs. Spec 030 makes the `SeatView`, proves it against the text and saves it with the game. It does not rebuild `runtime.zip`. Part 2 is split in three, as spec 038 says: 2a sends the view over the seat's channel and asks a person about optional costs and the order of triggers, 2b asks how costs are paid, and 2c asks the rest and rebuilds the archive again. Spec 045 has rebuilt it once already, with 030, 2a and spec 041, which teaches the game's process Brawl and two-player Commander.

**Python's pilot is never frozen.** Backlog items that change prompts or help can be built at any time, beside any step. Only while R is being built should they wait or go first, because R has to leave every prompt as it is.

**What L waits for:** D2, D3, C2, O, P and a model server on another computer, as with `--url` of `app.py`, which the Java app cannot use yet. C2 is needed because `play.py` then no longer serves a page, so its games are watched in the app. R can come before or after L.

B can be built at any time. Several steps are close to the limit of 450 lines. Split them when the spec is written, O and P first.

### Dropped by ADR 0007

| Step | What it was | What happens instead |
| --- | --- | --- |
| **E, F, G, H** | The pilot, written again in Java | It stays in `play.py` |
| **I** | The command line, `me`, `--compare`, `--save` and the list of results in Java | They stay in `play.py` and `bench.py`. Sets of games from the menu are step D3, and models in them are step P. |
| **J** | Measure both pilots, then switch | There is one pilot, so there is nothing to compare. What is left of the switch is in L. |
| **K** | The `table` and `seat` commands for Claude agents in Java | `table.py` and `seat.py` stay. A Claude agent is a model too, so it needs Python. It goes on reading the text, and `PILOT.md` does not change. |
| **N** | Pilots in Java read the `SeatView`, and the text goes | Step R does the first half, in Python. The text stays, for Claude agents, for a person at the command line and for the saved transcripts. |

## The browser seat

- **No guardrails and no help.** The page offers every legal choice in the `SeatView`. In Python, `guard` already leaves a person alone, but the menu still drops duplicate actions, X values it thinks cannot be paid for, and an action tried three times, and it answers forced choices. The browser seat does none of that. The page may show equal cards as one button.
- **The person sees only their own `SeatView`.** The live board comes from the recorder, which sees both hands. So the opponent's hand, its reasons and the card text that would give it away are removed on the server and never reach the page before the game ends.
- **Some choices are still Forge's.** A person is asked about optional costs such as kicker and the order of simultaneous triggers (spec 038). For now its AI still picks how a cost is paid unless the player taps first, and the rest of debt 4. For a person that is a real gap. The page has to say so, or the spec for O has to fix it.
- **It cannot run without `runtime.zip` changes.** M changes the Java, so the archive has to be rebuilt, at about 30 MB of git history each time. Finish M and whatever O needs from the game's process before rebuilding.

## A model in a seat

Step P is permanent. It is how a model plays in the app, not a bridge to a Java pilot. It is specs 042 and 043.

- **The pilot is a process of its own.** Python's `Seat` needs only a port, a key, a name and a model, so P starts with a small script that gets the key on stdin. The app starts one for each seat that has a model.
- **It begins with the text** and changes to the view in step R. The app does not notice the difference.
- **A coach is a Python program too** (spec 065). `coach.py` gets the view of a person's seat and has no way to the table. The app starts it, from spec 066 on.
- **Python finds the models.** The app asks it for the list, and never calls a model server itself.
- **Without Python nothing breaks.** The app looks for Python 3.9 or newer. If there is none, the menu says so and offers Forge's AI and a person. The ZIP for players holds the pilot's Python files, but not Python itself.
- **Reasons stay hidden from a person.** The pilot passes them back for the replay. The page shows them when the game is over.
- **The files of the game stay the same**, with the decisions and the counts in the summary, so `tools/blunders.py` and the viewer can read them.
- **A lost pilot voids the game.** If the Python process ends or its model stops answering, nobody plays on for it. Stop, Ctrl+C and a closed window end the pilot too.

## Reading the view

Step R changes how `Seat` learns what is on the table, and nothing about what it does with it.

- **It needs step M**, with the rebuilt `runtime.zip`. Otherwise players' games do not have the channel for views.
- **Some answers are still text.** Spec 038 gives a question as JSON, but not the answers to `deck`, `card`, `facts` and `mana`, which `Seat` asks for all the time. The spec for R decides whether they become data too or stay text requests.
- **Old transcripts hold only text.** `tests/prompts/`, `tools/blunders.py` and `tools/readings.py` replay them through `Seat`. So the code that reads text has to stay for them, or they need another way in. The spec for R decides that as well.

## The deck builder

- **Forge checks the deck, outside the app.** The app never has Forge on its classpath, so a separate Java process reads the card data and answers.
- **The format lists are in `runtime.zip`** (spec 059): six files of `forge-gui/res/formats` that say which sets are legal and which cards are banned. They are as old as the card data. `DeckCheck.java` is that separate process.
- **Card search and swaps from item 19 come later**, each with its own spec.

## Proving it is the same

**Same answers.** Until step L, the app gives the same answers as `viewer.py` and `app.py`, and tests compare the two.

**Same prompts.** Step A turned transcripts from `games/` into committed files, with the prompt and menu Python makes for each decision. They show what a change to the pilot does. Step R has to leave them as they are.

**Objects against text.** Old transcripts hold only text, so they cannot test a pilot that reads objects. That is why step M saves both for the same decision. The random games of step M prove the format. Step R needs boards from games with a pilot in both forms, so save some once M is done.

**Saved files.** `games/` and `benchmarks/` keep their formats. JSON is compared after parsing, not byte by byte. For the move, `viewer.html` was edited by step O, and after it by spec 043, so that the menu can say why there is no local model. `play.py` and the app both go on writing games, so a change to a format is made in both.

## Where a port goes wrong quietly

Each of these goes into the spec for its step. The pilot is not ported, so this is about the app.

- Python's `\s`, `\w`, `\d` and `\b` know all of Unicode, and Java's do not by default. Card text has long dashes and accents. Java also ends a line at more characters than Python does.
- Java's `split` drops empty parts at the end.
- Python keeps dictionaries in the order they were filled. Java needs `LinkedHashMap`.
- Python and Java round halves differently.
- Spring listens on every interface unless told not to, and takes one port. The viewer has to stay on 127.0.0.1 and try 8777 to 8796.
- If Spring serves `viewer.html` as a static file, or shows its own error page, the headers can go missing.
- Ctrl+C and a closed window must still stop the running game, and from step P the pilots.

## The harness

`make verify` stays the one gate, and stays in Python where it is Python now. It tests both languages for good.

- From step B it also runs the Java tests, last, because they are slowest. It then needs a JDK 21, and a network once to fetch libraries. A missing JDK is an error with instructions, never a skipped test.
- Tests of the pilots and the viewer need no Forge. Tests of the combat math need Forge's classes and card data from `build/engine`, not `runtime/`. Both are part of `verify`. If loading the card data makes it slow, that spec decides what to do and says so.
- `speccheck.py` accepts only `tests/*.py` as the place for a test. Step B teaches it names like `app/src/test/java/.../SeatTest.java::landDropComesFirst`.
- `verify` must not write to `runtime/`, so that it cannot break a running game.
- Tests on both sides of the seat's channel read the same saved views from step R on, so a change to the `SeatView` cannot break the pilot unseen.
- Step L also has to deal with finished specs that name Python files and tests that would be gone. `speccheck.py` reports those as errors, so the specs need new versions or successors. `runtime.py` stays, so `build.gradle.kts` can go on using it.

## What happens to each file

| File | Until step L | Afterwards |
| --- | --- | --- |
| `play.py`, `bench.py`, `reading.py` | Keep working, and keep changing | Stay |
| `table.py`, `seat.py` | Keep working | Stay |
| `runtime.py` | Keeps working | Stays, for benchmarks, Claude agents and the build. The app unpacks for itself (D2). |
| `app.py` | Keeps working | Removed in L |
| `viewer.py` | Keeps working | The web server is removed in L. `play.py` still needs `Recorder` and two small functions, so they stay, there or in another file. |
| `practice-run.command`, `mirror-test.command` | Use `play.py` | The same |
| `magic-table.command` | Starts `app.py` | Starts the app |
| `magic-table-java.command` | Starts the app, and unpacks for it with the JDK's `jar` (spec 055). Step D2 is still open, for the app itself. | Removed in L |
| `viewer.html` | Served by both. Step O adds the seat, and the page still works from `viewer.py`. | Served by the app |
| `runtime.zip` | Rebuilt for step M | Still separate |
| `tools/` | Unchanged | Stays in Python |

Our own classes are still to move out of `runtime.zip` (ADR 0005, part 6), so that a change to them needs no rebuild. That was part of L. It now needs its own spec, and both the app and `runtime.py` have to find the new jar.

## Building during a benchmark

Do not switch branches, run `make java` or rebuild `runtime.zip` in this folder while games are running. Each new game reads the decks, and starts Java from `runtime/`. Use a second folder (`git worktree`) or wait.

## Settled by the owner

1. **Players get the app as a download on GitHub Releases.** On Windows it is an installer with Java in it, for playing Forge's AI (spec 069). For the Mac, what is in it, how it is built and how it is updated is settled in a spec of its own, before step L. A git clone is then for people who build it. Until L, a clone runs the Python app as it does today, and trying the Java app means building it.
2. **Everything about models stays in Python for good** (ADR 0007, 2026-12-27). This replaces the earlier plan to port the pilots and to compare 20 rounds in each language.
3. **The browser seat comes before a model in the app**, and gives a person no guardrails.
