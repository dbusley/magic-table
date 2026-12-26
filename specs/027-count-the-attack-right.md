---
id: "027-count-the-attack-right"
title: "Count the sure attack right"
version: 1
status: implemented
depends_on:
  - "013-clearer-questions-in-games"
  - "016-java-tests"
produces:
  - "src/test/java/com/dnabusleyllc/magictable/DuelTest.java"
touches:
  - "src/main/java/com/dnabusleyllc/magictable/Duel.java"
  - "src/main/java/com/dnabusleyllc/magictable/ClaudeController.java"
  - "src/forge-changes.patch"
  - "runtime.zip"
  - "src/test/java/com/dnabusleyllc/magictable/Board.java"
  - "src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java"
  - "README.md"
  - "docs/ARCHITECTURE.md"
  - "specs/000-baseline.md"
  - "specs/README.md"
---

# Spec 027: Count the sure attack right

## 1. Purpose

With help on, the table works out what an attack is sure to do, and the pilot takes a win that follows from it without asking the model. That sum is wrong in four ways. This spec fixes them together, so that `runtime.zip` is rebuilt once. It serves `INTENT.md`: the engine does the arithmetic, so the arithmetic has to be right.

**It also carries a small change for spec 029**, benchmarks on the same deals: `Duel.java` can be given the seed of a game. It has nothing to do with the attack. It is here so that `runtime.zip` is rebuilt once for both specs. Nothing uses it until 029 is built.

| | What is wrong today | In the saved games of the red deck |
| --- | --- | --- |
| **Fanatical Firebrand** | It counts twice: 1 damage for its sacrifice, and 1 more as an attacker. So the table announces wins that are not there. | 2 false wins. The pilot sacrificed it, and the opponent was left with 1 life. It won both games later. |
| **Hired Claw** | The damage of its attack trigger is not counted, so wins are missed. | 8 turns with a missed win in 7 games, 2 of them lost |
| **Menace** | One creature is thought to block an attacker with menace, so wins are missed. This is backlog item 30. | None. No card with menace came up. |
| **Attackers used up by the burn** | An attacker still counts when the engine may tap it to pay for a burn spell, or when a cost may sacrifice it. So the table can announce wins that are not there. | With help, no turn changes: no false win of this kind, and no real one lost. In 1 plain game, the fix would hide a real win on 2 turns. |

**How it was counted.** On 2026-12-25 a throwaway script read the 426 finished games in which Gemma 3 4B played the red deck: 238 with help and 188 plain. Of the 8 turns with Hired Claw, 6 were in 5 games with help, 2 of them lost. The other 2 were in 2 plain games, both won, where this help would be off. A turn counts as missed if the game did not end in it. The script used the rules of section 4. Its sure attack, without the trigger, was the same as the table's in all 2,320 decisions in the pilot's own first main phase, with an empty stack, where the table printed one. In all 275 attacks with Hired Claw in those games, the trigger went off.

The false wins are in `games/20261224-220039-17-59710`, turn 14, and `games/20261225-054719-1-60519`, turn 18.

**The fourth fix has a price, and the saved games show only the price.** The one card in them that can attack and make mana is an animated Soulstone Sanctuary. It could attack while a burn spell could be cast on 13 turns, 5 of them with help. On 2 of the 13, both in the plain game `games/20261225-124711-2-54765`, which the pilot lost, the fix hides a win:

- Turn 27: Lightning Strike, the attack and Hired Claw's trigger for exactly 8.
- Turn 29: a kicked Burst Lightning and the attack for exactly 8. Today's sum finds this one.

Both were real wins if the engine had paid with the eight Mountains. No card with convoke or a cost that takes another creature came up. The owner decided to fix it anyway, because a false win is worse than a missed one.

**This will not show in a win rate.** With help, it would have changed a turn in 7 of the 238 games: 5 with Hired Claw and 2 with the Firebrand. Nobody may claim that it wins games.

## 2. Non-goals

- Any other trigger, prowess, or cards that add damage, such as Tomik, Izzet Sparkmage. Without them a win can be missed, but not invented.
- Wins that need more than one spell or ability (spec 026, dropped).
- Blockers with lifelink and other visible cards that make a sure win wrong. That is backlog item 31.
- Changing `play.py`, a prompt's layout or a menu.
- Changing what `facts` says about blocking on the opponent's turn. It already knows menace there.
- A benchmark.

