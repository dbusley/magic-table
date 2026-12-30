# Architecture

How Magic Table works today. Update this file in the same change that makes it wrong.

## The parts

```mermaid
flowchart LR
  B[Browser<br>viewer.html] <-->|HTTP on 127.0.0.1| V[viewer.py]
  A[app.py<br>menu] --> P[play.py<br>one_game]
  C[command line] --> P
  A --- V
  P -->|starts, keys on stdin| J[Java: Duel<br>one process per game]
  P <-->|seat key| J
  R[viewer.py<br>Recorder] -->|referee key, every 0.2 s| J
  P --> R
  P <-->|HTTP| M[LM Studio or Ollama]
  P -->|HTTPS, your API key| C2[A cloud service<br>only with a cloud: seat]
  J --- F[Forge engine<br>runtime/]
  JA[app/<br>menu and Table] <-->|HTTP on 127.0.0.1| B
  FB[Friend's browser<br>viewer.html] <-->|HTTPS| TS[Tailscale Serve]
  TS <-->|HTTP on 127.0.0.1:8797| JA
  JA -->|starts, keys on stdin| J
  JA <-->|referee key| J
  JA -->|starts, JSON lines on stdin and stdout| PI[pilot.py<br>one process per model seat]
  PI <-->|seat key| J
  PI <-->|HTTP| M
  T[table.py + seat.py] <-->|seat key| J
```

