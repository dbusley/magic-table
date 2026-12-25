---
id: "005-you-and-opponent"
title: "Tell the model who it is"
version: 1
status: implemented
depends_on:
  - "000-baseline"
  - "001-benchmark-records"
produces: []
touches:
  - "play.py"
  - "README.md"
  - "docs/ARCHITECTURE.md"
  - "specs/000-baseline.md"
---

# Spec 005: Tell the model who it is

## 1. Purpose

The prompt never says which player the model is when it asks for an action, but events and target menus call the players Ada and Ben. The board uses a third set of words: `me`, `them`, `MINE`, `THEIRS`. Small models mix them up. This spec uses one pair of words, "you" and "opponent", in everything the model reads. It serves the first half of the question in `INTENT.md`: making small models play better.

What the 40 games behind `benchmarks/20261225-000010-google-gemma-3-4b.json` show:

| | Plain | With help |
| --- | --- | --- |
| Reasons that name Ada | 112 of 402 | 74 of 397 |
| Reasons that treat Ada as the opponent (read by hand, give or take a few) | about 100, 1 in 4 | about 66, 1 in 6 |
| Damage aimed at itself (`Ada`) | 19 of 41 | 0 of 52 |
| Damage aimed at its own creature | 10 of 41 | 0 of 52 |

With help on, a guardrail already takes the model's own side off the menu for harmful targets, which is why that column is 0.

The names may not be the only cause. The model itself is always the first target on the menu, and all 19 of those picks were option 1. If this spec does not bring the number down, the order of the menu is the next suspect.

## 2. Non-goals

- Changing the order of any menu, or what is on it.
- Any new help or guardrail.
- Rewriting the `FACT` lines. They already say "you" and "they".
- Changing Java, the table protocol, `PILOT.md`, or what `seat.py` prints.
- Changing what a person at a seat sees in the terminal.
- Shortening the prompt.

## 3. Interfaces

One new method in `play.py`:

    class Seat:
        def you(self, text: str) -> str:
            """The text as this seat's model reads it: "you" and "opponent" in place of names and sides."""

What it replaces, for a seat named Ada. For Ben, swap the two names.

| Where | In the text | The model reads |
| --- | --- | --- |
| Anywhere | `Ada has`, `Ada discards` | `you have`, `you discard` |
| Anywhere | `Ada's`, `Ben's` | `your`, `opponent's` |
| Anywhere | `Ada`, `Ben`, as whole words | `you`, `opponent` |
| `== Turn` line | `(MINE)`, `(THEIRS)` | `(YOUR TURN)`, `(OPPONENT'S TURN)` |
| `== Turn` line | `\| me 20 life`, `\| them 20 life` | `\| you 20 life`, `\| opponent 20 life` |
| Start of a board line | `  MINE {`, `  THEIRS {` | `  YOU {`, `  OPPONENT {` |
| Start of a board line | `  MY GY`, `  THEIR GY`, `  MY HAND` | `  YOUR GY`, `  OPPONENT GY`, `  YOUR HAND` |
| Card labels | `[mine`, `[theirs` | `[yours`, `[opponent's` |
| End of an attack label | `-> player` | `-> opponent` |
| Events | `REVEALED (their` | `REVEALED (opponent's` |

In `SYSTEM`, the paragraph that starts `Reading the board:` becomes:

    Reading the board: "you" is the player you are playing and "opponent" is the other one. The YOU line is your side of the board, the OPPONENT line is theirs. In a card's rules text, "you" means the player who controls that card. (T) means tapped. "sick" creatures cannot attack yet. "2/3" is power/toughness. Numbers after = are how many copies. A type in <> is the creature type chosen for that land.

In `Seat.prompt`, `Board (MINE is yours, THEIRS is the opponent's):` becomes `Board:`, and `{self.name}, decide: ` becomes `You decide: `.

## 4. Behavior

- `prompt` passes the events, the board, the question and the menu labels through `you`. It leaves the deck list, the rules text, the facts and the model's own plan as they are.
- `decide` also passes the message it sends back after a bad reply through `you`, because that message can quote a label such as `[theirs,tapped]`.
- It applies with and without `--plain`. It corrects the prompt and is not help, so it never adds to `helped`.
- **Only what is sent to the model changes.** `self.state`, `self.events`, menu labels and commands keep their words, because `menu`, `guard`, `x_for` and `cavern` read them. The decision log, `--show`, the viewer, every file in `games/` and every command to the table keep the names. The model's own words are logged as it wrote them, so new reasons will say "opponent".
- **Card names are never changed.** A name in `self.deck`, `self.seen` or `self.cards` is left whole even if it holds a player's name. Forge has such cards, for example The Thing, Ben Grimm. A card the seat has not met yet can still be garbled in one event line. That is accepted.
- Text with nothing to replace comes back unchanged. `you` never raises.

**Old results.** Every model game played before this spec used a different prompt. Plain results from before it are no longer comparable with plain results after it, and the same goes for results with help. The one exception is the before and after check in AC-8, where the prompt is the thing being measured. `README.md` says so under "Saved results". `specs/000-baseline.md` lists the wording under "Always on".

## 5. Acceptance criteria

Tests use the fixtures in section 6. They go in `tests/test_play.py`, in a class `Names`.