## 3. Interfaces

### `ClaudeController.java`

    /** As sureAttack(Player), when this spell or ability is used first. */
    int sureAttack(Player o, SpellAbility first)

    /** The damage of the attackers that the best blocks can stop. */
    static int stopped(List<Card> at, List<Card> bl, Player o)

    /** One Hired Claw or a card like it for each attack trigger that is sure to hit o if these attack. */
    List<Card> sureTriggers(List<Card> at, Player o)

`sureAttack(Player)` stays. `facts` and both forms of `sureAttack` use `stopped` and `sureTriggers`, so there is one way to count.

### `Duel.java`, for spec 029

    /** The seed from -Dseed, or a random one without it. */
    static long seed()

`main` uses it in place of `System.nanoTime()` for the seed. Without `-Dseed`, games are random, as today. A value that is not a `long` throws, so the table does not start. `result.txt` keeps its `seed N` line. `play.py` gets its options in 029, not here.

### What the table prints

The lines `LETHAL`, `WINCAST` and `BURN` keep their form. Two `FACT` lines can look different:

    FACT Attacking with everything deals 2 if nothing blocks, and at least 1 even against their best blocks. They have 9 life. That counts 1 damage from attack triggers (Hired Claw).
    FACT Boggart Brute 3/2 id7 attacking: only 2 or more of these together can block it: Grizzly Bears 2/2, Hill Giant 3/3

- The last sentence of the first line is there only if a trigger is counted. Both numbers include it. With two of them it ends in `2 damage from attack triggers (Hired Claw, Hired Claw).`
- The second form is only for an attacker that needs more than one blocker. The number is how many it needs. It lists every creature that may block it, in the order of today's line. If there are fewer of them than it needs, the line ends in `nothing they have can block it`, as today.

### `Board.java`

    /** Picks this action while the pilot has priority, and returns the BURN line of its target question. */
    String burnLine(String action)

`Board` may also get small setters for a tapped creature. It stays a helper without tests.

## 4. Behavior

### Fanatical Firebrand

When a spell or ability is counted together with the attack, its own card does not attack if the cost taps or sacrifices that card. This goes for the `WINCAST` sum and for the second number of the `BURN` line. Such a card also gives no attack trigger.

- It goes for every card with such a cost, not only for Fanatical Firebrand.
- A win from the attack alone still counts it as an attacker.
- With another spell, such as Lightning Bolt, it still attacks and counts.

### Hired Claw

The damage of a trigger is added to the attack, and blockers cannot stop it. **A trigger that could fail is never counted.** It counts only if all of this holds:

1. Its card is on the battlefield under the pilot's control. It may be tapped or just have arrived: any attacking Lizard sets the trigger off.
2. It goes off when attackers are declared (`AttackersDeclared`). Its only condition is which creatures attack (`ValidAttackers`), and at least one creature in the counted attack fits.
3. All it does is deal a fixed number of damage to a target opponent (`DealDamage`, `ValidTgts$ Opponent`), and it can target this opponent now. So it does not count if the opponent has hexproof.
4. Apart from `TriggerZones$ Battlefield`, `Execute$` and the description, it has no other parameter: nothing optional, no further condition, no limit for each turn and no second effect. A parameter that the code does not know means that it does not count.

Two more rules:

- Together with a spell or ability, only the attackers that still count under the next heading can set it off.
- It counts only while attackers can still be declared. Once they are, the trigger has gone off or it never will.

Each trigger counts for itself, so two Hired Claws give 2 damage. When the table says `LETHAL`, the pilot attacks with everything that was counted, so the trigger goes off. With one opponent there is one target, and the engine does not ask.

The opponent can still remove the only Lizard before the attack. That is a trick, and the line already says "unless they have a trick".

### Attackers that the burn could use up

The engine chooses how a cost is paid. So when a spell or ability is counted together with the attack, an attacker that might be used up first is left out, in the `WINCAST` sum and in the second number of the `BURN` line:

