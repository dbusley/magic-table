---
id: "006-no-wasted-turn"
title: "Do not waste a turn, but let the model hold a spell"
version: 3
status: dropped
dropped_because: "Gemma 4 rarely wastes a turn this way, and the draft was written for an older model"
depends_on:
  - "000-baseline"
  - "001-benchmark-records"
  - "005-you-and-opponent"
produces: []
touches:
  - "play.py"
  - "README.md"
  - "docs/ARCHITECTURE.md"
  - "specs/000-baseline.md"
---

# Spec 006: Do not waste a turn, but let the model hold a spell

## 1. Purpose

Small models end their turn while holding a creature they can pay for. Sometimes that is right: to play around a counterspell, to avoid losing a full board to a sweeper, or because the deck wins by waiting. So this adds two things under principle 3 of `INTENT.md`. A guardrail blocks ending the turn only when holding the creature clearly gains nothing. In every other case the model keeps the choice and gets one line of fact, which covers every spell it can cast. Both are help, and `--plain` turns both off. The spec depends on 005 so that the two are built and measured one at a time.

What the 20 games with help in `benchmarks/20261225-000010-google-gemma-3-4b.json` show:

| | Rounds 1 to 11 | All 20 rounds |
| --- | --- | --- |
| Turns ended with any castable spell | 12 of 68, in 6 games | 17 of 127, in 9 games |
| Turns ended with a castable creature | 11 of 68, in 5 games | 13 of 127, in 6 games |
| The guardrail would have acted | 5 | 6 |
| The model would have kept the choice, with the line of fact | 7 | 11 |

The turns it would have caught are round 4 turns 1, 3 and 7, round 8 turn 9, round 10 turn 14, and round 18 turn 3. On all but one of them the opponent had no untapped mana. The other is round 10, where the model was about to die.

All six games with an uncast creature were losses, but this is not the main reason the model loses. In round 10 the creature would have stopped the only attacker on the board. The opponent then turned a land into a second 3/3 attacker, so the model would still have died.

## 2. Non-goals

- Making the model cast noncreature spells, activate abilities, or cast creatures before combat.
- Teaching the model when to bait or hold. Holding a spell to play around a counterspell, and leading with a weaker spell to draw one out, are both good plays. The help leaves them open and says nothing about them.
- Ranking spells or suggesting an order. Any choice still on the menu is allowed.
- Guessing what the opponent holds. The line of fact does not say "they may have a counterspell".
- The other blunders in these games. They need their own specs.
- Any change to Java.

## 3. Interfaces

Four new methods in `play.py`. `m` is a menu of `(label, command)` pairs, as `Seat.menu` returns it.

    class Seat:
        def creatures(self, m: list) -> list:
            """(card name, command) for each creature on this menu that is simply there to be cast."""

        def doomed(self, name: str) -> bool:
            """True if the creatures on the board kill us next turn, and casting this creature to block stops that."""

        def idle(self, m: list) -> list:
            """Commands from creatures where holding the creature clearly gains nothing. Empty if ending the turn may be right."""

        def hold_fact(self, m: list) -> str:
            """One line for the prompt: every spell on this menu, and the opponent's untapped lands. Empty if there is no spell."""

No new command-line option. `Seat.guard` and `Seat.fallback` keep their signatures.

## 4. Behavior

**When it applies.** In `guard`, with help on, for an action on the model's own turn in `MAIN2`, with an empty stack and no land to play. `MAIN1` needs nothing new: with help on, ending the turn from there is already off the menu, and going to combat leads to `MAIN2`.

- If `idle(m)` is not empty, `end the turn` is taken off the menu. Everything else stays. After each action the menu is built and judged again.
- Otherwise nothing is removed. If `end the turn` is on the menu and `hold_fact(m)` is not empty, that line is added to `self.facts`, so it appears under "Worked out for you". `m` is the menu the model is about to see, after the other guardrails.

**Holding and baiting stay open.** Only `end the turn` is ever removed, and only because of a creature. No spell is taken off the menu, moved or marked, so the model can always lead with any spell it likes. If the opponent has untapped mana, it can also hold everything, with one exception: rule 2 below, when the model dies next turn without a blocker.

