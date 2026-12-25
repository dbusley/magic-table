---
id: "017-playing-field"
title: "Playing field layout and color"
version: 1
status: draft
depends_on:
  - "000-baseline"
  - "007-readable-viewer"
produces: []
touches:
  - "viewer.html"
  - "README.md"
  - "docs/viewer.png"
---

# Spec 017: Playing field layout and color

## 1. Purpose

`INTENT.md` wants you to "follow what is happening and why". On a full board you cannot: a player's life and hand scroll away with the cards, every redraw jumps back to the start, and both halves look the same. This spec gives each half its own scrolling field and a background in its deck's colors.

It was measured on the 615 games saved in `games/` on 2026-12-25, in Chrome, with a throwaway copy of the page:

- The fullest half had 11 cards besides lands, and 6 piles of lands. Half of all players never had more than 3 such cards, and 95% never more than 7. The largest hand was 15 cards.
- The fullest half needs 575 px in a window of 1440 x 900, and gets 348. Most of that is one row of creatures 259 px tall, because a card with 15 counters says "+1/+1" 15 times.
- At 360 x 740 a half is 81 to 92 px tall, less than the 109 to 214 px its line with life and name takes. No card on the battlefield can be seen without scrolling.

With the sizes below, the fullest halves fit at 1440 x 900 without scrolling, and scroll at 1280 x 720.

## 2. Non-goals

- Any change to Python, Java, the replay format or what the server sends.
- Giving the fuller half more room. The phase bar would move whenever a card is played.
- Card images, mana symbols, or new colors for the stripe on a card.
- Colors for the side panel, the phase bar, the stack or the menu.
- A setting for colors or card size.
- Tidying other parts of `viewer.html`.

## 3. Interfaces

Three functions inside the pure block of `viewer.html`. Like the others there, they use only their arguments.

    // The colors of this player's deck, as far as these frames show them: letters from 'WUBRG', in that order, or ''.
    function deckColors(frames, cards, name)

    // The CSS background for those colors.
    function backdrop(colors)

    // A card's counters as text: 'P1P1, P1P1, LORE' gives '2 +1/+1, LORE'. '' gives ''.
    function counters(text)

New colors in `:root`. The page uses these names, so a test can read the values:

| Name | Value | Used for |
| --- | --- | --- |
| `--tint-w` | `#423c26` | white |
| `--tint-u` | `#16344f` | blue |
| `--tint-b` | `#30203f` | black |
| `--tint-r` | `#4a211b` | red |
| `--tint-g` | `#1b3d25` | green |
| `--tint-n` | `#2b2f31` | no color |
| `--edge` | `#8ea39a` | the edge of dark things on a tint |
| `--hit` | `#ff8a73` | a life total that just went down |
| `--up` | `#8fd19a` | a life total that just went up, same color as now |
| `--block` | `#6fa8dc` | the outline of a blocker, same color as now |

`backdrop` gives exactly:

| `colors` | Result |
| --- | --- |
| `''` | `var(--tint-n)` |
| `'R'` | `var(--tint-r)` |
| `'UB'` | `linear-gradient(90deg,var(--tint-u),var(--tint-b))` |

Three or more colors give the same form with one stop for each color, in the order given. No percentages are written, so the stops are evenly spaced.

Each half, `.side`, has three children: `.bar`, the hand `.row.h`, and the new `.field`, which holds the battlefield. The class `small` on a hand or a field gives the smaller cards.

## 4. Behavior

### 4.1 What scrolls

- Only `.field` scrolls, up and down, and each half by itself. The line with life and name, the hand, the phase bar and the stack do not move when a field scrolls. Reaching the end of a field does not scroll anything else.
- A field gets what its line and hand leave over, and at least 76 px with its padding, which is one row of small cards.
- The two halves are equally tall while each has room for its line, its hand and that minimum. If one does not, it takes what it lacks from the other half, as far as the other's own minimum.
- If both minimums do not fit, the whole playing field, `#table`, scrolls as a last resort. On the fullest board, at 1280 px wide, that starts below a window height of about 620 px.
- **The middle of the table comes first.** The inner edge of a field is the one nearest the phase bar: the bottom of the upper field, and the top of the lower one. In both fields the creatures are at the inner edge, then other cards, then lands. A field starts scrolled to its inner edge, so lands are what is out of sight. Cards that do not fill a field sit at its inner edge.
- While a field has more than fits, a thin scrollbar in `--edge` is always visible in Chrome and Safari. Firefox may hide it until you scroll.
- A field has `tabindex="0"` and a label such as "Ada's battlefield", so the arrow keys Up and Down scroll it. Left, Right and Space still step and play.
- A field has 10 px of padding above and below, so an outline or a raised attacker is not cut off at its ends.

