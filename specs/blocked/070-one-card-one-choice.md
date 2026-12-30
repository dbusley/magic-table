# Blocked: 070-one-card-one-choice

## The sentence that is the problem

Section 4, "The rule":

> `chooseSpellAbilityToPlay` leaves out a spell if one before it in the list has all of these the same: [...] - the description

It contradicts AC-1 and AC-2, which want the last column of the table in "What was tried".

## What the code does

When the permission comes from another card, Forge does not list two equal spells. It lists one with
" by <card>" at the end of its description, and a copy of that one with a second ending:

    Savannah Lions - Creature 2 / 1 by Karador, Ghost Chieftain (7)
    Savannah Lions - Creature 2 / 1 by Karador, Ghost Chieftain (7) by Karador, Ghost Chieftain (7)

Card, face, cost, alternative cost, optional costs and permission are the same. The description is
not. The lines that a seat reads do not show the description, so the two looked equal when the
table of the spec was made.

With the rule as written:

| Board | The table says | The rule gives |
| --- | --- | --- |
| Top of the library, Future Sight | 1 | 2 |
| Graveyard, Karador | 1 | 2 |
| Graveyard, Karador and Lurrus | 2 | 6 |

The other rows are right. There the card permits itself and gets no ending.

## The ways it could be read

1. **Leave the description out of the rule.** Tried: every row of the table then gives its last
   column for both kinds of seat, and the two permissions of Karador and Lurrus each keep a line.
   All other tests in `PersonTest` and `CommanderTest` pass, except the one assertion that wants two
   spells to stay when only their descriptions differ. Risk: two spells of one face with the same
   cost, alternative cost, optional costs and permission but other text would become one. I know of
   no card that has this, and I did not search for one.
2. **Compare the description without what a permission adds to it.** It keeps that guard. The code
   would have to take off every " by <card>" ending, and the permission's own words, for every
   permission of the card. It depends on how Forge builds that text. Not tried.

I would take 1. Either way the spec needs a new sentence about the description.

## What I need to continue

Which of the two, or another rule, written into the spec.

## What is already changed, on branch spec/070-one-card-one-choice

- `ClaudeController.java`: the whole spec, with the rule as written (description included).
- `PersonTest.java`: the tests of AC-1 to AC-6. `tests/test_viewer.py`: the test of AC-7.
- Failing now: `aSpellIsOfferedOnce`, `aSpellIsOfferedOnceToEverySeat` and `differentChoicesStay`,
  all for the reason above.

Not done: `src/forge-changes.patch` (so `test_patch_holds_the_same_controller` fails),
`runtime.zip`, `docs/ARCHITECTURE.md`, `specs/README.md`, `make verify`, `make smoke`.

One more thing that the rule needs, already in the code: for a person's seat the optional costs are
compared by what was picked, not only by their kind. `{1}` with `{4}` and `{2}` with `{3}` are the
same kind and the same sum. `everySetThatCanBePaid` fails without it.
