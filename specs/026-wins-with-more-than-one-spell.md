---
id: "026-wins-with-more-than-one-spell"
title: "Find wins that need more than one spell"
version: 1
status: draft
depends_on:
  - "013-clearer-questions-in-games"
  - "016-java-tests"
produces:
  - "src/test/java/com/dnabusleyllc/magictable/WinTest.java"
  - "tests/prompts/two-burns.txt"
  - "tests/prompts/two-burns.plain.txt"
  - "tests/prompts/two-burns.help.txt"
touches:
  - "src/main/java/com/dnabusleyllc/magictable/ClaudeController.java"
  - "src/forge-changes.patch"
  - "runtime.zip"
  - "play.py"
  - "src/test/java/com/dnabusleyllc/magictable/Board.java"
  - "tests/test_play.py"
  - "tests/prompts/README.md"
  - "README.md"
  - "docs/ARCHITECTURE.md"
  - "specs/000-baseline.md"
  - "specs/README.md"
---

# Spec 026: Find wins that need more than one spell

## 1. Purpose

With help on, the pilot takes a win from the attack alone, or from one burn spell or damage ability plus the attack. This spec looks for a win this turn from any combination of them. It is backlog item 4 and serves `INTENT.md`: the engine does the arithmetic.

**It would almost never matter.** In the saved games the pilot, Gemma 3 4B, missed such a win once, in a plain game that it won later anyway. With help it never missed one. Counted on 2026-12-25 with a throwaway script:

| Finished games of the model | Games | Its own turns | Turns with a win that needs two or more spells or abilities, missed | Of those games, lost |
| --- | --- | --- | --- | --- |
| Red deck, with help | 238, 150 lost | 1,933 | **0** | **0** |
| Red deck, plain | 188, 177 lost | 1,568 | **1** | **0** |
| Other decks | 142 | not counted | 0, they have no card that damages a player this way | 0 |

- The one win: `games/20261225-012628-93-62457`, turn 16. Lightning Strike and Plasma Bolt for exactly 5. The pilot cast Nova Hellkite instead. Help would have been off in that game, so this spec would not have changed it.
- The script looked at every decision where the pilot could act, with the damage and mana rules of section 4. The table counts its own main phases with an empty stack. There was no such win at any other moment either.
- It was checked against the table's own lines in the games with help. Its sure attack was right in 2,320 of 2,320 decisions. It agreed on whether there is a win in 5,432 of 5,434, and in the other 2 the table was wrong.

**Those 2 are a bug in today's help.** The table counts Fanatical Firebrand twice: 1 damage for its sacrifice, and 1 more as an attacker. In `games/20261224-220039-17-59710`, turn 14, and `games/20261225-054719-1-60519`, turn 18, it said "THAT WINS THE GAME", made the pilot sacrifice it, and the opponent was left with 1 life. The pilot won both games later. This spec fixes that too.

**Damage that is not counted matters more.** Prowess, Tomik, Izzet Sparkmage and the attack trigger of Hired Claw would have given 11 more turns with a missed win, in 10 games, 4 of them lost. Hired Claw's trigger alone gives 9 of the 11, in 8 games, 3 of them lost. That is not in this spec. See the first open question.

## 2. Non-goals

- Damage from triggers, prowess, or cards that add damage, such as Tomik. They are not counted, so a win can be missed but not invented.
- Abilities that do not target, such as the first ability of Chandra, Torch of Defiance.
- Casting a creature with haste to attack, removing a blocker, flashback, or X spells.
- Wins over more than one turn, or on the opponent's turn.
- Guessing what the opponent holds, or holding back because of it.
- Changing how blockers are counted. Menace on the pilot's attackers is backlog item 30.
- Help for plain games, for a person or for Forge's AI.
- A benchmark. The count above says it could not show a difference, so nobody may claim that this spec wins games.

## 3. Interfaces

### What the table prints for `facts`

At most one win is printed, as these lines, in this order:

    FACT Lightning Strike does 3 and Plasma Bolt does 2, all aimed at the opponent, and your attack does at least 1. They have 6 life. THAT WINS THE GAME unless they have a trick.
    WINCAST cast Lightning Strike {{1}{R}}  id19
    WINTAP tap id50 for C
    WINTAP tap id36 for R

Each line starts with two spaces, as today.

