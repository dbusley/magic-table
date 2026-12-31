---
id: "084-how-the-cards-of-a-deck-do"
title: "A report on the cards of a deck"
version: 2
status: implemented
depends_on:
  - "047-index-of-games"
produces:
  - "tools/deck_report.py"
  - "tests/test_deck_report.py"
touches:
  - "README.md"
  - "docs/ARCHITECTURE.md"
  - "specs/README.md"
---

# Spec 084: A report on the cards of a deck

## 1. Purpose

`INTENT.md` says that testing decks is the payoff. After hundreds of games a person learns today who won, and nothing about the cards. The replays have all of it: which cards were drawn, cast, and still in hand at the end. This makes a table of it, so that a person sees which cards are worth a second look.

## 2. Non-goals

- Suggesting swaps, or testing them. The report shows where to look. The person changes the deck and plays the next games.
- A page in the browser, or a chart.
- A new table in the database of spec 047. This reads the games itself.
- Calling a model, and playing games.
- Judging how well a card was played.

## 3. Interfaces

    python3 tools/deck_report.py DECK [--against DECK] [--pilot TEXT] [--label TEXT] [--games FOLDER]

| Argument | What it does |
| --- | --- |
| `DECK` | The deck's name as it is in the replays, such as `Mono-Red`. Upper and lower case do not matter. |
| `--against DECK` | Only games against this deck |
| `--pilot TEXT` | Only games in which this seat's pilot has this text in its name |
| `--label TEXT` | Only games whose label has this text |
| `--games FOLDER` | Where the games are. Default: `games/` of this folder |

It only reads. It exits with 0 when it printed a table, and otherwise with 1 and one line on the error output that says why: `No finished game with the deck X. These decks have games: ...`, or `No such folder: ...`.

`tools/deck_report.py` has one function for other code:

    def report(folder, deck, against='', pilot='', label='') -> dict
    # {'games': int, 'won': int, 'left_out': int, 'pilots': {name: games},
    #  'cards': [{'name', 'drawn', 'played', 'left', 'games_with', 'won_with', 'games_without', 'won_without'}],
    #  'other_names': {name: times}}

What it prints:

    Mono-Red: 1234 games, 451 won (37%)
    Pilots: google/gemma-3-4b 830, ...
    Left out: 14 games that are void, not finished or cannot be read

    Card                      Drawn  Played  In hand at the end   Won with it   Won without it   Difference
    Nova Hellkite              1343     94%                 13%           39%              30%    +9 (+-6)
    ...

    Hardly ever played: look at the pilot first, not at the card
    ...
    Also cast, under a name that no hand showed: Ancestral Recall 35

Most numbers in this example are made up.

## 4. Behavior

**Which games count.** A game with a winner, or a draw, whose replay and summary can be read. If both seats play the deck, each seat counts as a game of its own. Void and broken games are counted under `Left out` and stop nothing.

**What the columns mean.** A card is followed by its number in the replay.

- **Drawn:** how many copies were in this seat's hand in at least one picture, the opening hand included. After a mulligan only the hand that was kept counts, as far as the pictures show it.
- **Played:** of those, how many were cast or, for a land, played. In each game it is the number of lines in the log that say this player cast or played a card of this name, but at most the number of copies drawn. So a card cast twice, for instance from the graveyard, counts once.
- **Which log.** The lines come from the game's `gamelog.txt`. A replay keeps only the 40 newest lines in a picture, so in a busy turn some casts are missing there. A game without that file, or with one that cannot be read, is counted from the replay and stays in the table. If there are such games, a line below `Left out` says so: `From the replay, where some casts can be missing: 45 games`. The last line with the names of other halves uses the same log. Everything else comes from the replay, as before.
- **In hand at the end:** of those drawn, how many were in the hand in the last picture.
- **Won with it, won without it:** the games won by this seat, of those in which at least one copy was drawn, and of the others. A draw is a game that was not won.
- **Difference:** the first minus the second in points, and in brackets the 95% margin for two shares: `1.96 * sqrt(p1*(1-p1)/n1 + p2*(1-p2)/n2)`. With fewer than 30 games on either side it says `too few games`.

**The order** is by `Difference`, highest first. Cards with too few games come last, by name.

**Hardly ever played** lists cards with at least 20 copies drawn of which less than half were played. They are in the table too.

**Below the table** there are always these two sentences: `A long game shows more cards, so a card can look good or bad because of when games end, not because of what it does.` and `With this many cards, one or two differences beyond their margin are normal by chance.`

**Cards with two names.** The other half of a card is cast under its own name. Such a name is no row. It goes in the last line with how often it was cast, so that nobody takes the card for one that is never played.

**More than one pilot.** The line `Pilots` shows them all with their games. The table mixes them, and with more than one it says so: `These games have several pilots. Use --pilot for one of them.`

**Names from files** are printed without control characters, because a replay can come from somewhere else. Paths are not printed, except the folder that was given.

## 5. Acceptance criteria

- **AC-1** Made up games with known cards give exactly the counts of section 4: drawn, played, left, and won with and without, for both seats.
  Check: tests/test_deck_report.py::Report.test_counts
- **AC-2** A card cast twice counts once, a land counts by its line in the log, a discarded card is neither played nor left, and a hand that was mulliganed away does not count beyond the pictures.
  Check: tests/test_deck_report.py::Report.test_what_counts_as_played
- **AC-3** `--against`, `--pilot` and `--label` choose the right games, alone and together. A game between two seats with the deck counts twice.
  Check: tests/test_deck_report.py::Report.test_which_games
- **AC-4** Void games, a cut replay, a summary that is not JSON and a game without pictures are left out and counted, and the rest is in.
  Check: tests/test_deck_report.py::Report.test_games_that_cannot_be_used
- **AC-5** The difference and its margin are right for numbers worked out by hand, and 29 games on one side give `too few games`.
  Check: tests/test_deck_report.py::Report.test_difference
- **AC-6** The command prints the table, the list of cards hardly ever played, the two sentences and the names of other halves, in the order of section 4, and cleans control characters.
  Check: tests/test_deck_report.py::Command.test_output
- **AC-7** An unknown deck names the decks there are and exits with 1. So does a folder that does not exist.
  Check: tests/test_deck_report.py::Command.test_errors
- **AC-8** It writes nothing into the folder of games.
  Check: tests/test_deck_report.py::Command.test_only_reads
- **AC-9** It works on real games.
  Check: manual: run it for `Mono-Red`. Take one game from it with `--label`, step through its replay, and count two cards by hand.
- **AC-10** With 60 casts between two pictures all of them count, from `gamelog.txt`. Without that file, or with one that is cut, empty, a folder or a link, the game is counted from the replay, and the line names how many such games there are. Without such games the line is not there.
  Check: tests/test_deck_report.py::Report.test_the_whole_log

## 6. Context files

- `tools/games_db.py`: how replays and summaries are read safely. Use its way, and import from it what fits.
- `viewer.py`, `Recorder`, and `Duel.java`, `js`: what the letters in a picture mean (`hand`, `bf`, `i`, `n`).
- `bench.py`: how margins are shown today.

**Tried on 2026-12-30** with a throwaway script: 1,234 games of a model with Mono-Red took 2 seconds. Won with it went from 31% (Fanatical Firebrand) to 39% (Nova Hellkite), with 451 of 1,234 won in all (37%). Of the Chandras drawn, 16% were still in hand at the end, the most of any card. In 671 games of Dimir Deceit, `Ancestral Recall` was cast 35 times under a name that no hand had shown before.

About 170 lines of code are expected.

## 7. Open questions

None
