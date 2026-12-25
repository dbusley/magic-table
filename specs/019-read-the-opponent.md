---
id: "019-read-the-opponent"
title: "Say what kind of deck the opponent has"
version: 1
status: draft
depends_on:
  - "013-clearer-questions-in-games"
produces:
  - "reading.py"
  - "tools/readings.py"
  - "decks/kinds.json"
  - "tests/test_reading.py"
  - "tests/readings/cards.txt"
touches:
  - "Makefile"
  - "docs/ARCHITECTURE.md"
  - "specs/README.md"
---

# Spec 019: Say what kind of deck the opponent has

## 1. Purpose

A good player asks early what they are up against, and plays differently against aggro than against control. The pilot does not. This spec is the first half of backlog item 23. It adds a function that takes the cards the opponent has shown and says what kind of deck it is, its colors, how sure it is, and which cards made it think so. A script measures the function on saved games. It serves the first half of `INTENT.md`: making small models play better, and measuring every step.

**Nothing the pilot sees changes.** No game is played and no model is asked. The function is not called from a game yet.

**"Not sure yet" is a normal answer.** A confident wrong answer is worse, because the pilot would later act on it. The rules and the pass marks below lean that way.

### The second half, not specified here

It gets its own spec, once this one is measured. It would tell the pilot, as help:

- one or two lines of advice for each kind of deck, written by the owner
- how many untapped lands the opponent has and what colors they make, as in spec 006

It is tested on saved decisions first, and then in games.

## 2. Non-goals

- Any change to `play.py`, a prompt, a menu, the help, the viewer or a saved prompt.
- Advice, or any text for the pilot.
- Guessing which cards the opponent holds, or naming their deck. The answer is a kind, not a deck.
- Counting copies, the order cards came in, life totals or untapped lands. `Seat.shown` holds only names.
- Changing the points or the limits after seeing the measurement. That needs a new version of this spec.
- Training anything, or adding a library of decks from the internet.

## 3. Interfaces

**`reading.py`**, next to `play.py`. It imports nothing from this repository.

    KINDS = ('aggro', 'midrange', 'control')
    LIKELY, SURE = 0.6, 0.9

    class Reading(NamedTuple):
        kind: str | None     # one of KINDS. None is "not sure yet".
        colors: str          # letters from WUBRG, in that order. '' if none has been seen.
        sure: float          # 0 to 1: the share of the strongest kind, after the limits in section 4. 0 if the two ways disagree.
        because: list        # up to three card names. Empty when kind is None.

    class Known(NamedTuple):
        name: str            # 'red', the file name without .txt
        kind: str | None     # None for a deck that is none of the three
        cards: dict          # card name -> copies

    def library(folder: str) -> list:
        """The decks named in folder/kinds.json, as Known, sorted by name. ValueError if one cannot be used."""

    def by_library(shown: dict, known: list) -> Reading:
        """Compare the cards shown with known decks."""

    def by_cards(shown: dict) -> Reading:
        """Judge the cards themselves by cost, type and text."""

    def read(shown: dict, known: list) -> Reading:
        """Both ways together. This is the answer to use."""

`shown` maps each name in `Seat.shown` to its rules text as `Seat.card` returns it: `name | cost | type | power/toughness | text`, where only creatures have the fourth part. The text is `''` if there is none. On Python 3.9 these types need `from __future__ import annotations`.

`kind` is `None` when `sure` is below `LIKELY`. An answer is **likely** from `LIKELY` and **sure** from `SURE`.

**`decks/kinds.json`**, one entry for each deck in the library. The file is the owner's to edit.

    {"auras": "aggro", "azorius": "control", "control": "control", "control_lantern": "control",
     "dimir": "midrange", "reanimator": null, "red": "aggro"}

**`tests/readings/cards.txt`** has the rules text of every card in the seven decks, one line for each, sorted by name, as `Seat.card` returns it. It is made once: `python3 table.py` opens a table, each name is looked up with `card NAME`, and the table is closed. No move is made.