- `FACT` names every step in the order of section 4. For one step it is today's sentence, word for word. The part about the attack is left out when the attack adds nothing.
- `WINCAST` is the first step only, exactly as the table offers it.
- `WINTAP`, one for each mana, is a command that the table accepts. There is none if the first step costs no mana, or if it is a step that can only be used alone (section 4).

`LETHAL` and all other lines stay as they are. If the attack alone wins, no `WINCAST` is printed.

### The `BURN` line of a target question

    BURN damage rest life

The form stays. `rest` changes: it is what everything else in the win still does, if this is the first step of the win that `facts` last printed. Otherwise it is the sure attack, without the card itself if its cost taps or sacrifices it.

### `ClaudeController.java`

    /** One spell or ability of a win. */
    record Step(SpellAbility ability, String name, int damage) {}

    /** A win this turn: the steps in order, how to pay for the first, and the sure attack. */
    record Win(List<Step> steps, List<String> taps, int attack) {}

    /** The best win from what is offered now, or null. */
    Win win(Player foe)

    /** As sureAttack(Player), without the creatures in `out`. */
    int sureAttack(Player o, Set<Card> out)

### `play.py`

    class Seat:
        taps: list           # the WINTAP commands that go with self.win. Filled by study.

No new command-line options.

## 4. Behavior

### What can be a step

A step is a spell or ability that the table offers right now and that `burn` gives more than 0 damage for, as today. It can be part of a win **with other steps, or with the attack**, only if all of this holds:

- Its cost is only mana, `{T}`, loyalty, or sacrificing itself. The mana is generic or of one plain color.
- Its damage is a fixed number, or depends only on kicker or on void (`Count$Kicked`, `Count$Void`). Other numbers can shrink after the first step.

Any other step wins only alone, when its own damage is enough without the attack.

Each card is used once, so Burst Lightning is either kicked or not. If more than 8 cards have a step, only the 8 with the most damage are looked at.

### When it is certain

A combination wins if its damage plus the sure attack is at least the opponent's life, and all of it can be paid for together.

- **Mana.** Every step is paid at the same time, each mana used once, with the right colors. The cost of a step is what the engine asks now or what the action shows, whichever is more. A source counts if it is untapped, its mana ability costs only `{T}` and gives exactly one mana, and that mana may be spent on the step. So Rockface Village gives no red for a burn spell. Mana already in the pool is not counted.
- **The attack** is the sure attack as it is counted today: every creature that can attack does, and the opponent blocks as well as possible. A creature that a step taps or sacrifices, or that is tapped for mana, does not attack.
- **Lands in hand** are not counted. With help the land is played first, and then the table counts again.
- More than one step counts only in the pilot's own main phases with an empty stack. The attack counts only in the first one. A single step counts whenever it is offered, as today.

If several combinations win, the table takes the one with the fewest steps, then the least mana, then the one offered first. Of the ways to pay, it takes one with which the combination still wins.

### What it cannot know

The line keeps "unless they have a trick". The pilot cannot see a counterspell, removal for an attacker, a surprise blocker, life gain or damage prevention in the opponent's hand. The win is taken anyway: help does not guess.

Some things on the table are visible and still not counted, as today: a blocker with lifelink, a creature that can block two attackers, and permanents that prevent damage, gain life, punish spells or limit how many can be cast. With those on the table a win can be wrong. See the open questions.

### Finishing it

**No plan is stored in the pilot.** `facts` is asked each time the pilot may act, and before attacks and blocks, so each step is worked out from the table as it is then. Without a response, the rest of a win is still a win after each step, because the first step was paid with mana the others do not need. So the pilot goes on until the opponent is dead.

1. **Abilities come first**, because the opponent can remove a creature in response. **Then spells, the most damage first**, so that a counterspell is met early and the rest stays in hand. Equal ones go in the order offered.
2. The menu has only the step in `WINCAST`, so it is chosen without asking the model. `guard` finds it in the table's own options, not in the menu, because the menu leaves out duplicates.
3. `Seat.play` sends the `WINTAP` commands and the step together, in one message. Then nothing is left for the engine to choose about the cost.
4. The target question has `rest` in its `BURN` line, so the rule of today aims it at the opponent.
5. When the attack alone is enough, `LETHAL` takes over: go to combat, attack with everything.

