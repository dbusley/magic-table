---
id: "076-play-from-the-middle"
title: "Play from the middle: no panel at the bottom, and phases that can be clicked"
version: 1
status: draft
depends_on:
  - "038-a-persons-seat"
  - "046-click-cards-and-follow-the-game"
  - "071-results-and-room-on-the-page"
  - "072-win-probability-on-the-page"
  - "073-no-lost-attack-and-no-lost-creature"
produces: []
touches:
  - "viewer.html"
  - "tests/test_viewer.py"
  - "README.md"
  - "docs/ARCHITECTURE.md"
  - "specs/README.md"
---

# Spec 076: Play from the middle: no panel at the bottom, and phases that can be clicked

## 1. Purpose

After three games the friend who plays with the owner said that the controls at the bottom are far from where the game happens. A card in hand can be clicked, and the same card is a button in the panel below, which is there twice. The panel takes up to a third of the page, and the creatures get what is left. This serves the "person against an AI or a friend" part of `INTENT.md`.

## 2. Non-goals

- Any change to the table, the app, the answers that are sent, or when a person is asked.
- An answer that skips a question the player has not seen. One click is one answer.
- Stops that a player sets for later turns, and passing by itself.
- Dragging cards, arrows, sounds and shortcuts on the keyboard. Tab, Enter and space work as today.
- Moving the panel on the right, or the bar for replays at the foot of the page.
- Pages without a person's seat. They look as today.

## 3. Interfaces

**`viewer.html`** has these functions, next to the others that need no page:

    function needsButton(choice,view)  // whether an entry of choices(view) needs a button of its own, because no card on the page answers it
    function phaseMoves(view)          // {'Attack':{id:'pass',hint:'...'}}: the phases that one answer leads to, or {}

**The middle.** `#ask` moves out of the grid of the page into `#table`, between the phases and your half. It holds the stack (`#mid`), the question and the buttons. The ids of the parts in it stay.

## 4. Behavior

### The middle

    [ phases                                                        ]
    [ stack ] [ the question                 ] [ Attack with all ] [ Done ]

- One strip, between the two halves, for a person who plays. The stack is on the left and takes the room of one entry when it is empty. Then the question, then the buttons, with the one that goes on at the right end.
- Its height is that of the stack today plus one line, and is the same for every question that fits. So the halves do not jump when a question comes or goes. While you wait it says `Waiting for Ada`.
- A question with more buttons than fit opens them as a window over the board, against the strip, which scrolls in itself. This is so for a long list of names, for ordering cards, for a card name to type, and for lands that you tap yourself. The window can be folded to one button, so that the board can be read, and it opens again with the same picks.
- What went wrong, what was shown to you and what went by without a question stay in the strip as one line. `Since your last choice` opens over the board.
- `Concede` and `What Forge decides for you` move to the top of the page, beside `New game`.
- Below 860 pixels of width the strip is as wide as the page, and the question stands above the buttons.

### What still has a button

A choice has no button when a card on the page answers it: the card is on screen with a gold edge, and a click, Enter or space on it gives this choice or opens its short list. This is what spec 046 built.

| Choice | Button |
| --- | --- |
| Play or cast a card in your hand, or one in a pile that lies beside it | No |
| Use an ability of a permanent | No |
| An attacker, a blocker, a target or a card to discard, on the page | No |
| A player as a target | No, the player's name answers |
| A card that is not on the page, such as one from a library or their hand | Yes, in the window |
| Yes or no, a mode, a number, a type, a color, an order, a card's name | Yes |
| `Attack with all`, `No attack`, `No block`, `None`, `Done`, `Start over` | Yes |
| Passing: `OK`, `To combat`, `End turn` and what they are today | Yes |

- A choice whose card cannot be found on the page has a button. Nothing that can be answered today becomes impossible.
- The question says what to do where the buttons used to show it, such as `Choose a target for Burst Lightning. Click it.`
- For attackers and blockers the strip says how many are picked: `2 attackers`. `Done` keeps its place.
- With a screen reader, a card's name is what the button's was. The order of Tab is: the strip, your hand, your half, the other half.

### The phases

While you are asked what to play, and you are not looking back, some phases answer. They get a gold edge and their words are always shown. All others look as they do now and do nothing.

