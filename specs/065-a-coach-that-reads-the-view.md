---
id: "065-a-coach-that-reads-the-view"
title: "coach.py: a model says which move it would make in a person's seat, and why"
version: 1
status: draft
depends_on:
  - "000-baseline"
  - "030-seat-view"
  - "038-a-persons-seat"
  - "042-a-pilot-of-its-own"
produces:
  - "coach.py"
  - "tests/test_coach.py"
touches:
  - "Makefile"
  - "app/build.gradle.kts"
  - "tests/test_gradle.py"
  - "docs/ARCHITECTURE.md"
  - "docs/java-move.md"
---

# Spec 065: A coach that reads the view

## 1. Purpose

While the owner plays an AI in the browser, a model says which move it thinks is right and why. This is the Python part: a program that gets one question of a person's seat as data, asks a local model, and gives back the suggested choice and a reason. It serves "a small model that plays well enough to teach you something" in `INTENT.md`, for the player and not only for the deck.

### How the coach is split

All of it is about 670 lines of code in eleven files, over the limit of 300 lines and five files. So there are three specs, built in this order.

| Part | What it does | Lines, estimated |
| --- | --- | --- |
| **065**, this spec | `coach.py`: from the view to a suggestion and a reason | 220 in 3 files |
| **066** | The app: who may have a coach, turning it on and off, late advice, the saved game | 290 in 5 files |
| **067** | The page, the index of games and `training/data.py` | 160 in 3 files |

A player sees nothing of it before 067.

### Words for `INTENT.md`

The idea goes against `INTENT.md` as it stands, in two places. Principle 3 says that advice never says which option to pick, and "Not trying to do" rules out helping anyone during a live match. The first is about help for models, the second about other people's games, but neither says so.

**Only the owner changes `INTENT.md`.** No builder of 065, 066 or 067 edits it. 066 and 067 are not built before these words, or others that the owner prefers, are on `main`.

1. In principle 3, `Advice is general, never says which option to pick,` becomes:

   > Advice for a model is general, never says which option to pick,

2. After principle 6 comes a new one:

   > 7. **A coach is for a person, never for a model.** A person who plays against an AI at this table may ask a model which move it would make and why. The coach is off by default. It sees only what that person may see, and it cannot act: nothing is played that the person did not choose. The page says how well the model plays, or that nobody has measured it. A coached game is marked as one, so that no result takes it for the person's own play. There is no coach when both seats are people.

3. In "Not trying to do", `Connect to MTG Arena or any online client, or help anyone during a live match.` becomes:

   > Connect to MTG Arena or any online client, or help anyone during a live match there or anywhere else. The one exception is the coach of principle 7: at this table, against an AI, never against another person.

## 2. Non-goals

- Any change to `play.py`, `pilot.py`, `bench.py`, or to a prompt, menu or help that a pilot gets.
- Playing. `coach.py` has no way to reach a table.
- Combat math and guardrails for the coach. Section 4 says why.
- Cloud models, a model server on another computer, votes, and talking with the coach.
- Naming a card. The view lists no choices for that question.
- A claim that the advice is good. Nothing here measures that.

## 3. Interfaces

    python3 coach.py load   find a model, load it, and say how it did as a pilot
    python3 coach.py ask    advice on one question

Each reads one line of JSON from stdin, prints one line of JSON on stdout, and ends with exit code 0. For a first line that cannot be used, the exit code is 2 and nothing is printed on stdout. Stdin stays open: **when it closes, the program ends within a second**, also while it waits for a model. Everything else that is printed goes to stderr.

| Mode | Gets | Prints |
| --- | --- | --- |
| `load` | `{"url": null, "model": "google/gemma-3-4b"}` | `{"model": NAME, "url": URL, "measured": TEXT}`, or `{"problem": TEXT}` |
| `ask` | `{"url": URL, "model": NAME, "view": {...}}` | `{"picks": ["#3"], "why": TEXT}`, or `{"problem": TEXT}` |

`url` null means LM Studio or Ollama on this computer, as in `pilot.py`. `view` is a `SeatView` as JSON. `picks` has ids of `view.question.choices`, in the order picked. It is empty for "none". `why` is one line of plain text of at most 300 characters.

Neither mode takes a port, a key, a seat, a decision number or a folder of a game.

    def text(view: dict) -> str:
        """The question as the table prints it for a pilot, without the tap choices."""

    def seat(view: dict) -> play.Seat:
        """A Seat that knows this view and no table. Its send raises RuntimeError."""

    def messages(view: dict) -> tuple[list[dict], list[str]]:
        """What the model is asked, and the choice id behind each number of the menu."""

    def advise(model, view: dict) -> dict:
        """What `ask` prints."""

    def measured(folder: str, name: str) -> str:
        """How this model did as a pilot against Forge's AI, from the records in folder."""

In `play.py`, `coach` is the name of the switch for help. It has nothing to do with this file.

## 4. Behavior

### The question

`coach.py` uses the pilot's own code instead of a second copy of it.

