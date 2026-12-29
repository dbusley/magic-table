---
id: "066-a-coach-in-the-app"
title: "The app gives a person's seat a coach, only against an AI, and saves what it said"
version: 1
status: draft
depends_on:
  - "043-models-in-the-java-app"
  - "044-a-persons-seat-in-the-app"
  - "060-your-own-decks-in-the-app"
  - "062-play-with-a-commander-in-the-browser"
  - "065-a-coach-that-reads-the-view"
produces:
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Coach.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/CoachTest.java"
touches:
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Launcher.java"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Pilots.java"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Table.java"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Web.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/LauncherTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/SameAsPythonTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/TableTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/WebTest.java"
  - "docs/ARCHITECTURE.md"
  - "specs/README.md"
---

# Spec 066: A coach in the app

## 1. Purpose

The second of three parts. Spec 065 has the split, `coach.py`, and the words that `INTENT.md` needs before this is built. Here the app starts the coach for a person's seat, refuses it when the opponent is a person, drops advice that comes too late, and saves what was suggested and what was played. It serves "follow what is happening and why" in `INTENT.md`.

After this spec the server can do it and the page does not offer it yet.

**When to build it.** After 062, because 060 and 062 change the same files and are approved already.

## 2. Non-goals

- Any change to `viewer.html`, to a Python file, to `src/` or to `runtime.zip`.
- Two people in one game. Section 4 has the rule that the spec for it must keep.
- A coach in Brawl or Commander, on the command line, or in `play.py` and `app.py`.
- A coach for a model or for Forge's AI.
- Waiting for the coach anywhere, or a button that plays what it suggests.
- Asking a model from Java. The app starts `coach.py` (ADR 0007).

## 3. Interfaces

### Requests

They have the checks of spec 037.

| Request | What is new |
| --- | --- |
| `GET /options` | One more field, last: `"coach": true` |
| `POST /start` | May have `"coach"`: `""`, or `local:` and a name from `models`. Without it there is no coach. |
| `POST /coach` | New: `{"as": "Ada", "game": "20261229-201500-1-50123", "model": "local:google/gemma-3-4b"}`. `"model": ""` turns it off. It answers `{"error": ""}`, or the reason why nothing was done. |
| `GET /game` | While a person plays, `seat` has one more field, last: `coach`. |

In a game that may have a coach, `coach` is there from the start, with `state` `off`. In any other game the field is absent.

    "coach": {"state": "ready", "model": "google/gemma-3-4b", "measured": "As a pilot ...",
              "decision": 12, "picks": ["#3"], "why": "Their only blocker is tapped.", "problem": ""}

| `state` | Meaning |
| --- | --- |
| `off` | No coach. The other texts are empty. |
| `loading` | The model is being loaded. |
| `idle` | On, and there is nothing to advise on now: no open question, or a forced one. |
| `thinking` | Asked about question `decision`, no answer yet. |
| `ready` | `picks` and `why` are the advice on question `decision`. |
| `failed` | `problem` says why there is no advice. |

`decision` is 0 except with `thinking`, `ready`, and `failed` for one question. It is never another number than that of the open question in the same answer.

### Files of a game

Only a game in which a coach was turned on has these. No other file changes.

`summary.json`, last:

    "coach": {"Ada": {"models": ["google/gemma-3-4b"], "decisions": 40, "advised": 31, "followed": 20}}

`replay.json.gz`, last:

    "coach": {"Ada": {
      "changes": [{"at": 0.4, "pictures": 1, "model": "google/gemma-3-4b"},
                  {"at": 310.2, "pictures": 88, "model": ""}],
      "decisions": [{"decision": 12, "turn": 7, "phase": "MAIN1", "pictures": 57,
                     "question": "", "model": "google/gemma-3-4b", "state": "ready", "seen": true,
                     "seconds": 2.6, "picks": ["#3"], "suggested": ["cast Shock {{R}}  id36"],
                     "why": "Their only blocker is tapped.", "problem": "",
                     "answer": "#0", "did": ["play Mountain  id116"], "followed": false}]}}

- `decisions` has each question that the person answered while the coach was on, except forced ones. `question` is its title. `suggested` and `did` are the table's labels.
- `state` is what it was when the person answered. `thinking` means that the advice came too late.
- `seen` is whether an answer to `/game` for this seat held the advice before the person answered.
- `seconds` is from the question to the advice or the problem, or to the answer if neither had come.
- In the summary, `advised` counts the decisions that are `ready` and `seen`, and `followed` those of them that were followed.
- `followed`: the same ids were picked, in any order, or in the same order for `order`. At a `priority` question it also counts if the two labels differ only in ` idN`, such as two Mountains, or if one is `pass` and the other `next` in the person's own turn. Without `ready` and `seen` it is false.

