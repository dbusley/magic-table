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
  - "068-combat-math-in-the-view"
produces:
  - "coach.py"
  - "tests/coach_views.json"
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

While the owner plays an AI in the browser, a model says which move it thinks is right and why. This is the Python part: a program that gets one question of a person's seat as data, asks a local model, and gives back the suggested choice and a reason. The coach has the help that a pilot has: exact combat math, and guardrails that keep bad moves off its menu. It serves "a small model that plays well enough to teach you something" in `INTENT.md`, for the player and not only for the deck.

### How the coach is split

All of it is about 800 lines of code in thirteen files, over the limit of 300 lines and five files. So there are four specs, built in this order.

| Part | What it does | Lines, estimated |
| --- | --- | --- |
| **068** | The table: combat math in the view of a person's seat | 80 in 2 files |
| **065**, this spec | `coach.py`: from the view to a suggestion and a reason | 270 in 3 files |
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
- New help. The coach gets the numbers and guardrails that pilots have, and no others.
- Hiding anything from the person. The guardrails work on the coach's menu only, and the page shows every option.
- The deck list. The coach gets the view and nothing else.
- A test of the advice on saved decisions before it is offered.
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
        """What the model is asked, and the choice id behind each number of the shorter menu."""

    def alone(view: dict) -> dict | None:
        """The advice without a model, if the guardrails leave one move. Otherwise None."""

    def advise(model, view: dict) -> dict:
        """What `ask` prints."""

    def measured(folder: str, name: str) -> str:
        """How this model did as a pilot against Forge's AI, from the records in folder."""

In `play.py`, `coach` is the name of the switch for help. It has nothing to do with this file.

## 4. Behavior

### The question

`coach.py` uses the pilot's own code instead of a second copy of it.

1. `text` writes the view as the table prints it. `SeatText.java` in `src/test/` does the same in Java, and is what it has to match, except that `tap` choices are left out. They are in no pilot's menu either.
2. `seat` makes a `play.Seat` with help. Its card texts are those in `view.cards`, or an empty text for a card that has none there. Its `deck` has only the names of the person's own cards that the view shows, because `Seat` uses it to tell whose card is whose and to read a hand. It never asks a table.
3. `facts`, `lethal` and `win` of the seat are set from `view.worked` (spec 068) and not by `Seat.study`, which would ask the table. `win` becomes the label of that choice.
4. `Seat.parse`, `notice`, `menu`, `guard` and `prompt` then make the menu and the question. The first paragraph, `Your deck:`, is taken out, because the coach is not given the deck list.
5. Each line of the menu belongs to one choice id. A line without one in the view is left out. If one line stands for several choices and `worked.win` is one of them, it is that one.

So the coach reads the board, the card texts, the combat math and what happened since the last question in the words of a pilot with help. It has no plan from last time and no older events: each question stands alone.

**The instructions** are `play.SYSTEM` up to and without its paragraph that starts `Reply with only this JSON:`. In its place stands:

    A person plays this seat, and you are their coach. Choose the move you would make and tell them why.

    Reply with only this JSON:
    {"reason": "one or two short sentences to the person, naming the cards that matter", "choice": [number]}
    "choice" is a list of numbers from the menu, which starts at 1. Use [] only when the question allows choosing zero.

### The answer

The model is asked once, at temperature 0.3, with at most 3,000 tokens and 16,384 tokens of context. `play.read_choice` reads the reply, and `Seat.zero` and `Seat.check` judge it. If it cannot be used, the model is told why and asked once more, as a pilot is. After that it is a problem.

### The combat math

The numbers stand in the question under `Worked out for you (exact, but ignores tricks they may hold):`, as in a pilot's. **Without them there is no advice.** If a `priority`, `attack` or `block` question has no `worked`, or it has `failed`, the coach says so and asks no model. Advice without the numbers would be that of the plain pilot, which won 13 of 100 games where the one with help won 41 (`specs/README.md`).

### The guardrails

`Seat.guard` of `play.py` runs on the coach's menu, unchanged and not copied. The model never sees what it takes off, and a number that is not on the menu is refused. So the coach cannot suggest it.

