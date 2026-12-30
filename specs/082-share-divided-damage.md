---
id: "082-share-divided-damage"
title: "Choose how divided damage and counters are shared"
version: 1
status: draft
depends_on:
  - "045-play-in-the-browser"
produces: []
touches:
  - "src/main/java/com/dnabusleyllc/magictable/ClaudeController.java"
  - "src/forge-changes.patch"
  - "src/test/java/com/dnabusleyllc/magictable/EngineTest.java"
  - "src/test/java/com/dnabusleyllc/magictable/PersonTest.java"
  - "viewer.html"
  - "tests/test_viewer.py"
  - "runtime.zip"
  - "docs/ARCHITECTURE.md"
  - "specs/README.md"
---

# Spec 082: Choose how divided damage and counters are shared

## 1. Purpose

Forked Bolt deals 2 damage divided as you choose. At our seat you pick the targets, nobody sets the shares, and Forge then crashes: the game is lost for both players. It happens with a single target too, and to people, models and Claude agents alike. 133 cards in Forge divide something this way. No deck in the repository has one, but anybody can add a deck. This serves "full rules" in `INTENT.md`.

## 2. Non-goals

- How combat damage is divided among blockers. Forge decides that, as today.
- New targets for a copy, or for a spell that is turned elsewhere. Forge's AI decides that, as today.
- Cards that divide something while they resolve (`DividerOnResolution`, `DivideShield`: 5 cards).
- Advice for a model on how to share. There is no new help text.
- Taking a chosen share back.

## 3. Interfaces

No new public names and no new command. There is one new question. Its title is

    SHARE for SOURCE: WHAT to TARGET, LEFT left

- `SOURCE` is the card's name, as in the title `TARGET for`.
- `WHAT` is `damage`, `counters` or `prevention`, for the effects `DealDamage`, `PutCounter` and `PreventDamage`. Any other effect says `amount`.
- `TARGET` is the text that the target question had for it, such as `Grizzly Bears 2/2 [theirs] id7` or `Ben`.
- `LEFT` is how much is not given out yet.

The options are the numbers `1` to the highest possible share, in that order, and one is chosen. Example:

    ? SHARE for Arc Lightning: damage to Grizzly Bears 2/2 [theirs] id7, 3 left  [choose 1]
        #0 1
        #1 2

In the view it is a question of the kind `choose`, with choices of the kind `text`, like the question for X.

## 4. Behavior

**In `askTargets`,** for an ability where `isDividedAsYouChoose()` is true:

1. The amount is worked out before the targets are asked, as Forge does it in `clearTargets()`. X and a paid kicker count.
2. **At most as many targets as there is to divide.** With 3 damage and five creatures the question says `1..3`.
3. If the amount is 0, such as with X = 0, no target is asked and none is set. The spell can still be cast.
4. If the card needs more targets than the amount allows, it cannot be cast, as when there are no targets.
5. After the targets are chosen, everything is given out, and every target gets at least 1:

| Targets | What happens |
| --- | --- |
| None | Nothing |
| One | It gets all. No question. |
| As many as there is to divide | 1 each. No question. |
| Fewer | One question for each target but the last, in the order they were picked. The last one gets what is left. |

- The highest share in a question is what is left, minus 1 for each target that comes after. If that is 1, the target gets 1 without a question.
- The one card that may divide less than its amount (Lathiel, the Bounteous Dawn) divides all of it.
- It works the same for spells, activated abilities and triggers, and for a second part of a spell that has targets of its own.
- Whoever chooses the targets sets the shares, also when that is the opponent of the player who cast the spell.
- An answer that is no option is refused and asked again, as at every question. Concede and Stop work.
- The `BURN` line before the target question stays as it is: the whole amount. That is what one target can get.

**On the page** the question reads `How much damage to Grizzly Bears 2/2? 3 left.` For the others it is `How many counters on ...?`, `How much damage to prevent for ...?` and `How much for ...?`. The numbers are the buttons.

## 5. Acceptance criteria

- **AC-1** Forked Bolt with one target resolves and deals 2 to it, and no share is asked. This test fails before the change with a `NullPointerException`.
  Check: src/test/java/com/dnabusleyllc/magictable/EngineTest.java::oneTargetGetsEverything
- **AC-2** Forked Bolt with two targets deals 1 to each without a question.
  Check: src/test/java/com/dnabusleyllc/magictable/EngineTest.java::oneEachIsNotAsked
- **AC-3** Arc Lightning with two targets asks once, with the title and the options above. Both answers deal exactly the damage chosen.
  Check: src/test/java/com/dnabusleyllc/magictable/EngineTest.java::theShareIsAsked
- **AC-4** With 5 to divide among three targets there are two questions, their highest shares are right, and the last target gets the rest. Where only 1 is possible nothing is asked.
  Check: src/test/java/com/dnabusleyllc/magictable/EngineTest.java::everyTargetGetsAtLeastOne
- **AC-5** The target question allows no more targets than there is to divide. With X = 0 the spell is cast without targets and resolves.
  Check: src/test/java/com/dnabusleyllc/magictable/EngineTest.java::noMoreTargetsThanDamage
- **AC-6** A trigger that divides damage, one that divides +1/+1 counters, and a spell whose kicked part divides damage all work.
  Check: src/test/java/com/dnabusleyllc/magictable/EngineTest.java::triggersAndCountersToo
- **AC-7** A wrong answer is refused and asked again, and the shares are right afterwards.
  Check: src/test/java/com/dnabusleyllc/magictable/EngineTest.java::aWrongShareIsAskedAgain
- **AC-8** A person gets the question in the view, and an ordinary spell asks nothing new, for a person or for a pilot.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::sharesForAPerson
- **AC-9** The page words the question as in section 4, also with a player as the target, and sends the number that is pressed.
  Check: tests/test_viewer.py::Seat.test_shares_of_damage
- **AC-10** The saved prompts are unchanged.
  Check: tests/test_prompts.py::Prompts.test_saved_prompts
- **AC-11** It works in a real game.
  Check: manual: start a game as a person with a deck of 40 Mountain and 20 Arc Lightning against `red`. Cast it on two creatures and give 2 to one of them.

## 6. Context files

- `ClaudeController.java`: `askTargets`, `playChosenSpellAbility` (X), `triggerTargets`, `chooseTargetsFor`, `ask`.
- Forge's `SpellAbility.java`: `clearTargets`, `getStillToDivide`, `addDividedAllocation`. `PlayerControllerHuman.java`: `chooseTargetsFor`, which shares the same way after the targets are known.
- `viewer.html`: `TITLES` and `question`.
- `CLAUDE.md`, "A Java change touches four things". `runtime.zip` is rebuilt here.

**Tried on 2026-12-30** on a test board with the real engine: Forked Bolt with one and with two targets, and Arc Lightning with two, all ended in a `NullPointerException` in `DamageDealEffect`. Shock on the same board worked.

About 60 lines of code are expected.

## 7. Open questions

1. **Should models and Claude agents choose their shares too?** The other way is to share evenly for them, which saves a call to the model, and often wastes damage. Suggestion: ask everybody the same. A model sees its menus numbered from 1, so the number of the option is also the share.
2. **One question for each target, or one screen with all of them?** A screen with plus and minus buttons is nicer for a person, but it needs a new kind of question in the table, the view, the page and the pilots. Suggestion: one question for each target. With two targets it is a single click.
