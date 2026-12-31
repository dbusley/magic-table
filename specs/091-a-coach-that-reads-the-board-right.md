---
id: "091-a-coach-that-reads-the-board-right"
title: "The coach reads the board right and is easier to follow"
version: 1
status: draft
depends_on:
  - "065-a-coach-that-reads-the-view"
  - "066-a-coach-in-the-app"
  - "067-the-coach-on-the-page"
  - "087-do-not-waste-a-card"
produces: []
touches:
  - "coach.py"
  - "tests/test_coach.py"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Coach.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/CoachTest.java"
  - "src/main/java/com/dnabusleyllc/magictable/ClaudeController.java"
  - "src/main/java/com/dnabusleyllc/magictable/SeatView.java"
  - "src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java"
  - "src/forge-changes.patch"
  - "runtime.zip"
  - "viewer.html"
  - "tests/test_viewer.py"
  - "docs/ARCHITECTURE.md"
  - "README.md"
  - "specs/README.md"
---

# Spec 091: The coach reads the board right and is easier to follow

## 1. Purpose

On 2026-12-30 an agent played five games on the page with Gemma 4 12B as the coach, and judged each of 229 pieces of advice. 65% were good, 19% weak and 17% mistakes, and in 36% the reason was false. Many mistakes come from what the model is not told:

- **Cards outside the hand.** Nova Hellkite could be cast from exile for several turns. The model was given its name on the menu, but not its rules text and not where it was. It said "no cards to cast".
- **Mana.** With five untapped lands it said that there was no mana. The board line says `pool 0`, which means floating mana.
- **Targets.** At least ten times it suggested Erode when the only things that Erode could hit were the player's own. It wanted to destroy spells on the stack and creatures in the graveyard.
- **Ward.** It said not to pay for ward, because the creature was "already being exiled". Not paying counters the exile. That very likely threw away a won game.

The page has three weak spots of its own: no advice when there is one card to choose or none, a reason that long choices push out of sight, and technical words in "What happened".

It serves "The engine does rules and arithmetic" in `INTENT.md`.

## 2. Non-goals

- **What pilots are told.** The prompts, menus and help of models that play stay as they are, so results stay comparable. If the lines of this spec help the coach, a later spec may try them for pilots.
- A coach that remembers its last advice, or that is asked more than once.
- A promise that the advice gets better. AC-12 looks at it.
- How "followed" is counted, and the line on how the model did as a pilot.
- A coach in games with a friend, in Brawl and in commander.

## 3. Interfaces

**In the view**, a choice of the kind `cast` or `activate` may have one new field:

    "hits": "mine"

The table sets it when the spell or ability must have at least one target, and every legal target is a permanent or a card of the seat itself, or the seat's own player. Otherwise the field is not there.

**In `coach.py`:**

    def notes(view: dict) -> list[str]:
        """What the coach is told about this question besides what a pilot is told, one line each."""

`text`, `messages`, `alone` and `advise` keep their form. `Coach.real(JsonNode)` keeps its form too.

## 4. Behavior

### What the model is told

The question to the model is the same as today, with one new part before the question itself, `About this question:`, and the lines of `notes`, in this order. Without a line the part is not there.

| When | The line |
| --- | --- |
| It is a `priority` question with at least one `play`, `cast` or `activate` | `Everything on the menu can be paid for right now. You have 5 untapped lands.` One land is `1 untapped land`. |
| A card on the menu is not in the hand and not on the battlefield | `Nova Hellkite is in your exile and can be cast from there now.` The zone is the one that the view gives. For a card of the other player it is `in their exile`. |
| The rules text of a card on the menu, or of the card that asks, is nowhere else in the question to the model, and the view has it | `Nova Hellkite: ` and its cost, type and text, as in the lists of rules text |
| A choice has `hits` | `Erode can only hit your own cards or yourself right now.` |
| The top of the stack is not the seat's, and the menu has a spell or ability that can be used now | `A spell on the stack is not on the battlefield yet. Only something that counters spells can stop it.` It is there only if the stack has a spell that is a permanent card, an instant or a sorcery, and not for an ability. |
| The question is to pay, yes or no, and the top of the stack says that something is countered unless its player pays | `If you do not pay, your spell or ability is countered and does nothing.` |

- In what the coach is told, `pool` in the line of the board reads `floating mana`.
- The lines are worked out from the view alone. **They hold nothing that the person cannot see.** A face-down card is never named.
- Each card is named once in each kind of line. There are at most 12 lines. The ones of the table's first rows come first, and the rest is left out.
- If `notes` fails for any reason, the coach is asked as today.
- A choice with `hits` stays on the menu, because hitting your own card can be right.

### When it is asked

The rule `fewer than two choices` in spec 066 counts "none" as a choice where `min` is 0. So the coach is asked about an attack with one creature, a block with one blocker, and one card for scry or surveil. A question that has only one possible answer is still not asked about, and neither is a priority question with nothing but ways to pass.

### On the page

