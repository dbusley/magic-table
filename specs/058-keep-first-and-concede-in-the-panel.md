---
id: "058-keep-first-and-concede-in-the-panel"
title: "A person keeps or mulligans before picking the bottom cards, and Concede moves to the panel"
version: 1
status: draft
depends_on:
  - "000-baseline"
  - "038-a-persons-seat"
  - "041-games-with-a-commander"
  - "043-models-in-the-java-app"
  - "045-play-in-the-browser"
  - "046-click-cards-and-follow-the-game"
produces: []
touches:
  - "src/main/java/com/dnabusleyllc/magictable/ClaudeController.java"
  - "src/forge-changes.patch"
  - "runtime.zip"
  - "viewer.html"
  - "src/test/java/com/dnabusleyllc/magictable/PersonTest.java"
  - "tests/test_viewer.py"
  - "README.md"
  - "specs/045-play-in-the-browser.md"
---

# Spec 058: A person keeps or mulligans before picking the bottom cards, and Concede moves to the panel

## 1. Purpose

Two fixes from the owner's first game in the browser.

- **A. Mulligan order.** After a mulligan a person must pick the cards for the bottom before saying whether to keep the hand. That is work for nothing if the answer is another mulligan. The person should see all seven, choose keep or mulligan, and pick only after "keep".
- **B. Concede** is in the header, far from where you play. It moves to the panel under the board.

Both serve "start a game from the browser and follow what is happening" in `INTENT.md`. This is built after spec 043, because both change `viewer.html`.

## 2. Non-goals

- Changing the order for a model, a Claude agent at `seat.py` or Forge's AI. Saved prompts and benchmarks stay comparable.
- Changing any class of Forge. In the patch, only the part for `ClaudeController.java` changes.
- Changing how many cards go to the bottom, or which mulligan is free.
- Changing what Concede does, its question, `POST /concede`, or Stop, which stays in the header.
- A new kind of question or a new field in the `SeatView`.

## 3. Interfaces

No new public names, routes, options or files. The table asks a person the same two questions as today, with the same titles:

    KEEP? (on the play) bottom 2 | Mountain, Shock, ...
    BOTTOM after mulligan  [choose 2]

For a person, the number after `bottom` is now how many cards go to the bottom if this hand is kept. Today it is always 0. The page already has words for it: `2 of these cards would go to the bottom.`

In `viewer.html` the button keeps its id, `concede`, and its text, `Concede`. It becomes a direct child of `<section id="ask">`, after `<details id="forge">`. It is not inside `#moves`, because everything there is rebuilt with each question and switched off while an answer is sent.

## 4. Behavior

### A. Mulligan order

What Forge does, read in its code at the commit in `tools/build_runtime.py`: `LondonMulligan.mulliganDraw` draws seven, calls `tuckCardsViaMulligan(hand, n)`, and puts the cards it returns on the bottom. After that, `MulliganService` calls `mulliganKeepHand`. It does not call it when `canMulligan()` is false, which is once `n` is more than 7. It then keeps the hand without asking.

For a seat with `seat.person`, `ClaudeController` does this:

1. `tuckCardsViaMulligan` with `n` smaller than the hand asks nothing, returns no cards, and remembers `n`. The hand stays at seven.
2. `mulliganKeepHand` asks `KEEP?` with the remembered `n`.
3. On "no" it returns false, and nothing goes to the bottom. Forge shuffles all seven away as usual.
4. On "yes", with `n` above 0, it asks `BOTTOM after mulligan` for exactly `n` cards of the hand. It puts them on the bottom in the order picked, with the call Forge uses, `getGame().getAction().moveToLibrary(card, -1, null)`. It forgets `n` and returns true.

"Keep" cannot be taken back once the person is asked for the bottom cards.

**The first hand** has `n` = 0: one question, as today.

**The last possible mulligan.** This is where the new order could go wrong. If the seven cards were still in hand when `n` is 7, "no" would lead to a mulligan with `n` = 8, after which Forge keeps without asking, and the person would play with seven cards. So when `n` is the size of the hand or more, there is nothing to choose: `tuckCardsViaMulligan` returns the whole hand at once, as today. `mulliganKeepHand` with an empty hand returns true for a person without asking, because Forge does nothing for a mulligan of no cards. The game starts with an empty hand.

**The free mulligan.** Forge already counts it in `n`, so nothing here knows the format:

| Mulligans taken | Constructed and Commander: to the bottom | Brawl: to the bottom |
| --- | --- | --- |
| 1 | 1 | 0, the free one |
| 2 | 2 | 1 |
| 6 | 6 | 5 |
| 7 | the whole hand, no question | 6 |
| 8 | not possible | the whole hand, no question |

In this table's Commander the first mulligan is **not** free. The rules make it free in a game of more than two players and in Brawl (rule 103.5c), and our Commander games have two. Spec 041 says the same.

**What others see.** The opponent and the log get no new information about the cards, only the count. While a person decides, their hand has seven cards. Forge's log line about the mulligan is written before the bottom cards leave, so it says `mulliganed down to 7 cards` for a person. The line about keeping comes at the end and has the real number.

**Everyone else.** With `seat.person` false, both methods ask, print and return exactly what they do today.

### B. Concede