**When the opponent responds**, the next `facts` decides:

- Still a win, also a different one: it goes on with that.
- No longer a win: there is no `WINCAST`. The pilot gets its usual menu with help, and the model chooses what to do with what is left. What was spent is gone.
- With the opponent's spell on the stack only a single step can win. Otherwise the model decides whether to respond, as today.

**When the engine refuses the step**, or it was already tried three times this turn, `Seat.play` sets `win` to `None` and `taps` to `[]` for that decision, before the menu is made. The pilot then gets its usual menu. Today the menu would be empty there. Mana from the taps stays in the pool, and the lands stay tapped.

**If working out the win fails**, `facts` prints `FACT-ERROR`, as today, and there is no win.

### Plain games

No change. Plain games never ask for `facts`, so the table never has a win to remember. Menus and prompts stay the same. Only `rest` in a `BURN` line of the transcript can be lower, for a creature whose own ability taps or sacrifices it, and plain games do not read it.

### Saved prompts

**None of the saved files changes**, plain or with help. They are replayed from what the table printed then, and an old `WINCAST` without `WINTAP` works as before. If one changes, that is a bug.

One transcript is added, `two-burns.txt`, written by hand with invented cards like `made-by-hand.txt`. It holds a win with two spells and an attack, played to the end, and one where the opponent responds and it no longer wins. `tests/prompts/README.md` names it as the second file written by hand.

### Other files

- `runtime.zip` is rebuilt with `make runtime`. It is about 30 MB, and every rebuild adds that to the repository. `docs/java-move.md` already plans a rebuild for step M, and this one comes on top.
- `README.md` and `specs/000-baseline.md` say that help takes a win from any combination of burn, damage abilities and the attack. The baseline's AC-14 also names the tests in `WinTest`, and its version goes up by one.
- `docs/ARCHITECTURE.md` describes `WINCAST` as the first step of a win, and `WINTAP`.
- This has to be built before step E of `docs/java-move.md`, which freezes the pilot in `play.py`, or after step J.

## 5. Acceptance criteria

**The table.** In AC-1 to AC-8 it is your first main phase, the stack is empty, your creatures can attack, and the opponent has no creatures unless named. "A win" means a `WINCAST` line.

- **AC-1** Lightning Bolt and Shock in hand, two Mountains. At 5 life there is a win: Lightning Bolt first, with one `WINTAP` for R. At 6 life there is none. With one Mountain there is none at 5.
  Check: src/test/java/com/dnabusleyllc/magictable/WinTest.java::twoSpellsWin
- **AC-2** Lightning Strike and Shock at 5 life. With two Mountains and Wastes there is a win, and Lightning Strike is paid with one R and with C from Wastes. With one Mountain and two Wastes there is none.
  Check: src/test/java/com/dnabusleyllc/magictable/WinTest.java::colorsArePaidTogether
- **AC-3** Burst Lightning and six Mountains. At 4 life the kicked one wins. At 6 life there is no win, because the card is used once.
  Check: src/test/java/com/dnabusleyllc/magictable/WinTest.java::eachCardOnce
- **AC-4** Fanatical Firebrand, Shock and a Mountain against Grizzly Bears. At 3 life there is a win, and the Firebrand's ability is the first step. At 4 life there is none.
  Check: src/test/java/com/dnabusleyllc/magictable/WinTest.java::abilityComesFirst
- **AC-5** Fanatical Firebrand and Hill Giant, nothing else. At 5 life there is no win. If the Firebrand is used anyway, its `BURN` line is `1 3 5`.
  Check: src/test/java/com/dnabusleyllc/magictable/WinTest.java::sacrificedCreatureDoesNotAttack
- **AC-6** Iron Myr and Lightning Bolt. At 4 life there is no win, because the Myr has to pay. With a Mountain as well there is a win, and `WINTAP` names the Mountain.
  Check: src/test/java/com/dnabusleyllc/magictable/WinTest.java::manaCreatureDoesNotAttack
- **AC-7** Galvanic Blast and Shock with two Mountains: no win at 4 life, because the damage of Galvanic Blast is not fixed. With only Galvanic Blast there is a win at 2.
  Check: src/test/java/com/dnabusleyllc/magictable/WinTest.java::changingDamageOnlyAlone
