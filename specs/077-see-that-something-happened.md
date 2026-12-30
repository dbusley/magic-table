---
id: "077-see-that-something-happened"
title: "See that something happened: damage, new creatures, movement, and pictures in the hand"
version: 1
status: draft
depends_on:
  - "056-card-pictures"
  - "073-no-lost-attack-and-no-lost-creature"
  - "076-play-from-the-middle"
produces: []
touches:
  - "viewer.html"
  - "tests/test_viewer.py"
  - "README.md"
  - "docs/ARCHITECTURE.md"
  - "specs/README.md"
---

# Spec 077: See that something happened: damage, new creatures, movement, and pictures in the hand

## 1. Purpose

After three games the friend who plays with the owner said that much on the page is easy to miss. Damage is a small gray word. `new` does not say that a creature cannot attack yet. Something happens and nothing moves. The cards in hand are names without a picture. This serves the "person against an AI or a friend" part of `INTENT.md`.

## 2. Non-goals

- Sounds, arrows, cards that fly from one place to another, and pictures of effects.
- Slowing the game down, or holding back a question until a movement ends.
- Any change to the table, the app or a picture file. No new request to another site.
- Cutting a card's picture down to its art.
- Movement in a replay that runs or jumps.

## 3. Interfaces

**`viewer.html`** has these functions, next to the others that need no page:

    function strength(card)           // {power:'4',toughness:'3',hurt:1}: toughness less damage, or null without one
    function happenings(before,after) // [{kind:'enter'|'hurt'|'gone'|'life'|'cast',id,name,n}], from two pictures

## 4. Behavior

### Damage

- The toughness on the card is what is left: a 4/4 with 1 damage shows `4/3`, with the `3` in red and bold. The word `1 damage` goes away.
- The box shows `4/4 with 1 damage`. A screen reader hears `4/4 with 1 damage, 3 left`.
- What is left can be 0 or less, for a creature that is still there. It is shown as it is.
- When the turn ends the damage is gone, as in the game, and the number is as before.
- Buttons and lists that name a creature write it in the same way, `Seasoned Cryomancer 4/3, 1 damage`. What the table sends and what a model reads do not change.

### Creatures that cannot attack yet

- In place of `new` the card has the sign `💫` before its other notes, at the size of its power, and its text is a little paler. The box says `Came this turn: it cannot attack or use abilities with the tap symbol yet.` A screen reader hears `summoning sick`.
- A creature with haste has no sign, since Forge does not count it. The sign goes when Forge says so.

### Movement

Between two pictures that follow each other in a live game:

| What happened | What the page does |
| --- | --- |
| A permanent enters | It drops in and has a gold edge that fades |
| A creature is damaged | It shakes, and `−2` in red rises from it |
| A creature leaves the battlefield | A pale copy fades where it stood, or nothing if the line below it has moved |
| A player loses life | Their half shakes once, the life total is red and larger, and `−3` rises from it |
| A player gains life | The life total is green, and `+3` rises from it |
| A spell or ability goes on the stack | Its entry is lit and grows once |

- Each lasts at most 600 milliseconds. A shake moves by at most 6 pixels. Nothing flashes more than once, so the page stays below three flashes a second.
- Several at once run together. Two pictures that come within 600 milliseconds do not queue: the newer one replaces the older.
- No movement changes the size or the place of a card, a button or the halves, or takes a click or the focus. What can be clicked can be clicked during it.
- With `prefers-reduced-motion` nothing moves. The colors and the `−2` are still there for the same time.
- `happenings` reads the two pictures that this player sees, and nothing else. A face-down card is never named.

### Pictures in the hand

- A card in your hand has its picture, whole and small, with its name and its cost beside it. The box has its text, as today.
- The picture is 36 by 50 pixels, and the card is as wide as in the hand today. If the whole hand does not fit in one line, the pictures go away before a second line comes. With nine cards at 1440 pixels they stay.
- A card without a picture has its name and cost, at the same height.
- Below 860 pixels of width there are no pictures in the hand.
- Pictures are asked for as they are for the battlefield. A friend has them once spec 074 is built, and until then has the names.
- In a game that was played by others, and in a replay, hands are as today.

### Other files

`README.md` and `docs/ARCHITECTURE.md` name these where they describe the page.

## 5. Acceptance criteria

- **AC-1** `strength` for a 4/4 with 1 damage, one with none, a 2/2 with 3, a card without toughness and a `*`.
  Check: tests/test_viewer.py::Page.test_damage_comes_off_the_toughness
- **AC-2** The card shows `4/3` with a red `3`, the box and the screen reader have both numbers, and the old word is nowhere.
  Check: tests/test_viewer.py::Page.test_the_card_shows_what_is_left
- **AC-3** The sign stands on a creature that cannot attack yet, on none with haste, and with its words for a screen reader.
  Check: tests/test_viewer.py::Page.test_a_new_creature_has_a_sign
- **AC-4** `happenings` gives every row of the table, several at once, and an empty list for two equal pictures, for the first picture and for a face-down card's name.
  Check: tests/test_viewer.py::Page.test_what_happened_between_two_pictures
- **AC-5** During a movement every card keeps its box in the layout, a click on it still answers, and the focus stays. After it no trace is left on the page.
  Check: tests/test_viewer.py::Page.test_a_movement_disturbs_nothing
- **AC-6** Nothing moves in a replay, after a jump, or with `prefers-reduced-motion`, where the colors stay.
  Check: tests/test_viewer.py::Page.test_when_nothing_moves
- **AC-7** The hand has pictures, names and costs, a card without a picture has the same height, and a hand that is too wide loses the pictures and stays one line.
  Check: tests/test_viewer.py::Seat.test_the_hand_has_pictures
- **AC-8** At 1440 by 813 and 1280 by 720 with nine cards in hand and five creatures on each side, both names and life totals are in sight and the hand is one line. The pull request has the heights and pictures of each movement.
  Check: manual: the headless browser.
- **AC-9** It helps and does not annoy.
  Check: manual: a whole game against Forge's AI with an attack, a block, burn on a creature that survives and one that does not.

## 6. Context files

- `viewer.html`: `card`, `losses`, `lives`, `draw`, `fit`, `pictures`, `point`, and the styles of `.c`, `.h` and `.life`.
- `specs/056-card-pictures.md`: a picture is shown whole, and nothing lies on it.
- `Card.isSick` in Forge: false with haste.

About 220 lines of code are expected, all in `viewer.html`.

## 7. Open questions

1. **Should the page really shake?** It is the plainest sign that you were hit, and some people do not like it. Suggestion: yes, only the half of the player who loses life, once and short, and never for those who turned movement off in their system.
2. **Which sign for a creature that cannot attack yet?** `💫` is the dizzy star, `😵‍💫` is the dizzy face, which older computers show as two signs. Suggestion: `💫`.
3. **Should the hand show the whole card or only its art?** Scryfall allows a cut picture only with the artist's name beside it, which takes the room that was saved. Suggestion: the whole card, small.