**What `creatures` returns.** Only the guardrail uses it. Every `cast` command where all of these are true:

- the card's type includes `Creature`
- the cost on the menu is the card's printed cost. Warp, other alternative costs and costs with extras do not count.
- the cost has no `{X}`, since waiting for a bigger X can be right
- it is not a legendary creature with the same name as one the model already controls
- its rules text does not have the word `flash`. `flashback` does not count.

**What `idle` returns.** It is empty if the model's hand holds any of these, because they are reasons to wait:

- a card whose type includes `Instant`, which covers counterspells, or with the word `flash` in its rules text
- a card that may sweep the board: its rules text has `all creatures` or `each creature`
- a card it cannot identify, or has no rules text for

Otherwise it returns the commands from `creatures` where at least one of these is true:

1. **They cannot respond.** The opponent has no untapped mana, and the model controls fewer than two creatures.
2. **We die without it.** `doomed` is true for this creature. This applies however many creatures the model controls.

So with two or more creatures on the board, a creature is never forced unless the model is about to die.

**No untapped mana** means that every land of the opponent is tapped, and no untapped nonland permanent of theirs has the word `add` in its rules text. A permanent with no rules text to be found, such as a token, counts as mana if it is untapped.

**How `doomed` works it out**, from the board only:

- Every creature of the opponent attacks with its printed board power. Tapped ones untap first. Life totals come from the `== Turn` line.
- Each untapped creature of ours stops one attacker, the strongest first, whatever abilities it has. If the rest deal less than our life, the answer is no.
- The new creature then stops the strongest attacker left that it can surely block. An attacker with `flying`, `menace`, `trample`, `can't be blocked`, `fear`, `intimidate`, `shadow`, `skulk`, `horsemanship`, `protection` or a landwalk ability in its rules text, or with no rules text to be found, is not one of those. Nor is any attacker if the new creature's own text says `can't block`.
- The answer is yes only if what is left then deals less than our life.

Each doubt is settled towards "no", so the model keeps its choice. Burn, lands that turn into creatures, and attacks on planeswalkers are not counted.

**The line of fact.** `hold_fact` names every card with a `cast` command on the menu, creature or not, once each and in menu order, joined with ` or `. That includes cards the guardrail ignores, such as instants, a second legendary copy or a warp cost. Abilities are not spells and are left out. The line states facts only. It never says which spell is better, what to cast first, or whether to cast at all. Then it gives the number of untapped lands, and how many of them can make each colour, in the order white, blue, black, red, green:

    You can still cast Chandra, Torch of Defiance or Emberheart Challenger. They have 2 untapped lands. 2 can make blue.
    You can still cast Emberheart Challenger or Hired Claw. They have 1 untapped land. 1 can make red.
    You can still cast Hired Claw. They have no untapped lands.

A land that can make two colours counts for both. Colours come from the sentences with `Add` in the land's rules text: the symbols `{W}`, `{U}`, `{B}`, `{R}` and `{G}`, or all five for `any color`. If no colour is found, the last sentence is left out.

**Public information only.** The rule and the line read the opponent's `THEIRS` line, our own board and hand, our life, and the rules text of cards on that board. They never use the opponent's hand, the size of it, cards revealed from it, their decklist, or a guess. Rules text of a card in play is public.

**Why remove the choice at all.** On all 13 turns the model was offered a creature in both main phases and ended the turn anyway, and `SYSTEM` already tells it to look for a missed spell first. A plain warning may be ignored again. Where holding gains nothing, removing the choice costs nothing. Everywhere else holding may be the right play, so the model gets the facts and decides.

**It plays some turns by itself.** On 4 of the 6 turns it would have caught, the creature was the only other choice. `automatic` then casts it without asking the model, as it does for a lone land. That counts in `helped`, and the log says `automatic`.

**Never stuck.**

- `play` takes refused and repeated actions off the menu after `guard` runs. That order could leave an empty menu here, so the filter moves to before `guard`. If the engine refuses the creature, or it was already tried three times this turn, `idle` no longer sees it and `end the turn` comes back.
- `fallback` looks for a way to pass. If there is none, it picks the first command in `idle(m)`, and only then the last choice on the menu.
- As before, a guardrail that would leave nothing gives way.

**Known limits.** A spell the opponent can cast without mana is not seen. Nor is an instant of ours that can be cast from a graveyard or exile, or the instant half of a two-part card.

**Honesty.** `helped` goes up by one each time the choice is removed. The line of fact does not count, like the other facts. `README.md` adds both to "Help for small models". `specs/000-baseline.md` adds both to the list under "Help".

## 5. Acceptance criteria

Tests use the fixtures in section 6. They go in `tests/test_play.py`, in a class `Idle`. "Acts" means `end the turn` is not offered. "Holds" means it is offered and the line of fact is in `self.facts`.

- **AC-1** Round 10 (board A): it acts, though the opponent has an untapped land, and `helped` goes up by one.
  Check: tests/test_play.py::Idle.test_round_10_must_act
- **AC-2** On board A it holds at 4 life, and holds if Tersa Lightshatter has flying.
  Check: tests/test_play.py::Idle.test_not_dying_or_cannot_block
- **AC-3** On board B, with the opponent tapped out, it acts and the model still chooses between two creatures.
  Check: tests/test_play.py::Idle.test_tapped_out_opponent
- **AC-4** Board B with the opponent's lands changed to `{Island=1, Watery Grave=1}`: it holds, and the line is `You can still cast Emberheart Challenger or Hired Claw. They have 2 untapped lands. 2 can make blue, 1 can make black.`
  Check: tests/test_play.py::Idle.test_holds_against_open_blue_mana
- **AC-5** Board B with two creatures of ours in play: it holds, though the opponent is tapped out. With one, it acts.
  Check: tests/test_play.py::Idle.test_holds_with_a_board_out
- **AC-6** Two creatures of ours in play, both tapped, and lethal damage coming that a new blocker stops: it acts.
  Check: tests/test_play.py::Idle.test_acts_with_a_board_when_dying
- **AC-7** With the opponent tapped out, it holds if the hand has Burst Lightning (board C with their Mountain tapped), Countersculpt, a flash creature, Deadly Cover-Up, or a card that cannot be identified. The word `flashback` changes nothing.
  Check: tests/test_play.py::Idle.test_reasons_to_wait_in_hand
- **AC-8** With the opponent tapped out, an untapped permanent of theirs that makes mana, or one with no rules text, means it holds.
  Check: tests/test_play.py::Idle.test_other_mana
- **AC-9** On board D, a second Tomik, Izzet Sparkmage does not block ending the turn, but the line still names it. The same goes for Nova Hellkite at its warp cost, a creature with `{X}` in its cost, and a creature with flash.
  Check: tests/test_play.py::Idle.test_creatures_the_guardrail_ignores
- **AC-10** Changing the opponent's hand size, or adding a `REVEALED` event, changes neither the menu nor the line.
  Check: tests/test_play.py::Idle.test_public_information_only
- **AC-11** With `coach=False` on boards A, B and C, the menu is complete, there is no line, and `helped` stays 0.
  Check: tests/test_play.py::Idle.test_plain_has_neither
- **AC-12** When the engine refuses the only creature, the next menu offers `end the turn`, and the game goes on.
  Check: tests/test_play.py::Idle.test_refused_creature
- **AC-13** With no usable answer and no way to pass on the menu, `fallback` picks the creature.
  Check: tests/test_play.py::Idle.test_fallback
- **AC-14** A land still comes first, and nothing changes on the opponent's turn or with a spell on the stack.
  Check: tests/test_play.py::Idle.test_other_moments
- **AC-15** The benchmark is repeated and compared with the run made for spec 005.
  Check: manual: follow "Measuring" below, and give the owner the comparison.
- **AC-16** Board E, with open blue mana: every castable spell and `end the turn` stay on the menu, in the same order as with `coach=False`, and `helped` stays 0.
  Check: tests/test_play.py::Idle.test_open_blue_mana_keeps_every_choice
- **AC-17** On board E the line is exactly `You can still cast Fanatical Firebrand or Chandra, Torch of Defiance or Tomik, Izzet Sparkmage. They have 2 untapped lands. 2 can make blue, 1 can make black.` With the menu reversed, the names are reversed too.
  Check: tests/test_play.py::Idle.test_line_lists_every_spell_in_menu_order
- **AC-18** With only noncreature spells castable and the opponent tapped out, `end the turn` stays and the line names those spells.
  Check: tests/test_play.py::Idle.test_other_spells_never_block_ending_the_turn
- **AC-19** When the guardrail acts on board E with every land of the opponent tapped, only `end the turn` is gone. All three spells and the ability stay, in the same order.
  Check: tests/test_play.py::Idle.test_only_ending_the_turn_is_removed
- **AC-20** The control deck can still wait.
  Check: manual: run `python3 play.py decks/control_lantern.txt decks/red.txt --ada local --ben ai --games 3`. In each `seat1.txt`, look at every `MAIN2` menu with a castable creature. Where section 4 says to hold, `decisions-Ada.txt` must never show the creature cast as `automatic`.

**Measuring.** Run this only after spec 005 is merged and measured. Commit first, use the same model and settings, and run the same 20 rounds:

    python3 play.py decks/red.txt decks/red.txt --ada local:google/gemma-3-4b --ben ai --compare --games 20 --save

Compare with the run from spec 005, not the first one. The plain arm should not change, so any difference there shows how much two runs vary by chance. Report wins, `helped`, bad replies and fallbacks for each arm. Then count turns ended with a castable creature, over the `seat1.txt` files of one arm:

    cat FILES | awk '/^== Turn/{own=/\(MINE\)/;c=0} /^    #[0-9]+ cast (Hired Claw|Nova Hellkite|Emberheart Challenger|Tersa Lightshatter|Stingcaster Mage|Fanatical Firebrand|Tomik)/{c=1} /^  > turn/{t++; if(own&&c)n++} END{print n+0" of "t}'

On the first benchmark this prints `13 of 124` with help. It is 124 and not 127 because three games ended in the middle of the model's turn. Sort each turn it finds into those where the guardrail should have acted, which must be none, and those where the choice was kept. The second number was 7 before. To count every spell and not only creatures, use `cast /` in place of `cast (...)/`. That printed `17 of 124`. Report how often the model held a spell, but do not treat fewer as better, since holding can be right. 20 games are too few to show a change in win rate, so claim none. That takes at least 100 games per arm (spec 001).

## 6. Context files

- `play.py`: `Seat.guard`, `Seat.menu`, `Seat.automatic`, `Seat.fallback`, `Seat.x_for` and the loop in `Seat.play`.
- `docs/adr/0002-help-is-on-by-default-and-measurable.md`: what a new guardrail needs.
- `ClaudeController.java`: `chooseSpellAbilityToPlay` prints the menu labels.

Fixtures. `games/` is not committed, so copy these into the tests. Names, menus and boards are exact unless noted. Shorten rules text to what a test needs.

A, from `20261224-154343-10-61216`, turn 14:

    == Turn 14 (MINE) MAIN2 | me 2 life, lib 46 | them 11 life, hand 0 | pool 0
      THEIRS {Mountain(T)=2, Rockface Village=1, Soulstone Sanctuary(T)=1} | Tersa Lightshatter 3/3 [theirs,tapped] id117
      MINE {Mountain=5} | Stingcaster Mage 2/1 [mine,tapped] id52
      MY GY {Fanatical Firebrand=1, Hired Claw=2, Lightning Strike=1, Stingcaster Mage=1}
      THEIR GY {Emberheart Challenger=1, Fanatical Firebrand=2, Hired Claw=1, Plasma Bolt=1, Tersa Lightshatter=1}
      MY HAND: Emberheart Challenger, 
        #0 cast Emberheart Challenger {{1}{R}}  id9

B, from `20261224-153333-4-56287`, turn 3:

    == Turn 3 (MINE) MAIN2 | me 20 life, lib 52 | them 20 life, hand 6 | pool 0
      THEIRS {Mountain(T)=1} | Hired Claw 1/2 [theirs,sick] id76
      MINE {Mountain=2}
      MY GY {}
      THEIR GY {}
      MY HAND: Emberheart Challenger, Emberheart Challenger, Tersa Lightshatter, Nova Hellkite, Hired Claw, Mountain, 
        #0 cast Emberheart Challenger {{1}{R}}  id7
        #1 cast Emberheart Challenger {{1}{R}}  id9
        #2 cast Hired Claw {{R}}  id17

C, from `20261224-153008-2-54590`, turn 4:

    == Turn 4 (MINE) MAIN2 | me 18 life, lib 51 | them 20 life, hand 4 | pool 0
      THEIRS {Mountain=1, Mountain(T)=1} | Hired Claw 1/2 [theirs,tapped] id75
      MINE {Mountain=2}
      MY GY {Hired Claw=1}
      THEIR GY {Plasma Bolt=1}
      MY HAND: Emberheart Challenger, Chandra, Torch of Defiance, Emberheart Challenger, Nova Hellkite, Mountain, Burst Lightning, 
        #0 cast Emberheart Challenger {{1}{R}}  id9
        #1 cast Emberheart Challenger {{1}{R}}  id8
        #2 cast Burst Lightning {{R}}  id4

D, from `20261224-154725-12-62980`, turn 11. The saved menu is from `MAIN1`. Change that word to `MAIN2`, and take out Tersa Lightshatter, so that only the second Tomik is being tested:

    == Turn 11 (MINE) MAIN1 | me 10 life, lib 47 | them 15 life, hand 3 | pool 0
      THEIRS {Mountain(T)=3} | Fanatical Firebrand 1/1 [theirs,tapped] id73 | Stingcaster Mage 2/1 [theirs,tapped] id114
      MINE {Mountain=2, Mountain(T)=2} | Tersa Lightshatter 3/3 [mine] id56 | Tomik, Izzet Sparkmage 1/2 [mine,sick] id60
      MY GY {Burst Lightning=2, Fanatical Firebrand=2, Lightning Strike=2}
      THEIR GY {Emberheart Challenger=1, Hired Claw=2, Lightning Strike=1}
      MY HAND: Tomik, Izzet Sparkmage, 
        #0 cast Tomik, Izzet Sparkmage {{1}{R}}  id59

E, from `20261224-155652-18-51117`, turn 9. The saved menu is from `MAIN1`, against red. Change that word to `MAIN2`, and the opponent's lands to `{Island=1, Mountain(T)=2, Watery Grave=1}`:

    == Turn 9 (MINE) MAIN1 | me 9 life, lib 47 | them 12 life, hand 4 | pool 0
      THEIRS {Mountain(T)=3, Rockface Village(T)=1} | Hired Claw 1/2 [theirs,tapped] id78
      MINE {Mountain=4, Soulstone Sanctuary=1}
      MY GY {Burst Lightning=1, Stingcaster Mage=2, Tersa Lightshatter=2}
      THEIR GY {Burst Lightning=1, Lightning Strike=1}
      MY HAND: Fanatical Firebrand, Chandra, Torch of Defiance, Tomik, Izzet Sparkmage, 
        #0 cast Fanatical Firebrand {{R}}  id11
        #1 cast Chandra, Torch of Defiance {{2}{R}{R}}  id6
        #2 cast Tomik, Izzet Sparkmage {{1}{R}}  id60
        #3 activate Soulstone Sanctuary {{4}} {4}: This land becomes a 3/3 creature with vigilance and all creature types. It's still a land. id50

The tests for blue mana, sweepers and a board already out need boards made by hand, because no saved game has them. Change the boards above and keep the format. Card facts, from Forge's card data:

- Countersculpt `{U}{U}`, Instant. Deadly Cover-Up, "Destroy all creatures."
- Seasoned Cryomancer `{1}{U}{U}`, Creature. Sphinx of False Conclusions `{2}{U}{U}`, Creature with flash.
- Island, `({T}: Add {U}.)` Watery Grave, `({T}: Add {U} or {B}.)`

## 7. Open questions

1. **Is it fine that a lone creature is cast without asking the model?** It would have happened on 4 of the 6 turns. That is close to the line in principle 3, "if the help is doing the playing, say so". Suggestion: yes. It only happens where holding gains nothing, asking with one choice left changes nothing, and `helped` and the log show it.
