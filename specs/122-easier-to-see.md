---
id: "122-easier-to-see"
title: "Mana as signs, piles as buttons, and creatures that die in sight"
version: 1
status: draft
depends_on:
  - "093-lands-at-a-glance"
  - "117-a-done-button-you-cannot-miss"
produces: []
touches:
  - "viewer.html"
  - "tests/test_viewer.py"
  - "tests/test_layout.py"
  - "README.md"
  - "specs/README.md"
---

# Spec 122: Mana as signs, piles as buttons, and creatures that die in sight

## 1. Purpose

On 2027-01-01 four games were played through the real page: by a new player, by the owner with a friend, and by two computers. These things were hard to see:

- Costs are written as `{1}{R}`. Nobody writes them so on a card.
- The graveyard was hard to find. It is a small gray word among others in a player's bar.
- A creature that dies leaves a pale copy for 0.6 seconds, or nothing at all when the cards moved.
- Basic lands have no picture, while all other lands have one since spec 093.

This serves "follow what is happening and why" in `INTENT.md`.

## 2. Non-goals

- What the table tells or asks: specs 123 and 124, from the same games.
- Pictures from outside for the signs. The page draws them itself.
- Another window for the cards of a pile, or another order in it.
- Sounds. Those of spec 078 stay as they are.
- What models, Claude agents and Forge's AI read. They go on reading `{1}{R}`.

## 3. Interfaces

None outside `viewer.html`. In it, between `// pure:start` and `// pure:end`:

    // A text in pieces, in order: a string, or {sign, say} for a mana sign. 'Pay {1}{R}.' is ['Pay ', {sign:'1', say:'1'}, {sign:'R', say:'red'}, '.']
    function signs(text)

`sign` is what stands between the braces. What `signs` does not know stays in the text as it is, with its braces.

## 4. Behavior

### Mana signs

- Wherever the page shows `{1}{R}` to a reader, it draws round signs: on cards, buttons, in questions, in the window for a card, in the stack, in the lists and the log, in a replay and in the deck builder's list of cards. Text that a person types stays as typed.
- The signs are those of the lands (spec 093), with the same colors and the letter in them. So nobody needs to tell colors apart.

| In the text | The sign | Said as |
| --- | --- | --- |
| `{W}` `{U}` `{B}` `{R}` `{G}` `{C}` | the letter on its color | `white`, `blue`, `black`, `red`, `green`, `colorless` |
| `{0}` and higher, `{X}` | gray, with the number or X | the number, or `X` |
| `{W/U}`, `{2/W}` | two halves with both | `white or blue`, `2 or white` |
| `{W/P}` | the color, with `P` beside the letter | `white or 2 life` |
| `{T}`, `{Q}` | gray, with an arrow to the right, or to the left | `tap`, `untap` |
| `{S}`, `{E}` | gray, with the letter | `snow`, `energy` |

- A screen reader reads the words of the last column and never braces.
- A sign is as high as a capital letter of its line and a little more. It makes no line higher, and a cost is never broken between two lines.
- Bubbles that the browser draws itself can hold no signs. They keep the braces.

### Graveyard and exile are buttons

- Each player's bar has two buttons, `Graveyard 7` and `Exile 2`, which look like buttons: an edge, a darker ground, and white letters of at least 14 pixels. They are at least 28 pixels high, and 40 in a window of up to 860 pixels.
- Both are always there, also with 0. With 0 they are dim, and the window that a click opens says `There is nothing here.`, as today for an empty graveyard.
- They stand at the same place in the bar the whole game: directly after the life and the name, before the cards in hand. Their width leaves room for two digits, so that nothing moves when a card is added.
- A click, Enter and the list at the mouse do what they do today.
- The bar stays one line at 1280 and wider, and two below. If room is short, the words at the end of the bar are cut, never these buttons.

### Basic lands have their pictures

- A basic land is a card with its picture, exactly as a nonbasic one (spec 093). Snow-covered ones and Wastes too.
- **Equal lands are one card with their number**, such as `3`, large at the left above the picture. Tapped and untapped ones stay apart.
- If a half is full, its basic lands become tiles first, then the nonbasic ones, and only then do creatures lose their pictures. So lands still cost no creature its picture.
- Without a picture, or with pictures turned off, a basic land is the tile of today.

### A creature that dies

- When a creature goes from the battlefield to a graveyard, its card crumbles at the place where it lay: it breaks into small pieces that fall and fade, in 0.9 seconds. If it goes to exile, it fades to white in the same time and nothing falls.
- It is shown also if the other cards have moved together since. The pieces lie above the cards and take no clicks.
- **Several at once go one after another**, from left to right, yours after the other player's. The first starts at once and each next one 0.3 seconds later. All together take 3 seconds at most: with many, the time between them gets shorter.
- Nobody waits for it. Questions, buttons and clicks work meanwhile. The next picture of the board ends what is still going on, if a creature dies in it too.
- **Whether it died is what the log says,** not what lies in the graveyard: a token that dies is in none. If some of several equal tokens die, as many crumble, and the card of the others stays.
- A creature that goes to a hand, a library or the command zone has the pale copy of today. So has a planeswalker, an artifact or an enchantment.
- With reduced motion set on the computer nothing crumbles. As today, the list says what died.
- In a live game and for a step forward in a replay, and not for a jump or a step back.

