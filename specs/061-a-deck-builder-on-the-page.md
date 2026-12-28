---
id: "061-a-deck-builder-on-the-page"
title: "The deck builder on the page"
version: 1
status: draft
depends_on:
  - "045-play-in-the-browser"
  - "055-small-fixes-and-a-double-click"
  - "056-card-pictures"
  - "060-your-own-decks-in-the-app"
produces: []
touches:
  - "viewer.html"
  - "tests/test_viewer.py"
  - "README.md"
  - "docs/ARCHITECTURE.md"
  - "docs/java-move.md"
  - "specs/README.md"
---

# Spec 061: The deck builder on the page

## 1. Purpose

The last of three parts of step Q, and the one a player sees. Paste a deck from Arena, see what is wrong with it, edit it, save it, play it, and copy it back out. It serves "start a game from the browser in under a minute" in `INTENT.md`, for a deck of your own.

It is built after 058, because both change `viewer.html`. 058 is not in `depends_on`, because it is not on `main` yet.

## 2. Non-goals

- Any change to Java or Python programs. Spec 060 has all the routes.
- Card search, pictures of cards in the builder, a mana curve, and suggested swaps. Those come later in item 21, or with item 19.
- Buttons that add or take away one card.
- Reading the clipboard. The browser would ask for permission, and pasting with the keyboard does not need it.
- Deleting a deck.
- The builder in `app.py`. It has no routes for it, so it shows no button.

## 3. Interfaces

In the New game window, beside Cancel, stands a button `decks` with the text `Your decks`. It is hidden unless `/options` has `builder`.

It opens `<dialog id="builder">`:

| Element | What it is |
| --- | --- |
| `#b_open` | A select: `New deck`, then the player's own decks, then those of the repository |
| `#b_name` | The name, up to 40 characters |
| `#b_format` | A select with the formats of `/decks` |
| `#b_text` | A `textarea` with the deck, with the label `Deck, as Arena exports it` |
| `#b_said` | What the last check found, `role="status"` |
| `#b_problems` | The list of problems |
| `#b_check`, `#b_save`, `#b_copy`, `#b_play`, `#b_close` | The buttons `Check`, `Save`, `Copy`, `Play it`, `Close` |

Between `// pure:start` and `// pure:end`:

    // The sentence about an answer of /check or /save, for a format's name.
    function checked(answer, format)
    // One problem as text: "Line 3: Black Lotus is banned in Commander" or "The deck should have at least 60 cards".
    function problem(p)

## 4. Behavior

### Opening

- The New game window closes, and the builder opens in its place, with the lists of `/decks`. If they cannot be read: `Magic Table is not running any more. Start it again.`
- It begins with `New deck`: no text, no name and the format Standard. The text has the focus.
- Choosing a deck loads its text, name and format. A deck of the repository can be read and changed, but saving makes a deck of the player's own. So its name is left empty.

### Check

- `Check` sends the text and the format. Until the answer comes, `#b_said` says `Checking...`, and Check, Save and Play it are switched off. It takes about 3 seconds.
- If the answer is `usable`, its tidy text replaces the text in the box. If the name is empty and the answer has one, that one is filled in.
- `#b_said` is one of these:

| Answer | Sentence |
| --- | --- |
| `error` | The error |
| No problems | `This deck fits Standard. Deck 60, sideboard 15.` |
| Problems, usable | `This deck does not fit Standard yet. Deck 58, sideboard 0.` |
| Not usable | `Some lines could not be read.` |

- For `any` it says `This deck can be played.` and `This deck cannot be played yet.` In Brawl and Commander the counts are `Commander 1, deck 99.`
- Each problem is one item of the list. One with a line is a button that selects that line in the box.
- If the player changes the text or the format while a check runs, its answer is thrown away. `#b_said` is then empty, and nothing in the box is replaced.
- After any change the last result goes away, so an old "fits" never stands beside a new text.

### Save

- `Save` sends the text, the format, the name and the id of the opened deck. The answer is shown as after Check. When the deck was saved, the sentence begins with `Saved.`
- The saved deck is then the opened one, and the lists are read again. So a second Save writes to the same file.
- An error, such as a name that is taken, stands in `#b_said`, and the text stays as it is.

### Copy

- `Copy` puts the text of the box, exactly as it is, on the clipboard and says `Copied. In Arena, press Import in your decks.` After a Check or a Save the box holds Arena's format.
- It sends nothing, so it works at once and the browser allows it.
- If the browser refuses, the text is selected and the sentence is `Press Cmd+C or Ctrl+C to copy.`

### Play it

