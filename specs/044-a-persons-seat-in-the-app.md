---
id: "044-a-persons-seat-in-the-app"
title: "A person's seat in the Java app: the server side"
version: 2
status: implemented
depends_on:
  - "000-baseline"
  - "030-seat-view"
  - "031-start-a-game-in-java"
  - "037-new-game-in-java"
  - "038-a-persons-seat"
  - "040-own-turns-in-java"
produces:
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Person.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/PersonTest.java"
touches:
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Launcher.java"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Table.java"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Web.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/Duel.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/LauncherTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/SameAsPythonTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/TableTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/WebTest.java"
  - "docs/ARCHITECTURE.md"
  - "docs/java-move.md"
  - "specs/README.md"
  - "specs/037-new-game-in-java.md"
  - "specs/043-models-in-the-java-app.md"
---

# Spec 044: A person's seat in the Java app: the server side

## 1. Purpose

This is the first part of step O in `docs/java-move.md`. The app can seat a person: it passes the table's questions to the browser and the answers back, and it keeps everything that person may not know on the server until the game is over. It serves "Hidden information stays hidden" in `INTENT.md`.

### How step O is split

All of it is about 600 lines of code. The page alone is over the limit, so there are three specs, built in this order.

| Part | What it does | Lines, estimated |
| --- | --- | --- |
| **044**, this spec | The server: a person's seat, its questions and answers, what stays hidden, Concede | 240 in 4 files |
| **045** | The page: every choice as a button, "me" in the menu, End turn and pass. `runtime.zip` is rebuilt, so a person can play. | 270 in 2 files |
| **046** | Clicking the cards themselves, and the opponent's turn step by step | 190 in 1 file |

After this spec the server can do it and the page does not offer it yet.

## 2. Non-goals

- Any change to `viewer.html`, `src/`, `runtime.zip` or a Python file.
- Two people in one game, invitations, and other computers. That is backlog item 20. Section 4 says what is ready for it.
- Brawl and Commander with a person.
- A person's seat with `--deck-a` and `--deck-b`.
- Asking what Forge's AI still decides for a person. That is 2b and 2c of spec 038.
- Help, guardrails, or a menu that leaves something out.
- New libraries.

## 3. Interfaces

### Requests

They have the checks of spec 037: `X-Magic-Table`, `Origin`, `Host`, `Sec-Fetch-Site`, the size and JSON.

| Request | What is new |
| --- | --- |
| `GET /options` | One more field, `"person": true`, after `models` |
| `POST /start` | `ada` or `ben` may be `me` |
| `GET /game` | Two more parameters, `as` and `decision`. Two more fields, `people` and `seat`. |
| `POST /answer` | New: `{"as": "Ada", "game": "20261227-201500-1-50123", "decision": 12, "answer": "#0;#2"}` |
| `POST /concede` | New: `{"as": "Ada", "game": "20261227-201500-1-50123"}` |

Both new requests answer `{"error": ""}`, or the reason why nothing was done. Without a menu, so with decks on the command line, they get 403 like the others.

**`GET /game?id=live&from=57&feed=0&as=Ada&decision=12`**

- `as` says for whom the page asks. It counts only if a person has that seat in the game that is on. Any other value, or none, means nobody in particular.
- `decision` is the question the page already has. Then `view` is left out.

A game with a person has `people`, a list of the seats that people play, such as `["Ben"]`. Other games do not have the field. While the game is on and `as` counts, there is `seat` too:

    "seat": {"name": "Ada", "decision": 12, "pictures": 57, "problem": "",
             "revealed": [{"pictures": 31, "zone": "Hand", "cards": ["Duress"], "of": 4}],
             "view": {...}}

- `decision` is the number of the open question, or 0 if there is none. `view` is its `SeatView`. Only the log lines that section 4 leaves out are missing from its `said`. The rest is unchanged.
- `pictures` is how many pictures (`frames`) there are up to this question. The page shows those first.
- `problem` is why the table refused the last answer without asking again, or empty.
- `revealed` has every `said` of kind `revealed` so far, so that reloading the page does not lose what the person was shown.

### Classes