- **AC-1** For fixture A, a prompt built for Ada has no `Ada`, `Ben`, `MINE`, `THEIRS`, `[mine` or `[theirs`, and says `YOUR TURN` or `OPPONENT'S TURN`. The same holds with `coach=False`.
  Check: tests/test_play.py::Names.test_prompt_has_no_names
- **AC-2** Every row of the table in section 3 is replaced as written, and for a seat named Ben the names swap.
  Check: tests/test_play.py::Names.test_every_replacement
- **AC-3** In the target menu of fixture B the model reads `1. you` and `2. opponent`. Picking 2 still sends `#1`, and the decision log still says `Ben`.
  Check: tests/test_play.py::Names.test_log_and_commands_keep_the_names
- **AC-4** Building a prompt leaves `state`, `events` and the menu untouched.
  Check: tests/test_play.py::Names.test_nothing_else_changes
- **AC-5** A known card called `Ben-Ben, Akki Hermit` keeps its name, while `Ben cast` next to it becomes `opponent cast`.
  Check: tests/test_play.py::Names.test_card_names_survive
- **AC-6** After a pick that breaks the two-blocker rule, the message sent back to the model has no `[theirs`.
  Check: tests/test_play.py::Names.test_retry_message
- **AC-7** Rules text, the deck list and `FACT` lines reach the model unchanged.
  Check: tests/test_play.py::Names.test_rules_and_facts_unchanged
- **AC-8** The benchmark is repeated and compared, before spec 006 is built.
  Check: manual: follow "Measuring" below, and give the owner both tables.

**Measuring.** Commit first, so the record is not marked dirty. Load the same model with the same settings as before and at least 16,384 tokens of context. Then run the same 20 rounds:

    python3 play.py decks/red.txt decks/red.txt --ada local:google/gemma-3-4b --ben ai --compare --games 20 --save

Put these next to the numbers in section 1:

1. Wins, bad replies and fallbacks for each arm, from `python3 bench.py` and the saved files.
2. Damage aimed at its own side. In the folder of each plain game:

       grep -hE 'TARGET for (Burst Lightning|Lightning Strike|Plasma Bolt|Fanatical Firebrand).* -> (Ada  \[|[^[]*\[mine)' decisions-Ada.txt

3. Read 100 reasons from each arm and count those that mix up the two players. Without names, no search can find these.

Items 2 and 3 are what this spec is meant to change. 20 games are too few to show a change in win rate: the ranges before were 0% to 16% plain and 5% to 36% with help. Report the wins and claim nothing from them. An improvement in win rate takes at least 100 games per arm (spec 001). The earlier run was made from commit 2767508. Specs 002 to 004 changed the Java since, but nothing in it that this matchup uses.

## 6. Context files

- `play.py`: `SYSTEM`, `Seat.prompt`, `Seat.decide` and `Seat.check`. Then `Seat.guard` and `Seat.menu`, which must keep seeing the old words.
- `ClaudeController.java`: `state`, `desc`, `printLog`, `declareAttackers` and `declareBlockers` print everything in the table above.

Fixtures. `games/` is not committed, so copy these into the tests. Names, menus and boards are exact. Shorten rules text to what a test needs.

A, from `20261224-154012-8-59428`, turn 12, a block:

      | Add To Stack: Ben triggered Nova Hellkite targeting [Stingcaster Mage (55)]
      | Combat: Ben assigned Nova Hellkite (104) and Tersa Lightshatter (117) to attack Ada.
    == Turn 12 (THEIRS) COMBAT_DECLARE_BLOCKERS | me 10 life, lib 48 | them 12 life, hand 3 | pool 0
      THEIRS {Mountain(T)=4} | Tersa Lightshatter 3/3 [theirs,tapped] id117 | Nova Hellkite 4/5 [theirs,tapped] id104 | Hired Claw 1/2 [theirs,sick] id76
      MINE {Mountain(T)=2, Rockface Village(T)=1} | Hired Claw 1/2 [mine,sick] id18
      MY GY {Emberheart Challenger=1, Fanatical Firebrand=3, Lightning Strike=1, Plasma Bolt=1, Stingcaster Mage=1}
      THEIR GY {Burst Lightning=1, Lightning Strike=1, Tomik, Izzet Sparkmage=1}
      MY HAND: Chandra, Torch of Defiance, 
      ATTACKERS: [Nova Hellkite 4/5 [theirs,tapped] id104 -> Ada, Tersa Lightshatter 3/3 [theirs,tapped] id117 -> Ada]
    ? BLOCKS  [choose 0..1]
        #0 Hired Claw 1/2 [mine,sick] id18 blocks Tersa Lightshatter 3/3 [theirs,tapped] id117

B, from `20261224-153008-2-54590`, turn 5, a target:

    ? TARGET for Burst Lightning: CARDNAME deals 2 damage to any target. If CARDNAME was kicked, it deals 4 damage instead.  [choose 1]
        #0 Ada
        #1 Ben
        #2 Hired Claw 1/2 [theirs,tapped] id75

C, from the same game, turn 5, the stack:

      STACK: Hired Claw by Ben - Whenever you attack with one or more Lizards, Hired Claw deals 1 damage to target opponent. (Targeting: [[Ada]]) [Number Attackers: [Hired Claw (75)]]

## 7. Open questions

None