**Command**

    python3 tools/readings.py [--games FOLDER]

`FOLDER` is `games/` by default. It prints a report and writes no file. With these functions:

    def turns(text: str, name: str) -> list:
        """What the opponent had shown on each of their turns, as sets of names. text is one seat's transcript, name is that seat's player."""

    def deals(deck: Known, cards: dict, count: int = 200) -> list:
        """count dealt hands of this deck, each a list like that of turns."""

    def apart(deck: Known, known: list) -> list:
        """known without this deck and without any that shares 45 or more cards with it, counting copies."""

    def score(readings: list, kind: str | None) -> dict:
        """One game: first right turn or None, wrong turns, sure and wrong turns, changes of mind, and returns to not sure yet."""

    def report(folder: str) -> str
    def main(argv: list) -> int

`score` returns the keys `first`, `wrong`, `sure_wrong`, `changes` and `back`.

## 4. Behavior

### Only what was shown

- The three functions are pure. They use their arguments and nothing else: no file, no `Seat`, no network, no clock, no random numbers. The order of `shown` changes nothing.
- They are never told the opponent's deck, its name, or a hand. There is no argument for it.
- `library` takes a folder and is not told who is playing. It reads the same decks in every game. The opponent's deck may be one of them, and nothing marks it. That is what a player who knows the common decks has.
- A name with no rules text, such as a token, is ignored everywhere.
- A card of ours that the opponent takes over is in `Seat.shown` too, and counts as theirs. This is a known limit.

### Colors

- A nonland card gives the colors of the plain symbols in its cost: `{W}`, `{U}`, `{B}`, `{R}`, `{G}`. A mixed symbol such as `{U/B}` gives nothing, because either color can pay for it.
- A land gives the colors in the sentences of its text with `Add`, as in spec 006, but `any color` gives nothing.

Colors are given also when the kind is not sure yet.

### Way 1: the library

It answers "which known deck would show these cards?" Lands of the type `Basic` are left out, because many decks have them.

1. Before any card, `aggro`, `midrange`, `control` and "none of the three" get 1/6 each, split evenly over the known decks of that kind. The remaining 1/3 is for "a deck I do not know". If a kind has no known deck, its 1/6 goes there too.
2. For each card, a known deck's share is multiplied by copies / 60 if it has the card, and by 1/600 if not. The unknown deck's share is multiplied by 1/60.
3. The shares are divided by their sum. The share of a kind is the sum over its decks. Decks of kind `None` and the unknown deck count for no kind.

`because` has the shown cards that are in the strongest deck of that kind. Cards in fewer known decks come first, then by name.

### Way 2: the cards themselves

It never sees the library. All three kinds start equal. Each nonland card multiplies them by the first line that fits:

| Card | Aggro | Midrange | Control |
| --- | --- | --- | --- |
| Creature with `{X}` in its cost | 1 | 1 | 1 |
| Instant or sorcery with `counter target` in its text | 1 | 2 | 6 |
| Instant or sorcery with `all creatures` or `each creature` | 1 | 2 | 6 |
| Planeswalker | 1 | 2 | 2 |
| Creature that costs 0 or 1 | 6 | 2 | 1 |
| Creature that costs 2 | 4 | 3 | 1 |
| Creature that costs 3 | 2 | 3 | 2 |
| Creature that costs 4 or more | 1 | 3 | 2 |
| Aura or Equipment | 4 | 2 | 1 |
| Instant or sorcery with `damage to any target` | 4 | 2 | 1 |
| Instant or sorcery with `draw` or `into your hand` | 1 | 2 | 3 |
| Any other instant or sorcery | 1 | 2 | 2 |
| Anything else | 1 | 1 | 1 |

The products are divided by their sum. The cost is the printed one: a number counts as itself, any other symbol as 1. Upper and lower case are the same.