Package `com.dnabusleyllc.magictable.app`. `Person` does not import Spring.

    /** One seat that a person plays: gets its questions from the table and passes on the answers. */
    final class Person {
        /** An open question. `view` is a SeatView as JSON. */
        record Question(int decision, ObjectNode view) {}

        Person(String name, int port, String key)

        /** Talks to the table until the game is over or close() is called. `asked` runs when a question has come. */
        void run(Runnable asked)

        /** The question that waits for an answer, or null. */
        Question open()

        /** Sends an answer. Returns the reason why not, for the person, or "". It does not wait for the table. */
        String answer(int decision, String answer)

        /** Whether this answers the question: known ids, each once, and as many as it takes. */
        static boolean fits(JsonNode question, String answer)

        /** Why this seat cannot go on, or "". */
        String problem()

        /** Ends run(). It does not wait. */
        void close()
    }

    // Table
    /** `limit` null means that there is no time limit. */
    Table(Path folder, int number, Player ada, Player ben, Duration limit)

    /** What this viewer may see of a picture. `viewer` is a person's seat, or "" for nobody in particular. */
    static ObjectNode seen(ObjectNode picture, String viewer)

    /** Whether this line of Forge's log may be shown while a person plays. */
    static boolean open(String line)

    /** What the page may see, or null if `id` does not mean this game. */
    ObjectNode shown(String id, int from, int feed, String as, int decision)

    /** The answer to POST /answer. */
    String answer(String as, String game, int decision, String answer)

    /** Ends the game as lost for this person. It does not wait. The answer to POST /concede. */
    String concede(String as, String game)

    // Launcher: the same three, for the game that is on.

`Player` takes the pilot `me`. The three-argument `shown` stays and means `as` "" and `decision` 0. If spec 041 is built first, the constructor has a format as well, and nothing here depends on it.

## 4. Behavior

### Starting

- `me` may have either seat. If both are `me`, `/start` answers `Only one seat can be yours for now.` This check comes right after the one for the pilots.
- With a person, `games` has to be 1. Otherwise: `With a person in a seat, play one game at a time.` It comes right after the check that `games` is from 1 to 100.
- The person's seat gets a key of 8 random bytes in hex, in the place of `AI` on the table's stdin. The third line names the seat: the referee's key, a space, and `1` or `2`.
- **There is no time limit**, also against a model.
- `pilots` has `you` for the person's seat, as in `play.py`.

### A question

1. `Person` asks the table with a `json` request. `{"waiting":true}` means ask again, so a person can think as long as they like.
2. When a question has come, the game loop takes a picture at once and does not wait for its next 0.2 seconds. The table stands still while a question is open, so this picture shows the board of the question.
3. Only then does `/game` show the question, with `pictures`. If that picture fails, the question is shown all the same.
4. `POST /answer` checks the answer and hands it on. From then on the question is no longer open. Of two answers at the same moment, one counts.

**What `fits` accepts**, for the open question:

| Question | Answer |
| --- | --- |
| Any with choices | Their ids, joined with `;`, each at most once, between `min` and `max` of them |
| `min` is 0 | `none` too |
| `order` | The same rule, which means every id once |
| `name` | 1 to 200 characters without control characters |

Nothing else reaches the table, so an answer can never hold a second line or a command such as `deck`. The table refuses some of what fits, such as an illegal attack. It then asks again, with the reason as a `said` of kind `error`.

| What is wrong with a request | `error` |
| --- | --- |
| No game is on, `game` is another one, or `as` is not a person's seat in it | `You have no seat in a game that is on.` |
| Another decision number, or it was answered already | `That question is no longer open.` |
| `answer` is not a text, or it does not fit | `That is not an answer to this question.` |

`game` is there because an old tab could otherwise answer a question of the next game that has the same number.

If the table answers `rejected`, which only a card name such as `deck` can cause, the question is open again and `problem` has the reason.

### What stays hidden

**The rule: while a game with a person is on, an answer of the app depends only on what the asker may know.** The referee's pictures hold both hands, so every picture goes through `Table.seen`. It copies what is on this list and nothing else. A field that is added to the pictures later stays hidden until somebody adds it here.

