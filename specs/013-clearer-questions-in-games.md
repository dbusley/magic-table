---
id: "013-clearer-questions-in-games"
title: "Use the clearer questions in games, and fix two that void them"
version: 1
status: draft
depends_on:
  - "008-saved-prompts"
  - "012-clearer-questions"
produces: []
touches:
  - "play.py"
  - "tools/formats.py"
  - "tests/prompts/"
  - "specs/000-baseline.md"
  - "specs/README.md"
  - "benchmarks/"
---

# Spec 013: Use the clearer questions in games, and fix two that void them

## 1. Purpose

Spec 012 tests clearer questions on saved prompts. This spec puts the ones that won into real games, plain and with help, and measures them. It also fixes two questions a small model could not get out of. It serves `INTENT.md`: small models play better, and the engine does the rules while the model makes the choices.

**The two questions**

| | Discard | Name |
| --- | --- | --- |
| Question | `DISCARD 2, or 1 of type Creature` | `NAME a card for Petrified Hamlet: Land` |
| Seen in | `games/20261225-015134-1-55185` | `games/20261225-062936-1-59933` |
| What happened | She picked one card that is not a creature, was told `illegal discard`, and did it again until the game was void. Her hand was Swamp, Requiting Hex, Multiversal Passage and Stock Up: no creature, so one card could never be enough. | The menu offered every card she knew. She named Bitter Triumph, was told `not a legal name`, and did it again until the game was void. |
| Games with the error so far | 13, of which 9 void | 18, of which 1 void |

She picked exactly one card all 150 times she was asked the discard question.

## 2. Non-goals

- Wordings that did not win 012, or were not in it.
- New help. The changes are for plain and with help alike.
- Changing the Java side. `play.py` has what it needs, so `runtime.zip` stays as it is.
- Stopping endless loops in general. That is backlog item 24.
- Games with Dimir decks as proof. The two fixes are proved by tests. A run of `dimir` against `control_lantern` is backlog item 28 and waits for item 24.
- Rules for other name questions. Only `Land` has been seen.

## 3. Interfaces

**The wordings.** The functions of the winning formats move from `tools/formats.py` to `play.py` as methods of `Seat`, and write exactly what 012 describes. `tools/formats.py` calls them there and keeps no copy. Those that did not win stay where they are.

    class Seat:
        shown: set           # names the opponent has shown, as 012 defines it. Filled by notice.

        def order(self, p: dict, m: list) -> list: ...
        def spell(self, p: dict, label: str) -> str: ...
        def ask_who(self, p: dict) -> str | None: ...
        def rules(self) -> str: ...      # uses self.shown

Which of them are built depends on 012, see Open questions. `order` and `spell` belong together (`targets`). `shown` comes with `rules` (`owners`).

**The discard**

    class Seat:
        def unless(self, p: dict, m: list) -> tuple[int, str, list[int]] | None:
            """For a discard of N cards or 1 of a type: how many cards, the type, and which options have it.
            None for any other question."""

No new command-line options, and no change to the protocol or to saved game files.

## 4. Behavior

**The wordings**

- `menu` ends with `order`, so the options, the numbers, the log and the saved menus all have the new order.
- `prompt` uses `spell`, `ask_who` and `rules`. The labels inside `play.py` stay as they are, because `guard`, the log and the viewer read them.
- They apply to every question 012 counts as damage, also when help has taken the model's own side off the menu.
- A person sees the new order too. The question and labels a person sees do not change.
- `fallback` takes the first options. For damage that is now the opponent, not the model itself.
- **The opponent's list never shows a card the opponent has not revealed**, in a mirror too.

**The discard.** The question has the form `DISCARD N, or 1 of type TYPE`. `TYPE` can be several, joined by `/`. A card has the type if one of them is in the type line of its rules text. A card without rules text does not have it.

The prompt no longer quotes the question. N is never more than the cards on the menu.

| Hand | Question | Then |
| --- | --- | --- |
| Has the type | `Discard 2 cards, or just 1 Creature card.` | `Choose from 1 to 2.` Each card of the type has ` (Creature, enough alone)` after its label. |
| Does not have it | `Discard 2 cards. You have no Creature card, so 1 card is not enough.` | `Choose exactly 2.` |

`check` refuses what the table would refuse, before it is sent, and says what is allowed:

- `Requiting Hex is not a Creature card. Discard 2 cards, or 1 Creature card.`
- `You chose 1 card. Discard 2 cards: you have no Creature card.`

The model gets this as it gets any unusable reply, and it counts as one. A person sees the same line. If no reply is usable, `fallback` takes the first N cards, which is always legal, so the game goes on. It counts as a fallback, as today.

If a part of `TYPE` is not a card type (Artifact, Battle, Creature, Enchantment, Instant, Land, Planeswalker or Sorcery), `unless` returns `None` and everything stays as today.

**The name.** When a question starts with `NAME a card` and ends with `: Land`, the menu holds only names with `Land` in the type line of their rules text. They come from the same places as today, the cards seen and the model's own deck, in the same order. The limit of 40 names comes after this filter. If no name is left, the menu is Plains, Island, Swamp, Mountain and Forest. Other name questions stay as they are. Nothing is offered that the seat has not seen: an unknown land in the opponent's deck is not on the menu.

