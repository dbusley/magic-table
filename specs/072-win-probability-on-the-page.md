---
id: "072-win-probability-on-the-page"
title: "The page shows each player's chance to win"
version: 2
status: implemented
depends_on:
  - "048-win-probability-data-and-test"
produces:
  - "training/export.py"
  - "tests/test_chance.py"
  - "tests/chances.json"
  - "docs/adr/0009-the-page-works-out-the-chance.md"
touches:
  - "viewer.html"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Table.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/TableTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/LauncherTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/SameAsPythonTest.java"
  - "tests/test_viewer.py"
  - "README.md"
  - "docs/ARCHITECTURE.md"
  - "specs/README.md"
---

# Spec 072: The page shows each player's chance to win

## 1. Purpose

The owner's model for win probability is in `training/model.py`. So far its chances are only in the report of `training/evaluate.py`. This spec puts them on the page, in live games and in replays, so that a person can see when a game turned. It is the next step of backlog item 41.

The model is a logistic regression: 22 numbers about the table, a weight for each, and one sum. So the page can work out the chance itself, from the picture that it shows anyway. **That keeps hidden cards hidden without a new rule:** in a live game the page of a person never receives the other hand, so no number on it can depend on that hand. It also needs no Python and no package to play, and a replay needs no new file.

## 2. Non-goals

- **Changing the model.** `training/model.py`, `data.py` and `evaluate.py` stay as they are.
- A model that also knows both hands and the order of the libraries, for replays. It comes in a spec of its own, once the owner has written it. Until then a replay uses this model too.
- A graph over the turns, which is the next spec, and marking moves that lowered the chance.
- Showing the chance to a pilot, in a prompt, in a transcript or in `seat.py`. A model never gets it.
- Saving the chance in a game's files. The page works it out each time.
- Brawl, commander, and games between two people. The model has never seen one.

## 3. Interfaces

**`training/export.py`** needs the packages of `training/requirements.txt`, as `evaluate.py` does with a model.

    python3 training/export.py [--db FILE]

    def line(model, source: bytes, decks: list[str]) -> str         # the line for viewer.html, without a line break
    def examples(model) -> list[dict]                               # what tests/chances.json holds

The owner agreed on 2026-12-29 that an agent may install those packages in `build/training` on the owner's computer and run the export there.

It learns on `split(load(db)).train`, so the page has the model that `evaluate.py --test` judges. It never reads the test set or the held out games for anything. Then it writes two things:

1. In `viewer.html` it replaces the one line that starts with `const CHANCE=`:

       const CHANCE={"model":"0123456789ab","known":["..."],"bias":0.0,"weights":[0.0]};

   `model` is the first 12 characters of the SHA-256 of `training/model.py`. `known` has the names of the decks in the training set, sorted. It is not called `decks`, because spec 064 lets nothing with that word in double quotes reach a friend. `weights` has one number for each line of `features`, in that order. They are for the plain features: the scaler is worked into `weights` and `bias`. Numbers have 6 decimals.

2. `tests/chances.json` has 200 made-up views with the chance that Python gives for each: `[{"view": {...}, "chance": 0.123456}]`. The views come from `random.Random(72)`, with card names from a fixed list in `export.py`. Nothing in the file comes from a saved game.

**`viewer.html`** has these functions, next to the others that need no page:

    function startOf(frames,at)              // the picture that stands for the turn of frames[at], or null
    function viewOf(game,frames,frame,name)  // what this player can see, with the names of data.View, or null
    function features(view)                  // the same numbers as features() in training/model.py, in the same order
    function chance(view)                    // 0 to 1
    function chances(game,frames,at)         // {Ada:0.62,Ben:0.38}, or {Ada:0.62}, or {}
    function chanceText(p)                   // '62% to win', 'under 1% to win', 'over 99% to win'

**`Table.java`** adds one field to what it puts at the top of a game: `"help"`, a list of two, for Ada and Ben. It is `true` or `false` for a model, and `null` for everyone else. The answer to a friend is built field by field and does not get it.

**The page's text.** In a player's bar, after the number of cards in the library: ` · 62% to win`. Hovering over it shows:

> An estimate from what NAME can see at the start of this turn: life, lands, creatures and cards in hand. It learned from games between Forge's AI and small local models, so it takes a person to play like Forge's AI.

For a deck that is not in `known` it adds: `It has never seen one of these decks, so take it as a rough guess.` In a person's own game, while it runs, only their own deck counts for this, and the words are `It has never seen your deck, so take it as a rough guess.` Otherwise the note would say something about the opponent's deck.

**ADR 0009**, "The page works out the chance to win", status `accepted, with spec 072`. It says: training, testing and exporting stay in Python, as ADR 0007 decides. The page holds the weights and does the sum, because playing without a model must never need Python, and because the page already has only what its viewer may see. What gets harder: a change to `features()` has to be made twice, and a test compares the two.

## 4. Behavior

**One number for each turn.** The model learned from one picture for each turn, the first one after the draw. The page uses the same rule as `_turns` in `tools/games_db.py`, but looks only at the pictures up to the one on screen: the first one of this turn that is not in `UNTAP`, `UPKEEP` or `DRAW`, or else the latest one so far. So the number changes once in a turn, not with every attacker, and a replay never shows a number from a later moment than the one on screen.