| In the picture | What the viewer gets |
| --- | --- |
| The viewer's own hand | As it is |
| Every other hand | For each card `{"i": 0, "n": ""}`, so only the number |
| A card in exile without a name, which is face down | `{"i": 0, "n": ""}` |
| `ct`, a chosen type | Left out. Forge keeps a type chosen in secret there. The person's `SeatView` has the public ones. |
| `log` | Only the lines that `Table.open` lets through, see below |
| `turn`, `phase`, `active`, `nlog`, `at`, `stack`, and of each player `name`, `life`, `lib`, `gy`, `ex`, `bf`, and `cz`, `cmd`, `cd` of spec 041 | As they are |
| Of each card: `i`, `n`, `pt`, `l`, `k`, `t`, `s`, `lo`, `d`, `c`, `a`, `b` | As they are |

**Which log lines are open.** Forge's log is written for everyone at the table, but some lines name a card that is hidden, or hidden again. The seat's own `said` has the same lines, so `open` decides for the pictures and for `said` alike. Since spec 049 the rule is in `OpenLog`, which `Table.open` calls, and the table filters a seat's `said` with it too. It lets through:

- lines that start with `Turn: `, `Mulligan: `, `Land: `, `Combat: `, `Discard: `, `Life: ` or `Damage: `
- `Add To Stack: ` only if a name and then `cast`, `activated` or `triggered` follow. Forge puts other lines there too, such as `Three Steps Ahead (55) - returned to Hand (could not be put on the stack)` and `... - [AI did not cast, no legal targets] - ...`. They name a card in the opponent's hand.
- `Zone Change: ` only in the four forms that Forge has today:

| Form | Why it is open |
| --- | --- |
| `CARD was put into Graveyard from Battlefield.`, or `Exile` | It was on the battlefield. Forge writes no such line for any other move. |
| `Ada milled CARD, CARD and CARD.` | They are in the graveyard. With another zone in brackets at the end, the line is left out. |
| `Send countered spell to ZONE` | It names no card |
| `CARD has moved from Command Zone to Ada's hand.` | The command zone is public |

So a card that goes to a hand or a library from a hidden place is never named by a `Zone Change` line today. A form that a later Forge adds is left out until somebody adds it here.

- `cards`, the card texts, has only names that are in the pictures this viewer gets, or on the stack in them. Today's map also has the opponent's hand: in two trial games it did in 154 of 156 pictures.
- **Reasons of a model** stay away: `feed` is empty, as `Table.feed` of spec 043 says. The number of entries is not told either.
- **Asked for nobody in particular**, every hand is hidden, the person's own too. So the page has to say whose seat it wants, and a game with two people would hide the right things.
- The id of the game's folder gets the same treatment as `live`, until the game is over.
- **Keys** are in no answer, file, message, command line or environment.
- **When the game is over** and its files are written, `/game` gives everything: both hands, all card texts and all reasons, from picture 0 on. The numbers of the pictures are the same as before, so the page asks again from 0. A game that was stopped or conceded is over too.

What is left, both small: a card such as Library of Leng can put a discarded card back into the library, and Forge's `Discard` line names it all the same. No deck here has one. And a picture is kept when anything in it changes. So the number of pictures can tell that something in a hand changed, although its size did not.

### Reloading

The game is on the server, not in the page. A page that is opened again asks for `live`, reads `people`, and asks once more with `as`. It gets every picture, the open question and `revealed`. The game waits meanwhile, however long that takes. Two tabs show the same question, and the first answer counts.

### Ending

- **Stop** throws the game out: `void`, `stopped`, as today.
- **Concede** is a loss. The game's process is ended as by Stop, but the summary has the other seat as `winner`, `Ada conceded` as `detail`, and the turn of the last picture as `turns`. The replay's `result` has its usual form, `Ben wins on turn 12`. It counts in `record` and `over`, and the app prints `Game 1: Ben (Ada conceded)`.
- If the game had its result before Stop or Concede came, the result counts.
- As after Stop, the files that Java writes at the end are missing, `gamelog.txt` among them. So the list of games says `Ben won`, without the turn.
- Ctrl+C and a closed window are a Stop. Closing the browser is not: the game waits.

### When things go wrong

| What happens | What the app does |
| --- | --- |
| The connection to the table breaks while its process runs | It tries again for 10 seconds. Then the game is `void`, `Ada: lost the table`. |
| The game's process ends without a result | `void`, as in spec 031 |
| An answer of the table is not JSON | `void`, `Ada: the table cannot show its questions. Its archive may be older than the app.` That is what the old `runtime.zip` does. |
| The view has only `error` | The question stays open with that view, and the game goes on waiting. No answer fits, so the person can stop or concede. |