- It saves first, as Save does. If the deck was saved and has no problems, the builder closes, and the New game window opens with this deck for Ada and `Me` as her pilot. The player picks the opponent and presses Start.
- Otherwise the builder stays open and says why.
- In Brawl and Commander it is switched off, and beside it stands `The menu plays Constructed games only for now.`

### Closing

- `Close` and Escape go back to the New game window.
- If the box has changes since the last save or since it was opened, the page asks first, with the window of Stop and Concede: `Close without saving this deck?`, `Close it`. The same question comes, with `Open it`, before another deck is loaded.
- A set that is running goes on. The builder does not open by itself, and an error of a set does not open the New game window over it. It opens once the builder is closed.

### Safety and keys

- Names, texts and problems come from files and from pasted text. They are shown with `textContent` and `value` only.
- The space bar, Return and Escape do nothing to the game behind the window while the builder is open.
- In a window 600 pixels wide everything can be reached, and the text keeps at least 8 lines.

### Other files

- `README.md`: a part "Your own decks" with the steps from Arena and back, the formats, and what is not checked.
- `docs/ARCHITECTURE.md`: the builder in the row of `viewer.html`.
- `docs/java-move.md`: step Q is built. `specs/README.md`: item 21 names what is left, card search and the link to item 19.

About 130 lines in one code file.

## 5. Acceptance criteria

- **AC-1** The button is there with `builder` and not without it. It opens the builder with a new deck, and with the decks of `/decks` in their order.
  Check: tests/test_viewer.py::Seat.test_builder_opens
- **AC-2** `checked` and `problem` give the sentences of section 4 for each row, for `any`, for Brawl, and for a problem with and without a line.
  Check: tests/test_viewer.py::Page.test_deck_sentences
- **AC-3** Check sends the text and the format, and puts the tidy text into the box only if it is usable. An answer that comes after a change is thrown away.
  Check: tests/test_viewer.py::Seat.test_builder_checks
- **AC-4** Pressing a problem with a line selects that line, the first and the last included.
  Check: tests/test_viewer.py::Seat.test_problem_selects_its_line
- **AC-5** Save sends the opened deck's id, and after a save the new one. For a deck of the repository it sends none, and the name is empty. An error changes nothing in the box.
  Check: tests/test_viewer.py::Seat.test_builder_saves
- **AC-6** Copy puts the text of the box on the clipboard and sends no request. When the browser refuses, the text is selected and the other sentence is shown.
  Check: tests/test_viewer.py::Seat.test_builder_copies
- **AC-7** Play it saves, and opens the New game window with the deck and `Me` for Ada. With problems, an error, or an unusable deck, the builder stays. It is switched off in Brawl and Commander.
  Check: tests/test_viewer.py::Seat.test_builder_plays
- **AC-8** Closing with changes asks first, and without changes does not. Loading another deck does the same. The error of a set waits until the builder is closed.
  Check: tests/test_viewer.py::Seat.test_builder_keeps_changes
- **AC-9** A deck whose name, card and problem hold `<img onerror=...>` adds no element to the page.
  Check: tests/test_viewer.py::Seat.test_builder_shows_text_only
- **AC-10** The whole way works, from Arena and back.
  Check: manual: export a Standard deck with a sideboard from Arena and paste it into the builder. Check, name and save it, press Play it, and play a game against Forge's AI. Open it again, press Copy, and import it in Arena: it is the same deck. Paste the copied text into a new deck and check it: the text does not change. Do the same with a Brawl deck, without the game.
- **AC-11** Mistakes are easy to find.
  Check: manual: misspell a card, add a fifth copy of another, and put a card that is not in Standard into the sideboard. Correct them one by one from the list. Do it in a window 600 pixels wide, once with the keyboard alone, and once in Safari, for Copy.

## 6. Context files

- `specs/060-your-own-decks-in-the-app.md`: the requests and answers.
- `viewer.html`: `options`, `menu`, `fill`, `send`, `sureTo`, `M`, the `keydown` listeners, and the part between `pure:start` and `pure:end`.
- `tests/test_viewer.py`: `Seat` and its stand-in for the browser, and `Source`, which allows `.decks` only on `O`.

**Not tried:** nothing on the page was built. That a page at `http://127.0.0.1` may write to the clipboard is from memory, and AC-11 checks it in Safari.

## 7. Open questions

1. **Is the deck edited as text?** The other way is a list with plus and minus buttons for each card, which is more to build and needs card search to be useful. Suggestion: text. It is what you paste, and the problems jump to their line.
2. **Where does the builder open from?** Suggestion: a button in the New game window, because that is where you pick a deck. The bar at the top is already full, and stays free for the game.
3. **Who gets the deck after "Play it"?** Suggestion: Ada, with `Me` as the pilot. You can change both before Start.