- **AC-8** In AC-1 at 5 life, choosing the step gives a target question with `BURN 3 2 5`. With Goblin Piker as well, at 7 life, it is `BURN 3 4 7`.
  Check: src/test/java/com/dnabusleyllc/magictable/WinTest.java::restOfTheWin
- **AC-9** The board of AC-1 at 5 life gives no win on the opponent's turn. At 3 life Lightning Bolt alone does.
  Check: src/test/java/com/dnabusleyllc/magictable/WinTest.java::severalStepsOnlyInOwnMainPhase
- **AC-10** The boards of spec 016 give the same answers as before.
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::burnPlusAttackWins

**The pilot.** In `tests/test_play.py`, in the class `Winning`, with a stand-in table.

- **AC-11** With `WINCAST` and two `WINTAP` lines, the seat sends both taps and the step in one message, without asking the model. Without `WINTAP` it sends only the step.
  Check: tests/test_play.py::Winning.test_step_is_paid_as_told
- **AC-12** A win over two steps and an attack is played to the end without asking the model, and both spells are aimed at the opponent.
  Check: tests/test_play.py::Winning.test_win_is_finished
- **AC-13** If there is no `WINCAST` after the first step, the seat offers the usual menu and asks the model.
  Check: tests/test_play.py::Winning.test_win_is_lost_to_a_response
- **AC-14** A step whose label is a duplicate on the menu is still the one that is sent.
  Check: tests/test_play.py::Winning.test_step_is_not_lost_as_a_duplicate
- **AC-15** After the engine refused the step, or after three tries, the menu is the usual one and not empty.
  Check: tests/test_play.py::Winning.test_refused_step
- **AC-16** With `--plain` the seat never asks for `facts`, and nothing is forced.
  Check: tests/test_play.py::Winning.test_plain_ignores_wins
- **AC-17** The saved prompts match, and `git diff` shows no change to a `.txt` file in `tests/prompts/` that was there before.
  Check: tests/test_prompts.py::Prompts.test_saved_prompts
- **AC-18** It works in a real game with the shipped archive.
  Check: manual: run `make runtime`, delete `runtime/` when no game is running, and play red against red with `--ada local` and help until a transcript has a `FACT` with two steps. Read that turn in `seat1.txt`: the lands tapped are those in `WINTAP`, and both spells hit the opponent. The count says this may take hundreds of games. After 20 without one, play such a turn by hand with `table.py` and `seat.py`, and send the `WINTAP` lines and the step yourself. Then say in the report that the pilot's part was checked only by AC-11 and AC-12.

## 6. Context files

- `ClaudeController.java`: `burn`, `sureAttack`, `facts`, `askTargets`, `playChosenSpellAbility`, and `chooseSpellAbilityToPlay`, which offers actions and takes `tap`.
- `play.py`, on the branch of spec 013: `study`, `guard`, `cavern` and `play` in `Seat`. Cavern of Souls already sends a tap with a spell.
- `specs/016-java-tests.md`: `Board`, and how a check names a Java test.
- `docs/adr/0002-help-is-on-by-default-and-measurable.md`: what new help needs.
- `tests/prompts/README.md` and `made-by-hand.txt`: how to write a transcript by hand.

## 7. Open questions

1. **Build this at all?** The count found 0 missed wins in 238 games with help. Suggestion: no. Drop this spec, and write a smaller one that fixes the Firebrand counted twice and adds Hired Claw's attack trigger to the sure attack. That trigger alone would have shown a win on 9 missed turns, in 8 games, 3 of them lost.
2. **If it is built, fix the Firebrand first on its own?** It is a false "guaranteed win" in today's help, so it can be a bug fix with a test that fails first, without this spec. Suggestion: yes. Spec 016 is built, so it can have a Java test. Do it together with backlog item 30, so that `runtime.zip` is rebuilt once for both.
3. **Visible cards that make a win wrong**, such as a blocker with lifelink. You asked for blockers as they are counted today, so this draft leaves it and says so. But then "certain" is not quite true with such a card on the table. Suggestion: leave it here and add a backlog item, because it is just as wrong for one spell or the attack alone. No deck in `decks/` that the pilot has met in a benchmark has such a blocker.
4. **Spec 016 as a dependency.** You named only 013. Suggestion: keep 016 as well, because the mana and color rules need its Java tests. It is already implemented, so it holds nothing up.