| File | Job |
| --- | --- |
| `app.py` | Browser menu. `Launcher` checks every value against known lists and runs one set of games at a time. |
| `play.py` | `Model` talks to a model server, and `Cloud` to a service with the player's own API key, whose calls `Bill` counts and limits (spec 051). `Seat` is one pilot's loop. `one_game` owns a game from start to files on disk. `main` is the command line. |
| `pilot.py` | For a program that started a table itself: plays one seat in a process of its own with `Model` and `Seat`, lists the local models, or loads one (spec 042). It takes and gives one JSON object a line on stdin and stdout, and a seat ends when stdin closes. The Java app starts it (spec 043). |
| `coach.py` | Advice for a person's seat (spec 065). It gets one question as a `SeatView`, writes it as the table prints it, makes the menu with a `Seat` of `play.py` that has no table, asks a local model once or twice, and prints the suggested choice and a reason. `load` finds a model and says how it did as a pilot, from `benchmarks/`. It takes and gives one line of JSON, and ends when stdin closes. Nothing starts it yet. |
| `bench.py` | The interval for a win rate, the saved results of benchmark runs, the seeds of each list of deals, and the comparison of two arms deal by deal. |
| `reading.py` | Says what kind of deck the opponent has, its colors and how sure it is, from the cards they have shown: by comparing them with the decks named in `decks/kinds.json`, and by judging the cards themselves. It reads no hand and no deck of the game. Nothing in a game calls it yet (spec 019). |
| `viewer.py` | `Recorder` photographs the table. `Show` holds the live game and finds old ones. `serve` is the web server. |
| `app/` | The Spring Boot app of ADR 0005, a second Gradle project with no Forge on its classpath (spec 024). `./gradlew -q :app:run` serves the menu, shows finished games and plays sets of games (spec 037). Its seats are Forge's AI, a person, or a local model through `pilot.py` (spec 043). It never talks to a model itself. With two decks it plays one game and shows it live (spec 031). `viewer.py` still does everything it did, so two programs can serve the page, and until step L of `docs/java-move.md` removes the Python menu and viewer, a change to what `viewer.py` answers for finished games, or to the menu's requests in `app.py` or `viewer.py`, is also made here. `SameAsPythonTest` compares the two. |
| `app/.../ViewerApp.java` | Reads the options, refuses any address but 127.0.0.1, takes the first free port from 8777 to 8796. Without decks it serves the menu. With `--friends=https://NAME.ts.net` it also opens port 8797, the friends' port, on 127.0.0.1 (spec 063, ADR 0008), and does not start if that port is taken. |
| `app/.../Games.java` | The finished games on disk: the list and one replay. No Spring. |
| `app/.../Web.java` | The routes, the checks (a filter), with those of `do_POST` for Start, Stop, `/answer` and `/concede`, and the security headers (a Tomcat valve, ADR 0006), for both ports. It tells a friend from the owner by the port that the connection arrived on, `getLocalPort()`, and by nothing in the request (spec 063). See "The two ports". |
| `app/.../Invitation.java` | The link to one seat in one game: a secret of 32 random bytes, kept in memory only, compared in constant time. It works until the game is over and then 30 seconds more, for reading (spec 063). No Spring. |
| `app/.../Pictures.java` | The pictures of cards, from Scryfall (spec 056). It gives each card of an answer of `/game` a random key, new at each start, in `pictures` beside `cards`. `GET /picture/KEY` answers 200 with the picture, 202 while it is on its way and 404 if there is none. Only that request makes it fetch. One thread asks: `POST /cards/collection` for up to 75 cards, `GET /cards/search` for a token, then one picture at a time, with the API at least a second apart, nothing for 60 seconds after a failure and nothing more after 401 or 403. Pictures are kept in `pictures/`, and `pictures/off` turns them off. No Spring. |
| `app/.../Launcher.java` | One set of games at a time, as the menu asks: the checks of each value, the thread of a set, Stop, and what the page sees of the newest game. With a person it plays one game without a time limit, and passes on the answer and the concession (spec 044). With a model it asks `Pilots` for the list, has each model loaded once before the first game, gives a game 30 minutes for each vote, and ends the set when a model server is gone (spec 043). It plays Constructed, Brawl and Commander, the last two with a person or Forge's AI only, and refuses a format, deck or pilot that does not fit before anything is made (spec 062). With a friend it makes the link when `/start` has passed every check, ends it with the game, Stop and the next Start, and checks it again for each thing the friend asks (spec 063). No Spring. |
| `app/.../Engine.java` | Whether `runtime/` matches `runtime.zip`, the Java command of a game, and `Guard`, which runs in the game's process. `run` starts a program of the engine that reads stdin to its end, without `Guard`. No Spring. |
| `app/.../Decks.java` | The decks in `decks/`, and a player's own in `decks/mine/FORMAT/`, which git ignores (spec 060). It lists them and gives one back, has `DeckCheck` check a text, saves it as a `.part` file that is renamed, and says before a game why a player's own deck does not fit. An id from a request is only compared with the list. Each check is a process of its own with 512 MB, killed after 30 seconds, and one runs at a time. It does not read a deck's text itself. The routes, only with the menu: `GET /decks`, `GET /deck?id=`, `POST /check` and `POST /save`. No Spring. |
| `app/.../Table.java` | One game of the app, from its process to `replay.json.gz` and `summary.json`, and what the page sees of it. It records as `Recorder` does. `play.py` goes on recording its own games (ADR 0007), so a change to what `one_game` or `Recorder` saves for two AI seats is also made here. No Spring. It also plays Brawl and Commander, with the decks in that folder of `decks/` (spec 041). A seat can be a person's (spec 044): `seen` and `open` decide what a viewer may see while the game is on, and a concession is saved as a loss. For a model's seat it starts a pilot, keeps what it says as the feed, saves its log and counts, and voids the game if the pilot has a problem (spec 043). The pilot `friend` is a person's seat that only the link reaches: on the owner's port it is nobody, and `shownToFriend` builds the friend's answer field by field (spec 063). |
| `app/.../Pilots.java` | The app's side of `pilot.py`: finds Python 3.9 or newer (`PYTHON`, then `python3` and `python`), keeps one process that lists the local models, loads one, and starts the pilot of a seat. Without Python or `pilot.py` there are no models, and it says why. No Spring (spec 043). |
| `app/.../Person.java` | One seat that a person plays: it asks the table for the seat's questions over the `json` channel on a thread of its own, checks an answer against the open question and passes it on. No Spring. |
| `viewer.html` | The whole front end: board, thoughts, phase strip, list of moves, log, replay controls, menu, and the seat of a person in the Java app (spec 045), with every choice as a button in words, made from the seat's `SeatView`, and on the cards of the board (spec 046). In the New game window the format picks which decks and pilots are listed. In a game with a commander its card lies beside the hand while there is a choice for it (spec 062). The page paces itself: it shows the opponent's moves one by one from the pictures it has, and only then the question. The table and the server know nothing of these steps. The list is worked out from Forge's log and the feed, by the functions between `// pure:start` and `// pure:end`. What happened and Since your last choice also say, below the move that came before it, what a change of life was and what went from the battlefield to a graveyard or to exile, in lines that begin with `= ` and are no steps. The line above the question begins with each life total that is not what it was at the last answer, then says what went by without a question (spec 071). From 861 pixels of width on, the friend's link folds into a button after the opening hands, a hidden hand of the opponent has no row, and a half whose rows do not fit lets them share rows that wrap. `tests/test_viewer.py` runs those with Node. With `#seat=` and a secret in its address it is a friend's page (spec 064): it asks only for `/game`, `/answer` and `/concede`, with the secret in the header `X-Magic-Seat` and nowhere else, has no menu and no list of games, stops asking once it has the result, and after a 403 takes everything out of the page but `This link does not work.` On the owner's page it shows the link from `/options` to copy. Where `/options` has `builder`, the New game window has the deck builder (spec 061): a `dialog` over `/decks`, `/deck`, `/check` and `/save`. It drops an answer that comes after the text, the format or the opened deck changed, asks before unsaved text is replaced, and shows names and problems as text only. |
| `table.py`, `seat.py` | The table without `play.py`, for Claude agents. Fixed port 7788. |
| `runtime.py` | Unpacks `runtime.zip` once, safely, and builds the Java command. |
| `magic-table-java.command` | Starts the Java app with a double click (spec 055): finds a JDK 21 by its files, unpacks `runtime.zip` with the JDK's `jar` under the rule of `Engine.ready`, and runs `./gradlew :app:run`. No Python. |
| `src/main/java/com/dnabusleyllc/magictable/Duel.java` | Loads the card data, seats two players, serves the socket, answers `spectate`, writes the results. For Brawl and Commander it reads and checks the decks, refuses a game that does not fit before `ready`, and keeps each commander's cost at every priority, because only the game's thread may work it out (spec 041). A Constructed deck with a card that Forge does not know is refused too (spec 055). Every deck is read by `DeckCheck`, so one that Arena exported plays, without its sideboard and companion (spec 059). |
| `src/main/java/com/dnabusleyllc/magictable/DeckCheck.java` | Reads a deck as Arena exports it and says everything that is wrong with it (spec 059). Also a program of its own, started like the table, that uses no port and writes no file. On stdin, in UTF-8, comes a block for each deck: a line with the format (`standard`, `pioneer`, `modern`, `historic`, `any`, `brawl` or `commander`) and the number of lines, such as `standard 3`, then those lines. On stdout goes one line of JSON for each, and nothing else: `usable`, `name`, `text` (the tidy deck), `deck`, `sideboard`, `commander` and `problems`, each with `line` and `text`. It ends with 0 when stdin ends, and with 1 on input it cannot read, a block over 100,000 characters or a missing list. The legal sets and banned cards are Forge's lists in `res/formats`, as old as the card data. |
| `src/main/java/com/dnabusleyllc/magictable/SeatView.java` | One question to a seat as data (spec 030): the public board, the seat's own hand, the question and every choice with the command that picks it. It depends only on what the seat may know. A seat can ask for it over its channel (spec 038). In Brawl and Commander a side also has its command zone, its commanders and the commander damage it has taken (spec 041). For a person's seat, at a priority, attack or block question, it also has `worked`: the lines of `facts` for that seat, without any spell whose damage leads to something hidden or random (spec 068). |
| `src/main/java/com/dnabusleyllc/magictable/ClaudeController.java` | A Forge player whose decisions come from its seat's channel. Anything it does not handle falls back to Forge's AI. A spell that Forge lists twice, as it is and as a card or an effect permits it, is offered once, in every zone (specs 062 and 070). For a person the title of a target or trigger question also has the trigger's text, unless that would tell of a hidden card, and an optional trigger whose cost they cannot pay is not asked about (spec 070). |
| `src/main/java/com/dnabusleyllc/magictable/OpenLog.java` | Which lines of Forge's log every player may see (spec 049). The controller asks it before a seat is told a line, and the app, which compiles this one file too, before a person sees one. |
| `src/forge-changes.patch` | Every change to Forge, including the controller, against one pinned commit. |
| `tools/build_runtime.py` | Rebuilds `runtime.zip` from Forge's source. |
| `tools/speccheck.py` | Checks that the specs are well formed, and that an implemented one has its tests and the files it produces. On the branch `spec/ID` it asks the same of that spec (spec 055). |
| `tools/blunders.py` | Counts three blunders in ended games: damage at the model's own side, turns ended with a castable creature, and Fanatical Firebrand sacrificed for nothing. Replays each transcript through `Seat` and reads the decisions file for the moves the model was not asked or could not answer. `play.py --save` uses it on the games of each arm, and on the command line it counts saved games. Asks no model and writes no file (spec 025). |
| `tools/prompts.py` | Replays the transcripts in `tests/prompts/` through `Seat` and compares every menu and prompt with a committed file (spec 008). |
| `tools/formats.py` | Asks a local model, or a cloud model, some of those saved decisions in several formats and counts blunders. Plays no game (spec 012). The three wordings it tested are now in `play.py` (spec 013), so every format sends the game's own prompt and a run compares nothing until a later spec adds a wording. |
| `tools/several.py` | Asks a local model, or a cloud model, the saved decisions of `tests/prompts/several.json` with another reply example, another attack question or both, and counts how many attackers and cards it picks. Uses `Case` and `run` of `tools/formats.py`. Plays no game and changes no prompt of a game (spec 028). |
| `tools/advice.py` | Asks a local model, or a cloud model, the saved decisions of `tests/prompts/advice.json` with help on, with advice on sacrifice abilities, facts about the opponent's planeswalkers or both, and counts what it chooses. Uses `Case` and `run` of `tools/formats.py`. Plays no game and changes no prompt of a game (spec 018). |
| `tools/attacks.py` | Asks a local model, or a cloud model, the attacks with a clear label in `tests/prompts/several.json` and `tests/prompts/advice.json`, with another attack question, clearer menu lines, facts about the attack back and the opponent's planeswalkers, or all of them, and counts what it chooses. Answers are checked on today's menu labels. Uses `Case` and `run` of `tools/formats.py`, and the seats and labels of the two tools. Plays no game and changes no prompt of a game (spec 033). |
| `tools/steps.py` | Asks a local model, or a cloud model, the attacks of `tools/attacks.py` with the planeswalker lines first, with a question for the target and then one for the creatures, or with a question for each creature, and counts what it chooses. Uses the cases, rules and marks of `tools/attacks.py` and `run` of `tools/formats.py`. Plays no game and changes no prompt of a game (spec 034). |
| `tools/walkers.py` | Asks a local model the attacks of `tools/attacks.py`, and 30 more from `tests/prompts/walkers.json`, with the rule for planeswalkers in the system message, with lines on what the attack does to each target, or with both, and counts what it chooses. Uses the cases of `tools/attacks.py`, the seats and rules of `tools/advice.py`, `run` of `tools/formats.py` and the stand-in for the system message of `tools/several.py`. Plays no game and changes no prompt of a game (spec 050). |
| `tools/readings.py` | Measures `reading.py` on saved games and on dealt hands, and prints a report with the pass marks. Takes card text from `tests/readings/cards.txt`, asks no model and writes no file (spec 019). |
| `tools/measure.py` | Runs a job that a spec names in `jobs`, a format test or a benchmark, and judges the result against the spec's mark (spec 020). `tools/speccheck.py` reads the jobs with it. |
| `tools/jobs.py` | The first part of a queue for the measurements (spec 021). `python3 tools/jobs.py wake` reads the open pull requests with `gh` and the specs on the `main` of `origin`, and says for each job what it waits for, and which one would run. It starts nothing and writes nothing to GitHub. Each round fetches that `main` into `refs/magic-table/main`, a ref of its own in the owner's repository, and reads the specs from there. It does not move `origin/main`. Specs 035 and 036 add the rest. Its files are in `~/.magic-table-jobs/`: `state.json`, and `wake.lock` and `state.lock` for the locks. A tool that asks the model has to be named in its list `_TOOLS`, or the queue does not see it running. |
| `tools/games_db.py` | Reads the saved games into one SQLite file, `build/games.sqlite`, with a row for each game and one for each turn. `read` gives the rows back. It is the only Python file outside the tests that imports `sqlite3` or holds SQL. Only reads `games/`, and only `training/data.py` uses it (specs 047 and 048). |
| `training/data.py` | Turns the rows of `tools/games_db.py` into examples for win probability: what one player can see at one turn, and who won. It splits them by deal into a training set, a test set and a held out matchup (spec 048). Nothing that plays imports anything from `training/`. |
| `training/evaluate.py` | Judges the chances that a model states, against a simple baseline, by matchup and pilot. The model is `make()` in `training/model.py`, which the owner writes and which alone may use the packages of `training/requirements.txt`. Without `--test` it shows no result of the test set or the held out matchup (spec 048). |
| `tools/run_tests.py` | The Python tests of `make verify`. Runs every test method on its own, in up to 8 processes, those of `test_finish` first, and shows what a test printed only when it fails (spec 032). A test must not write into the repository or use a fixed port or path, because others run beside it. |
| `tools/java_tests.py` | The last step of `make verify`. Finds a JDK 21 and runs the Java tests with it (spec 016). |
| `src/test/java/` | The Java tests. `Board` sets up a game that is never started, `CombatMathTest` compares `facts` with answers worked out by hand, `EngineTest` checks that the source is what is tested, `SeatViewTest` checks the views of set up boards, `ViewChannelTest` asks for them as a seat does, and `PersonTest` checks what only a person is asked. `CommanderTest` checks Brawl and Commander: the decks, the choice of format, the costs, the damage and what stays hidden. `DeckCheckTest` checks reading a deck, the rules of each format and the program. `RandomGamesTest` plays whole games with random answers in processes of their own, and `SeatText` writes the text again from their views, which must give what was printed. |
| `tools/finish.py` | `make finish`, once the owner has merged a spec's pull request: marks the spec implemented and deletes its branch and worktree (spec 010). `make approve` and `make drop`, which only the owner runs: set a draft to approved or dropped on `main`, commit and push (spec 015). `make approve` first merges the draft's `docs/` branch if it is not on `main`, and asks once whether to accept the suggestions for its open questions (spec 022). Both run `make verify` before they commit, or only `make verify-text` when every changed file is text on the list at `_TEXT` (spec 032). GitHub then runs the rest. |
| `.github/workflows/verify.yml` | Runs `make verify` on GitHub, on Python 3.9 and 3.13 with Java 21, for pull requests and pushes to `main`. |
| `.claude/skills/review-spec/SKILL.md` | `/review-spec`: a new agent compares a built branch with its spec and changes nothing. |
| `build.gradle.kts` | Compiles and tests our Java, gets the jars from Maven Central and fetches Forge's source. Only for people who change the code (ADR 0004). `unpackEngine` unpacks `runtime.zip` into `build/engine`, for compiling and testing. `unpackRuntime` unpacks `runtime/`, only for `installClasses` (`make java`). `test` runs the Java tests with JUnit. |