- **If it costs mana, no creature with a mana ability attacks in the sum**, even if there is enough other mana. An animated Soulstone Sanctuary is such a creature.
- **If it could take another creature, the attack does not count at all.** Then it wins only if its own damage is enough. This goes for a spell with convoke, improvise or harmonize, and for a cost with any part other than mana, `{T}`, loyalty, life, discarding, or sacrificing its own card. A part that the code does not know counts as taking a creature.

A win from the attack alone still counts all of them. After the burn has resolved, `facts` counts again with what is really left, so a win that was left out is then seen, if the pilot chose to cast the burn at the opponent.

### Menace

An attacker needs as many blockers as the engine says (`getMinNumBlockersForAttacker`), so 2 with menace. `stopped` finds the blocks that stop the most damage:

- Each creature blocks one attacker, as today.
- An attacker is stopped only if as many creatures as it needs block it, and each of them can.
- The answer has to be the best one. Taking the biggest attacker first is not enough: two creatures may stop more by blocking two small attackers than one big one with menace.
- If more than 8 attackers need more than one blocker, the others are counted as if one were enough. That can only make the sure attack smaller.

If no attacker needs more than one blocker, every answer is the same as today.

### When something goes wrong

If the sum fails, `facts` prints `FACT-ERROR`, as today. The pilot then has no sure win and gets its usual menu.

### Plain games and saved prompts

Plain games never ask for `facts`, so nothing changes for them. In their transcripts the second number of a `BURN` line can be different. They do not read it.

**No saved prompt changes.** They are replayed from what the table printed then. If one changes, that is a bug.

### Order of work

- The tests of AC-1 to AC-11 are written first, in a commit of their own, and the pull request shows how those that have to fail do fail on today's code. The code changes come after that. Section 5 says what today's code gives.
- `runtime.zip` is rebuilt **once**, with `make runtime`, in the last commit that changes Java. It is about 30 MB, and each rebuild adds that to the repository. If a review changes the Java again, tell the owner before rebuilding.
- This spec changes how the pilot plays with help. It waits for 013 because the benchmark of 013 must run first.

### Other files

- `README.md` and `specs/000-baseline.md` say that the guaranteed win counts Hired Claw's attack trigger, and leaves out attackers that the burn could use up. The baseline's AC-14 also names the new tests, and its version goes up by one.
- `docs/ARCHITECTURE.md`: debt 2 no longer names menace when you attack, or the `BURN` line.
- `specs/README.md`: backlog item 30 is done.

## 5. Acceptance criteria

"You" is the seat that asks for `facts`. It is your first main phase, your creatures can attack unless a criterion says otherwise, and the opponent has only what is named. "Today" is what the code gives before this spec.

**Fanatical Firebrand**

- **AC-1** Fanatical Firebrand and Hill Giant at 5 life: no `WINCAST`. Today there is one, with "at least 4". At 4 life `facts` prints `LETHAL` with both ids, as today.
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::sacrificedCreatureDoesNotAttack
- **AC-2** On the same board at 5 life, using the Firebrand's ability gives `BURN 1 3 5`. Today it is `BURN 1 4 5`.
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::burnLineLeavesOutTheSacrifice

**Hired Claw**

- **AC-3** Hired Claw 1/2 against Grizzly Bears: 2 if nothing blocks and at least 1, with the sentence about the trigger. At 1 life there is `LETHAL`. Today it is 1 and at least 0, without `LETHAL`. A tapped Hired Claw next to an attacking one, against no creatures, gives at least 3. Today it is 1.
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::attackTriggerCounts
- **AC-4** Hired Claw, a Mountain and Lightning Bolt in hand against Grizzly Bears: `WINCAST` at 4 life, and none at 5. Today there is none at 4.
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::burnPlusTriggerWins
- **AC-5** The trigger is not counted on the first three boards, nor together with the spell or ability on the last two. Each has Grizzly Bears on the opponent's side, and `facts` says at least 0 for the first three:
  - Hired Claw, and the opponent has Leyline of Sanctity.
  - A tapped Hired Claw and Goblin Piker, which is not a Lizard.
  - Raging Regisaur, whose trigger can have any target.
  - A tapped Hired Claw, Maskwood Nexus, Iron Myr, a Mountain and Lightning Bolt in hand, at 4 life: no `WINCAST`, because the Myr could be tapped to pay.
  - Hired Claw and Goblin Bombardment, at 2 life: no `WINCAST`, because Hired Claw could be the creature that is sacrificed.

  On the last two, the attack alone does count the trigger: at least 1. That part fails today, and the rest passes today and must still pass.
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::triggerThatCouldFailIsNotCounted