### Classes

Package `com.dnabusleyllc.magictable.app`. `Coach` does not import Spring.

    /** A model's advice to one person's seat. It is given questions, and has no way to answer one. */
    final class Coach {
        /** `limit` is how long one piece of advice may take. The app gives 60 seconds. */
        Coach(Pilots pilots, Duration limit)

        /** Whether this game may have a coach: one seat is a person and the other an AI. */
        static boolean allowed(Table.Player ada, Table.Player ben)

        /** Whether the person really chooses here. */
        static boolean real(JsonNode question)

        /** Coaches with this model from now on, "local:NAME", or with none for "". It does not wait. */
        void use(String model)

        /** The open question and its view, as the page is told them. An older one is dropped. It does not wait. */
        void ask(int decision, ObjectNode view)

        /** The question has been answered. What the coach would still say of it is dropped. */
        void answered()

        /** The field `coach` for the page, for this open question or 0. */
        ObjectNode shown(int decision)

        /** Ends what runs. It does not wait. */
        void close()
    }

    // Pilots
    /** Starts `coach.py WHAT` with this line on its stdin, which stays open. */
    Process coach(String what, ObjectNode line) throws IOException

    // Table
    static final String NO_COACH = "A coach is only for a game against Forge's AI or a model.";

    /** The coach that this person starts with. Called before play(). IllegalStateException with NO_COACH if there may be none. Returns this. */
    Table coach(String model)

    /** The answer to POST /coach. */
    String coach(String as, String game, String model)

    // Launcher: the same, for the game that is on.
    String coach(String as, String game, String model)

`lines` and `read` of `Pilots` lose their `private`, so that `Coach` can use them.

## 4. Behavior

### Who may have a coach

`Coach.allowed` is a list of what is allowed: exactly one pilot is `me`, and the other is `ai` or `local:` and a name. **Anything else is refused, also a kind of pilot that does not exist yet.** So a friend's seat has no coach until somebody changes this method on purpose.

It is asked in three places on the server, and what the page shows does not matter:

1. `/start` with a `coach` that is not empty. This check comes right after the one for the pilots, and **before** the one that refuses two people. So it does its work now, and still does when two people may play.
2. `Table.coach`, before the game.
3. `POST /coach`, during the game.

**The rule for the play-with-friends spec.** That is spec 063, a draft on `docs/spec-063` when this was written. The two fit: its pilot is called `friend`, which `Coach.allowed` refuses, and a friend's answer is built field by field, so `seat.coach` does not reach a friend by itself. But 063 does not mention the coach yet. It has to have this sentence and a criterion for it:

> When both seats are people, the server refuses a coach for either of them, at the start and during the game, whatever the page sends. `Coach.allowed` does not change, and the tests of AC-1 and AC-2 of spec 066 still pass.

Backlog item 52 says so too.

### Turning it on and off

| What is wrong with a request | `error` |
| --- | --- |
| Not a game with one person and an AI | `A coach is only for a game against Forge's AI or a model.` |
| The game is Brawl or Commander | `There is no coach in this format yet.` |
| The model is not one that `models()` gives now | The text of `Pilots.missing()` if there is one, otherwise `That coach is not available. Check that its model server is running.` |
| `/coach` for no game, another game, or a seat that is not a person's | `You have no seat in a game that is on.` |

- It is off unless the request turns it on, for each game anew.
- The model is loaded after the game has begun, with `coach.py load`. **The start of a game never waits for a coach**, and the game goes on while it loads. A model of the opponent is loaded before the game, as today, so the two do not load at once.
- Turning it on during a question asks about that question as soon as the model is loaded. Turning it on with another model changes to that one. Turning it off ends what runs.
- `/coach` asks for the list of models without a lock that `/game`, `/answer` or Stop needs.

### Advice

1. When a question has its picture and the page may see it, the coach is asked. It gets **the object that the page gets as `view`**, after the same lines of the log were left out.
2. A question is not `real`, and nothing is asked, if one of these holds. `tap` choices do not count here.
   - The view has an `error`, the question is a card name, or it has fewer than two choices.
   - It is a `priority` question with nothing but `pass`, `next`, `turn` and `ok`.
   - All choices have to be taken, and it is not an `order`.
   - All choices read the same but for their ids, and `min` equals `max`.