| Guardrail | Applied to the coach |
| --- | --- |
| Keep a hand with the right number of lands and colors, and no other | Yes |
| If an all-out attack is sure to win: go to combat, and attack the player with all of them | Yes, from `worked.lethal` |
| If a spell or ability is sure to win: use it | Yes, from `worked.win` |
| If this damage wins, alone or with a sure attack: aim it at the opponent | Yes, from the `BURN` line in `said` |
| Play a land before anything else | Yes |
| Do not end the turn before combat | Yes |
| No attack with a creature of 0 power | Yes |
| No X spell for X = 0, and no X that cannot be paid | Yes |
| Hurt their side, help your own | Yes, from the `HARMFUL` and `HELPFUL` lines in `said` |
| **A spell that the engine refused stays off the menu for the turn** | **Only for the next question** |
| **No action more than three times in a turn** | **No** |
| **No answer a fourth time if it changed nothing three times** (`Seat.fresh`) | **No** |

**Why the last three do not fit.** They need a memory of earlier questions, and the coach has none: it is a new process for each question and is given the view and nothing else. They keep a pilot from going round in circles alone. Here the person answers, so nothing repeats unless the person repeats it.

For the first of the three the view helps a little. After a refusal, `said` has `engine could not play NAME (ID)`. Then the coach takes the choices of that card off its own menu, if others are left. In a later question of the same turn it may suggest the card again.

The combat rules that `Seat.check` knows, such as two blockers for menace, hold for the coach too. Paying with Cavern of Souls so that a creature cannot be countered is something the pilot does by itself and no guardrail. The coach says nothing about it.

### When one move is left

The guardrails often leave one move where the person has several, above all when keeping a hand and playing a land. The person still gets advice, but the model is not asked: `alone` gives the move at once, with a sentence of its own.

| What is left | `why` |
| --- | --- |
| Keep, with more than five cards | `The number of lands is right, and their colors fit.` |
| Keep, with five cards or fewer | `It has a land, and another mulligan would cost more.` |
| Mulligan | `It has too few or too many lands, or they cannot pay for the cheap cards.` |
| Combat or an attack that is sure to win | `Attacking with everything wins the game unless they have a trick.` |
| A spell, an ability or a target that is sure to win | `This wins the game unless they have a trick.` |
| One land | `Play a land first. You can do the rest afterwards.` |
| Anything else | `The other moves waste something or help your opponent.` |

`Seat.automatic` says when one move is left. **An `order` question is the exception:** `automatic` would take the triggers as they stand, because no pilot is ever asked to order them. A person is, so there the model is asked.

### How the model did as a pilot

`measured` reads `benchmarks/` with `bench.load`. It looks at finished records in which this exact model, as `bench.py` writes its name, has a seat and Forge's AI has the other. Of the plain arms, and of those with help, it takes the one with the most games that were not void, and the newest if several have as many. With today's records:

    As a pilot against Forge's AI it won 38 of 100 games with help (29% to 48%, red against control_lantern) and 13 of 100 without (8% to 21%, red against control_lantern). The coach has nearly the same help, so the first number is closer. Its advice has not been measured.

"Nearly", because the coach does not have the deck list, a plan, older events, or the three guardrails that need a memory. With one kind of arm only, the sentence has that part alone. Then `The coach has nearly the same help.` follows if it is the one with help, and `The coach has help that these games did not have.` if it is the one without. The deck of the model comes first. Without a record:

    This model has not been measured against Forge's AI, and neither has its advice.

A decision on saved questions, as in specs 050 and 057, is not a result against Forge's AI and does not count. That is all there is for Gemma 3 12B today, so the second text is what it gets.

### How long it takes

**Not measured for the coach.** What is known from pilots, and what is only worked out:

| | Seconds for each question | Where from |
| --- | --- | --- |
| Gemma 3 4B | 2.4 on average, 2.0 to 2.6 from arm to arm | All 21,009 calls in `benchmarks/`, 50,837 seconds |
| Gemma 3 12B | 6 to 8, an estimate | Spec 057: 2,320 questions in "about 4 to 5 hours", at the speed seen in spec 050. No record has the time itself. |

These are averages over a whole run and say nothing about the slowest answers. The coach's prompt is about as long as that of a pilot with help, and its reason may be longer. Where one move is left there is no wait for a model. Spec 066 saves the seconds of each piece of advice, so real games will show it.