| You are in | Click on | The same as |
| --- | --- | --- |
| Your first main phase, empty stack | `Attack` | `To combat` (`pass`) |
| Your first main phase, empty stack | `End` | `End turn` (`turn`) |
| Your attack question | `Main 2` | `No attack` (`none`), if no attacker is picked |
| Your second main phase, empty stack | `End` | `End turn` (`pass`) |
| Anything on the stack, or the other player's turn | none | |

- The warning about a land that you can still play comes as with the button.
- The words of the button for the same answer are the hint of the phase.
- Clicking a phase never sends two answers. From the first main phase `Main 2` does nothing, because that would answer the attack question unseen.
- Looking back, and in a replay, a click on a phase goes to the next picture with that phase, as today.
- The buttons for passing stay, for those who do not find the phases.

### When things go wrong

A lost connection, a question that is taken back, an answer that the table refuses, a click in the first 400 milliseconds and a double click behave as today: the strip shows the line that the panel showed.

### Other files

- `README.md`: the text on playing in the browser, where it names the panel.
- `docs/ARCHITECTURE.md`: the row of `viewer.html`.

## 5. Acceptance criteria

- **AC-1** `needsButton` gives the table under "What still has a button", with a card in hand, in a graveyard beside the hand, on the battlefield, in a library, and one whose card is not in the view.
  Check: tests/test_viewer.py::Seat.test_what_still_needs_a_button
- **AC-2** For every saved question of a person's games in the tests, each choice can be answered with the mouse and with the keyboard, by a card or a button, and the answer that is sent is the same as before.
  Check: tests/test_viewer.py::Seat.test_every_choice_can_still_be_answered
- **AC-3** `phaseMoves` gives the table under "The phases" and nothing in all other cases.
  Check: tests/test_viewer.py::Seat.test_a_phase_is_an_answer
- **AC-4** One click on a phase sends one answer. With a land left it asks first, in the first 400 milliseconds it does nothing, and looking back it browses.
  Check: tests/test_viewer.py::Seat.test_a_click_on_a_phase
- **AC-5** The strip is between the halves and has the stack, the question and the buttons. Concede is at the top, and nothing of the seat is below your half but the bar for replays.
  Check: tests/test_viewer.py::Seat.test_the_strip_is_in_the_middle
- **AC-6** A long list opens over the board, folds and opens again with its picks, and Done sends them.
  Check: tests/test_viewer.py::Seat.test_a_long_list_opens_over_the_board
- **AC-7** Refusals, a lost connection, what was shown and `Since your last choice` are in the strip.
  Check: tests/test_viewer.py::Seat.test_the_strip_says_what_the_panel_said
- **AC-8** A page without a person's seat looks as before.
  Check: tests/test_viewer.py::Page.test_no_strip_without_a_seat
- **AC-9** At 1440 by 813, 1280 by 720 and 900 by 700 the halves keep their heights from the question for the main phase to attackers, to a target, to waiting and back. Both names and life totals are in sight. With five creatures on each side no card of either is cut off at 1440 by 813. The pull request has the heights before and after, and pictures.
  Check: manual: the headless browser.
- **AC-10** It can be played.
  Check: manual: a whole game against Forge's AI, with an attack with several creatures, a block, a target, a card with modes and one search through a library, and once without a mouse.

## 6. Context files

- `viewer.html`: `panel`, `build`, `mark`, `clicks`, `openList`, `phases`, `share`, `fit`, and the styles of `#ask`, `#moves`, `#pass` and `#mid`.
- `specs/046-click-cards-and-follow-the-game.md`: what a click on a card does. This spec takes back its line that every card has a button too.
- `specs/073-no-lost-attack-and-no-lost-creature.md`: `Done` stays in its place while attackers are picked.

About 260 lines of code are expected, all in `viewer.html`.

## 7. Open questions

1. **Should the panel at the bottom go away completely?** Some questions have no card to click, such as yes or no and modes. They need buttons somewhere. Suggestion: yes, it goes away. The strip in the middle has the few buttons that are left.
2. **Should the buttons for cards on the page go too?** They are there twice today, but they also list everything you can do in one place. Suggestion: they go. The gold edge shows what can be clicked.
3. **What does a click on `Main 2` do in your first main phase?** It would skip the attack without asking. Suggestion: nothing. Click `Attack`, then `Main 2`.
4. **Do the buttons for passing stay beside the phases?** `OK` has to, since no phase means it. Suggestion: they all stay, small, in the strip.
