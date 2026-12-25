---
id: "014-no-void-games"
title: "Fix the questions and loops that void games"
version: 1
status: implemented
depends_on:
  - "000-baseline"
  - "008-saved-prompts"
produces: []
touches:
  - "play.py"
  - "app.py"
  - "README.md"
  - "CLAUDE.md"
  - "specs/000-baseline.md"
---

# Spec 014: Fix the questions and loops that void games

## 1. Purpose

Some games end as void because the pilot cannot get out of a question, and one endless loop can hold up a whole night of games. This spec fixes two questions, stops loops, and gives each game a time limit. It serves `INTENT.md`: the engine does the rules and the model makes the choices, and a void game beats a fake one, but fewer void games beat both.

| | Discard | Name | Loop |
| --- | --- | --- | --- |
| Question | `DISCARD 2, or 1 of type Creature` | `NAME a card for Petrified Hamlet: Land` | `Apply? copy a creature with Spider-Man`, then `Superior Spider-Man: Choose a card` |
| Seen in | `games/20261225-015134-1-55185` | `games/20261225-062936-1-59933` | `games/20261224-204918-4-60297` |
| What happened | She picked one card that is not a creature, was told `illegal discard`, and did it again. Her hand was Swamp, Requiting Hex, Multiversal Passage and Stock Up: no creature, so one card could never be enough. | The menu offered every card she knew. She named Bitter Triumph, was told `not a legal name`, and did it again. | She said yes, and picked Superior Spider-Man in the graveyard, which asks both questions again: 315 times in 21 minutes. |
| Saved games with it | 13, of which 9 void | 18, of which 1 void | 12 with more than 3 rounds, of which 8 void |

She picked exactly one card all 150 times she was asked the discard question.

## 2. Non-goals

- The wordings of specs 012 and 013. This spec does not wait for them.
- Changing the Java side, so `runtime.zip` stays as it is.
- Rules for other name questions. Only `Land` has been seen.
- Saying which answer is good. An option comes off only because it led nowhere.
- Actions such as casting a spell. They already come off after three tries in a turn.
- Limits for Claude agents that play through `table.py` and `seat.py`.
- Real games as proof. The fixes are proved by tests. A run of `dimir` against `control_lantern` is backlog item 28.

## 3. Interfaces

**Command.** `play.py` gets one option:

| Option | Meaning |
| --- | --- |
| `--minutes N` | Time limit for each game, a whole number. `0` means none. Default: 30 for each vote, so 30 with 1 vote and 150 with 5. With a person in a seat the default is none. |

**`play.py`**

    REPEATS = 3          # how often the same answer to the same question may lead nowhere

    def minutes(a) -> int:
        """The time limit of a game in minutes, 0 for none. `a` has minutes (None for the default), votes, ada and ben."""

    class Seat:
        def unless(self, p: dict, m: list) -> tuple[int, str, list[int]] | None:
            """For a discard of N cards or 1 of a type: how many cards, the type, and which options have it.
            None for any other question."""

        def fresh(self, p: dict, m: list) -> list:
            """The menu without answers that have led nowhere REPEATS times."""

`app.py` sets `minutes=None` where it builds the arguments of a set. No change to the protocol, `summary.json`, the replay or the files in `benchmarks/`.

## 4. Behavior

All of this applies to plain and with help alike.

**The discard.** The question has the form `DISCARD N, or 1 of type TYPE`. `TYPE` can be several, joined by `/`. A card has the type if one of them is in the type line of its rules text. A card without rules text does not have it. N is never more than the cards on the menu.

The prompt no longer quotes the question:

| Hand | Question | Then |
| --- | --- | --- |
| Has the type | `Discard 2 cards, or just 1 Creature card.` | `Choose from 1 to 2.` Each card of the type has ` (Creature, enough alone)` after its label. |
| Does not have it | `Discard 2 cards. You have no Creature card, so 1 card is not enough.` | `Choose exactly 2.` |

`check` refuses what the table would refuse, before it is sent, and says what is allowed:

- `Requiting Hex is not a Creature card. Discard 2 cards, or 1 Creature card.`
- `You chose 1 card. Discard 2 cards: you have no Creature card.`

The model gets this as it gets any unusable reply, and it counts as one. A person sees the same line. If no reply is usable, `fallback` takes the first N cards, which is always legal, so the game goes on. It counts as a fallback, as today.

If a part of `TYPE` is not a card type (Artifact, Battle, Creature, Enchantment, Instant, Land, Planeswalker or Sorcery), `unless` returns `None` and the question is handled as today.

**The name.** When a question starts with `NAME a card` and ends with `: Land`, the menu holds only names with `Land` in the type line of their rules text. They come from the same places as today, the cards seen and the model's own deck, in the same order. The limit of 40 names comes after this filter. If no name is left, the menu is Plains, Island, Swamp, Mountain and Forest. Other name questions stay as they are. Nothing is offered that the seat has not seen: an unknown land in the opponent's deck is not on the menu.

**Loops**

- The seat counts how often each answer was given to each question. A question is its text, and an answer is the labels picked, with their ids.
- **Each question has its own count.** Another question in between does not reset it, so a loop that alternates between two questions is caught.
- **All counts start again when the board changes:** when the table prints a board that differs from the last one, or a new line of the game log.
- An answer that has been given 3 times comes off the menu: `fresh` drops its options. It runs after `guard`, so help cannot bring them back.
- At least one option, and at least as many as the question demands, must stay. Otherwise the menu stays as it is, and the time limit is what ends the game. An empty answer cannot come off.
- If only one option is left and one must be chosen, it is taken without asking the model, as today.
- The log gets a line `   off the menu, chosen 3 times and nothing changed: LABEL`.
- Automatic answers count too. Actions, where the question is what to do now, are not counted here.
- For a person nothing comes off.

