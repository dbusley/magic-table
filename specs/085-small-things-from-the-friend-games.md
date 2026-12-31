---
id: "085-small-things-from-the-friend-games"
title: "Clearer words, a real ending, and card text for everyone"
version: 4
status: implemented
depends_on:
  - "075-see-what-a-card-really-is"
  - "077-see-that-something-happened"
  - "080-the-same-link-for-the-next-game"
produces: []
touches:
  - "viewer.html"
  - "tests/test_viewer.py"
  - "tests/test_layout.py"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Table.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/TableTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/FriendTest.java"
  - "src/test/java/com/dnabusleyllc/magictable/DuelTest.java"
  - "src/main/java/com/dnabusleyllc/magictable/Duel.java"
  - "runtime.zip"
  - "README.md"
  - "docs/ARCHITECTURE.md"
  - "specs/README.md"
---

# Spec 085: Clearer words, a real ending, and card text for everyone

## 1. Purpose

These are the points from the games with a friend that no spec has yet. Putting triggers in order works backwards. `Waiting for Ben` does not say for what. `yes` and `no` answer the question whether to keep a hand. The game ends with half a line. And who plays with the keyboard or a touch screen can only read the text of cards that can be chosen. It serves "follow what is happening and why" in `INTENT.md`.

Version 2, on the owner's word of 2026-12-30, adds three things: lands stand at the left of a hand, the card you just drew is marked, and a text flies over the board when a turn begins.

Version 3, on the owner's word of 2026-12-31: the app tells both pages and the replay how a game ended, and each player gets the text of their own cards right from the start. The page cannot know either by itself.

Version 4, on the owner's word of 2026-12-31: the table tells the printed type and color of a card that is not in play. It told the current ones, of the first card with the name. With a card like Leyline of Transformation, that could show a player that the other one holds the same card.

## 2. Non-goals

- Any change in the table (the five Java files) but the one in point 3 under "What the app tells", and any in the app but the two under "What the app tells".
- Telling whether the friend's page is still open. That needs the server. That is backlog item 66.
- `Play again` and what the friend sees after a game. Spec 080 has them.
- Sounds or movement at the end of a game.
- Other `yes` and `no` questions than the one about the hand.
- Moving the cards of a hand by dragging. It can follow in a spec of its own.
- The order of a hand in the table, in the view, or in what a model reads.

## 3. Interfaces

| Element in `viewer.html` | What it is |
| --- | --- |
| `#end` | The result, in the place of the question when a game with a person is over |
| `#read` | A button `Read the cards` in the header, shown when there is a board |
| `#whoseturn` | The text that flies over the board when a turn begins. `aria-hidden`, `pointer-events: none` |

Two new functions between `// pure:start` and `// pure:end`:

    // The hand in the order it is shown: lands first, equal names together. cards is G.cards.
    function sorted(hand,cards)
    // The ids of the cards in this hand that were not in the hand of the picture before
    function drawn(before,after)

**What the app tells** (`Table.java`)

1. `ended`, a text beside `result` in the answer of `/game`, in the friend's answer and in the replay:

| `ended` | When |
| --- | --- |
| `life` | Forge says that the loser's life went to 0 or less |
| `library` | Forge says that the loser could not draw |
| `conceded` | The loser pressed `Concede` |
| `stopped` | The game was stopped before it had a result |
| empty | Another reason, a void game, a draw, and as long as the game goes on |

It says nothing else: no name, no path and none of Forge's words. Who won and when is in `result`, as today.

2. The text of a card (cost, type, text and color) comes to a player together with the picture that has the card in their own hand or on their own side, and does not wait for their next question. It is the printed text. Nothing in it may depend on a card that this player does not see, and no name is sent that they do not see. The rest comes with a question, as today.

3. In the picture of the table (`Duel.java`, `js`), the type and the color of a card that is not in play are the printed ones, whatever changes them in the game. For a card in play they stay the current ones. The form of the picture does not change.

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
2. Why, and when: `Ben's life went to 0 on your turn 6.`, `Ben could not draw a card on Ben's turn 17.`, `You conceded on Ben's turn 4.` The reason comes from `ended`. A replay from before this spec has none: there it comes from the life in the last picture. If nothing says why, the line is `The game ended on Ben's turn 5.`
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

### Lands at the left of the hand

- Every hand whose cards are shown has its lands first, at the far left, for the whole game and also while you choose whether to keep it. Lands with the same name stand together, in the order in which the first of each name came. All other cards follow in today's order.
- A card is a land if its type has the word `Land`. A card with two halves of which only the back is a land is not one.
- Tab goes through the hand in the order that is shown.
- A question about cards in the hand works as before. Buttons keep the order of the table.
- A hidden hand stays a row of card backs, and nothing on the page says how many lands it has.

