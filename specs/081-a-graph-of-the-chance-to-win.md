---
id: "081-a-graph-of-the-chance-to-win"
title: "A graph of the chance to win"
version: 1
status: draft
depends_on:
  - "072-win-probability-on-the-page"
produces: []
touches:
  - "viewer.html"
  - "tests/test_viewer.py"
  - "tests/test_layout.py"
  - "README.md"
  - "docs/ARCHITECTURE.md"
  - "specs/README.md"
---

# Spec 081: A graph of the chance to win

## 1. Purpose

Since spec 072 a player's bar says `62% to win`, for the turn on screen. Whoever wants to know when a game turned has to step through all of it and remember the numbers. A line over all turns shows it at once, and a click goes to that turn. It serves "follow what is happening and why" in `INTENT.md`, and helps to find the moment worth talking about in a finished game.

## 2. Non-goals

- Another model, other numbers, or a number where spec 072 has none.
- A model that knows both hands, for replays. That is a spec of its own.
- Marking a move as a mistake, or saying what caused a change. The chance belongs to a turn and not to a move.
- A number after each attacker or spell.
- The graph for a friend, in Brawl and commander, in the list of games, or in a file.
- Graphs over many games.
- Any change to the app, the table or Python.

## 3. Interfaces

**`viewer.html`** has this function, next to the others that need no page:

    // One entry for each turn that has pictures, in order. at: the place of its picture in frames, as startOf finds it.
    // turn: "Ben's turn 4". odds: what chances() gives for that turn, {} without a number
    function curve(game,frames)   // [{at,turn,odds}]

| Element | What it is |
| --- | --- |
| `#odds` | A button `Chance` in the footer, before the speed, with `aria-expanded` and `aria-controls="curve"` |
| `#curve` | The strip with the graph, above the footer. Hidden at first. |

## 4. Behavior

### Which numbers

Only those that the bars show, from `chances` of spec 072. So the rules of that spec hold here without being written again:

| Page | The graph |
| --- | --- |
| A finished game, and a game between two computer players | One line, Ada's chance. Ben's is the rest to 100%. |
| A person's own game while it runs | One line, their own chance, from their own view |
| The friend's page, a game with a friend, Brawl and commander | No button and no graph |

- A turn's entry uses the picture that `startOf` finds with all pictures of that turn that the page has. For a turn that goes on in a live game that is the latest one, so its point can still move.
- `chances` gives nothing for the last picture of a game with a result. A turn whose only picture is that one has no point.
- A turn without a number is a gap in the line, not a zero and not a straight line across.
- **With fewer than two points there is no button.**

### The strip

- 72 pixels high, as wide as the footer. The turns stand side by side at equal distances, whatever number of pictures they have.
- From 0% at the bottom to 100% at the top, with a thin line at 50%.
- At the left: `Ada` at the top and `Ben` at the bottom, because the line is near the one who is ahead. In a person's own game: `You win` at the top and `You lose` at the bottom.
- A vertical line marks the turn on screen. What comes after it is pale, also in a finished game.
- **A click on the strip goes to the nearest turn**, to the first picture that has the number, as the slider would. In a live game that is looking back, and `Live` goes on.
- Pointing at it shows `Ben's turn 4: Ada 62%, Ben 38%`, or `Ben's turn 4: you 62%`, in the words of `chanceText` without `to win`. A turn without a number says `Ben's turn 4: no number`.
- Below the graph's text for screen readers is one sentence with the first, the lowest, the highest and the last number, each with its turn. The strip is not a stop for Tab: the slider reaches every picture already, and the bars say the number.
- The text of spec 072 that explains the estimate, with its sentence about a deck it has never seen, is what pointing at the button shows.

### Room

- The strip is closed at first, on every page and for every game. `Chance` opens and closes it. The choice stays for the next game on the same page, and is not kept in the browser.
- When it is closed, nothing on the page has another height than today.
- When it is open, the board measures itself again as after a change of the window's size. A question that waits is not lost, and marks stay.
- In a window of 860 pixels or less the button and the strip are there too, and the page scrolls as today.

### How it is drawn

As SVG elements made with `createElementNS`, and text with `textContent`. No library, no `canvas`, no request, and nothing that the content security policy has to allow. A game's points are worked out again only when the page has new pictures or another game, because one draw must not cost more in a long game.

### When things go wrong

- An error in `curve` or while drawing hides the button and the strip. It never stops the board from drawing.
- A picture that lacks something gives a gap, as it gives no number in the bar today.

### Other files

- `README.md`: one sentence where it describes the page.
- `docs/ARCHITECTURE.md`: the row of `viewer.html`.
- `specs/README.md`: the backlog item.

## 5. Acceptance criteria

- **AC-1** `curve` has one entry for each turn, with the place, the words and the numbers that the bars show for that turn, for a finished game, a live game between computer players, and a person's own game that runs.
  Check: tests/test_viewer.py::Page.test_the_curve_has_the_numbers_of_the_bars
- **AC-2** A turn without a number is a gap, and fewer than two points, a friend's game, a friend's page and a game with a commander have no button.
  Check: tests/test_viewer.py::Page.test_when_there_is_no_curve
- **AC-3** In a person's own game that runs, neither the strip nor its texts have the other player's number or anything about their deck.
  Check: tests/test_viewer.py::Seat.test_the_curve_tells_only_your_own_chance
- **AC-4** A click goes to the nearest turn's picture, the mark follows the slider, and what comes after it is pale.
  Check: tests/test_viewer.py::Page.test_a_click_on_the_curve_goes_to_the_turn
- **AC-5** The button opens and closes the strip, the choice stays for the next game, and a waiting question with marks is the same afterwards.
  Check: tests/test_viewer.py::Seat.test_the_curve_opens_beside_a_question
- **AC-6** Closed, the page has the same heights as before. Open, both names and life totals are in sight at 1440 by 813 and 1280 by 720.
  Check: tests/test_layout.py::Layout.test_the_curve_takes_no_room_when_closed
- **AC-7** An error in it leaves the board as it is.
  Check: tests/test_viewer.py::Page.test_a_broken_curve_stops_nothing
- **AC-8** It is easy to read in a real game.
  Check: manual: open three finished games of 10 to 20 turns, find the turn on which each was decided, and click on it. Then look at it in a game of your own.

## 6. Context files

- `viewer.html`: `startOf`, `viewOf`, `chance`, `chances`, `chanceText`, `ownTurns`, `draw`, `fit`, `go`, and the footer.
- `specs/072-win-probability-on-the-page.md`, "Whose number is shown" and "When there is no number".
- `docs/adr/0009-*.md`: the page works out the chance.
- `tests/test_layout.py`: how the heights are measured.

About 80 lines of code are expected, all in `viewer.html`.

## 7. Open questions

1. **Is the strip closed at first?** Open, it takes 72 pixels from the board, which matters in a window 720 high. Suggestion: closed, with the button `Chance` in the footer.
2. **Does a finished game show the whole line at once?** It gives away who wins before you have watched the game. The list of games already does. Suggestion: yes, with the part after the turn on screen pale.
3. **Is it there in your own game while you play?** It shows only your own line, from what you can see, as the number in your bar does. Suggestion: yes.