## The two ports

The app listens on 127.0.0.1 only. The owner's port is the first free one from 8777 to 8796. With `--friends` there is also port 8797, which Tailscale Serve passes a friend's requests to (spec 063, ADR 0008).

Both need `GET` or `POST`, the right `Host`, and for a `POST` the header `X-Magic-Table: 1`, an `Origin` that fits if there is one, and `Sec-Fetch-Site: same-origin` if there is one. A `GET` from another site is refused but for `/`. The owner's `Host` is 127.0.0.1 or localhost and its `Origin` is `http://`. The friends' `Host` is exactly the name of the setting and its `Origin` is `https://`. A request with `Tailscale-Funnel-Request` is refused there. Nothing reads `X-Forwarded-*` or `Tailscale-User-*`.

The owner's port:

| Request | What it does |
| --- | --- |
| `GET /`, `/ada.svg`, `/ben.svg` | The page and its pictures |
| `GET /options` | What the menu needs. With friends also `link`, while one works, and `"friends": true`. `"builder": true`, and last `formats`: Brawl and Commander, each with the ids and names of its decks (spec 062). `decks` has the Constructed ones only |
| `GET /games`, `/game` | The finished games, and one game, also the live one |
| `GET /picture/KEY` | The picture of a card (spec 056) |
| `GET /decks`, `/deck?id=` | The decks, and one with its text (spec 060) |
| `POST /check`, `/save` | A check of a deck's text, and saving one of the player's own (spec 060) |
| `POST /start`, `/stop`, `/answer`, `/concede` | A set, its end, and what a person does. `/start` may have `format`: `""`, `brawl` or `commander` (spec 062). In the last two only `me` and `ai` are pilots |