Lands count only for colors. `because` has the cards whose points for that kind, squared, are more than the product of the other two. The largest ratio comes first, then by name.

The points are a judgement about Magic in general, set before any measurement. They were not fitted to the saved games. But whoever wrote them had read the seven deck lists, so leaving a deck out is a weaker test for this way than for the library.

### Both ways: fewer than three cards

With fewer than three cards that count, `sure` is at most 0.85, so no answer is sure. For the library, cards that count are the shown ones that are not basic lands. For the cards themselves, they are the nonland ones.

### Both together

| The two ways | Answer of `read` |
| --- | --- |
| The same kind | that kind, with the higher `sure` |
| Only one has a kind | that kind, with `sure` at most 0.85 |
| Neither has one | not sure yet, with the higher `sure` |
| Different kinds | not sure yet, with `sure` 0 |

`because` is from the way whose `sure` was used, and from the cards themselves if they are equal.

So one way alone is never enough to be sure.

### Worked examples

| Shown | Library | Cards | Both |
| --- | --- | --- | --- |
| Mountain | not sure, 0 cards | not sure, 0.33 | not sure, colors R |
| Mountain, Hired Claw | not sure, 0.47 | aggro, 0.67 | **aggro, likely, 0.67, colors R, because of Hired Claw** |
| and Fanatical Firebrand | aggro, 0.80 | aggro, 0.85 (0.88 before the limit) | aggro, likely, 0.85 |
| Island, Countersculpt | control, 0.63 | control, 0.67 | control, likely, 0.67, colors U |

With no card that counts, the library's strongest share is 1/6.

### The measurement

**Which games.** Every folder with a `summary.json` and a `seat1.txt` or `seat2.txt` in which the opponent has a turn. On 2026-12-25 these were 572 games, all seen from Ada's seat:

| Opponent's deck | Games |
| --- | --- |
| `control_lantern` | 321 |
| `red` | 180 |
| `dimir` | 70 |
| `auras` | 1 |

Only the number of games was counted for this spec. No reading was made. `azorius`, `control` and `reanimator` were never the opponent in a saved game.

**What is read.** `turns` feeds each answer in the transcript to `Seat.parse` and `Seat.notice`, as a game does, and looks at `Seat.shown`. It cuts the transcript with `Transcript` of `tools/prompts.py`. Rules text comes from `tests/readings/cards.txt`. The transcript's other lines are not used, except to count turns.

**Turns are the opponent's own.** Turn 1 is their first turn, whoever began. The answer for a turn is the one at our last decision before their next turn begins. A turn without a decision of ours has the answer of the turn before it, or "not sure yet" if there is none.

**The right answer** comes from the deck's name in the label of `summary.json`, matched with `viewer.title`, and its entry in `kinds.json`. It is looked up only after all readings of that game are made. The label has Ada's deck first.

**What is counted**, for each opponent's deck separately and never as one total:

- **First right**: the first turn with the right kind, as the median over games and as the share of games by turns 1, 2, 3, 4 and 6. The share is over games that got to that turn.
- **Wrong**: games with a wrong kind on any turn, and the share of turns.
- **Sure and wrong**: the same for answers that are sure.
- **Changes its mind**: games where the kind goes from one kind to another, with or without "not sure yet" between, and the number of changes per game. Going back to "not sure yet" is counted in its own line and is no change.
- **Colors**: the share of games by the same turns in which it has found every color of the deck, worked out from its list by the same rule.

This is done for `by_library`, `by_cards` and `read` side by side, first with the full library and then with the deck left out.

**Leaving a deck out.** `apart` also removes near copies: `control` and `control_lantern` share 58 of 60 cards, so leaving out only one tests nothing. `dimir` shares 32 with each of them and stays. When `dimir` is left out, the library has no midrange deck, so `by_library` cannot be right. The question there is whether it says "not sure yet" or wrongly says control.