3. Each question gets a process of its own, `coach.py ask`. It keeps nothing from one question to the next.
4. When the person answers, conceding and Stop included, the process is killed. Its connection to the model server closes with it. A line that it wrote before is not read.
5. The advice is told only with the number of the open question. So advice for an older question cannot reach the page.

**Nobody waits.** `/answer` takes the answer whatever the coach is doing. Neither `/game` nor the loop that takes pictures waits for the coach or for its process to end.

**Not known:** whether LM Studio and Ollama stop working on a reply when its connection closes. If they do not, an opponent on the same server waits for the rest of it. AC-17 looks at that.

### What the coach cannot do

- **It has no key.** What `coach.py` gets is `url`, `model` and `view`. No key, port or folder is in it, in its command line or in its environment.
- **It cannot answer.** What it prints goes to the page and into the replay. `Table.answer` is called by `/answer` alone.
- **It knows nothing of the opponent's model**, also when both are the same model. They are separate processes, and neither is given what the other was asked or said. The opponent's reasons stay hidden as in spec 043.
- **The opponent is not told either.** The pilot of the other seat gets what it gets today. Its prompt does not say that there is a coach.

### When things go wrong

In each case the game goes on.

| What happens | What `coach` says |
| --- | --- |
| The model cannot be loaded | `failed` with the problem, until it is turned on again |
| `coach.py` cannot be started, or ends without a line | `failed`, `The coach stopped.` It is asked again at the next question. |
| A problem with one question | `failed` with that problem. It is asked again at the next question. |
| No advice after 60 seconds | `failed`, `The coach took too long.` Its process is killed. It is asked again at the next question. |
| Ids that the question does not have, too few or too many | `failed`, `The coach gave no usable answer.` `Person.fits` decides. |
| Python is missing | `/options` has no models, so there is none to choose |
| The app is gone, also after `kill -9` | `coach.py` ends because its stdin closes |

A `failed` coach never makes a game `void`. The coach's processes are ended before the game's files are written, and Stop and Ctrl+C still finish within their 5 seconds.

### The saved game

- The decision is added once `/answer` was accepted. If the table refuses the answer and asks again, that is a new question and a new entry.
- While the game is on, `/game` does not have the saved list. When it is over, `/game` has the field `coach` of the replay, under `live` and under its id.
- `pilots` stays `you`, so `training/data.py` leaves the game out as it does with every person's game. 067 makes that a rule of its own.

### Other files

- `docs/ARCHITECTURE.md`: a row for `Coach`, those of `Table`, `Launcher`, `Web` and `Pilots`, the process under "One game", the two fields of a game, and under "Trust boundaries" what a coach is given and who may have one.
- `specs/README.md`: backlog item 52.

Expect about 290 lines of code in five files: 150 in `Coach`, 80 in `Table`, 35 in `Launcher`, 15 in `Pilots` and 10 in `Web`. If it grows past 300, stop and follow rule 8.

## 5. Acceptance criteria

`coach.py` in these tests is a stand-in that the test controls: it writes down its stdin, arguments and environment, and waits, answers or fails as told. AC-16 uses the real one with a stand-in for the model server.

**Only against an AI**

- **AC-1** `allowed` is true for `me` against `ai` and against `local:NAME`, in either seat. It is false for two people, two AIs, and every other text as the opponent. With `me` in both seats and a coach, `/start` gives the text of `NO_COACH`, and not the one about two people.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/LauncherTest.java::coachOnlyAgainstAnAi
- **AC-2** In a `Table` with two people, `coach` before the game throws, `POST /coach` for each seat gives the text of `NO_COACH`, no process is started, and `seat` has no `coach`. The requests are sent without the page.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/TableTest.java::noCoachBetweenPeople
- **AC-3** Without `coach` in `/start`, no `coach.py` is started in the whole game, and `state` is `off`.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/LauncherTest.java::coachIsOffByDefault
- **AC-4** Each row of the table of wrong requests gives its `error` and changes nothing. A request from another website gets 403.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/WebTest.java::refusesWrongCoachRequests

**What it sees**

- **AC-5** The `view` that `coach.py` gets equals the one that `/game` gives for the same question. In a game whose opponent has a hand, a deck, a face-down card, a hidden line of the log and reasons with names found nowhere else, none of those names is in anything that `coach.py` was given. This holds with the same model in the opponent's seat.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/CoachTest.java::seesWhatThePageSees
- **AC-6** With a coach, the opponent's pilot gets the same line on its stdin and sends the same commands as without, and `/game` holds none of its reasons until the game is over.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/CoachTest.java::theOpponentIsNotAffected