The friends' port has these and no others. Every other path is a 404:

| Request | Needs `X-Magic-Seat` | What it does |
| --- | --- | --- |
| `GET /`, `/ada.svg`, `/ben.svg` | No | The same files |
| `GET /game?from=N&decision=N` | Yes | The friend's own view: `id`, `live`, `result`, `pilots`, `frames`, `feed`, `cards`, `seat` and maybe `format` |
| `POST /answer`, `/concede` | Yes | An answer, or the end of the game as lost |

The secret is after `#` in the link, so a browser never sends it to a server but in the header. A missing, wrong, old or doubled one gets the same 403, before the body is read. A friend gets no card pictures.

## One game

1. `one_game` picks a free port, makes a folder in `games/`, and starts Java. Names, seat keys, deck paths and the referee key go in on **stdin**, so they never appear in the process list. The referee key is on the third line. The numbers of the seats that people play may follow it, such as `KEY 1 2`. Without a number no seat is a person's, which is what every program but the Java app sends. The app gives a person's seat a key of its own in the place of `AI`, and names the seat with its number. A format, `brawl` or `commander`, may stand between the key and the numbers, such as `KEY brawl 1`. Without one the game is Constructed. Only the Java app sends a format.
2. `Duel` prints `ready`. The recorder and one thread per non-AI seat connect.
3. Forge asks a seat for a decision. `ClaudeController` prints the question into that seat's private buffer and waits.
4. `Seat` reads it, narrows it, asks its model, and sends back a command.
   The controller also keeps each question as a `SeatView`, made next to the text and not from it.