- It is shown when it is today: while a person has a seat in a game that is on, also while waiting for the opponent, during the opponent's moves one by one, when looking back, and when Forge could not describe the question. It is hidden once the game is over and in replays.
- It asks `Give up this game? It counts as a loss.` first, as today. A refusal is shown in the panel, as today.
- It stands apart: at least 24 pixels from every button in `#pass`, and at least 12 from every other button in `#moves`, at every width. It looks quieter than they do, with no gold. It comes last in the panel with Tab.
- It never moves into the place of a button of `#moves` when the question changes. It may make the panel at most 40 pixels higher.
- It stays usable while an answer is being sent, and the 0.4 seconds in which a new question takes no answer do not apply to it.
- If it has the focus when a new question comes, it keeps the focus. If it goes because the game ended, the focus goes to the panel.

### `runtime.zip`

It is rebuilt here with `make java` and `make runtime`, because a player gets the table from it. If spec 055 is approved too, it also rebuilds the archive. Whichever is built second starts from a `main` that has the first.

### Docs

- `README.md`: Concede is in the panel, Stop at the top. After a mulligan you see all seven cards, and pick the bottom ones after keeping.
- `specs/045-play-in-the-browser.md`: the sentence that puts Concede next to Stop in the header names the panel and this spec. Its version goes up by one.

## 5. Acceptance criteria

The Java tests for A run Forge's own `MulliganService` on a board with libraries, so that they check the order in which Forge really calls.

- **AC-1** A person who mulligans twice and keeps is asked `KEEP?` three times, with `bottom` 0, 1 and 2 and seven cards each time, and then `BOTTOM after mulligan` once, for exactly 2. The view of each question says the same.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::keepComesBeforeTheBottom
- **AC-2** The cards picked are the last ones of the library, in the order Forge puts them there today for the same picks. The hand has the other five, and the log says that a hand of 5 was kept.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::thePickedCardsGoToTheBottom
- **AC-3** A person who mulligans as often as possible in Constructed is asked for no cards at the seventh mulligan and nothing after it, and starts with an empty hand and all cards in the library. One who keeps after the sixth picks 6 and has one card.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::theLastMulliganLeavesNoHand
- **AC-4** In Brawl a person who keeps after the first mulligan has seven cards and is asked for none, after the second picks 1, and after the eighth has no hand and was asked nothing more.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::theFreeMulliganInBrawl
- **AC-5** In Commander a person who keeps after the first mulligan picks 1.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::noFreeMulliganInCommander
- **AC-6** A seat that is not a person's gets today's questions in today's order: `BOTTOM` before `KEEP?`, with `bottom 0`. The text of two mulligans is compared in full with a text taken before the change.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::aPilotsMulliganIsAsBefore
- **AC-7** Random games with two people still end, and their views still say what the text says.
  Check: src/test/java/com/dnabusleyllc/magictable/RandomGamesTest.java::viewsSayWhatTheTextSays
- **AC-8** Concede is in the panel, outside `#moves`, and not in the header. It is there during a question, while waiting, when looking back and when the question could not be described. It is gone when the game is over and in a replay.
  Check: tests/test_viewer.py::Seat.test_concede_is_in_the_panel
- **AC-9** Concede still asks first, sends nothing on Back, and sends one `/concede` on yes. A refusal is shown in the panel.
  Check: tests/test_viewer.py::Seat.test_the_game_and_the_menu
- **AC-10** Concede keeps the focus when a new question comes, and can be pressed while an answer is being sent.
  Check: tests/test_viewer.py::Seat.test_concede_keeps_the_focus
- **AC-11** The distances and the height of section 4 hold.
  Check: manual: in a game as `Me`, at window widths of 1400, 1050, 900 and 600 pixels, with a question of two choices and one of ten or more, measure with the browser's tools the gap from Concede to the nearest button of `#pass` and of `#moves`, and the height of the panel against `main`.
- **AC-12** `runtime.zip` has the new table.
  Check: manual: after `make runtime`, unpack the new `runtime.zip` into an empty folder. `cmp` finds no difference between its `Duel`, `SeatView`, `OpenLog` and `ClaudeController` classes, inner ones included, and a fresh build. Then `make smoke` names a winner.
- **AC-13** It works in a real game.
  Check: manual: start the app and a Constructed game as `Me`. Mulligan twice, keep, pick two cards, and see five in hand and `Ada kept 5 cards` in the log. Then concede from the panel: the list shows a win for the other seat. Do the first mulligan of a Brawl game too, and see that no cards are asked for.

## 6. Context files

- `ClaudeController.java`: `mulliganKeepHand`, `tuckCardsViaMulligan`, `pick`, and the other uses of `seat.person`.
- Forge's `LondonMulligan`, `AbstractMulligan` and `MulliganService`, from the checkout that `make runtime` fetches.
- `viewer.html`: `panel`, `build`, `sureTo`, the layouts of `#ask` in the styles, and the two `keydown` listeners.
- `tests/test_viewer.py`: `unseen`, `lookingBack`, `ends`, `stopAndConcede`, `refusedConcede` and the steps ended with the space bar. Several look for Concede in the header and change here.
- `src/test/java/com/dnabusleyllc/magictable/Board.java`: `Board.ask` queues all answers before the call.
- Specs 041 and 045.

## 7. Open questions

1. **What happens at the mulligan that costs the whole hand?** All seven cards would go to the bottom, so there is nothing to pick and no hand to mulligan again. Suggestion: ask nothing more and start the game with an empty hand. The question before it already says that 6 cards would go to the bottom.
2. **May the log say `mulliganed down to 7 cards` for a person?** Forge writes that line before the bottom cards leave, so it can say 6 only if Forge or the page is changed. Suggestion: leave it. It is true at that moment, and the line about keeping has the real number.
