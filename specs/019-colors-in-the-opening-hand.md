---
id: "019-colors-in-the-opening-hand"
title: "Check colors in the opening hand"
version: 1
status: draft
depends_on:
  - "000-baseline"
  - "013-clearer-questions-in-games"
produces: []
touches:
  - "play.py"
  - "tests/test_play.py"
  - "README.md"
  - "docs/ARCHITECTURE.md"
  - "specs/000-baseline.md"
---

# Spec 019: Check colors in the opening hand

## 1. Purpose

With help, code keeps any opening hand with two to five lands. It counts lands and not colors, so a red hand with two Soulstone Sanctuaries and no Mountain is kept, although it can cast nothing. This spec also asks whether the lands make the colors for at least one cheap card. It serves `INTENT.md`: help is arithmetic and blocking obvious blunders. It is backlog item 26 and needs no model.

**It is rare.** In the saved games, 554 hands of six or seven cards had two to five lands. The new rule sends back 4 of them: 3 of 415 red hands and 1 of 139 others. So this fixes a blunder and will not show in a win rate.

## 2. Non-goals

- Judging a hand in any other way: too many expensive cards, no creatures, on the play or on the draw.
- Counting whether there is enough mana. A hand with two lands and only cards that cost three is kept, as today.
- Lands that enter tapped, or whose ability works only under a condition, such as Gloomlake Verge. They count as making the color. Mana that may be spent only on creatures is different: see section 4.
- Plain games and people. Neither gets help.
- Which cards go away in a mulligan, and what the table says after `bottom`. The Java side does not change.

## 3. Interfaces

In `play.py`:

    class Seat:
        def castable(self, hand: list[str]) -> bool:
            """Whether the lands in this hand make the colors of at least one of its cheap cards. True if it has none."""

No new options, and no change to the protocol, the prompts or the saved files.

## 4. Behavior

`guard` answers the question `KEEP?` as today, with one more condition:

| Hand | Today | New |
| --- | --- | --- |
| 6 or 7 cards, 2 to 5 lands | keep | keep if `castable`, else mulligan |
| 6 or 7 cards, any other number of lands | mulligan | the same |
| 5 cards or fewer, 2 to 5 lands | keep | the same: another mulligan costs more than a wrong color |
| 5 cards or fewer, 1 land | meant to keep, but it mulligans | keep |
| 5 cards or fewer, no land | mulligan | the same |

**The number of cards** is the number of cards in the question, minus the number after `bottom`. Today `guard` takes 7 minus the number after `bottom`. But after a mulligan the table already shows the smaller hand and says `bottom 0`: it says so in all 721 saved questions. So `guard` takes every hand for 7 cards, and its rule for small hands never applies. The color check needs the right number, or it would send back small hands too, so this spec corrects it. With help, 4 saved hands of four or five cards with one land were sent back because of it.

**A cheap card** is a card that is not a land and has a mana value of 3 or less, with X as 0. If the hand has none, `castable` is true and the hand is kept as today.

**The colors of a card** are the colored symbols of its cost. Each needs a land of its own that makes that color. A symbol with two colors, such as `{U/B}`, needs one of them. `{1}`, `{X}` and `{C}` are ignored. A card without colored symbols can always be cast.

**What a land makes** comes from its type line and its rules text:

- a basic land type makes its color: Plains W, Island U, Swamp B, Mountain R, Forest G
- each color in an `Add ...` sentence. `Add {C}` makes no color.
- all five colors if a line has `any color` or `basic land type`, such as Multiversal Passage
- a line with `only to cast a creature spell` counts only for creature cards, such as the red mana of Rockface Village
- all five colors if the land has no basic land type and no rules text: when in doubt, the hand is kept

Examples with the red deck:

| Lands | Cheap cards | |
| --- | --- | --- |
| Soulstone Sanctuary, Soulstone Sanctuary | Hired Claw, Burst Lightning | mulligan |
| Soulstone Sanctuary, Mountain | Burst Lightning | keep |
| Soulstone Sanctuary, Rockface Village | Hired Claw | keep |
| Soulstone Sanctuary, Rockface Village | Burst Lightning | mulligan |
| Soulstone Sanctuary, Soulstone Sanctuary | none, only Nova Hellkite | keep, as today |

**Saved prompts** do not change: no saved hand with help fails the new rule. If `tools/prompts.py` shows a difference, that is a bug.

**Other files.** `specs/000-baseline.md` gets the new condition in its paragraph on help and in AC-11, with this spec's number. `README.md` and `docs/ARCHITECTURE.md` say it in a few words where they list the guardrails.

**Why it waits for 013.** Spec 013 compares its games with an earlier run, and only 013 and 014 may change how the pilot plays between the two.

## 5. Acceptance criteria

Tests are in `tests/test_play.py`, in a class `OpeningHands`, unless said otherwise.

- **AC-1** Each example in section 4 is kept or sent back as the table says.
  Check: tests/test_play.py::OpeningHands.test_examples
- **AC-2** A card with two colored symbols needs two lands that make them. One land of two colors is not enough for `{U}{B}`, and is enough for `{U/B}`.
  Check: tests/test_play.py::OpeningHands.test_two_colors
- **AC-3** Each rule for what a land makes holds: basic land types, `Add`, all five colors, creature spells only, and a land without text.
  Check: tests/test_play.py::OpeningHands.test_lands
- **AC-4** With `bottom 0` and five cards or fewer in the question, a hand with at least one land is kept, also without the right colors, and one without a land is sent back. Six cards follow the rule for seven.
  Check: tests/test_play.py::OpeningHands.test_small_hands
- **AC-5** Hands with too few or too many lands are sent back as before, and hands with two to five lands of the right color are kept.
  Check: tests/test_play.py::Menus.test_opening_hands
- **AC-6** In a plain game and for a person, both answers stay on the menu.
  Check: tests/test_play.py::OpeningHands.test_no_help
- **AC-7** The saved prompts do not change.
  Check: tests/test_prompts.py::Prompts.test_saved_prompts

## 6. Context files

- `play.py`: in `Seat` above all `guard`, which has today's rule, and `card`.
- `tests/test_play.py`: `Menus.test_opening_hands`.
- `specs/000-baseline.md`: the paragraph on help, and AC-11.
- `specs/README.md`: backlog item 26.

## 7. Open questions

1. **What is a cheap card?** Suggestion: a mana value of 3 or less.
2. **Keep a hand with no cheap card at all?** Suggestion: yes, as today. Sending it back would be a rule about expensive cards, not about colors. It is 4 of the 554 hands.
3. **Correct the hand size here too?** `guard` takes every hand for 7 cards, so its rule for small hands never applies. Suggestion: yes, in this spec. It is one line, and without it the color check would also send back hands of five cards or fewer.