5. At the end `Duel` writes its files, `play.py` writes the decisions and summary, and the recorder writes the replay.

The Java app does the same, with `Table` in the place of `one_game` and `Recorder`. For a model's seat it starts `pilot.py seat` through `Pilots` and gives it the port, the seat's key, the name and the model on stdin. The pilot plays the seat over the channel, and its stdout brings back each decision's reason and, at the end, its log and counts. `Table` closes the pilot's stdin when the game is over, and the system closes it when the app is gone, which ends the pilot. For a person, `Person` gets each question, `Table` takes a picture at once and only then shows the question in `/game`, and the answer comes back by `POST /answer`. It never unpacks `runtime/`. It starts `Engine$Guard`, which hands the three lines on to `Duel`. The app keeps the process's stdin open. When the app is gone, also after `kill -9`, the system closes it, and `Guard` ends the process. When the app stops in an ordinary way, a shutdown hook ends the game and writes it as `void`. From the menu, `Launcher` makes one `Table` for each game of a set, and the hook ends the set.

**Cloud seats** (spec 051). The address is `--url` with `/chat/completions` behind it, and `/v1` in between if `--url` has no path. The request is the one that goes to LM Studio. A service that refuses `temperature`, or wants `max_completion_tokens` for `max_tokens`, is asked again at once without or with it. `Cloud.ask` has a table of the other errors: which are tried again, after 5, 20 and 60 seconds, and what the message says. When it gives up, it sets `problem`, raises `Lost`, and `Bill` lets nothing more be sent, so the set ends. A seat of a game that has ended also sends nothing more.

The tools that ask saved decisions, `tools/formats.py`, `several.py`, `advice.py`, `attacks.py` and `steps.py`, take the same key options and then ask a `Cloud` (spec 052). A run with more decisions than `--max-calls` does not start. Each line of their `--out` file gets `temperature`, `sent` or `left out`, last.