### 4.2 Keeping your place

- A field keeps its distance from the inner edge when it is redrawn: in a live game, while playing, stepping or dragging, and when cards change size. If the field is now too short for that distance, it goes as far as it can.
- The two fields are independent. A different game starts both at their inner edges.
- The field is reused between redraws, so it also keeps the focus.

### 4.3 Card sizes

| | Normal, as now | Small |
| --- | --- | --- |
| Card on the battlefield | 118 px wide, at least 68 px tall | 100 px wide, at least 54 px tall |
| Its name, its small text, its power and toughness | 12 px, 11 px, 15 px | 11 px, 11 px, 12 px |
| Its color stripe | 7 px | 5 px |
| Gap between cards, and between rows | 7 px, 7 px | 5 px, 6 px |
| An attacker moves towards the middle by | 6 px | 3 px |
| Pile of lands, text | 12.5 px | 11.5 px |
| Card in hand | 104 px wide, at least 44 px tall | 76 px wide, growing to at most 104 px to fill the line, 26 px tall, only the name, cut with an ellipsis |
| Hidden card in hand | 34 px wide | 22 px wide |

- **A field** is drawn at normal size. If that does not fit, all its cards become small. If they still do not fit, it scrolls. There is no size in between and none smaller.
- **A hand** is drawn at normal size if that fits on one line. Otherwise its cards become small and use as many lines as they need. At 860 px and below a hand is always small.
- Both are worked out again at every redraw and whenever the field changes size, for example when the window does.
- Power, toughness and loyalty are never cut off or covered. If they do not fit beside the text on a small card, they go on a line of their own. No word is broken.
- `counters` groups equal counters, in the order they first appear. The number is left out when it is 1. `P1P1` is written `+1/+1`, and every other name stays as it is.

### 4.4 Which colors a deck has

`deckColors` looks at every frame it is given. For the named player it takes:

1. Cards in the hand and the graveyard.
2. Lands on the battlefield, which are the entries with `l`, also while they are creatures.
3. Cards in log lines of the form `Add To Stack: NAME cast CARD`, read as `actions` reads them.

Tokens, entries with an empty name, and names that are not in `cards` are skipped. Then:

- A card whose type has no `Land` in it gives the color letters in its mana cost.
- A land gives the color letters that stand between any `Add` in its text and the next full stop. Gloomlake Verge has two such places, one for blue and one for black. Its type is not used: Multiversal Passage takes the type its player picks, which made two blue and black decks look red.
- Symbols with one color are collected first, from all of the player's cards and lands. A symbol with two colors, such as `{W/U}`, then counts only if neither of its colors is among them, and gives both. So Skyward Spider does not make a white deck blue.

Other creatures on the battlefield are not used, because a copy has the name of what it copied. Exile is not used, because the page never shows which cards are there.

In all 615 games this gives the right colors for both players: red, white, black, and blue with black. No saved game has the `azorius` or `reanimator` deck, so those were not tried.

- The page passes every frame it has received, not only those up to the current step. So a replay has its final colors from the first step, and stepping back in a live game does not change them.
- It passes them again when frames arrive, so a background can gain a color during a live game. It changes at once, without an animation.
- Old replays work, because all of this was always recorded.

### 4.5 When a person plays

- The person's page gets the opponent's hand as blanks, and the functions see only what the page got. So the opponent's half is grey until the opponent plays a card with a color or a land that adds one, or such a card is put into its graveyard.
- Blanking the hands of all 615 games this way, the median half got its first color on turn 2.
- `cards` holds the cards of both players. It is used only to look up a name found as in 4.4, never as a list of what the opponent has.
- The color never comes from the name of the deck, and the server sends nothing new for it.
- The finished game, opened from the list, shows both hands, as now, and so all colors.

### 4.6 What has to stay readable

These contrast ratios, as WCAG 2 defines them, hold on each of the six tints:

| On a tint | Color | At least | With these values, on `--tint-w`, the lightest |
| --- | --- | --- | --- |
| Names, life | `--ink` | 4.5 | 9.2 |
| Pilot, hand, library, graveyard | `--dim` | 4.5 | 4.8 |
| Life that went down, up | `--hit`, `--up` | 4.5 | 4.8, 6.2 |
| Outline of an attacker | `--red` | 3 | 3.3 |
| Outline of a blocker | `--block` | 3 | 4.4 |
| Focus outline | `--gold` | 3 | 5.7 |
| Edge of a hidden card, a pile of lands and the bubble | `--edge` | 3 | 4.1 |
| Fill of a card | `--card` | 3 | 9.5 |