### The card you just drew

- Each card that comes into your hand has the small tag `new` until the next turn begins, wherever in the hand it stands. It also drops in with an edge that fades, like a permanent that enters (spec 077).
- That holds for every way into the hand, and for several cards at once. The hand at the start of the game has no tags, nor has a new hand after a mulligan.
- The tag is a word on the card, and no gold ring, because gold means that a card can be chosen. A screen reader hears `new`.
- It does not change the size of a card or the place of any other card.
- Only a hand that is shown has tags. An opponent's draw shows as it does today.
- After a reload the page does not know what is new, so there is no tag until the next card comes.

### Whose turn it is

- When a turn begins, `Ada's turn` or `Ben's turn` flies over the middle of the board in large letters, from the left to the middle and out to the right. It takes 1.2 seconds. The names are always those of the players, also for yourself.
- It takes no click and no focus, moves nothing, and holds nothing up. What can be clicked can be clicked during it.
- If another turn begins meanwhile, the newer text replaces the older one.
- It comes together with the chime of spec 078.
- It shows in a live game for both players and whoever watches, and in a replay while it plays or goes one step forward. It does not show after a jump with the slider, when stepping back, or on loading a page.
- With `prefers-reduced-motion` it stands still in the middle for the same time.
- A screen reader is not told, because the header already says whose turn it is.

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
- **AC-10** Lands stand first and equal ones together, in your own hand, in both hands of a watched game and in a replay, and Tab follows. The other cards keep their order, and a click on a card sends the same answer as before.
  Check: tests/test_viewer.py::Seat.test_lands_stand_at_the_left
- **AC-11** A drawn card, two drawn at once and one that returns to the hand have the tag until the next turn begins. The first hand, a hand after a mulligan and a page just loaded have none.
  Check: tests/test_viewer.py::Seat.test_the_card_you_just_drew
- **AC-12** A hidden hand looks the same whatever is in it, and whatever its owner draws.
  Check: tests/test_viewer.py::Seat.test_a_hidden_hand_says_nothing
- **AC-13** The text shows once for each turn, with the right name, for either seat, a watcher and a replay that plays. It does not show after a jump, a step back or a load. A newer one replaces an older one.
  Check: tests/test_viewer.py::Seat.test_whose_turn_it_is
- **AC-14** While the text flies, a button and a card under it can be clicked, and the focus stays. With less movement it stands still.
  Check: tests/test_layout.py::Layout.test_the_turn_text_blocks_nothing
- **AC-15** It helps.
  Check: manual: play a short game with a friend. Order two triggers, wait for the friend's answer to a spell, read a card with the keyboard only, and look at the end on both computers. Watch your hand as you draw lands and other cards, and see whether the turn text helps or annoys.

- **AC-16** `ended` is right for life, an empty library, a concession, a stop, a void game and another reason, in the answer and in the replay, and empty while the game goes on. A replay without it opens as before.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/TableTest.java::saysHowAGameEnded
- **AC-17** The friend's answer has the same `ended` as the owner's, and nothing else that is new.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/FriendTest.java::theFriendIsToldHowItEnded
- **AC-18** While the other player decides first about their hand, each player already has the texts of their own hand, and no name or text of a card in the other hand.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/FriendTest.java::yourOwnCardsComeWithTheirText
- **AC-19** While an effect changes the type or color of cards that are not in play, the picture has their printed type and color, and a player's answer is the same whether or not the other player holds a card with the same name.
  Check: src/test/java/com/dnabusleyllc/magictable/DuelTest.java::aCardOutOfPlayIsAsPrinted

## 6. Context files

- `viewer.html`: `TITLES`, `question`, `choices`, `build` (the list for `order`, and the text of `#q`), `ending`, `PARTS`, and `drawHeap`, `openHeap` and `shutHeap` of spec 075.
- `ClaudeController.java`, `askOrder`: the first in the answer resolves last.
- `specs/071-results-and-room-on-the-page.md`: how the page tells results, and which height it has.
- `viewer.html`: where a hand is drawn (`p.hand`), `happenings` and `#fx` of spec 077, and the chime of spec 078.

**Looked up on 2026-12-30** in the last 1,486 saved games with a winner: 1,396 ended with a life of 0 or less in the last picture, 87 with an empty library and a line of Forge about it, and 3 with a concession.

Fixed since the friend games, so not here: the question about discarding says `you`, a spell on the stack says that it targets you, and Auras show on their creature (spec 075).

About 230 lines of code are expected.

## 7. Open questions

None
