---
id: "046-click-cards-and-follow-the-game"
title: "Click the cards, and follow the opponent's turn step by step"
version: 1
status: implemented
depends_on:
  - "000-baseline"
  - "007-readable-viewer"
  - "039-a-players-own-turns"
  - "044-a-persons-seat-in-the-app"
  - "045-play-in-the-browser"
produces: []
touches:
  - "viewer.html"
  - "tests/test_viewer.py"
  - "README.md"
  - "docs/ARCHITECTURE.md"
  - "docs/java-move.md"
  - "specs/README.md"
---

# Spec 046: Click the cards, and follow the opponent's turn step by step

## 1. Purpose

This is the last part of step O in `docs/java-move.md`. After spec 045 a person can play, but only with the buttons of the panel, and Forge's AI plays its turn faster than anyone can read. Now the cards themselves can be clicked, and the opponent's moves are shown one after the other. It serves "follow what is happening and why" in `INTENT.md`.

## 2. Non-goals

- Taking away the buttons of the panel. Whatever a card can do, a button does too.
- Slowing down the game itself. The table and the server know nothing of the steps.
- Steps in games that no person plays. They are followed live and replayed as today.
- Dragging, arrows between cards, animations, sounds, card art.
- Any change to the app, the table or a Python file outside `tests/`.
- Saying why a move was made. Reasons stay hidden until the end.

## 3. Interfaces

New functions in `viewer.html`, between `// pure:start` and `// pure:end`:

    // What clicking each card offers, by card id: {"57": {ids:["#0"], list:false}}.
    // list: a click opens the list. Otherwise it does or picks the one choice.
    function clicks(view)
    // The steps to show for the pictures after `from`, up to `to`: [{at, text}].
    // One for each move and each new turn of anyone but `me`, in order.
    function steps(frames,cards,from,to,me)
    // What happened since the last question, in lines, from what the table told the seat.
    function since(view)
    // What went by without a question, in sentences. `sent` is the last answer.
    function wentBy(before,after,sent)

## 4. Behavior

### Clicking cards

- Cards that a choice belongs to have a gold edge. The rest do nothing, as today. This is only while the question is open and the board is the current one.
- **Priority, a card in your hand:** with one choice, a click does it at once. With several, such as with and without a kicker, a small list opens at the card, with the same words as in the panel.
- **Priority, any other card:** a click always opens the list, also with one choice. A wrong click on a permanent with an ability could sacrifice it. This holds for the battlefield, and for cards in a graveyard or in exile that can be played.
- Escape or a click elsewhere closes it. Tapping for mana counts only after `Tap lands yourself` was pressed, so a click on a land never taps it by accident.
- **Targets and other choices of cards:** a click picks the card, wherever it is shown. A player is picked by the name beside their life. Cards that are not on the board, such as those from a library, are only in the panel.
- **Attack:** a click on a creature sends it at the player, and a second click takes it back. If there are planeswalkers to attack, the list opens instead.
- **Block:** a click on your creature and then on an attacker makes a block. The same again takes it back. Every block is also a line in the panel.
- Lands that are shown as one, such as `3 Mountain`, act for the first of them that has a choice.
- Cards that can be clicked are buttons for the keyboard and for screen readers, with the choice in their name.
- The 0.4 seconds of spec 045 hold here too.

### Step by step

The recorder takes a picture every 0.2 seconds, and Forge's AI often makes several moves in that time. So the page goes by moves and not by pictures.

- Each move of an opponent, and each turn that begins, is one step. A line above the panel says it in the words of "What happened": `Ben cast Requiting Hex -> Hired Claw`. The board is that of the picture the move is in. If a picture has several moves, the board already shows the last of them while the lines go by.
- If the recorder lost lines, one step says `Some moves here may be missing`, as "What happened" does. `Since your last choice` has them.
- A step stays for twice the time that is set at `Replay speed`: 1.6 seconds at Normal, 3.2 at Slow and 0.6 at Fast. Your own moves have no step.
- **The question waits for the steps.** It shows when the last one had its time. `Skip` ends them at once, and so does the space bar. A line says how many are left.
- An opponent's spell that you can respond to is a question by itself, so the steps end there.
- Pause, Back and the slider stop the steps, and Live goes on.
- After a reload there are no steps. The page shows the current board and question.
- With `prefers-reduced-motion` nothing changes, because nothing moves.

### What happened in between

- With each question the panel has `Since your last choice`, folded in after more than 4 lines. It is made from the `said` lines of the view, so it is complete, also when the recorder lost lines. What was revealed to you is there too.
- **When the game moves on by itself, the page says so**, above the question:

