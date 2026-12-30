---
id: "085-small-things-from-the-friend-games"
title: "Clearer words, a real ending, and card text for everyone"
version: 1
status: draft
depends_on:
  - "075-see-what-a-card-really-is"
  - "080-the-same-link-for-the-next-game"
produces: []
touches:
  - "viewer.html"
  - "tests/test_viewer.py"
  - "tests/test_layout.py"
  - "README.md"
  - "docs/ARCHITECTURE.md"
  - "specs/README.md"
---

# Spec 085: Clearer words, a real ending, and card text for everyone

## 1. Purpose

These are the points from the games with a friend that no spec has yet. Putting triggers in order works backwards. `Waiting for Ben` does not say for what. `yes` and `no` answer the question whether to keep a hand. The game ends with half a line. And who plays with the keyboard or a touch screen can only read the text of cards that can be chosen. It serves "follow what is happening and why" in `INTENT.md`.

## 2. Non-goals

- Any change in the table or the server. All of it comes from what the page gets already.
- Telling whether the friend's page is still open. That needs the server, see open question 2.
- `Play again` and what the friend sees after a game. Spec 080 has them.
- Sounds or movement at the end of a game.
- Other `yes` and `no` questions than the one about the hand.

## 3. Interfaces

| Element in `viewer.html` | What it is |
| --- | --- |
| `#end` | The result, in the place of the question when a game with a person is over |
| `#read` | A button `Read the cards` in the header, shown when there is a board |

The window of a pile (`#heap`, spec 075) is used for `#read` too. No answer that is sent to the server gets a new form.

## 4. Behavior

### Triggers in order

The question is `Which of your triggers happens first? Pick them in that order.` The first one picked is the one that resolves first. The table wants the opposite order, so the page turns the list around when it sends it.

- The list of what is picked is numbered, and its first line ends with `(first)`. `Start over` stays.
- When only one is left to pick, the page adds it by itself, and `Done` can be pressed. So two triggers take two clicks, not three.

### The hand at the start

The buttons are `Keep` and `Mulligan`. The question stays as it is. The answers sent are the same as today.

### Waiting

`Waiting for Ben` gets a second sentence that says what is going on, from what both players can see:

| What the page sees | Sentence |
| --- | --- |
| Before the first turn | `Ben is choosing whether to keep their hand.` |
| Something is on the stack | `Ben may answer NAME.`, with the top of the stack |
| You attack, step of blocks | `Ben may choose blocks.` |
| Ben attacks, step of attackers | `Ben may choose attackers.` |
| Anything else | `It is Ben's PART.` or `It is your PART.`, with the words that the page has for a step, such as `first main phase` |

- For something without a name on the stack it says `Ben may answer what is on the stack.`
- The sentence says `may`, because Forge can still be working when Ben has nothing to decide. It never says that Ben can or cannot do something.
- Against Forge's AI it is the same.
- The sentence is not read out by a screen reader each time it changes. `Waiting for Ben` is, once.

### The end of a game

`#end` has up to three lines. The first is large.

1. `You win` or `You lose`, or `Draw`. For somebody who only watches: `Ben wins`.
2. Why, and when: `Ben's life went to 0 on your turn 6.`, `Ben could not draw a card on Ben's turn 17.`, `You conceded on Ben's turn 4.` The reason comes from the lines of the log that Forge writes at the end, then from the life in the last picture. If neither says why, the line is `The game ended on Ben's turn 5.`
3. The last blow, if damage or lost life in the last turn did it: `The last damage: Nova Hellkite, 4.`

- A void game shows what it shows today, without `#end`.
- A game that was stopped says `The game was stopped.`
- `Play again` and the line for the friend (spec 080) come below. The board stays on screen, nothing is covered, and the halves keep their height.
- Finished games in the list show it at their last picture.

### Card text without a mouse

`Read the cards` opens the window of spec 075 with every card that is in play on screen, with name, cost, type and whole text, in these groups: the stack, your hand, your side, the other side. Cards with the same name in one group are one entry, with their number.

- It shows only what the page shows: a hidden card is not there, and a face-down one is `A face-down card`.
- It opens with Enter, Space, a click or a touch, closes with Escape or `Close`, and the focus goes back to the button.
- It changes with the board while it is open, as the window of a pile does. A question that comes meanwhile waits, and can be answered after closing.
- Graveyards and exile keep their own windows.

## 5. Acceptance criteria

- **AC-1** Picking triggers A, B and C sends the table C, B and A. With two triggers, one pick fills the list. `Start over` empties it.
  Check: tests/test_viewer.py::Seat.test_the_first_trigger_picked_happens_first
- **AC-2** The question about the hand has `Keep` and `Mulligan` and sends what it sent before. Another question with yes and no keeps them.
  Check: tests/test_viewer.py::Seat.test_keep_and_mulligan
- **AC-3** Each row of the table under "Waiting" gives its sentence, for either seat.
  Check: tests/test_viewer.py::Seat.test_what_you_wait_for
- **AC-4** The sentence depends only on step, active player, combat and the stack: with another hand of the owner or of the friend it is the same.
  Check: tests/test_viewer.py::Seat.test_waiting_tells_nothing_hidden
- **AC-5** The end says who won and why for life, an empty library, a concession and an unknown reason, for the winner, the loser and somebody who watches.
  Check: tests/test_viewer.py::Seat.test_the_end_of_a_game
- **AC-6** The last blow is named only when it ended the game.
  Check: tests/test_viewer.py::Seat.test_the_last_blow
- **AC-7** A void and a stopped game, and what spec 080 shows after a game, are right beside the new lines.
  Check: tests/test_viewer.py::Seat.test_other_ends
- **AC-8** `Read the cards` lists every visible card once per group with its whole text, and no hidden one. It works by keyboard, and the focus comes back.
  Check: tests/test_viewer.py::Seat.test_read_the_cards
- **AC-9** At 1440x813, 1280x720 and 390x844 nothing is cut off at the end of a game or while waiting, and the halves keep their height.
  Check: tests/test_layout.py::Layout.test_the_end_and_waiting_fit
- **AC-10** It helps.
  Check: manual: play a short game with a friend. Order two triggers, wait for the friend's answer to a spell, read a card with the keyboard only, and look at the end on both computers.

## 6. Context files

- `viewer.html`: `TITLES`, `question`, `choices`, `build` (the list for `order`, and the text of `#q`), `ending`, `PARTS`, and `drawHeap`, `openHeap` and `shutHeap` of spec 075.
- `ClaudeController.java`, `askOrder`: the first in the answer resolves last.
- `specs/071-results-and-room-on-the-page.md`: how the page tells results, and which height it has.

**Looked up on 2026-12-30** in the last 1,486 saved games with a winner: 1,396 ended with a life of 0 or less in the last picture, 87 with an empty library and a line of Forge about it, and 3 with a concession.

Fixed since the friend games, so not here: the question about discarding says `you`, a spell on the stack says that it targets you, and Auras show on their creature (spec 075).

About 130 lines of code are expected.

## 7. Open questions

1. **Triggers: pick the one that happens first?** Magic itself puts them on the stack, where the last one happens first. Experienced players may expect that. Suggestion: the first pick happens first, and the question says so.
2. **Say when the friend's page has gone away?** `Waiting for Ben` looks the same when Ben thinks and when Ben closed the browser. The server could notice that nobody has asked for 15 seconds. It needs Java and a rule on what each side is told. Suggestion: not here, as a backlog item of its own.
3. **How much ending?** Suggestion: three lines in the place of the question, as above, and no window over the board, because players like to look at the last board.