### Room for more

Nothing in the server knows that the person is Ada, or that there is only one. `people` is a list, each person has their own `Person` with their own key, `seen` works for any viewer, and only the check in Start refuses a second person. For item 20, `as` has to be backed by a secret for each seat, because until then anyone who can open the page can ask for any seat. That is no loss today: the page answers only this computer.

### Together with spec 043

If 043 is built first, this spec puts the two together:

- `/start` accepts `me` against `local:` and a name.
- `Table` passes `person` as true to `feed` when a person plays, and `over` once the files are complete.
- A model that loads, a lost pilot and a lost model server do what 043 says.

If this spec is built first, 043 does these three. Either way AC-6 stays, and has a model in the other seat as soon as there can be one.

### Settled by the owner

On 2026-12-27 the owner decided: Concede is a loss and Stop throws the game out, one game at a time with a person, and if the table cannot describe a question, the page says so and the person stops or concedes. Log lines that name a card the other player cannot see are left out.

### Other files

- `docs/ARCHITECTURE.md`: a row for `Person`, those of `Table`, `Launcher` and `Web`, the third line under "One game", what stays hidden under "Trust boundaries", and debt 9, which is then paid for the app and still open for `viewer.py`.
- `docs/java-move.md`: row O names the three specs, and no longer waits for 2c.
- `specs/README.md`: backlog items 1, 8 and 16 name the specs. Two new items: seats of models are told the same lines about cards in the opponent's hand, and `Discard` names a card that goes to the library.
- `specs/037-new-game-in-java.md`, one version up: `me` is no longer refused, and `/options` has `person`. That is one more difference from `app.py`.
- `specs/043-models-in-the-java-app.md`, one version up: which of the two put them together, and `me`.

Expect about 240 lines of code in four files: 95 in `Person`, 95 in `Table`, 25 in `Launcher` and 25 in `Web`.

## 5. Acceptance criteria

The stand-in `Duel.java` learns `json` requests: a file with views tells it what to ask, and it writes down the answers it gets. The pictures and views in these tests come from real games.

**Hidden information**

- **AC-1** During a game with a person, no answer of the app holds a card that only the opponent knows. The test plays a game in which the opponent's hand, a face-down card in exile and a type chosen in secret, and a log line about a spell that went back to the opponent's hand, have names, ids and texts found nowhere else. It sends every request the app knows: each path, `/game` for `live`, for the folder's id and for other ids, with `as` for each seat, for nobody and for a name that is not there, with several `from` and `feed`, and every request that is refused. All go through one helper, which searches status line, headers and body for those names, ids and texts, and for both keys.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/WebTest.java::personSeesNoHiddenCard
- **AC-2** Two pictures that differ only in what is hidden from a viewer give the same `seen`, byte for byte. A field that is not in the table of section 4 is left out, on a picture, a player and a card.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/TableTest.java::seenHidesTheRest
- **AC-3** `open` lets through one line of each open kind and each of the four forms of `Zone Change`. It leaves out a `Zone Change` line that names a card going to a hand or a library from a hidden zone, a milled line with another zone, a form it does not know, and each of the other lines under `Add To Stack`. `/game` has none of those in `log` and none in `said`.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/TableTest.java::logNamesNoHiddenCard
- **AC-4** It works the same with the person in Ben's seat. With `as` for nobody, for the AI's seat or for a name that is not there, both hands are hidden and there is no `seat`.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/WebTest.java::eitherSeatIsHidden
- **AC-5** Once the game is over, `/game` for `live` and for its id has both hands, all card texts and the whole feed from 0 on. This holds after a win, Stop and Concede. Until the files are written it is hidden.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/WebTest.java::everythingIsShownAtTheEnd
- **AC-6** During a game with a person, `feed` is empty for every `feed` that is asked for, and no answer holds a reason.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/WebTest.java::personSeesNoReasons
- **AC-7** A game without a person gives the same answers as before, without `people` and `seat`.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/SameAsPythonTest.java::sameSet

**Playing**