**`tools/formats.py`.** `today` stays what the game sends, so it now holds the winning wordings. A format whose change is already in the game sends the same as `today`. The tests of 012 keep their names. Where one expects the old wording, only that text changes.

**Saved prompts.** `python3 tools/prompts.py --write` writes them again. The owner sees the diff. It may differ only in the order of damage options, in the question, in the damage labels and in the rules text, as far as those won.

**The baseline.** In `specs/000-baseline.md`, the paragraph "Always on" gets the two fixes and the wordings, with this spec's number.

**The measure.** 100 rounds of `red` against `control_lantern`, plain and with help, with 1 vote, in the same way as the run of 2026-12-25:

    python3 play.py decks/red.txt decks/control_lantern.txt --ada local:google/gemma-3-4b --ben ai --compare --games 100 --save

| | To beat | About where a gain is clear |
| --- | --- | --- |
| With help | 42-58 | 56 wins |
| Plain | 8-92 | 18 wins |

Fewer wins than the last column can be chance, and the report says so. With help the model's own side is already off the menu for damage, so expect less there. The red deck never gets the discard or the name question, so this run says nothing about the two fixes. The result goes into `specs/README.md` whatever it is. Whether to keep the wordings if it is not better is the owner's decision.

No other change to how the pilot plays may be merged between the start of the build and this run, or the two runs cannot be compared.

## 5. Acceptance criteria

Tests are in `tests/test_play.py`, in a class `Questions`, unless said otherwise. The two fixes are tested plain and with help, on the questions in the exact form the table prints them. The discard uses the hand from the void game.

- **AC-1** The damage menu and prompt in a game have the wordings that won 012, plain and with help. The labels in the log are as before.
  Check: tests/test_play.py::Questions.test_wordings
- **AC-2** If `owners` won: a card only the model has shown, hidden or only on a `REVEALED` line is not on the opponent's list, also when both decks are the same.
  Check: tests/test_play.py::Questions.test_owners_hides
- **AC-3** For the discard that failed, with Swamp, Requiting Hex, Multiversal Passage and Stock Up in hand, one card is refused with a message that says to discard 2 cards. Nothing is sent to the table. Two cards are accepted.
  Check: tests/test_play.py::Questions.test_discard_without_creature
- **AC-4** With `Superior Spider-Man 4/4 (Hand) id42` and `Bitter Triumph (Hand) id2` among the options, Superior Spider-Man alone is accepted and marked in the prompt. Bitter Triumph alone is refused, with a message that says 2 cards or 1 Creature card. Any two cards are accepted.
  Check: tests/test_play.py::Questions.test_discard_with_creature
- **AC-5** A model that answers the discard of AC-3 with one card every time does not loop: the seat sends two cards, the stand-in table accepts them, and one fallback is counted.
  Check: tests/test_play.py::Questions.test_discard_never_loops
- **AC-6** With one card on the menu, one card is enough. A question with an unknown type is handled as today.
  Check: tests/test_play.py::Questions.test_discard_edges
- **AC-7** For `NAME a card for Petrified Hamlet: Land`, with Bitter Triumph seen and in the deck, the menu holds only lands and no Bitter Triumph. Every number on the menu sends a land name. A number that is not on the menu is refused with the numbers that are.
  Check: tests/test_play.py::Questions.test_name_a_land
- **AC-8** With more than 40 other cards known, lands are still offered. With no land known, the five basic lands are. A question that ends in `: Card` has the same menu as today.
  Check: tests/test_play.py::Questions.test_name_edges
- **AC-9** The saved prompts match, and the tests of 012 pass.
  Check: tests/test_prompts.py::Prompts.test_saved_prompts
- **AC-10** The new wordings are measured.
  Check: manual: load Gemma 3 4B with 16,384 tokens and run the command under "The measure". It takes about 4 hours. Commit the file in `benchmarks/`, add a table to `specs/README.md` next to 42-58 and 8-92, and tell the owner whether each arm is a clear gain.

## 6. Context files

- `specs/012-clearer-questions.md`: the wordings, word for word, and what counts as shown.
- `play.py`: in `Seat` above all `notice`, `menu`, `guard`, `prompt`, `check`, `fallback`, `decide` and `play`.
- `ClaudeController.java`: `chooseCardsToDiscardUnlessType`, `chooseCardName`, `pick` and `desc`. They print the two questions and decide what is legal.
- `tests/prompts/README.md`: when the saved prompts may change.

## 7. Open questions

1. **Which wordings won?** Nobody can say before 012 has been run. The owner reads its report and names the winners among `targets`, `question` and `owners`, or none. Before approval this answer replaces the question, sections 3 and 4 lose what did not win, and AC-2 goes if `owners` did not win. Suggestion: take a wording if it lowers its own blunder clearly and raises no other row, and take several together only if `all` is at least as good as the best one alone. The two fixes do not wait for this answer in substance, but they share the spec.