### Two small things

- A page whose link does not work says what to do: `This link does not work. Ask your friend for a new one.` It says the same for a wrong, an old and an empty link.
- If a window with choices can be scrolled, its lower edge says so as long as there is more below: a soft shadow and `More below`. A click on it scrolls on. It covers no button.

### When something goes wrong

If a text has braces that `signs` cannot read, they stand there as today. If the page cannot find where a creature lay, nothing crumbles and the list says what died.

## 5. Acceptance criteria

- **AC-1** `signs` gives the pieces of the table above, several in a row, signs in the middle of a sentence, and unknown or open braces as text.
  Check: tests/test_viewer.py::Page.test_signs_in_a_text
- **AC-2** No `{` is left in what a reader sees: a card in the hand, a button, a question with a cost, the window for a card, the stack, the lists, the log, a replay and the deck builder. The words for a screen reader are those of the table.
  Check: tests/test_viewer.py::Seat.test_no_braces_on_the_page
- **AC-3** A name or a rules text with HTML in it stays text beside signs.
  Check: tests/test_viewer.py::Seat.test_signs_are_no_html
- **AC-4** Signs make no line higher, and no cost is broken, at 1440x813 and 390x844.
  Check: tests/test_layout.py::Layout.test_signs_fit_their_line
- **AC-5** Both buttons are in each bar with 0, 1 and 23 cards, have the sizes above, stand at the same place, and nothing covers them, at 1440x813, 1280x720, 1024x700 and 390x844. The bar has one line at 1280 and wider and two below, with a commander too.
  Check: tests/test_layout.py::Layout.test_piles_are_buttons
- **AC-6** Click, keyboard and the list at the mouse work as before. With 0 cards the window says so.
  Check: tests/test_viewer.py::Seat.test_open_a_pile
- **AC-7** Basic lands are cards with a picture and a number. With a full half they become tiles before nonbasic lands do, and no creature loses a picture that it has without them.
  Check: tests/test_layout.py::Layout.test_basic_lands_have_pictures
- **AC-8** One creature crumbles where it lay, also when the row has closed up, and one that is exiled fades. Of twelve, the last one is gone after 3 seconds at most. The order is the one above. A token that dies crumbles, two of five equal tokens do while the others stay, and a creature that goes to a hand does not.
  Check: tests/test_layout.py::Layout.test_creatures_die_in_sight
- **AC-9** While creatures crumble, a click on a card below them counts, and a question can be answered. With reduced motion, for a jump in a replay and for a step back nothing crumbles.
  Check: tests/test_layout.py::Layout.test_dying_holds_nobody_up
- **AC-10** The sentence for a wrong link.
  Check: tests/test_viewer.py::Seat.test_a_wrong_link_says_what_to_do
- **AC-11** `More below` is there only while there is more below, covers no button and scrolls on a click, at 1440x813 and 390x844.
  Check: tests/test_layout.py::Layout.test_more_below
- **AC-12** One game through the real page with card pictures on: signs can be read, the graveyard is found at once, and a board wipe is pleasant to look at.
  Check: manual: an agent plays it, and the owner looks at it in the next real game

## 6. Context files

- `viewer.html`: `pip`, `MANA` and `COL` (the signs of spec 093), `lands`, the loop that makes `.pile` in the bar, `.ghost` with `copies` and `lay`, `#nolink`, and every place that puts a cost or a rules text on the page.
- `tests/test_layout.py`, `movement`: how the tests hold short effects still.
- Spec 117 for the place of the main button. Spec 101 is built later and sets the height of the bar: the two buttons stay in it.
- **Sentences of older specs that this one changes.** In 093: basic lands are no longer always tiles (section 4, AC-4 and AC-12), and they become tiles before nonbasic ones (AC-14). In 077, for a creature that dies or is exiled: `Each lasts at most 600 milliseconds`, `Several at once run together`, `or nothing if the line below it has moved`, and only in a live game. All other effects of 077 stay as they are.
- `tests/test_viewer.py`: `landPictures` says today that a Swamp has no picture.

About 260 lines of code are expected.

## 7. Open questions

1. **Are equal basic lands one card with a number?** Five Plains as five cards take the room of five creatures. Suggestion: one card with a large `5`, tapped ones apart.
2. **How long may a board wipe take?** One after another is easier to follow, but it must not get tiresome. Suggestion: 0.9 seconds for one creature and 3 seconds for any number, and nobody has to wait for it.
3. **Is `Exile 0` always there?** Today it comes with the first exiled card. Suggestion: yes, so that both buttons are always at the same place.