If a model server stops answering, a seat gets stuck, someone presses Stop, or the game runs over its time limit (`--minutes`), the game is recorded as `void`. It is never finished by a stand-in.

## How a seat decides

```
parse -> study -> menu -> guard -> fresh -> automatic? -> prompt -> model (votes) -> check -> send
```

- **parse** splits the printout into events, board and question.
- **study** asks the table for `facts`: combat arithmetic from public information, a guaranteed attack (`LETHAL`), and a spell that wins with that attack (`WINCAST`).
- **menu** turns the question into numbered choices. The model never writes a command.
- **guard** removes choices that are nearly always wrong. It keeps an opening hand by its number of lands, and `castable` also asks whether they make the colors of a cheap card. `--plain` skips both `study` and `guard`, and only those. The menu still drops duplicate actions and X values that cannot be paid for, an action tried three times in a turn is taken off, `fresh` takes off an answer a model has given three times to the same question while the board and game log stood still, Cavern of Souls is tapped, and forced choices are answered.
- `--compare` plays each round plain, then with help. Both use `--votes` votes (default 1), so help is the only difference.
- **Wordings** (spec 013), plain and with help. For damage to exactly one target, `menu` ends with `order`, which puts the opponent's side first, also for a person. `prompt` writes each target in full (`spell`) and asks who takes the damage (`ask_who`), but never above an option it cannot spell out. The labels in the state, log and files do not change. In every prompt, `rules` splits the rules text into your cards and cards the opponent has shown. `notice` keeps those names in `shown`: only from the opponent's side of the board, the opponent's graveyard and the opponent's spells on the stack.
- **prompt** calls the players "you" and "opponent" (`Seat.you`). Only the text sent to the model changes. The state, menu labels, commands and files keep the table's words, so `menu`, `guard`, `x_for` and `cavern` read those.
- **automatic** answers when one choice is left, or the win is certain.
- **check** rejects impossible picks, including a discard of N cards or 1 of a type that the table would refuse. The model gets two extra tries, then `fallback` makes a safe legal move, and the summary counts it.

## The table protocol

One TCP connection per request, on localhost. The client sends its key, then lines, then a line with `\x04`. The server answers and closes.

| Sender | Lines | Answer |
| --- | --- | --- |
| Seat | none | Waits for that seat's next decision, then prints everything new. |
| Seat | `D12`, then commands | Runs them if D12 is the current decision, otherwise rejects them all. |
| Seat | `json` | One line of JSON: `decision` and `view`, the `SeatView` of the open question, or of the next one. `waiting` if none came in time, and `over` with the result after the game. It takes nothing out of the text. |
| Seat | `json`, `D12`, one answer | Answers D12, then answers as above. `rejected` says why nothing was sent: the number, not exactly one answer, or a command that is not an answer (`deck`, `card`, `view`, `facts`, `mana`, `flip`). |
| Referee | `spectate` | The whole table as JSON, both hands included. |
| Referee | `full` | Full log and both transcripts. |
| Referee | anything else | One line: turn, phase, time and each seat's counts. |

Seat commands: `#n` or text to choose, `;` between several, `none`, `ok`, `pass`, `next`, `turn`, `tap id42 for U`, `flip` (reverse the order of the next simultaneous triggers, not for a person), and the free ones `deck`, `card NAME`, `view`, `facts`, `mana`.

A person's seat is asked two things that Forge's AI decides for the others (spec 038): which optional costs to pay, such as kicker, as a menu line for each set, and the order of triggers that happen at once, as a question of kind `order`. Its text is otherwise the same.

## Files a game leaves in `games/ID/`

| File | What it holds |
| --- | --- |
| `summary.json` | Label (deck names), game number, winner, turns, detail, folder, and per seat that is not Forge's AI: model, decisions, model calls, unusable replies, fallbacks, decisions where help removed choices, seconds. A cloud model's seat also has `temperature`, `sent` or `left out` |
| `decisions-NAME.txt` | Every choice with its reason, and every bad reply. Not written for Forge's AI |
| `replay.json.gz` | Frames, feed and card text for the viewer |
| `seat1.txt`, `seat2.txt` | Everything each seat was shown and sent |
| `seat1.jsonl.gz`, `seat2.jsonl.gz` | One `SeatView` on each line, for each question of that seat. Not written for Forge's AI |
| `gamelog.txt`, `result.txt` | Forge's log, the outcome and the seed |
| `out.txt`, `err.txt` | What Java printed |