In the Spider-Man loop, `yes` comes off when the first question is asked for the fourth time. `no` is then the only answer, the creature enters without copying, and the game goes on.

**Why 3 is safe.** In 1,164 saved transcripts, the only answers given twice or more while the board stood still were the Spider-Man loop and names and discards the table had refused. The board lines and the game log are what the seat was shown.

**The time limit**

- The clock starts when the pilots start, not while the table loads.
- When it runs out, the game is stopped in the same way as with Stop. It is `void` and counts for nobody, and its `detail` starts with `time limit of 30 minutes`. If the result is already there, the result counts.
- The next game of the set starts, also with `--compare` and in a set started from the browser. A void game is not played again.
- `--minutes` below 0 or not a whole number: one line that says so, exit before the first game.

**Why 30 minutes.** The longest finished game among 600 saved replays took 7.5 minutes, with 1 vote and Gemma 3 4B at about 2 seconds a call. A model more than four times slower may need `--minutes`. `README.md` says so, because games that run out of time are the long ones, and leaving them out would distort a result.

**Other files.** The paragraphs "Always on" and "Failure" in `specs/000-baseline.md`, the options in `README.md`, and the trap about Superior Spider-Man in `CLAUDE.md` are brought up to date.

**Saved prompts** do not change: none of the saved games has these questions or a loop.

## 5. Acceptance criteria

Tests are in `tests/test_play.py`, in a class `NoVoid`, unless said otherwise. Those for questions and loops run plain and with help. The questions are in the exact form the table prints them.

- **AC-1** For the discard that failed, with Swamp, Requiting Hex, Multiversal Passage and Stock Up in hand, one card is refused with a message that says to discard 2 cards. Nothing is sent to the table. Two cards are accepted.
  Check: tests/test_play.py::NoVoid.test_discard_without_creature
- **AC-2** With `Superior Spider-Man 4/4 (Hand) id42` and `Bitter Triumph (Hand) id2` among the options, Superior Spider-Man alone is accepted and marked in the prompt. Bitter Triumph alone is refused, with a message that says 2 cards or 1 Creature card. Any two cards are accepted.
  Check: tests/test_play.py::NoVoid.test_discard_with_creature
- **AC-3** A model that answers the discard of AC-1 with one card every time does not loop: the seat sends two cards, the stand-in table accepts them, and one fallback is counted.
  Check: tests/test_play.py::NoVoid.test_discard_never_loops
- **AC-4** With one card on the menu, one card is enough. A question with an unknown type is handled as today.
  Check: tests/test_play.py::NoVoid.test_discard_edges
- **AC-5** For `NAME a card for Petrified Hamlet: Land`, with Bitter Triumph seen and in the deck, the menu holds only lands and no Bitter Triumph. Every number on the menu sends a land name. A number that is not on the menu is refused with the numbers that are.
  Check: tests/test_play.py::NoVoid.test_name_a_land
- **AC-6** With more than 40 other cards known, lands are still offered. With no land known, the five basic lands are. A question that ends in `: Card` has the same menu as today.
  Check: tests/test_play.py::NoVoid.test_name_edges
- **AC-7** A stand-in table asks the two questions of `games/20261224-204918-4-60297` in turn, for as long as it gets `yes` and `Superior Spider-Man 4/4 (Graveyard) id43`. A model that always gives these answers gets out: the fourth time, `yes` is not on the menu, `no` is sent, and the log says why.
  Check: tests/test_play.py::NoVoid.test_spider_man_loop
- **AC-8** If the board or the game log changes between two rounds, nothing comes off. The same answer to another question, or another answer to the same question, has its own count.
  Check: tests/test_play.py::NoVoid.test_counts_start_again
- **AC-9** The last option stays on the menu, and so do as many as the question demands. For a person nothing comes off.
  Check: tests/test_play.py::NoVoid.test_never_an_empty_menu
- **AC-10** `minutes` gives 30 with 1 vote, 150 with 5, none with a person, and the value of `--minutes` whenever it is given. A negative value is refused.
  Check: tests/test_play.py::NoVoid.test_minutes
- **AC-11** A game that never ends, with a stand-in for the table's process and a very short limit, is void with `time limit` in its detail, and its process is stopped. A game with a result when time runs out keeps its result.
  Check: tests/test_play.py::NoVoid.test_time_limit
- **AC-12** After a game that ran out of time, `main` plays the next one, and the void game counts for nobody.
  Check: tests/test_play.py::NoVoid.test_next_game_starts
- **AC-13** A set started from the browser has the default limit and goes on after a game that ran out of time.
  Check: tests/test_safety.py::Menu.test_time_limit
- **AC-14** The saved prompts have not changed.
  Check: tests/test_prompts.py::Prompts.test_saved_prompts

## 6. Context files

- `play.py`: in `Seat` above all `parse`, `menu`, `guard`, `prompt`, `check`, `fallback`, `automatic`, `decide` and `play`. Then `one_game`, and the loop at the end of `main`.
- `app.py`: `Launcher.start` and `Launcher.work`.
- `ClaudeController.java`: `chooseCardsToDiscardUnlessType`, `chooseCardName`, `pick` and `desc`. They print the questions and decide what is legal.
- `games/20261225-074759-1-56034/seat1.txt`: the Spider-Man loop as the table prints it. The table prints no board and no log line between two rounds. The game in the table above kept no such file, so its questions and answers come from `decisions-Ada.txt`. Games are not committed, so the test holds its own copy of the questions.

## 7. Open questions

None