### When things go wrong

| What happens | What is printed |
| --- | --- |
| No server, or no such model | `{"problem": "No local model found."}` |
| The server stops answering | `{"problem": ...}` with the text of `play.Lost` |
| Two replies that cannot be used | `{"problem": "The model gave no usable answer."}` |
| The view has only `error`, or its question is a card name or has no choices | `{"problem": "There is nothing to advise on."}`, without asking a model |
| A `priority`, `attack` or `block` question without `worked`, or with `failed` in it | `{"problem": "There is no combat math for this question."}`, without asking a model |
| The view cannot be read | `{"problem": "The question could not be read."}`. The exception's text is not printed. |
| Stdin closes, or the program is killed | It ends, and nothing is played, because it cannot play |

SIGINT and SIGHUP are ignored, as in `pilot.py`. The one that started it closes stdin.

### Other files

- `Makefile`: `coach.py` is one of the `SOURCES`.
- `app/build.gradle.kts` and `tests/test_gradle.py`: `coach.py` is an input of the app's tests. It is done here so that 066 stays within five files.
- `docs/ARCHITECTURE.md`: a row for `coach.py`, and under "Trust boundaries" what it is given and what not.
- `docs/java-move.md`: a coach is a Python program too, started by the app.

- `tests/coach_views.json`: 40 to 60 views of a person's seat with `worked` and `cards`, from random games of the Java tests with the decks of this repository. Paths, web addresses and keys may not be in it.

Expect about 270 lines of code, nearly all in `coach.py`. If it grows past 300, stop and follow rule 8.

## 5. Acceptance criteria

The model server in these tests is a stand-in. The views come from real games, or are made by hand where no saved one has the case.

**What the coach is given**

- **AC-1** For the views in `tests/seat_views.json` and `tests/coach_views.json`, `text` gives the lines that a pilot's transcript has for the same board and question, and `Seat.parse` reads them back with the same options. `tap` choices are not in it.
  Check: tests/test_coach.py::Question.test_reads_like_the_table
- **AC-2** Nothing but the view reaches the model. With a hand size, a face-down card and a revealed card in the view, the messages hold each name that the view holds in a place a player reads, and none that it does not. Two calls in a row share nothing: the second set of messages is the same whether or not the first call was made.
  Check: tests/test_coach.py::Question.test_only_the_view_is_told
- **AC-3** `coach.py` cannot reach a table. `send` of its seat raises for every view, and no socket but the one to the model server is opened during `ask`.
  Check: tests/test_coach.py::Question.test_never_talks_to_a_table
- **AC-4** Every number of the menu has an id of the view, for every view with choices. No id comes twice. Two Mountains in hand are one line.
  Check: tests/test_coach.py::Question.test_every_line_has_its_choice

**The help**

- **AC-5** The lines of `worked.facts` are in the question, in the place and under the heading that they have in a pilot's prompt. Without `worked`, and with `failed`, a priority question, an attack and a block give the problem of section 4 and no model is asked. A target question needs no `worked`.
  Check: tests/test_coach.py::Help.test_combat_math_is_told
- **AC-6** For each view of `tests/coach_views.json`, the coach's menu is the one that a `play.Seat` with help makes when a stand-in table prints the text of this view and answers `facts` with these numbers.
  Check: tests/test_coach.py::Help.test_same_menu_as_a_pilot
- **AC-7** For each guardrail with `Yes` in section 4 there is a view in which it takes a move off. The move is in neither the messages nor the advice, whatever number the stand-in replies with.
  Check: tests/test_coach.py::Help.test_never_suggests_what_guardrails_remove
- **AC-8** Right after `engine could not play Shock (36)`, the choices of card 36 are off the coach's menu, and those of another Shock are not. If nothing else is left, they stay.
  Check: tests/test_coach.py::Help.test_a_refused_spell_is_not_suggested_next
- **AC-9** Each row of "When one move is left" gives its move and sentence, and no model is asked. For an `order` question the model is asked.
  Check: tests/test_coach.py::Help.test_one_move_left