**Brawl and Commander** (spec 041). Their decks are in `decks/brawl/` and `decks/commander/`, so the lists of `decks/*.txt` stay Constructed. In these games only, each player in `spectate` and the replay has three more keys: `cz` (the command zone, written like the other zones), `cmd` (each commander's name, how often it was cast from the command zone, and the cost to cast it now, empty if it is not there) and `cd` (commander damage taken: whose commander, its name and the damage). `replay.json.gz` and `summary.json` then have `format`. The cost is the mana cost, with the commander tax and all that raises or lowers it. One exception: Liesa, Shroud of Dusk replaces her tax with life by an effect that works only on the stack, so her cost shows {2} too much for each earlier cast. What a player may choose to pay in another way, such as by tapping creatures or exiling cards, is not taken off: Forge would ask its AI, which looks at hidden cards. So `SeatView` uses `CostAdjustment` with a controller of its own that chooses nothing.

Forge numbers the turns of both players in one row. These files keep that number: `turns` in `summary.json`, the `T7` in a decisions file, the replay, `gamelog.txt` and the transcripts. What a person reads counts each player's own turns (spec 039). It is worked out when it is shown: by `ownTurns` in `viewer.html`, by `turn_owners`, `own_turn` and `last_turn` in `viewer.py`, by `Seat.own` in `play.py` and by `Games.lastTurn` in Java. Each game in `/games` has `on`, such as "Ben's turn 5", from its `gamelog.txt`, or `""` if that is not known or the game is void.

A game that is stopped or stuck may lack the files Java writes: `result.txt`, `gamelog.txt` and the seat files.

`python3 tools/games_db.py` puts these files into `build/games.sqlite`: a table `games`, and a table `turns` with one picture of each turn that the replay has, the first after the draw. Ada is `a` and Ben is `b` in the column names. `hand_cards_a` and `hand_cards_b` hold what is hidden from the other player. The database is never committed and can be deleted: every run reads all the games again, writes `games.sqlite.part` and then puts it in place of the old file. A folder without a summary or a replay is counted, and a game that cannot be read is named and left out whole. A second run that writes into the same folder waits for the first. See spec 047.

## Saved results

`play.py --save` writes one JSON file to `benchmarks/` when a run ends, also after Ctrl+C or a lost model server (`finished` is then false). These files are committed. A file holds, for each arm, the wins, the win rate of the local model's seat with its interval, and that seat's counts. It also holds the commit, deck names and pilots, and no paths or server addresses. `python3 bench.py` lists them. Spec 001 has the format.

`pilots` names a cloud model `cloud:NAME`. A file has `cloud` only when a cloud model played: `calls` (requests sent, refused and repeated ones too), `sent` and `received` tokens, `unknown` (answers that did not say), `cut` (replies cut off by `--max-tokens`) and `no_temperature` (the names of the models that refused one). No file names the service.

A saved run also has `deals`, the number of its list of seeds, and each arm has `games`: the `seed` and `winner` of every game in the order played, void ones included. Round k of a list has the seed `bench.seed(deals, k)`. `play.py` passes it to the table as `-Dseed`. `python3 bench.py FILE` and `python3 bench.py FILE FILE` match two arms by seed. Older files have no seeds and can only be listed. See spec 029.

Each arm of a saved run also has `blunders`: how many ended games were counted and skipped, and `[blunders, chances]` for `own_side`, `ended` and `wasted`, or null for a count that cannot be made in that arm. The whole field is null if no game could be counted. `play.py` loads `tools/blunders.py` before the first game, so the code that played also counts, and no failure in it stops the record from being saved. `bench.py` lists it on a second line. Nothing else reads it. See spec 025.

## Trust boundaries

- **Between seats:** the key. `play.py` keeps both in one process, so models cannot cross. Two Claude agents using `seat.py` could find each other's key in the process list. We ask them not to and count their calls. A process of `pilot.py` knows one key, that of its own seat, and gets it on stdin. The app makes a key for each model's seat, and it is never on a command line, in the environment, in a file, in an answer or in the output. A reason names cards of the model's hand, so while a person plays, `/game` has no reasons until the game is over and its files are written (spec 043).
- **The log** (spec 049). Forge writes it for everyone at the table, and some lines name a card in a hand. A seat is told only the lines that `OpenLog.open` lets through, a model, a Claude agent and a person alike. The referee's picture, `gamelog.txt` and replays keep the whole log.
- **The coach** (spec 065). `coach.py` is given the view of the person's own seat, the model server and a model's name: no port, key, seat, decision number or folder of a game, so it cannot act and cannot ask for more. The model is told only what is in that view: no deck list, plan or older events. Card names and texts come from the view. The only files it reads besides the program are the records in `benchmarks/`. The model's reason is cut to one plain line of 300 characters.
- **The API key** of a cloud seat (spec 051) is read from a variable or from a file outside the folder, kept in memory only, and its variable is taken out of the environment before Java or git starts. It is sent in one header to `--url` and nowhere else: the address is `https` unless it is this computer, no redirect is followed, a server on this computer is not called through a proxy, and the local model's server is looked for without `--url`. In every reply and error text of the service, a stretch of 8 or more characters of the key becomes `[key]` before the text is cut, logged or put into a prompt, also in other letters, escaped as JSON or across a `<think>` block. The text of an exception is shown only for a failed connection, hidden the same way.
- **A player's own decks** (spec 060). Only the owner's port has `/decks`, `/deck`, `/check` and `/save`: on the friends' port they are not found, and nothing tells a friend of a deck. A body of `/check` or `/save` may have 65,536 bytes, and every other 4,096. A name is letters from A to Z, digits, spaces, `-` and `'`, so it is never a path. Links below `decks/mine/` are not listed, and nothing is written through a linked format folder. `decks/mine` itself may be a link, to a synced folder for example, and is then written to. A deck's name and text reach the page only as JSON.
- **Model output** is untrusted text. It is stripped of control characters, shown with `textContent`, and can only choose numbers.
- **A person's seat in the Java app** (spec 044). While such a game is on, what the app answers depends only on what the asker may know. Every picture goes through `Table.seen`, which copies a list of fields and nothing else: a field added to the pictures stays hidden until it is added there. Other hands are only counted, a face-down card in exile and a type chosen in secret are left out, and `Table.open` keeps the lines of Forge's log that name no hidden card. The card texts come from the person's own `SeatView`, which has the printed cards, and a viewer gets those of the cards it sees when a question comes. A card that comes and goes between two questions has no text until the game is over. With a friend, each person's texts come from their own questions only, and nobody's from the owner's: a view has its seat's hand, and when it comes may say something of that hand (spec 063). There are no reasons until then. `/game` shows a seat's own hand only if `as` names it. Anyone who can open the owner's page can ask for the owner's seat. Once the game is over and its files are written, `/game` shows everything.
- **Two people** (spec 063). What separates them is the port and the link. On the friends' port only the routes of its table exist, and the seat is the one that the link was made for: no name, `as` or `game` in a request is read. The friend's answer is built field by field from their own view of the game, so a field added to `/game` does not reach them. On the owner's port the friend's seat is nobody: `as` for it gives no seat, and `/answer` and `/concede` refuse it. While the game is on the owner's `/game` has no `label` or `decks`. The 30 seconds after the end show the friend their own view still, never the other hand or the deck names. The secret is not written to a file, printed, or put on a command line or into the environment. An owner who cheats is not guarded against: the owner runs the server. Each side can guess from the waiting that the other can do something.
- **Scryfall** (spec 056). A key exists only for a name in the `cards` of an answer that the asker got, and `/picture/` takes no names, so a hidden card is never asked for and no file is made for it. Scryfall learns the names of the cards shown. Its answers are untrusted: only `https://api.scryfall.com` and hosts under `scryfall.io` are asked, no redirect is followed, and only a WebP of at most 5 MB is kept, under a name made by the app. The limits hold for one running app. Two apps at once count each on their own.
- **Pull requests** (spec 021). What `gh` and `git` give to `tools/jobs.py` is untrusted. A job has to be the owner's pull request from a branch of this repository, pushed last by the owner, with every check passed and the owner's review mark for that commit. The job itself is read from the `main` of `origin`, never from the branch. It is read from `refs/magic-table/main`, which the round has just fetched, because a local name such as `origin/main` can stand for something else. No title or comment is printed or passed on, and only a branch name of the shape `spec/ID` goes into a command.
- **Other web pages:** Host, Origin and fetch-site checks, a custom header on POST, and a strict CSP.
- **`runtime.zip`** is checked for unsafe names, duplicates and size before anything is written.

## Known debts

1. Nothing detects a `runtime.zip` that is older than the Java source. Spec 068 rebuilt it, so it is current from that spec until the next change to the Java source. Whoever makes one rebuilds it, or says in the spec which later one does.
2. Parts of the combat math and blocking rules in Java have no automated test: the attack and block menus. `facts` and the `BURN` line are tested on set up boards (specs 016 and 027).
3. `ClaudeController` parses and prints text that `play.py` parses again. A change to one breaks the other quietly. Step R of `docs/java-move.md` ends this for the models: `Seat` then reads the `SeatView`. The text stays for Claude agents and for a person at the command line.
4. Forge's AI still makes some choices for a seat: how costs are paid unless the pilot taps first, and, for a seat that is not a person's, optional costs such as kicker and the order of simultaneous triggers. The seat is not told. Spec 030 lists them all in section 4, and spec 038 says which part of step M asks a person about each. In the browser a person can read what is left to Forge (spec 045).
5. The deal can be repeated, the game cannot. The same seed gives the same opening hands and deck order, but Forge's AI searches against a clock and a model's answers vary, so the games drift apart.
6. `viewer.html` is dense. `ClaudeController` is long and does many jobs. Split it only behind a spec.

<!-- Debt 7 is paid. This comment keeps the numbers below from shifting. -->

8. `make smoke` exits 0 when the game is void. Read its output.
9. No test checks that a person playing cannot see the opponent's hand in `viewer.py`. Only the feed is tested. The page also shows that person the whole log, with the lines that name a card in a hand and that no seat is told (spec 049). The Java app has such tests (spec 044).
10. Only the app asks LM Studio for a big enough context. `play.py` never calls `Model.warm`, so `--context` only works with Ollama there.