**Dealt hands.** Four decks have no saved games or only one, so all seven are also dealt, with the deck left out. The deck is shuffled with a fixed seed, seven cards are drawn, and it plays six turns: draw a card except on turn 1, play the first land in hand, then cast the most expensive card its lands can pay for until none is left. Colors are ignored, `{X}` is 0, and equal costs go by name. What it played is shown. This is a check on decks that were never an opponent. It is not a game and the report says so.

For a deck of kind `None`, "not sure yet" is right on every turn, and any kind is wrong.

### The pass marks

They are set here, before anything is measured. They hold for each deck with at least 20 saved games: `red`, `control_lantern` and `dimir`. All three must pass.

| | `read`, full library | `read`, deck left out | `by_cards` |
| --- | --- | --- | --- |
| Games with a sure and wrong answer, at most | 5% | 5% | 5% |
| Games with any wrong answer, at most | 20% | 20% | 20% |
| Games that change from one kind to another, at most | 10% | 10% | 10% |
| First right by their turn 4, at least | 70% | no mark | no mark |
| First right by their turn 6, at least | no mark | no mark | 60% |

In the dealt hands there is one mark, for every deck: at most 5% of the hands with a sure and wrong answer from `read`.

Always saying "not sure yet" fails the last two rows. Always saying the same kind fails the second row for some deck.

`dimir` is the hard one. It shares about half its cards with `control_lantern`, so it may well fail.

**The report** prints each mark next to its number, with `pass` or `fail`. Then it lists every saved game with a sure and wrong answer from `read`: folder, turn, answer and `because`.

**Afterwards.** The result goes into `specs/README.md` under "What has been measured", whatever it is, with the number of games and the day. If a mark is missed, the builder changes nothing and tells the owner, who decides. The function is still built as specified, and a missed mark does not block the spec. It does block the second half.

### When things go wrong

- `kinds.json` is missing, is not JSON, names a deck without a file, or has a kind that is not one of `KINDS` or null: `library` raises `ValueError` with the file and the entry. So does a deck line that is not a number and a name.
- A deck in `decks/` without an entry in `kinds.json` is not in the library. That is not an error.
- An empty library is allowed. `by_library` is then never sure of anything.
- A game that cannot be read, or whose opponent's deck is not in `kinds.json`, is skipped. The report gives the number skipped and why.
- No game can be used: the report has only the dealt hands and says so.
- A card in the library has no line in `cards.txt`: the script names it and exits with 1. A shown name without a line is ignored, as a token is. The report lists these names and in how many games each came.
- The command exits with 0 when it printed a report, also when marks are missed, and with 1 when it could not.

### Other files

`Makefile` adds the two Python files to `SOURCES`. `docs/ARCHITECTURE.md` lists both files, and says that nothing in a game calls `reading.py` yet.

## 5. Acceptance criteria

Tests are in `tests/test_reading.py`. They need no `games/` folder.

- **AC-1** Every row of the table under "Way 2" gives its points, and the first line that fits wins. A cost with `{X}`, a mixed symbol and a card without rules text are counted as written.
  Check: tests/test_reading.py::Cards.test_points
- **AC-2** Mountain and Hired Claw give aggro, likely but not sure, color R, because of Hired Claw, with the full library and with an empty one. Mountain alone gives color R and not sure yet. An empty `shown` gives not sure yet and no colors.
  Check: tests/test_reading.py::Both.test_first_turn
- **AC-3** `by_library` gives the shares that section 4 describes for a small made-up library, worked out by hand in the test. Basic lands do not change the shares. Cards of an unknown deck, and of a deck of kind `None`, give not sure yet.
  Check: tests/test_reading.py::Library.test_shares
- **AC-4** Each row of "Both together" gives its answer. With fewer than three cards that count, no answer is sure.
  Check: tests/test_reading.py::Both.test_together
- **AC-5** Colors follow the rule: a cost, a mixed symbol, a land with two colors, a land with `any color`, in WUBRG order.
  Check: tests/test_reading.py::Cards.test_colors
