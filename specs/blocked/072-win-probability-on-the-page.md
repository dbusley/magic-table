# Blocked: 072-win-probability-on-the-page

Everything in the spec is built. `make verify` does not pass, because two things the spec asks for are forbidden by older checks. I did not change those checks or write around them.

## 1. The page may not read the deck names

Spec 072, section 4: "The decks and pilots are those at the top of the game." Section 3: "For a deck that is not in `decks` it adds: ..."

Spec 053, AC-1, which is implemented: "The page does not read the names of the decks of a game: `G.decks` is nowhere in `viewer.html`".

Fails: `tests/test_viewer.py::Source.test_no_deck_name_at_the_table`. It also forbids any `.decks` outside the New game menu, so `game.decks` and `CHANCE.decks` too.

## 2. The page may not hold the word "decks" in quotes

Spec 072, section 3, gives the line as `const CHANCE={"model":"...","decks":["..."],...};`

A friend gets this page too, and `FriendTest` forbids `"decks"` in anything a friend gets (spec 064).

Fails: `tests/test_viewer.py::Seat.test_builder_opens` and `FriendTest.friendSeesNothingOfTheOwner`.

## Ways to read it

1. **What 053 and 064 protect is that no deck name is shown or sent for the game that is on.** Then the spec gets a new version that says so: the page may read the decks to work out the number and never shows them, and the key in `CHANCE` gets another name, such as `known`. `test_no_deck_name_at_the_table` changes to look at what the table writes. I recommend this.
2. **053 and 064 stand as written.** Then the page cannot know its own deck, four of the 22 features are lost, and spec 072 cannot be built as it is.

A third way, reading `decks` by destructuring, passes the test of 1. but not the words of 053 AC-1.

## Also for the owner to decide

`CHANCE` lists the decks of the training set, in a public file that a friend's browser gets too. Today these are five decks of the repository. After a later export they could include names of the owner's own decks.

## What I need

A new version of spec 072 that answers this, with the tests that may change in `touches`.

## What is changed already

`training/export.py`, `tests/test_chance.py`, `tests/chances.json`, `viewer.html` (with the exported model), `Table.java`, ADR 0009, `README.md`, `docs/ARCHITECTURE.md`, `specs/README.md`. In `TableTest`, `helpIsTold` is new. `LauncherTest` and `SameAsPythonTest` now expect the new field `help`, which only the app tells.
