---
id: "111-both-commanders-in-sight"
title: "Both commanders in sight, as whole cards"
version: 1
status: draft
depends_on:
  - "056-card-pictures"
  - "062-play-with-a-commander-in-the-browser"
  - "101-commander-and-the-board-in-view"
produces: []
touches:
  - "viewer.html"
  - "tests/test_viewer.py"
  - "tests/test_layout.py"
  - "README.md"
  - "specs/README.md"
---

# Spec 111: Both commanders in sight, as whole cards

## 1. Purpose

In Brawl and Commander the game turns on two cards, and the page shows them as two lines of text. The whole card appears only while the mouse rests on a name. The owner asked on 2027-01-01, after playing: show the full card without pointing at it.

After this spec both commanders stand at the top of the right column for the whole game, as whole cards. The board loses no room for it. This serves "follow what is happening and why" in `INTENT.md`.

## 2. Non-goals

- Large pictures of other cards on the board. In these formats twenty cards and more are out, and the board would have to scroll.
- Casting the commander by a click on its large card. That is done with its card beside the hand, as today.
- Games without a commander. Their page does not change.
- New data from the table or the app. Everything is in the pictures of the game already, with what spec 101 adds.
- Narrow pages, 860 pixels and below. They keep the line in the bar, which shows the card when it is pointed at or tapped, as today.

## 3. Interfaces

**In `viewer.html`**, between `// pure:start` and `// pure:end`:

    // The commanders to show large: [{who, name, line}], first those of the player at the top of the board. [] in a game without any
    function leaders(players)

**Element** `#leaders`, the first thing in the right column, above `Since your last action` and `What happened`. `hidden` in a game without a commander.

## 4. Behavior

**What is shown**

- The commander of the player at the top of the board on the left, the one of the player at the bottom on the right, side by side. The name of the player stands above each card.
- Each is the picture of the whole card, without anything on it. It is never cut, faded, turned or colored.
- Without a picture, because pictures are off or this one is not there, it is a card of text as in spec 095: name, cost, type and rules text, with power and toughness.
- Below the card stands one line, `line`:

| Where the commander is | The line |
| --- | --- |
| In the command zone | `Command zone, {4}{W} to cast` |
| On the battlefield, on the stack, in a graveyard, in exile | `On the battlefield`, `On the stack`, `In the graveyard`, `In exile` |
| Anywhere else | `cast 2 times`, or nothing if it was never cast |

- A player with two partners has both, side by side in their half.
- Pointing at a card shows the large one with its text, as everywhere on the page. With the keyboard it can be reached and read, too.

**Room**

- At 1440x813 each card is about 150 by 209 pixels. The picture and the name can be made out at that size. For the rules text one still points at it.
- `What happened` keeps a height of at least 160 pixels. If the window is too low for that, the cards get smaller. Below 100 pixels of width they are not shown, and the bar says it all as today.
- The size is set by the window, never by the state of the game. Nothing in the column moves when a commander changes its place.
- The board, the strip with the question and the hand have the same size as without the cards.

**When it is there.** From the first picture of a game to the last, also for who watches, for a friend, after the end and in a replay. In a replay the line goes by the picture that is shown.

**Hidden information.** Who the commanders are is open to all from the start. Where one is, is not: in a hand, in a library and face down the line is the same, letter for letter, for both players.

**When something goes wrong.** A replay from before spec 101 does not say which card on the battlefield is the commander. Then the line is that of "anywhere else". A replay from before spec 041 has no commanders, and `#leaders` stays hidden.

## 5. Acceptance criteria

- **AC-1** `leaders` gives the right entries and lines for every row of the table, for two partners, for the same commander on both sides, and `[]` without a commander. A token copy or another card of the name does not count as the commander.
  Check: tests/test_viewer.py::Page.test_leaders
- **AC-2** In a hand, in a library and face down the line is the same for both seats and for who watches.
  Check: tests/test_viewer.py::Page.test_leaders_tell_no_place
- **AC-3** The element shows both whole pictures, or cards of text without pictures. Nothing lies over a picture. Names with HTML in them stay text. Pointing at one shows its card.
  Check: tests/test_viewer.py::Page.test_leaders_are_whole_cards
- **AC-4** At 1440x813, 1280x720 and 1024x700 `What happened` has at least 160 pixels, both cards are whole, and the board, the strip and the hand are as large as without the element. At 390x844 it is not there.
  Check: tests/test_layout.py::Layout.test_leaders_take_no_room_from_the_board
- **AC-5** Nothing in the column moves when the commander is cast, dies and goes back to the command zone.
  Check: tests/test_layout.py::Layout.test_leaders_stay_where_they_are
- **AC-6** A game without a commander has the page of before, and the element is hidden.
  Check: tests/test_viewer.py::Page.test_no_leaders
- **AC-7** It helps.
  Check: manual: play a few turns of Brawl with pictures on

## 6. Context files

- `viewer.html`: `commanders`, `picture` and `pictures` (spec 056), `face` (spec 095), `newest`, which puts `#since` into the right column, and the style of `aside`.
- Spec 101: `cm` marks a commander in a picture, and the entry in the bar must not tell where a hidden one is.
- Spec 041: `cz`, `cmd` and `cd` of a player in a picture.

## 7. Open questions

1. **How large?** Side by side in the right column each card is about 150 pixels wide: you see the picture, the name and the size, but the small rules text is hard to read. One above the other they would be readable, but then nothing is left of "What happened". Suggestion: side by side, and pointing at one still shows it large.
2. **Should the opponent's commander be there too?** Both take the same height as one, and the other one is the card you most often look up. Suggestion: both.