- **AC-10** The view that `coach.py` was given is the same afterwards, with every choice in it. Nothing that it prints says which moves were taken off.
  Check: tests/test_coach.py::Help.test_the_persons_options_stay

**What it answers**

- **AC-11** For one choice, several, none, an order and an attack, `picks` has the ids behind the numbers, in the order of the reply. `Person.fits` would take each of them.
  Check: tests/test_coach.py::Answer.test_picks_are_ids
- **AC-12** After a number that is not on the menu, too many, or no JSON, the model is asked once more with the reason. A second one gives the problem of section 4.
  Check: tests/test_coach.py::Answer.test_asks_once_more
- **AC-13** `why` is one line of at most 300 characters without control characters, whatever the model sends.
  Check: tests/test_coach.py::Answer.test_reason_is_plain_text
- **AC-14** Each row of "When things go wrong" gives its line and exit code 0. A first line that is not JSON gives exit code 2 and nothing on stdout.
  Check: tests/test_coach.py::Answer.test_when_things_go_wrong
- **AC-15** When stdin closes while the server holds back its reply, the process is gone within a second and its connection to the server is closed.
  Check: tests/test_coach.py::Answer.test_ends_when_stdin_closes

**How the model did**

- **AC-16** With the records in `benchmarks/`, `measured` gives the first text of section 4 for `google/gemma-3-4b` and the second for a model without a record. With only one kind of arm it gives the sentence for that kind. Unfinished runs, games between two models and void games do not count.
  Check: tests/test_coach.py::Measured.test_newest_of_the_largest
- **AC-17** `load` gives the name and address that `pilot.py load` gives, and `measured` with them.
  Check: tests/test_coach.py::Measured.test_load

**The pilots stay as they are**

- **AC-18** The saved prompts match, and `play.SYSTEM` is the text in `tests/prompts/system.txt`.
  Check: tests/test_prompts.py::Prompts.test_saved_prompts
- **AC-19** No pilot's file has changed.
  Check: manual: `git diff --stat main...spec/065-a-coach-that-reads-the-view` lists none of `play.py`, `pilot.py`, `bench.py`, `src/`, `runtime.zip` and `tests/prompts/`.

**By hand**

- **AC-20** It works with real models, and the time is measured.
  Check: manual: with no game and no benchmark running, load Gemma 3 4B with 16,384 tokens and run `ask` on each view in `tests/coach_views.json` that has choices, three times. Write the median, the slowest, the longest question in characters, the number of problems and how many had one move left into the pull request. Do the same with Gemma 3 12B. Read ten reasons of each and say how many name another move than the one picked.

## 6. Context files

- `play.py`: `SYSTEM`, `Model`, `read_choice`, and in `Seat` `parse`, `notice`, `study`, `menu`, `guard`, `fresh`, `automatic`, `prompt`, `zero` and `check`. `decide` is the example for asking again, and `play` for the actions that are left out after a refusal.
- `src/test/java/com/dnabusleyllc/magictable/SeatText.java`: every line that `text` has to write.
- `pilot.py`: stdout for JSON only, and how it ends when stdin closes.
- `specs/068-combat-math-in-the-view.md`: `worked`. `specs/030-seat-view.md`, `tests/seat_views.json`, `tests/prompts/README.md`.
- `bench.py`: `load`, `_arm` and `_model`. `docs/adr/0007-models-stay-in-python.md`.
- `ClaudeController.java`: `note` and `err`, for the lines in `said` that the guardrails read.

**Tried on 2026-12-29** with throwaway scripts and no model. All 26 views in `tests/seat_views.json` that have choices went through `Seat.parse`, `menu`, `guard` and `prompt` with `play.py` as it is, and every line of every menu had an id in the view. Each guardrail with `Yes` in section 4 took off what it should on a view made by hand, with `worked` written in by hand, and none asked the table. These saved views have no card texts, so the length of a real prompt is not known. The rule for a refused spell was not tried. No model was asked and no game was played.

## 7. Open questions

1. **Who gives the reason when the guardrails leave one move?** The move is fixed, so a model could only explain it. That takes seconds, and a small model may give a wrong reason for a right move. But a fixed sentence says less about your board, and you will see the ones for a land and for keeping a hand often. Suggestion: the fixed sentences of section 4, at once and without a model.