- **The reason is always in sight.** The text of the advice names at most two choices, and each is cut after 60 characters with `…`. For more it says `and 3 more, marked below`. For an order of more than two it says `suggests an order: see the numbers below`. The marks on the buttons and on the board are as before and show all of it.
- **Without a reason** from the model it says `It gave no reason.`
- **A question that the coach is not asked about** says `Coach NAME is on. Nothing to advise here.` while the question is open. Without an open question it says `Coach NAME is on.` as today.
- **"What happened" uses the words of the page**, also for games that were saved before:

  | Saved | Shown |
  | --- | --- |
  | `pass` | `Pass` |
  | `next` | `Go on` |
  | `turn` | `End turn` |
  | `ok` | `Let it resolve` |
  | `[mine]`, `[theirs]` with all that stands in the brackets | left out |
  | `X -> player` | `X attacks the player` |
  | `X -> Y` | `X attacks Y` |
  | two full stops at the end | one |

  Only a whole saved choice is replaced by a word of the first four rows, so a card with such a name keeps it. The text of a choice is cut after 120 characters. All of it is still in the replay.

### When things go wrong

If the table cannot work out the legal targets of a spell, `hits` is left out and the question comes as today. It ends no game.

## 5. Acceptance criteria

- **AC-1** For a card in the player's exile or graveyard that can be cast, the model is told where it is and its rules text, once. A card in the hand gets no such line. A face-down card is not named.
  Check: tests/test_coach.py::Question.test_cards_outside_the_hand
- **AC-2** The number of untapped lands is right for 0, 1 and 5, with tapped lands and creature lands too, and the word `pool` is not in what the model is told. Without anything to play there is no such line.
  Check: tests/test_coach.py::Question.test_mana_in_words
- **AC-3** The lines for `hits`, for a spell on the stack and for a payment are there in the cases of section 4, and not in others: an ability on the stack, the player's own spell on top, and a payment that counters nothing.
  Check: tests/test_coach.py::Question.test_targets_stack_and_payment
- **AC-4** There are at most 12 lines, and an error in `notes` leaves the question as it was.
  Check: tests/test_coach.py::Question.test_notes_are_short_and_safe
- **AC-5** `hits` is there for Erode with only an own planeswalker on the board. It is not there with one creature of the opponent, for a spell without a target, for one with any target, and for one whose target is optional. What a pilot is sent is unchanged by it.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::hitsOnlyOwn
- **AC-6** An error while the targets are worked out leaves the field out and ends no game.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::targetsThatCannotBeWorkedOut
- **AC-7** The coach is asked about one attacker, one blocker and one card with `min` 0. It is not asked about one card that has to be taken, or about a priority question with nothing but ways to pass.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/CoachTest.java::oneOrNoneIsAChoice
- **AC-8** The text of the advice for one, two, three and twelve choices, an order, a long choice, and advice without a reason is as in section 4, and the marks are all there.
  Check: tests/test_viewer.py::Seat.test_short_advice
- **AC-9** With the coach on and a question that it is not asked about, the page says so, and not while there is no question.
  Check: tests/test_viewer.py::Seat.test_nothing_to_advise
- **AC-10** "What happened" shows the words of the table above for old and new games. A card called `Turn` keeps its name.
  Check: tests/test_viewer.py::Seat.test_the_coachs_lines_in_plain_words
- **AC-11** The saved prompts of the pilots are unchanged.
  Check: tests/test_prompts.py::Prompts.test_saved_prompts
- **AC-12** The advice is better than before.
  Check: manual: with the owner's yes to the model run, an agent plays the five pairs of decks of 2026-12-30 again with Gemma 4 12B as the coach and judges each piece of advice in the same way. The pull request gives good, weak, mistakes and false reasons for both days, and says how often the four causes of section 1 came again. No number has to be reached.

## 6. Context files

- `coach.py`: `_question`, `_messages`, `_written` and `seat`. Nova Hellkite got no rules text because `Seat.names_in_play` in `play.py` does not look at the menu. Do not change `play.py`.
- `SeatView.java`: how a choice is written. `ClaudeController.java`: `priority`, where the choices come from, and `yesNo` for the wording of a payment.
- `Coach.java`: `real`. It has the rule on fewer than two choices.
- `viewer.html`: `coaching`, `advised`, `reviewed`, `coachShow`, and `choices`, which has the page's words for `pass`, `next`, `turn` and `ok`.
- `tests/coach_views.json`: saved views for the tests of `coach.py`.

If specs 089 and 090 are built first, the page is in `page/` and `make format` has to run.

About 170 lines of code are expected, 30 of them in Java.

## 7. Open questions

1. **Only for the coach, or for models that play too?** The same gaps may cost a playing model games. But a change of the pilots' prompts makes older results useless for comparison. Suggestion: only for the coach now, and try it for pilots in a test of its own when it has helped here.
2. **May the table tell which spells can only hit your own cards?** This was the most frequent mistake. It needs a small change in the table's Java and a new `runtime.zip`. The model cannot be told exactly without it. Suggestion: yes.
3. **When is it built?** It changes the same files as 087. Suggestion: right after 087, before 085.