| What went by | Sentence |
| --- | --- |
| A whole turn of the opponent without a question | `Ben's turn 4 went by without a question. You are only asked when you have something to play.` |
| The same, after `Pass until my turn` | `Ben's turn 4 went by, as you asked.` |
| Your turn ended after `End turn` or a pass in your second main phase | `Your turn ended.` |
| You passed your first main phase and were not asked about attacking | `There was no attack: none of your creatures could.` |

`wentBy` reads only the two views and the last answer. If it cannot tell, it says nothing.

### Settled by the owner

On 2026-12-27 the owner decided: a step stays for 1.6 seconds at Normal and can be skipped. A click plays at once only for a card in hand with one choice. A card on the battlefield with an ability always opens the list. Targets, attackers and blockers take one click.

### Other files

- `README.md`: clicking, the steps and their speed.
- `docs/ARCHITECTURE.md`: the row of `viewer.html`, and how the page paces itself.
- `docs/java-move.md` and `specs/README.md`: step O and backlog item 8 are done with this spec.

Expect about 190 lines of code in one file.

## 5. Acceptance criteria

- **AC-1** For saved views of every kind of question, every id that `clicks` gives is a choice of the view and belongs to that card. Every choice with a card is under it. `tap` choices are left out until they are asked for. `list` is false for a card in hand with one choice, and true for one with several. At priority it is true for a card on the battlefield, in a graveyard or in exile, also with one choice. For a target, a blocker, and an attacker with one thing to attack, it is false.
  Check: tests/test_viewer.py::Seat.test_clicks
- **AC-2** `steps` gives one step for each move of an opponent and each new turn, in order. A picture with seven moves gives seven steps, and a picture with only your own moves gives none. It works for a person in either seat, and for two opponents.
  Check: tests/test_viewer.py::Seat.test_steps
- **AC-3** With a clock the test can set, the question shows only after the last step had its time. `Skip` shows it at once. After a reload there are no steps.
  Check: tests/test_viewer.py::Seat.test_question_waits_for_the_steps
- **AC-4** `since` has every move of the view's `said`, also with more than 40 lines, and what was revealed.
  Check: tests/test_viewer.py::Seat.test_since_your_last_choice
- **AC-5** `wentBy` gives each sentence of its table, and nothing for two questions of the same step.
  Check: tests/test_viewer.py::Seat.test_what_went_by
- **AC-6** A game without a person has no steps, no gold edges and no new requests.
  Check: tests/test_viewer.py::Seat.test_other_games_are_unchanged
- **AC-7** A game can be played with the board alone.
  Check: manual: play `red` against Forge's AI with `control_lantern` by clicking cards only, with a kicked spell, a target on each side, an attack on Jace if he comes, and a double block. A click on Fanatical Firebrand on the battlefield opens the list and does nothing yet. Use the panel only for pass, End turn and Done. Say where the board was not enough.
- **AC-8** Nothing flies by.
  Check: manual: in the same game, read each opponent's turn at Normal. Compare `Since your last choice` with the steps you saw: none is missing, unless a step said so. Press `Skip` in one turn: the question is there at once, and `Since your last choice` has the moves.
- **AC-9** Only the page changed.
  Check: manual: `git diff --stat main...spec/046-click-cards-and-follow-the-game` lists no code file but `viewer.html` and `tests/test_viewer.py`.

## 6. Context files

- `specs/045-play-in-the-browser.md`: the panel, and the functions this one adds to.
- `specs/039-a-players-own-turns.md`: `ownTurns`, for whose turn it is.
- `viewer.html`: `actions`, which finds the moves in the log, `lands`, `card`, and the timer behind `#speed`.
- `viewer.py`: `Recorder.snap`, which keeps at most 40 log lines for a picture.
- `ClaudeController.java`: `chooseSpellAbilityToPlay`, for when a seat is asked.

**Tried on 2026-12-27** with the two finished games of spec 044, one picture every 0.2 seconds. The steps themselves were not built.

- The opponent made 40 and 31 moves in games of 19 turns, so about 4 in each of its turns. At 1.6 seconds that is 5 to 7 seconds for a turn.
- 17 of the 41 pictures with a move of the opponent had more than one, and one had seven. Showing each picture for a while would not be enough.
- The person was asked 8 times in the opponent's turns, of 90 questions in all. So most of those turns go by without a question, and the page has to say it.
- Once there were 55 new log lines between two pictures, and only the last 40 are kept. In that game the pictures had 66 moves of both players and the views' `said` had 71. Only lines such as `Ben didn't block` are left out there.

## 7. Open questions

None