- **AC-8** A game is played to its end with `/game` and `/answer` alone. The stand-in got exactly the answers that were sent, each with its number. `view` is the table's, but for the log lines that are left out.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/PersonTest.java::playsAGame
- **AC-9** `fits` accepts and refuses each row of its table: an unknown id, an id twice, too few, too many, `none` with and without `min` 0, an `order` with one missing, a name with a line break, one of 201 characters, and an empty answer.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/PersonTest.java::fitsTheQuestion
- **AC-10** Each row of the table of wrong requests gives its `error`, and the table gets nothing. Of twenty equal answers at the same moment, one is sent.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/PersonTest.java::refusesWrongRequests
- **AC-11** `pictures` counts the picture that was taken after the question came, and the question is not shown before that picture is.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/PersonTest.java::pictureComesFirst
- **AC-12** A second page that starts from nothing gets every picture, the open question and `revealed`. With `decision` it gets no `view` for the question it has.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/PersonTest.java::reloadComesBack
- **AC-13** After `{"waiting":true}` the app asks again, and the answer that comes later still counts. A game with a person has no time limit.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/PersonTest.java::noTimeLimit

**Starting and ending**

- **AC-14** `/start` accepts `me` in either seat, and refuses it in both and with two games, with the texts of section 4. The third line on stdin names the right seat, and without a person it is as before. `/options` has `person`.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/LauncherTest.java::startsWithAPerson
- **AC-15** Concede during a question and while the opponent thinks gives the summary, `record`, `over` and printed line of section 4. No process is left, and the next Start works. A game that had its result keeps it.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/LauncherTest.java::concedeIsALoss
- **AC-16** Stop while a question is open ends the game within 5 seconds as `void`, `stopped`, and no process is left.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/LauncherTest.java::stopWhileAPersonThinks
- **AC-17** Each row of "When things go wrong" gives its result.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/PersonTest.java::whenTheTableGoesWrong
- **AC-18** `/answer` and `/concede` from another website change nothing: each case of AC-4 of spec 037 gets 403.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/WebTest.java::otherSitesCannotAnswer

**By hand**

- **AC-19** It works with Forge.
  Check: manual: run `make java` in the worktree, then the app. Start a game with `me` as Ben with a request by `curl`, with the header `X-Magic-Table: 1`. Answer five questions with `curl`. During the game, search every answer for the names in Ada's hand: `/game` without `as` and with `as=Ben` has none of them, except cards that Ada has shown. Concede, and read `summary.json`.
- **AC-20** The page, the table and the Python side are unchanged.
  Check: manual: `git diff --stat main...spec/044-a-persons-seat-in-the-app` lists none of `viewer.html`, `src/`, `runtime.zip` and `.py` files.

## 6. Context files

- `specs/038-a-persons-seat.md`: the `json` request, its answers, and the third line on stdin.
- `specs/030-seat-view.md`: what a view holds, what an answer is, and the rule for hidden information.
- `specs/037-new-game-in-java.md` and `Launcher.java`. `specs/031-start-a-game-in-java.md` and `Table.java`: `play`, `snap`, `keep`, `save` and `shown`.
- `specs/043-models-in-the-java-app.md`: "When a person plays".
- `viewer.py`: `Recorder.snap` with `hide`, which does part of this for `play.py`.
- `Duel.java` in `src/`: `js`, `zone` and `spectate`, for every field of a picture. `SeatView.shown`, for why `ct` is not public.

**Tried on 2026-12-27** with a throwaway script, the merged code of spec 038 and Forge. The script played a person's seat over the `json` channel and took the referee's pictures every 0.2 seconds. Nothing of the app was tried.

- Two games were played to their end, `red` against `control_lantern` with 52 questions and `auras` against `azorius` with 38. Each took about 20 seconds.
- A view was 6 to 9 KB in the middle and 16 KB at most, so sending it as it is costs nothing here.
- After an answer the next question came within 0.02 seconds in the middle, and after 4 seconds at most, when Forge's AI was thinking.
- **The log, in Forge's code and in the logs of 1,002 saved games.** All 10,574 `Zone Change` lines had one of the first three forms. All 602 lines of card script that mill, mill into the graveyard. `returned to Hand` came 35 times, in 13 games, always about the card of the seat that could read it. By the code it can be the opponent's card just as well.
- An answer that fits can be refused again and again: with `DISCARD 2, or 1 of type Creature`, one card that is no creature is refused with `illegal discard`, and the question comes back.

## 7. Open questions

None