- **AC-6** `because` has at most three names, all of them shown, in the order section 4 gives, and none when the kind is `None`.
  Check: tests/test_reading.py::Both.test_because
- **AC-7** The functions use only what was shown. While they run, opening a file or a socket raises an error, and they still answer. The same `shown` in another order gives the same answer.
  Check: tests/test_reading.py::Hidden.test_pure
- **AC-8** The opponent's deck, name and hand change nothing. For each transcript of a real game in `tests/prompts/`, the readings stay the same when every card on a `REVEALED` line is changed, and when the folder's label names another deck. A card that is only in the opponent's hand, as in `blackmail`, is never in `because`.
  Check: tests/test_reading.py::Hidden.test_not_the_opponents_list
- **AC-9** `library` reads the seven decks with their kinds, skips a deck without an entry, and raises `ValueError` for each error in section 4.
  Check: tests/test_reading.py::Library.test_load
- **AC-10** For each of the seven decks, `apart` leaves out that deck. `control` and `control_lantern` go together, and no other two do. `by_cards` gives the same answers whatever is left out.
  Check: tests/test_reading.py::Library.test_leave_out
- **AC-11** `turns` gives the names shown by each of the opponent's turns for a short made-up transcript, when we begin and when they begin, and with a turn in which we decide nothing.
  Check: tests/test_reading.py::Measure.test_turns
- **AC-12** `score` counts the first right turn, wrong turns, sure and wrong turns, changes of mind and returns to "not sure yet" for made-up readings, also with "not sure yet" between two kinds and for a deck of kind `None`.
  Check: tests/test_reading.py::Measure.test_score
- **AC-13** `deals` gives the same hands every time, plays at most one land each turn, and never shows a card its lands cannot pay for.
  Check: tests/test_reading.py::Measure.test_deals
- **AC-14** The report on a made-up folder has every count for each deck separately and every mark for each deck it holds for, lists the sure and wrong games, says how many games were skipped, and says that dealt hands are not games. Without games it still reports the dealt hands.
  Check: tests/test_reading.py::Measure.test_report
- **AC-15** `cards.txt` has one line for every card of the seven decks.
  Check: tests/test_reading.py::Library.test_cards_file
- **AC-16** What the pilot sees does not change.
  Check: tests/test_prompts.py::Prompts.test_saved_prompts
- **AC-17** It is measured on the saved games.
  Check: manual: run `python3 tools/readings.py` once the code is final and all tests pass. Show the owner the whole report, put the table in `specs/README.md`, and read each sure and wrong game to say what misled it. Do not change points or limits afterwards.

## 6. Context files

- `INTENT.md`: principles 1 and 3.
- `specs/012-clearer-questions.md` and `specs/013-clearer-questions-in-games.md`: what counts as shown.
- `play.py`: `Seat.parse`, `Seat.notice`, `Seat.card`, and `Seat.play` for the order they are called in.
- `tools/prompts.py`: `Transcript`.
- `specs/006-no-wasted-turn.md`: how colors are read from a land.
- `viewer.py`: `title`.
- `decks/`: the seven decks.

## 7. Open questions

1. **Are these the right kinds?** `red` and `auras` aggro, `dimir` midrange, `azorius`, `control` and `control_lantern` control. The deck lists do not say, and every number depends on it. *Suggestion: yes.*
2. **What is `reanimator`?** It fits none of the three well. *Suggestion: null, "none of the three". It then also tests whether the function stays unsure about a deck it has no word for. The other choice is midrange.*
3. **Are the pass marks right?** The strictest is 5% of games with a sure and wrong answer. For `dimir` that is 3 games of 70. *Suggestion: keep them. They can change until the first measurement and not after it.*
4. **Does the second half fit `INTENT.md`?** Principle 3 says help is "arithmetic and blocking obvious blunders, no more". Advice for each kind of deck is more than that. This spec is not affected. *Suggestion: decide before the second half is drafted, and change principle 3 if you want the advice.*