**What goes into a view.** The counts follow `_side` in `tools/games_db.py`: a land has `l`, a creature has `pt`, a planeswalker has `lo`, and the power is the sum of the creatures' power, where less than 0 counts as 0. `i_started` comes from who had turn 1. The decks and pilots are those at the top of the game. A person, `you`, counts as `Forge's AI`. A model's name gets `, with help` or `, plain` from `help`, or from the end of `label` in a benchmark game, or nothing if neither says it.

**Whose number is shown.**

| Page | Numbers |
| --- | --- |
| A person's own game, while it runs | Only their own, from their own view. The other bar has none. |
| A live game between two computer players, and every finished game | Both, and they add up to 100%. |
| The friend's page, and the owner's page in a game with a friend, live and afterwards | None |

A person's own game shows the number without a setting and gets no mark for it: the number never names a move.

For both, the page works out the chance from each side's view. Ada's number is the middle between her own chance and 100% minus Ben's.

**Deck names (version 2, agreed by the owner on 2026-12-29).** Spec 053 AC-1 says that the page does not read the names of a game's decks. From this spec on it may read them in `viewOf` and for the note above, only to work these out. In a person's own game, while it runs, it reads only their own. It never shows one, puts one into the page's elements, or says anything about the opponent's. What spec 053 is for stays as it is: no deck name at the table. Its test `test_no_deck_name_at_the_table` changes to check that.

**When there is no number.** Before turn 1, in a picture where a player has 0 life or less, once the result is shown on the last picture, in a game with a `format`, in a game with `a friend`, and when something in the picture is missing. Then the bar is as it is today. An error here never stops the page from drawing.

**When the export fails.** Without the packages, the index of games or `training/model.py`, `export.py` says what to do, as `evaluate.py` does, and ends with 1. If `viewer.html` does not have exactly one line that starts with `const CHANCE=`, it writes nothing. If the model is not a scaler followed by a logistic regression, it says so and writes nothing.

**When the model changes.** `make verify` fails until `export.py` has run again: a test compares `model` in the page with the file. If `features()` changed, the page's `features` has to change too, and the 200 examples show whether it did.

## 5. Acceptance criteria

- **AC-1** The page gives the same chance as Python for each of the 200 examples, to within 0.0001. The examples have every feature both on and off, or above and below 0.
  Check: tests/test_chance.py::Page.test_the_page_and_python_agree
- **AC-2** `CHANCE.model` belongs to today's `training/model.py`. The failure message names the command to run.
  Check: tests/test_chance.py::Page.test_the_page_has_todays_model
- **AC-3** For saved pictures of made-up games, `startOf` picks the same picture as `tools/games_db.py` when the whole game is on the page, and `viewOf` gives the same numbers as `data.load` for both players.
  Check: tests/test_chance.py::Page.test_the_page_reads_a_picture_as_the_index_does
- **AC-4** In a replay at any picture, changing any later picture does not change the number.
  Check: tests/test_chance.py::Page.test_nothing_from_later_in_the_game_counts
- **AC-5** In a person's running game only their own number is there. It is the same when the other hand's cards have names and when they do not.
  Check: tests/test_chance.py::Page.test_a_person_sees_only_their_own_number
- **AC-6** In a game without a person, and in a finished one, the two numbers add up to 100%, also as shown.
  Check: tests/test_chance.py::Page.test_both_numbers_add_up
- **AC-7** There is no number in each case of "When there is no number". A picture with a missing field does not throw.
  Check: tests/test_chance.py::Page.test_when_there_is_no_number
- **AC-8** `line` works the scaler into the weights: for a stand-in with a scaler and a regression made of plain Python objects, the sum over the plain features gives the stand-in's own chance.
  Check: tests/test_chance.py::Export.test_the_line_gives_the_models_own_chance
- **AC-9** `export.py` learns on the training set alone, and writes nothing in each case of "When the export fails".
  Check: tests/test_chance.py::Export.test_it_learns_on_the_training_set_and_fails_cleanly
- **AC-10** A game in the app has `help` for a model and `null` for others, and the answer to a friend has no `help`.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/TableTest.java::helpIsTold
- **AC-11** With the number in it, a player's bar has the same height as before at 1280 by 720 and 1440 by 813, in a game with the longest pilot name of the menu.
  Check: manual: measure both bars in the headless browser with and without the number.
- **AC-12** The chances on the page are worth showing: `training/evaluate.py` without `--test` gives the model a lower Brier score than the baseline, with the whole 95% range of the gain above 0. The pull request has the numbers.
  Check: manual: run it in `build/training`.
- **AC-13** No deck name is on the page of a game, in its text, its hover text or its attributes, and in a person's running game the number and the note are the same whatever the opponent's deck is called. The name of a deck is read nowhere but in the functions named under "Deck names".
  Check: tests/test_viewer.py::Source.test_no_deck_name_at_the_table
  Check: tests/test_chance.py::Page.test_the_opponents_deck_changes_nothing

## 6. Context files

- `training/model.py`, `training/data.py`: the features, and what a view is.
- `tools/games_db.py`, `_turns` and `_side`: how a saved picture becomes a row.
- `viewer.html`: `side`, `ownTurns`, `pictured`, and how tests run its functions (`page_run` in `tests/test_viewer.py`).
- `Table.java`: `begin`, `shown`, `friendsAnswer`.
- `docs/adr/0007-models-stay-in-python.md`, `specs/048-win-probability-data-and-test.md`.

About 150 lines of code in three files: 60 in `export.py`, 85 in `viewer.html`, 5 in `Table.java`.

## 7. Open questions

None