1. `text` writes the view as the table prints it. `SeatText.java` in `src/test/` does the same in Java, and is what it has to match, except that `tap` choices are left out. They are in no pilot's menu either.
2. `seat` makes a `play.Seat` without help. Its card texts are those in `view.cards`, or an empty text for a card that has none there. It never asks a table.
3. `Seat.parse`, `notice`, `menu` and `prompt` then make the menu and the question. The first paragraph, `Your deck:`, is taken out, because the coach is not given the deck list.
4. Each line of the menu belongs to one choice id. A line without one in the view is left out.

So the coach reads the board, the card texts and what happened since the last question in the words of today's pilots. It has no plan from last time and no older events: each question stands alone.

**The instructions** are `play.SYSTEM` up to and without its paragraph that starts `Reply with only this JSON:`. In its place stands:

    A person plays this seat, and you are their coach. Choose the move you would make and tell them why.

    Reply with only this JSON:
    {"reason": "one or two short sentences to the person, naming the cards that matter", "choice": [number]}
    "choice" is a list of numbers from the menu, which starts at 1. Use [] only when the question allows choosing zero.

### The answer

The model is asked once, at temperature 0.3, with at most 3,000 tokens and 16,384 tokens of context. `play.read_choice` reads the reply, and `Seat.zero` and `Seat.check` judge it. If it cannot be used, the model is told why and asked once more, as a pilot is. After that it is a problem.

### No combat math

A pilot with help gets exact combat math from the table, and guardrails take bad options off its menu. The coach has neither:

- `facts` is a text command that answers the open question and opens it again under a new number. The answer that the person is about to give would then be refused. The view does not hold the numbers.
- Guardrails hide options. A person has all of them on the page.

So the coach plays like a pilot in `--plain`, and that is much weaker: 13 of 100 against 41 of 100 in the same benchmark of Gemma 3 4B (`specs/README.md`). `measured` says it.

### How the model did as a pilot

`measured` reads `benchmarks/` with `bench.load`. It looks at finished records in which this exact model, as `bench.py` writes its name, has a seat and Forge's AI has the other. Of the plain arms, and of those with help, it takes the one with the most games that were not void, and the newest if several have as many. With today's records:

    As a pilot against Forge's AI it won 13 of 100 games plain (8% to 21%, red against control_lantern) and 38 of 100 with help (29% to 48%, red against control_lantern). The coach gets no help, so the plain number is closer. Its advice has not been measured.

With one kind of arm only, the sentence has that part alone. If it is the one with help, `The coach gets no help, so expect less.` follows. The deck of the model comes first. Without a record:

    This model has not been measured against Forge's AI, and neither has its advice.

A decision on saved questions, as in specs 050 and 057, is not a result against Forge's AI and does not count. That is all there is for Gemma 3 12B today, so the second text is what it gets.

### How long it takes

**Not measured for the coach.** What is known from pilots, and what is only worked out:

| | Seconds for each question | Where from |
| --- | --- | --- |
| Gemma 3 4B | 2.4 on average, 2.0 to 2.6 from arm to arm | All 21,009 calls in `benchmarks/`, 50,837 seconds |
| Gemma 3 12B | 6 to 8, an estimate | Spec 057: 2,320 questions in "about 4 to 5 hours", at the speed seen in spec 050. No record has the time itself. |

These are averages over a whole run and say nothing about the slowest answers. The coach's prompt is shorter than a pilot's and its reason may be longer. Spec 066 saves the seconds of each piece of advice, so real games will show it.

### When things go wrong

| What happens | What is printed |
| --- | --- |
| No server, or no such model | `{"problem": "No local model found."}` |
| The server stops answering | `{"problem": ...}` with the text of `play.Lost` |
| Two replies that cannot be used | `{"problem": "The model gave no usable answer."}` |
| The view has only `error`, or its question is a card name or has no choices | `{"problem": "There is nothing to advise on."}`, without asking a model |
| The view cannot be read | `{"problem": "The question could not be read."}`. The exception's text is not printed. |
| Stdin closes, or the program is killed | It ends, and nothing is played, because it cannot play |

SIGINT and SIGHUP are ignored, as in `pilot.py`. The one that started it closes stdin.

### Other files

- `Makefile`: `coach.py` is one of the `SOURCES`.
- `app/build.gradle.kts` and `tests/test_gradle.py`: `coach.py` is an input of the app's tests. It is done here so that 066 stays within five files.
- `docs/ARCHITECTURE.md`: a row for `coach.py`, and under "Trust boundaries" what it is given and what not.
- `docs/java-move.md`: a coach is a Python program too, started by the app.

Expect about 220 lines of code, nearly all in `coach.py`. If it grows past 300, stop and follow rule 8.

## 5. Acceptance criteria

The model server in these tests is a stand-in. The views come from real games.

**What the coach is given**

- **AC-1** For the views in `tests/seat_views.json`, `text` gives the lines that a pilot's transcript has for the same board and question, and `Seat.parse` reads them back with the same options. `tap` choices are not in it.
  Check: tests/test_coach.py::Question.test_reads_like_the_table
