---
id: "000-baseline"
title: "What Magic Table does today"
version: 9
status: implemented
depends_on: []
produces:
  - "app.py"
  - "play.py"
  - "viewer.py"
  - "viewer.html"
  - "runtime.py"
  - "table.py"
  - "seat.py"
  - "src/main/java/com/dnabusleyllc/magictable/Duel.java"
  - "src/main/java/com/dnabusleyllc/magictable/ClaudeController.java"
  - "src/forge-changes.patch"
  - "tools/build_runtime.py"
touches: []
---

# Spec 000: What Magic Table does today

Written after the code, to give later specs something to stand on. It records promises, not every detail. `docs/ARCHITECTURE.md` explains how.

## 1. Purpose

Two pilots play a complete, legal, best-of-one game of Magic on one computer. Each sees only what a player in that seat would see. A person can start games, watch them live and replay them.

## 2. Non-goals

Sideboarding and matches, more than two players, drafting, any online client, and any promise about how well a pilot plays.

## 3. Interfaces

    python3 app.py [--url URL] [--no-browser]
    python3 play.py DECK_A DECK_B [--ada PILOT] [--ben PILOT] [--games N] [--votes N] [--minutes N]
                    [--seed N] [--deals N] [--plain] [--compare] [--save] [--url URL] [--context N] [--max-tokens N] [--show] [--no-view]
    python3 viewer.py
    python3 table.py DECK_A DECK_B [--fuzz]
    python3 seat.py KEY [Dn COMMAND ...]

`PILOT` is `local`, `local:NAME`, `ai` or `me`. A deck is a text file with one `count card name` per line.

A model answers with JSON: `{"reason": string, "choice": [numbers from 1], "plan": string}`.

## 4. Behavior

**Hidden information.** A seat is shown its own hand and public information. When a person plays, the live viewer and `--show` hide the opponent's hand and reasoning until the game ends.

**Decisions.** Models pick from a numbered menu of legal choices. Unusable answers get two more tries. After that a safe legal move is made and counted.

**Help**, unless `--plain`: combat arithmetic in the prompt, and guardrails. It keeps sensible opening hands (two to five lands, and in a hand of six or seven cards lands that make the colors of a cheap card, if it has one, spec 023), plays a land when it can, does not skip the attack step by accident, does not attack with 0 power, avoids aiming removal at its own side or help at the other, avoids casting an X spell for nothing, and takes a guaranteed win, including one burn spell plus the attack. The guaranteed win counts Hired Claw's attack trigger, and leaves out attackers that the burn could use up. A guardrail gives way when it would leave no legal choice.

**Always on**, even with `--plain`: duplicate actions and X values that cannot be paid for are left off the menu, an action tried three times in a turn is taken off, forced choices are answered, and Cavern of Souls is tapped when that makes a creature uncounterable. When a model gives the same answer to the same question 3 times and the board and game log stand still, that answer comes off the menu, as long as enough choices stay. The model is not allowed a discard that the table would refuse, and for a land name it is offered only lands (spec 014). The model reads "you" and "opponent" in place of the players' names and sides. Card names are not changed, and logs, files and the viewer keep the names (spec 005). Damage to one target is put in three clearer ways (spec 013): the opponent's side comes first on the menu, also for a person; the model reads each target in full, as in `deal 2 damage to your opponent`; and it is asked who takes the damage, unless an option cannot be spelled out or the card has no rules text. In every prompt the rules text is in two lists: your cards, and cards your opponent has shown.

**Comparing.** `--compare` plays each round plain, then with help, both with `--votes` votes (default 1).

**Deals** (spec 029). `--deals N` deals round k of every arm from the same seed of list N. With `--save` the list is 1, unless `--deals` says otherwise. `--seed N` deals one game or one `--compare` round from that seed. Without the three, deals are random. A seed is never shown while playing.

**Failure.** If the model server stops, a seat is stuck, someone presses Stop, or the game runs over its time limit, the game is `void` and counts for nobody. The limit is 30 minutes for each vote, none with a person in a seat, and `--minutes` changes it (spec 014).

**Safety.** The servers listen on this computer only. The viewer refuses other host names and other sites. The archive is checked before it is unpacked.

## 5. Acceptance criteria

Replies

- **AC-1** A JSON answer is found inside chatter, code fences and thinking text.
  Check: tests/test_play.py::Replies.test_chatter_and_thinking
- **AC-2** A reply without a usable answer is recognised as such.
  Check: tests/test_play.py::Replies.test_no_answer
- **AC-3** Control characters in model text never reach the terminal.
  Check: tests/test_play.py::Replies.test_control_characters_removed
- **AC-4** Menus are numbered from 1, and 0 means none only where none is allowed.
  Check: tests/test_play.py::Winning.test_numbers_start_at_one_and_zero_means_none
- **AC-5** Picks that are off the menu, too many, or impossible together are refused.
  Check: tests/test_play.py::Menus.test_check_rejects_bad_picks

Help

- **AC-6** A land drop comes before anything else in a main phase.
  Check: tests/test_play.py::Menus.test_land_drop_comes_first
- **AC-7** A guaranteed attack goes straight to combat.
  Check: tests/test_play.py::Menus.test_lethal_goes_to_combat
- **AC-8** Burn goes to the opponent when that wins, and is a free choice when it does not.
  Check: tests/test_play.py::Winning.test_burn_goes_to_the_face_when_it_wins
  Check: tests/test_play.py::Winning.test_burn_is_a_free_choice_when_it_does_not_win