- **A gradient is safe if its stops are.** Everything in the table is lighter than the tints, and a mix of two tints is never lighter than the lighter one.
- The edge is a `box-shadow` of 1 px, not a border: the stripe of a land with two colors is a `border-image`, which removes the other borders.
- A tapped card is see-through, so its text is checked as it looks on the tint, at its opacity of 0.62. On a tapped card the small text becomes `--cink`, because the grey it has today would have only 3.2. All text on it then has at least 4.5.
- Attacking, blocking and tapped are still also written on the card, so nothing depends on color alone.

### 4.7 Narrow windows

At 860 px and below:

- The playing field is as tall as the window less 150 px, and at least 560 px. "What happened" and the log come below it, and the page scrolls as a whole to reach them. The list is at most half the window tall. The footer with the controls stays at the bottom of the window.
- The picture is 30 px. The thinking bubble goes on a line of its own under the name, 24 px tall with one line of text. This replaces the two lines of spec 007, section 4.1, at this width. The full text opens as now.
- Side padding is 10 px. The page does not scroll sideways at 360 px.

At 360 x 740 this gives a half 232 px and its field 76 to 116 px, so at least one row of cards shows. A very large hand makes its half taller at the cost of the other, as in 4.1.

This is about narrow windows. `INTENT.md` rules out running on a phone, and that stays so.

### 4.8 Next to other specs

- **Spec 011** (approved) changes the same page. Neither needs the other, and they can be built in either order. The second one merges `main` first.
  - Both add a function to the pure block and its name to `RUN` in `tests/test_viewer.py`. Keep both.
  - Its notice makes the header taller. Above 860 px the fields get smaller and are fitted again, as in 4.3. At 860 px and below the page gets longer instead.
  - Both add sentences to "The viewer" in `README.md`. Keep both.
  - It dims the board when the server is lost. The ratios in 4.6 are for a board that is not dimmed.
  - It says `body` is a grid with three rows. At 860 px and below there are four, now and after this spec.
- **Spec 013** (open pull request) changes `play.py`, not the page. This spec touches none of its files.

Expect about 90 lines of code. `README.md` ("The viewer") gets two sentences, on scrolling and on the colors. `docs/viewer.png` is taken again from a finished game with a real model.

## 5. Acceptance criteria

`Page` tests need Node, as in spec 007. `Source` tests need only Python.

- **AC-1** Colors come from mana costs, from what lands add, and from casts in the log, in WUBRG order. A deck without any gives `''`.
  Check: tests/test_viewer.py::Page.test_deck_colors
- **AC-2** A two-color symbol adds nothing when one of its colors comes from a one-color symbol, whatever the order of the cards, and both when neither does.
  Check: tests/test_viewer.py::Page.test_two_color_symbols
- **AC-3** Tokens, creatures on the battlefield that are not lands, exile, a land's type, a land's other abilities and unknown names add no color.
  Check: tests/test_viewer.py::Page.test_what_gives_no_color
- **AC-4** With the opponent's hand blank, its colors come only from its own graveyard, lands and casts, also when `cards` holds cards of other colors.
  Check: tests/test_viewer.py::Page.test_colors_of_a_hidden_opponent
- **AC-5** `backdrop` gives the three results in section 3, and five stops in order for `'WUBRG'`.
  Check: tests/test_viewer.py::Page.test_backdrop
- **AC-6** `counters` turns 15 times `P1P1` into `15 +1/+1`, keeps a single `LORE` as it is, and keeps the order of a mix.
  Check: tests/test_viewer.py::Page.test_counters
- **AC-7** Every ratio in the table in 4.6 holds on all six tints, with the values read from the page.
  Check: tests/test_viewer.py::Source.test_contrast_on_every_tint
- **AC-8** The text of a tapped card has at least 4.5 on all six tints, at the opacity read from the page.
  Check: tests/test_viewer.py::Source.test_contrast_of_a_tapped_card
- **AC-9** A changed life total uses `--hit` and `--up`, the outline of a blocker uses `--block`, and the edge of a hidden card, a pile of lands and the bubble uses `--edge`.
  Check: tests/test_viewer.py::Source.test_colors_are_used_by_name