- **AC-2** Nothing but the view reaches the model. With a hand size, a face-down card and a revealed card in the view, the messages hold each name that the view holds in a place a player reads, and none that it does not. Two calls in a row share nothing: the second set of messages is the same whether or not the first call was made.
  Check: tests/test_coach.py::Question.test_only_the_view_is_told
- **AC-3** `coach.py` cannot reach a table. `send` of its seat raises for every view, and no socket but the one to the model server is opened during `ask`.
  Check: tests/test_coach.py::Question.test_never_talks_to_a_table
- **AC-4** Every number of the menu has an id of the view, for every view with choices. No id comes twice. Two Mountains in hand are one line.
  Check: tests/test_coach.py::Question.test_every_line_has_its_choice

**What it answers**

- **AC-5** For one choice, several, none, an order and an attack, `picks` has the ids behind the numbers, in the order of the reply. `Person.fits` would take each of them.
  Check: tests/test_coach.py::Answer.test_picks_are_ids
- **AC-6** After a number that is not on the menu, too many, or no JSON, the model is asked once more with the reason. A second one gives the problem of section 4.
  Check: tests/test_coach.py::Answer.test_asks_once_more
- **AC-7** `why` is one line of at most 300 characters without control characters, whatever the model sends.
  Check: tests/test_coach.py::Answer.test_reason_is_plain_text
- **AC-8** Each row of "When things go wrong" gives its line and exit code 0. A first line that is not JSON gives exit code 2 and nothing on stdout.
  Check: tests/test_coach.py::Answer.test_when_things_go_wrong
- **AC-9** When stdin closes while the server holds back its reply, the process is gone within a second and its connection to the server is closed.
  Check: tests/test_coach.py::Answer.test_ends_when_stdin_closes

**How the model did**

- **AC-10** With the records in `benchmarks/`, `measured` gives the first text of section 4 for `google/gemma-3-4b` and the second for a model without a record. Unfinished runs, games between two models and void games do not count.
  Check: tests/test_coach.py::Measured.test_newest_of_the_largest
- **AC-11** `load` gives the name and address that `pilot.py load` gives, and `measured` with them.
  Check: tests/test_coach.py::Measured.test_load

**The pilots stay as they are**

- **AC-12** The saved prompts match, and `play.SYSTEM` is the text in `tests/prompts/system.txt`.
  Check: tests/test_prompts.py::Prompts.test_saved_prompts
- **AC-13** No pilot's file has changed.
  Check: manual: `git diff --stat main...spec/065-a-coach-that-reads-the-view` lists none of `play.py`, `pilot.py`, `bench.py`, `src/`, `runtime.zip` and `tests/prompts/`.

**By hand**

- **AC-14** It works with real models, and the time is measured.
  Check: manual: with no game and no benchmark running, load Gemma 3 4B with 16,384 tokens and run `ask` on each view in `tests/seat_views.json` that has choices, three times. Write the median, the slowest and the number of problems into the pull request. Do the same with Gemma 3 12B. Read ten reasons of each and say how many name another move than the one picked.

## 6. Context files

- `play.py`: `SYSTEM`, `Model`, `read_choice`, and in `Seat` `parse`, `notice`, `menu`, `prompt`, `zero` and `check`. `decide` is the example for asking again.
- `src/test/java/com/dnabusleyllc/magictable/SeatText.java`: every line that `text` has to write.
- `pilot.py`: stdout for JSON only, and how it ends when stdin closes.
- `specs/030-seat-view.md`, `tests/seat_views.json`, `tests/prompts/README.md`.
- `bench.py`: `load`, `_arm` and `_model`. `docs/adr/0007-models-stay-in-python.md`.
- `ClaudeController.java`: `Seat.take` and `next`, for why `facts` changes the number of the question.

**Tried on 2026-12-29** with a throwaway script and no model: all 26 views in `tests/seat_views.json` that have choices went through `Seat.parse`, `menu` and `prompt` with `play.py` as it is, and every line of every menu had an id in the view. These saved views have no card texts, so the length of a real prompt is not known. No model was asked and no game was played.

## 7. Open questions

1. **Are these the right words for `INTENT.md`?** They decide what a coach may ever be. The third change keeps the ban on online clients and on every match between people. Suggestion: take the three changes in section 1 as they stand, and merge them yourself before 066 is built.
2. **May the coach start without combat math?** Without it the coach is close to a plain pilot, which won 13 of 100 where help won 41. Getting the numbers needs a change to the table and a new `runtime.zip`. Suggestion: start without, let the page say so, and give the view the combat math in a spec of its own once real games show what the advice is worth.
3. **Should the coach know your deck list?** Your seat may know it, and a pilot gets it. It would help with keeping a hand and with plans. But then the coach needs something beside the view, and "it gets the view and nothing else" is the easiest rule to test. Suggestion: leave it out for now.
4. **Must the advice pass a test on saved decisions first?** Principle 3 asks that of help for models. Here a person judges each piece of advice, and wrong advice costs one game and no benchmark. Suggestion: no test before it is offered. The page says that the advice has not been measured, and the saved games of 066 are the material for a test later.