- **AC-9** Removal is never aimed at the pilot's own side.
  Check: tests/test_play.py::Menus.test_removal_never_targets_own_side
- **AC-10** X is never zero and never more than can be paid for.
  Check: tests/test_play.py::Menus.test_x_is_affordable_and_not_zero
- **AC-11** Opening hands with two to five lands are kept. A hand of six or seven cards also needs lands that make the colors of one of its cheap cards, if it has any. A smaller hand is kept with one land (spec 023).
  Check: tests/test_play.py::Menus.test_opening_hands
  Check: tests/test_play.py::OpeningHands.test_examples
  Check: tests/test_play.py::OpeningHands.test_small_hands
- **AC-12** Cavern of Souls pays for a creature of its type when the rest can still be paid.
  Check: tests/test_play.py::Cavern.test_generic_part
  Check: tests/test_play.py::Cavern.test_coloured_part_only_cavern_can_make
- **AC-13** `--plain` turns off the guardrails.
  Check: tests/test_play.py::Menus.test_plain_mode_keeps_everything
- **AC-14** The engine's combat and burn math is right, and attackers that need two blockers are never offered to one.
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::oneBlockerStopsTheBiggestAttacker
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::flyerWinsPastGroundBlocker
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::doubleStrikeCountsTwice
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::firstStrikeKillsFirst
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::deathtouchKillsAnything
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::indestructibleSurvives
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::damageWithoutABlock
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::menaceNeedsTwoBlockers
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::burnPlusAttackWins
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::sacrificedCreatureDoesNotAttack
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::burnLineLeavesOutTheSacrifice
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::attackTriggerCounts
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::burnPlusTriggerWins
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::triggerThatCouldFailIsNotCounted
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::oneCreatureCannotBlockMenace
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::twoCreaturesCanBlockMenace
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::bestBlocksWithMenace
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::attackerThatCouldPayIsNotCounted
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::attackerThatCouldBeSacrificedIsNotCounted
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::attackerThatCouldConvokeIsNotCounted
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::onlyASureTriggerIsCounted
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::triggerNeedsItsCardOnYourSide
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::noTriggerOnceAttackersAreDeclared
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::onlyTheCostsKnownToLeaveCreaturesAloneKeepTheAttack
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::theCardThatPaysGivesNoTrigger
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::improviseAndHarmonizeCouldTakeACreature
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::anotherSpellLeavesTheFirebrandAttacking
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::burnLineCountsTheTrigger
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::pastEightOneBlockerIsEnough
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::anAttackerThatNeedsThree
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::eachBlockerHasToBeAbleToBlock
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::theMenaceOneCanBeTheBetterBlock
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::triggerStillCountsAtTheAttackQuestion
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::conspireCouldTakeACreature
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::casualtyCouldTakeACreature
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::anOptionalAdditionalCostCouldTakeACreature
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::manaFromAnotherCreatureLeavesNoSureAttack
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::onlySomeOfTheMenaceAttackersCanBeBlocked
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::noTriggerFromACreatureThatIsNotCounted
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::anActionThatDoesNotBurnHidesNothing
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::eachBurnIsCountedWithItsOwnCost
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::anAttackerThatCannotBeStoppedDoesNotEndTheSearch
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::burnInASecondPartStillPaysTheCostOfTheSpell
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::eachAttackerNeedsItsOwnNumberOfBlockers
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::aBlockerMovesOverToMakeRoomForAnother
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::doubleStrikeCountsTwiceWhenItIsBlockedToo
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::eachTriggerOfOneCardCountsOnce
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::noAttackIsAddedOnTheirTurn
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::waterbendInsideTheManaCostCouldTakeACreature
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::aFlyerOverheadDoesNotHideTheBlockBelow
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::aThirdBlockerStopsTheOneBesideMenace
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::animatedLandCouldPay
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::aCreatureLeftAtHomeDoesNotAttackLater
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::damageToACreatureIsNoBurn
  Check: manual: play with `--show`, and compare the `FACT` lines in `games/*/seat1.txt` with the board.

Hidden information and safety

- **AC-15** A person never sees the opponent's reasoning in the live feed.
  Check: tests/test_safety.py::Hidden.test_a_person_does_not_see_the_opponents_thoughts
- **AC-16** The viewer listens on this computer only and refuses other hosts and sites.
  Check: tests/test_safety.py::Viewer.test_this_computer_only
  Check: tests/test_safety.py::Viewer.test_other_host_names_refused
  Check: tests/test_safety.py::Viewer.test_other_sites_refused
- **AC-17** The page never builds HTML from text, and its script is pinned.
  Check: tests/test_safety.py::Viewer.test_page_never_builds_html_from_text
  Check: tests/test_safety.py::Viewer.test_script_is_pinned
- **AC-18** The menu starts only what it offered.
  Check: tests/test_safety.py::Menu.test_good_request_starts
  Check: tests/test_safety.py::Menu.test_bad_requests_do_not
- **AC-19** An archive with unsafe or duplicate names is refused.
  Check: tests/test_safety.py::Unpacking.test_refuses_unsafe_names
  Check: tests/test_safety.py::Unpacking.test_refuses_duplicates
- **AC-20** The published patch holds the same controller as the source.
  Check: tests/test_safety.py::Sources.test_patch_holds_the_same_controller

Whole games

- **AC-21** A game between two AI pilots finishes and names a winner.
  Check: manual: `make smoke`
- **AC-22** A game whose model server dies ends as void.
  Check: manual: stop the model server during a game. The summary says `void`.

## 6. Context files

`docs/ARCHITECTURE.md`, then the file you are about to change.

## 7. Open questions

None