- **AC-10** There is still one script, nothing from outside, and no HTML built from text.
  Check: tests/test_viewer.py::Source.test_one_script_and_nothing_from_outside
  Check: tests/test_safety.py::Viewer.test_page_never_builds_html_from_text
- **AC-11** On a full board only the field scrolls.
  Check: manual: open `games/20261225-070115-1-55180` or another game with 10 creatures on one side, go to its fullest step (91 of 93 in the game named), and make the window 1280 x 720. The cards are small and Ben's field has a scrollbar. It starts at the creatures. Scroll to the lands and past the end: life, hand, phase bar and the other half do not move.
- **AC-12** Cards shrink only when they have to.
  Check: manual: at the same step, make the window 1440 x 900: the cards are small and all fit, with no scrollbar. Go to turn 3: the cards are normal size. Make the window lower and higher again: they shrink and grow without a step being taken.
- **AC-13** Redrawing keeps your place.
  Check: manual: in a live game with a field that scrolls, scroll it part of the way and wait for several redraws. It stays, and the other field too. Do the same while stepping through a replay. Pick another game: both fields start at their inner edges.
- **AC-14** Nothing on a card is lost.
  Check: manual: at the step of AC-11, during the attack, every power and toughness can be read in full, no word is broken, and no outline is cut off at the top or bottom of the field.
- **AC-15** A large hand stays in view.
  Check: manual: at 1280 x 720, open the game of AC-11 and go to step 78 of 93, where Ben has 15 cards in hand. The hand has small cards on two lines, all in view. Hover over one: its full name and text open. Press Hands: hidden cards have a visible edge.
- **AC-16** It works in a narrow window.
  Check: manual: try 860, 600 and 360 px wide, 740 px tall. Each field shows at least one row of cards and scrolls by itself. The page scrolls down to "What happened", never sideways, and the controls stay in view.
- **AC-17** Each color looks right.
  Check: manual: open one game each with a red deck, a white deck and a blue and black deck, and the oldest saved game. Play short games for `azorius` and `reanimator`. The backgrounds match the decks, stay the same at every step, and are dark enough that the cards stand out. White does not look like "no color".
- **AC-18** A person learns nothing from the color.
  Check: manual: start a game with `--ada me --ben ai`. Ben's half is grey until Ben plays a card with a color or a land that adds one, or such a card is put into Ben's graveyard. Then it has only colors of cards Ben has shown.
- **AC-19** The keyboard works.
  Check: manual: reach a field with Tab. Its focus outline shows. Up and Down scroll it, Left and Right step, and the focus stays after a step.

## 6. Context files

- `viewer.html`: `side`, `card`, `lands`, `draw`, `actions` for the log lines, and the two `@media` rules for narrow windows.
- `viewer.py`: `Recorder.snap`, for what is left out when a person plays. Read only.
- `src/main/java/com/dnabusleyllc/magictable/Duel.java`: `js` and `spectate`, for what a card entry holds. Read only.
- `tests/test_viewer.py`: `RUN`, `Page.call` and `Source`.
- `specs/007-readable-viewer.md`: section 4.6, which still holds.
- `specs/011-lost-connection.md`: the other change to this page.

A few real entries, for tests:

    {"i": 118, "n": "Watery Grave", "l": 1}
    {"i": 130, "n": "Illusion Token", "pt": "16/16", "k": 1, "c": "P1P1, P1P1", "a": "Ada"}
    "Watery Grave": {"cost": "", "type": "Land - Island Swamp", "text": "({T}: Add {U} or {B}.)\\nAs Watery Grave enters, you may pay 2 life. If you don't, it enters tapped.", ...}
    "Multiversal Passage": {"cost": "", "type": "Land - Mountain", "text": "As this land enters, choose a basic land type. ...", ...}
    "Deceit": {"cost": "{4}{U/B}{U/B}", "type": "Creature - Elemental Incarnation", ...}

## 7. Open questions

1. **May the page scroll as a whole in a narrow window?** Today everything is squeezed into one screen, and at 360 px no card on the battlefield is in view. Then the phase bar stays put when a field scrolls, but not when you scroll the page down to "What happened". Suggestion: yes, as written in 4.7. The alternative is to hide the list behind a button.
2. **Should equal counters be grouped, as in "15 +1/+1"?** It is not in the backlog item. Without it, the fullest boards do not fit even with small cards. Suggestion: yes.
3. **Which end of a full field shows first?** Suggestion: the creatures, at the middle, so the lands are out of sight until you scroll. The alternative is the lands, nearest the player.