**It cannot act**

- **AC-7** No key and no port is in the stdin, the arguments or the environment of `coach.py`.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/CoachTest.java::getsNoKey
- **AC-8** After advice has come, and after lines from `coach.py` that look like an answer or a command, the table has been sent nothing until `/answer` comes. Then it gets that answer and no other.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/CoachTest.java::playsNothing

**Nobody waits**

- **AC-9** With a `coach.py` that never answers, a whole game is played with `/answer`, each answer is taken at once, and at no time is more than one `coach.py ask` running.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/CoachTest.java::aSlowCoachHoldsUpNothing
- **AC-10** Advice that comes after the answer, and just before the next question, is in no answer of the app. `coach.decision` is 0 or the number of the open question in every answer to `/game`.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/CoachTest.java::lateAdviceIsThrownAway
- **AC-11** `real` is false for each kind of forced question in section 4 and true for the other questions in `tests/seat_views.json`. For a forced one no process is started.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/CoachTest.java::forcedChoicesGetNoAdvice
- **AC-12** The coach can be turned on during a question, changed to another model, and turned off. After turning it off no process is left. The game begins before the model is loaded.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/CoachTest.java::onAndOffDuringTheGame

**When it fails**

- **AC-13** Each row of "When things go wrong" that has a text gives it, the question can still be answered, the next question is asked again, and the game ends with a winner. No process is left after the end, Stop and `SIGKILL`.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/CoachTest.java::theGameGoesOnWithoutIt

**The saved game**

- **AC-14** A game with advice that was followed, not followed, too late, failed and not seen has the entries and counts of section 3. So does one that was conceded or stopped. The two changes of a coach that was turned on and off are there.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/CoachTest.java::savesWhatWasSaidAndDone
- **AC-15** A game in which no coach was turned on has the same files as before, without `coach`.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/SameAsPythonTest.java::sameGameWithModels

**Together**

- **AC-16** With the real `coach.py` and a stand-in for the model server, a question goes to the model and its answer comes back in `/game`, with `measured`.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/CoachTest.java::asksTheRealProgram

**By hand**

- **AC-17** It works with a real model that also plays the other seat.
  Check: manual: with no benchmark running, start a game as `Me` against Gemma 3 4B with the same model as coach, by `curl`. Read `seat.coach` at five questions. Answer one before the advice comes, and see in the log of LM Studio whether it stops the old reply. Concede, and read `summary.json` and the field `coach` of `/game`. Then play five turns with 12B as the coach and 4B as the opponent, and note the `seconds` and whether both stay loaded.
- **AC-18** The page, the table and the Python side are unchanged.
  Check: manual: `git diff --stat main...spec/066-a-coach-in-the-app` lists none of `viewer.html`, `src/`, `runtime.zip` and `.py` files.

## 6. Context files

- `specs/065-a-coach-that-reads-the-view.md`: what `coach.py` reads and prints, and the words for `INTENT.md`.
- `Table.java`: `publish`, `seat`, `answer`, `play` and `save`. `Launcher.java`: `start` and `load`. `Pilots.java`: `start`, `lines` and `load`.
- `specs/044-a-persons-seat-in-the-app.md`: what stays hidden, and "Room for more".
- `specs/043-models-in-the-java-app.md`: how a pilot is started and ended.
- `specs/060-your-own-decks-in-the-app.md` and `specs/062-play-with-a-commander-in-the-browser.md`: what they change in `/start`.
- Backlog item 20 in `specs/README.md`.

**Not tried:** nothing of the app was built, and no model was asked.

## 7. Open questions

1. **How long may one piece of advice take?** Pilots take about 2.4 seconds with Gemma 3 4B, and an estimated 6 to 8 with 12B. The limit only matters when something hangs, as you never wait for it. Suggestion: 60 seconds, then "The coach took too long".
2. **Is there a coach in Brawl and Commander?** After 062 you can play them against Forge's AI. No model has ever been asked about such a game here, and the prompt has no words for commanders. Suggestion: refuse it for now, until models can play these formats.
3. **Build it after 062?** It could be built sooner, but 060 and 062 are approved and change `/start` and `Table` too. Then one of them would have to be written again. Suggestion: after 062. 065 depends on none of them and can be built at once.
4. **What if the coach is another model than the opponent?** Then two models are in memory on a 24 GB laptop. Whether 4B and 12B fit together is not known. Suggestion: allow it, and let AC-17 find out. If loading fails, the page says so and the game goes on.