**Menace**

- **AC-6** Boggart Brute 3/2 against one Grizzly Bears: at least 3, nothing can block it, and at 3 life there is `LETHAL`. Today it is at least 0.
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::oneCreatureCannotBlockMenace
- **AC-7** Boggart Brute against Grizzly Bears and Hill Giant: at least 0, and the line about the Brute is the second one in section 3. Today that line gives a result for each blocker alone.
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::twoCreaturesCanBlockMenace
- **AC-8** Boggart Brute and two Grizzly Bears against two Grizzly Bears: 7 if nothing blocks, and at least 3. Today it is at least 2, and blocking the biggest attacker first would give 4.
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::bestBlocksWithMenace

**Attackers that the burn could use up**

- **AC-9** Iron Myr 1/1, a Mountain and Lightning Bolt in hand, against no creatures, at 4 life: no `WINCAST`, and casting Lightning Bolt gives `BURN 3 0 4`. Today there is a `WINCAST`, and the line is `BURN 3 1 4`. At 3 life there is one, as today. With Goblin Piker as well, at 5 life, there is one that says "at least 2". Today it says "at least 3".
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::attackerThatCouldPayIsNotCounted
- **AC-10** Goblin Bombardment and Hill Giant, against no creatures, at 4 life: no `WINCAST`. Today there is one. At 1 life there is one, as today.
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::attackerThatCouldBeSacrificedIsNotCounted
- **AC-11** Stoke the Flames in hand, which has convoke and does 4, four Mountains and Goblin Piker, against no creatures, at 6 life: no `WINCAST`. Today there is one. At 4 life there is one, as today.
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::attackerThatCouldConvokeIsNotCounted

**The rest**

- **AC-12** The boards of spec 016 give the same answers, and their tests are not changed.
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::oneBlockerStopsTheBiggestAttacker
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::flyerWinsPastGroundBlocker
  Check: src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::burnPlusAttackWins
- **AC-13** The saved prompts match, and no file in `tests/prompts/` is changed.
  Check: tests/test_prompts.py::Prompts.test_saved_prompts
- **AC-14** The published patch holds the same controller as the source.
  Check: tests/test_safety.py::Sources.test_patch_holds_the_same_controller
- **AC-15** The shipped archive has the new code, and it was rebuilt once.
  Check: manual: clone the branch into a new folder, so that `runtime/` is unpacked from the new `runtime.zip`. Play red against red there with a local model and help until a `seat1.txt` has `from attack triggers (Hired Claw`. That should take a few games. `git log --oneline origin/main..HEAD -- runtime.zip` shows one commit. In the same folder, run `JAVA_TOOL_OPTIONS=-Dseed=7 python3 play.py decks/red.txt decks/red.txt --ada ai --ben ai --no-view`. The `result.txt` of that game says `seed 7`.

**The seed, for spec 029**

- **AC-16** Without the property, `seed()` gives a number. With `7` it gives 7, and with `x` it throws. The test puts the property back afterwards.
  Check: src/test/java/com/dnabusleyllc/magictable/DuelTest.java::seedComesFromTheProperty

## 6. Context files

- `ClaudeController.java`: `burn`, `sureAttack`, `augment` and `facts`, and `askTargets`, which prints `BURN`.
- `play.py`: `study`, `guard` and `automatic` in `Seat`, which read these lines. They do not change.
- `CombatMathTest.java` and `Board.java`: how a board is set up, and `factsWithSpells` for spells in hand.
- `specs/016-java-tests.md`: where the tests find the engine.
- `hired_claw.txt` and `fanatical_firebrand.txt` under `res/cardsfolder/` in the unpacked engine: how Forge writes a trigger and a cost.

## 7. Open questions

None
