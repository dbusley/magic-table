---
id: "101-commander-and-the-board-in-view"
title: "Commander in plain sight, a board that stays still, and refusals with a reason"
version: 1
status: draft
depends_on:
  - "097-commanders-with-a-friend"
  - "088-say-what-happened"
  - "092-easier-for-a-new-player"
  - "093-lands-at-a-glance"
  - "095-see-what-you-choose"
  - "096-pay-costs-yourself"
  - "100-faces-that-show-the-life"
produces: []
touches:
  - "src/main/java/com/dnabusleyllc/magictable/ClaudeController.java"
  - "src/main/java/com/dnabusleyllc/magictable/Duel.java"
  - "src/main/java/com/dnabusleyllc/magictable/SeatView.java"
  - "src/forge-changes.patch"
  - "src/test/java/com/dnabusleyllc/magictable/PersonTest.java"
  - "src/test/java/com/dnabusleyllc/magictable/CommanderTest.java"
  - "src/test/java/com/dnabusleyllc/magictable/Board.java"
  - "runtime.zip"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Table.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/PersonTest.java"
  - "viewer.html"
  - "tests/test_viewer.py"
  - "tests/test_layout.py"
  - "docs/ARCHITECTURE.md"
  - "README.md"
  - "specs/README.md"
---

# Spec 101: Commander in plain sight, a board that stays still, and refusals with a reason

## 1. Purpose

On 2026-12-31 two agents played Brawl and Commander against each other on two computers, with spec 097. Nothing crashed and no hidden card was shown. But the page left much to guess:

- One player lost at 51 life and read only `The game ended on Ada's turn 14.` It was 21 damage from one commander.
- The line with that damage wrapped the player's bar to a second row. The own battlefield then scrolled with two creatures on it.
- The card of a commander showed `{2}{W}` while it cost `{10}{W}`.
- A commander that went back to the command zone, a creature that came back from exile and new tokens were told nowhere.
- A click on a creature that may not block did nothing, and an attack that Forge refused said only `illegal attack`.

This serves "follow what is happening and why" in `INTENT.md`.

**Size.** About 240 lines of code, 70 of them in Java. If it grows past 400, stop and follow rule 8.

## 2. Non-goals

- Who blocks whom, targets and keywords: spec 088. Modes on the stack: spec 095. Clicks that a resting mouse loses: spec 099. The ring to 21: spec 100.
- Which lands pay for a spell.
- New rules for when a commander may be cast, or advice on it.
- What models, Claude agents and Forge's AI are asked and told. Their texts and the saved prompts do not change.

## 3. Interfaces

**`ended`** (spec 085) has two more values: `commander` for 21 damage from one commander, and `poison` for 10 poison counters. Both come from Forge's line about the loser. Spec 097 left them empty.

**A card in a picture (`Duel.java`) and in the view of a seat (`SeatView.Shown`)** has two new fields:

| Picture | View | What it says |
| --- | --- | --- |
| `cm` | `commander` | `1` or `true` for a card that is a commander. Left out or `false` for every other card, and always for a face-down card |
| `pc` | `price` | What it costs now to cast this card from where it is, if that is not the printed cost, such as `{4}{W}`. Otherwise left out or `""` |

`price` is there only for cards in the command zone, and for cards in a graveyard or in exile that their owner can use from there, such as with embalm or flashback. A card in a hand never has it. With several ways to use a card it is left out. Both fields stand only on cards that the reader can see anyway.

**In `viewer.html`**, between `// pure:start` and `// pure:end`:

    // What came or went between two pictures and stands in no line of the log, as sentences in the order of the board
    function moved(before, after)

## 4. Behavior

### The end of a game

- `Ben took 21 damage from your commander Danitha Capashen, Paragon.`, or `You took 21 damage from Ben's commander Danitha Capashen, Paragon.` The number is the real one, so it may be 24. It stands where spec 085 says why a game ended, with the turn as for the other reasons.
- For poison: `You had 10 poison counters.`
- A replay from before this spec says what it said before.

### The bar of a player

- **Its height never changes during a game.** It is one line at 1280 and wider and two lines below that, from the first picture on. This holds with a commander, with `active`, with a target frame, and with the ring of spec 100.
- The commander is one short entry: `Danitha Capashen, Paragon {4}{W}`. Where the command zone does not have it, `cast 2 times, so {4} more` stands in place of the cost. That number is public. What does not fit ends with `...`, and pointing at it shows all of it.
- **The list of commander damage leaves the bar.** The ring of spec 100 and its text say it. Under a player without a picture the entry `18/21 from Danitha Capashen, Paragon` stays. This changes one sentence of spec 100.

### The board stays still

- The card of a commander that can be cast from beside the hand is as high as the other cards of the hand, with its name on one line. When it comes or goes, nothing else on the page moves up or down.
- With a commander out, one Equipment on it and six lands, all own cards are in sight without scrolling at 1440x813 and 1280x720.
- At 390x844 a question of up to 160 letters is in sight as a whole.

### The commander's card

- A card with `commander` has a small crown after its name and the word `commander` at the mouse, on the battlefield, on the stack and in a pile.
- A card with `price` shows that cost in place of the printed one, in another color, with `printed cost {2}{W}` at the mouse.
- If the commander can be cast in only one way, one click on its card starts it, as for a card in the hand.
- **The question for its place** names it: `Danitha Capashen, Paragon was put into exile. Where should it go?` The answers are `Command zone (next time {6}{W})` and `Leave it in exile`. For a graveyard, a hand and a library the same. If the cost is not known, the bracket is left out.
- While the opening hands are chosen, the cost of each commander is there too.
- The first mulligan in Brawl says so: `Your first mulligan is free: you draw 7 cards and keep all of them.`

### What happened

`moved` finds what the log leaves out, by comparing two pictures. "What happened", "Since your last action" and the gold line have it:

- `Ben's Danitha Capashen, Paragon went to the command zone.`
- `Hero of Bladehold came back from exile.`, or `from the graveyard`
- `Ben got a Plains.` and `You got 2 Soldier Tokens.` for what came onto the battlefield in another way. What was cast, or played as a land, is not told twice.
- If both players have a card of the same name on the battlefield, on the stack or as a commander, lines about it say whose: `Ben's Danitha Capashen, Paragon blocked your Danitha Capashen, Paragon.` If the page cannot tell whose it was, the line stays as it is.

### Refusals have a reason

- **A creature that cannot block** and is clicked while blocks are chosen says why in the strip: `This creature is tapped.`, or else `Scavenger cannot block any of these attackers.` If an attacker is picked that this creature cannot block: `Scavenger cannot block Danitha Capashen, Paragon.`
- **An attack that Forge refuses** names the creatures that must attack and do not: `Goblin Token must attack.` If Forge knows none: `This attack is not allowed.` What was picked stays picked.
- **Blocks that Forge refuses** have Forge's sentence, without the numbers of the cards.
- This is said to a person only.

### Small words

- The red frame of an attacker and the gold frame of a card that can be used are both in sight when a card has both.
- `Done` stands in place of `No block` and `No attack` as soon as something is picked, never beside it.
- A text in square brackets that Forge adds to a trigger, such as `[Number Attackers: ...]`, is not shown. Two triggers with one name on the stack are told apart by their text.
- A question with `Yes` and `No` about a card shows the rules text of that card below the title, if the reader may know the card. So `Path to Exile: Search your library?` says for what.
- `indestructible` joins the keywords of spec 088. So one sees on Adanto Vanguard that it has been paid for.
- The line `You were shown Ben's battlefield.` is not shown, because the battlefield is open to all.

### Hidden information

- A commander that goes to a hand or to a library is named nowhere, and `moved` says nothing about it. Its bar entry is the same, letter for letter, as when it lies face down, in a hand or in a library.
- A face-down card has neither `cm` nor `pc`. In `moved` it is `a face-down card`.
- `price` of a card that only its owner can see, such as one exiled face down, is in that owner's view alone.
- The refusals go only to the player who chose.

### When something goes wrong

If the table cannot work out a price, or the reason for a refusal, it leaves it out and the game goes on. A replay without the new fields shows the printed cost and no crown.

## 5. Acceptance criteria

- **AC-1** `ended` is `commander` after 21 damage from one commander and `poison` after 10 counters, in the answer, in the friend's answer and in the replay. The other reasons are as before. This test fails before the change.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/PersonTest.java::whyTheGameEnded
- **AC-2** The sentence at the end names the commander, whose it is and the damage, for the winner, the loser and who watches. It works with two commanders on one side and with the same commander on both sides.
  Check: tests/test_viewer.py::Page.test_lost_to_a_commander
- **AC-3** The real engine marks a commander in the command zone, on the battlefield, on the stack, in a graveyard and in exile. A token copy of it and another card of the same name have no mark, and neither has a commander that lies face down.
  Check: src/test/java/com/dnabusleyllc/magictable/CommanderTest.java::theCommanderIsMarked
- **AC-4** `price` is right for a commander that was cast twice, with something that makes it cheaper, and for a card with embalm in the graveyard. It is missing when the printed cost is right, and for every card in a hand.
  Check: src/test/java/com/dnabusleyllc/magictable/CommanderTest.java::whatItCostsNow
- **AC-5** A commander that goes to a hand, to a library or face down gives the other seat the same view and the same pictures, byte for byte, as another card that does so.
  Check: src/test/java/com/dnabusleyllc/magictable/CommanderTest.java::aHiddenCommanderStaysHidden
- **AC-6** The bar keeps its height through the first damage, `active`, a target frame and a commander that becomes castable, and the two halves do not move, at 1440x813, 1280x720 and 900x700.
  Check: tests/test_layout.py::Layout.test_the_bar_keeps_its_height
- **AC-7** With a commander, an Equipment on it and six lands nothing of the own half scrolls at 1440x813 and 1280x720, and the question for the commander's place is in sight as a whole at 390x844.
  Check: tests/test_layout.py::Layout.test_a_commander_game_fits
- **AC-8** The crown, the price in place of the printed cost, one click for one way to cast, and the entry in the bar in the command zone and elsewhere.
  Check: tests/test_viewer.py::Seat.test_the_commanders_card
- **AC-9** The question for the place, for all four places, with the cost of the next time. Each of the two answers does what it says.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::whereTheCommanderGoes
- **AC-10** `moved` tells the command zone, a return from exile and from the graveyard, tokens and a land that was fetched, each once. It does not tell what was cast or played, and nothing about a hand or a library.
  Check: tests/test_viewer.py::Page.test_what_the_log_leaves_out
- **AC-11** Cards with one name on both sides are told apart in the lines for blocks, damage and losses.
  Check: tests/test_viewer.py::Page.test_whose_card_it_was
- **AC-12** A refused attack names the creature that must attack, and refused blocks have their reason. What was picked is still picked. A model reads `illegal attack` as before.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::aRefusalHasAReason
- **AC-13** A click on a creature that cannot block says why: tapped, no attacker that it can block, and not this attacker.
  Check: tests/test_viewer.py::Seat.test_why_it_cannot_block
- **AC-14** The small words: both frames, `Done`, brackets, two triggers with one name, the text of the card at yes and no, `indestructible`, the free mulligan, and no line about a battlefield that was shown.
  Check: tests/test_viewer.py::Seat.test_small_words_in_commander
- **AC-15** Names with HTML in them stay text in all new lines.
  Check: tests/test_viewer.py::Page.test_commander_lines_are_text
- **AC-16** The saved prompts are unchanged.
  Check: tests/test_prompts.py::Prompts.test_saved_prompts
- **AC-17** It helps.
  Check: manual: play Commander with a friend or against Forge's AI with danitha on both sides. Let your commander die and cast it again, look at the lands late in the game, and read why the game ended

## 6. Context files

- `Table.java`: `lostBy`. Forge's line is `Ben has lost due to accumulation of 21 damage from generals`.
- `SeatView.java`: `commanders`, `castCost`, `commanderName` and `commanderDamage`. Spec 041 says why these have no card ids.
- `ClaudeController.java`: `confirmReplacementEffect`, `declareAttackers`, `declareBlockers`, `mulliganKeepHand` and `err`. A question for the graveyard and for exile comes another way than the one for a hand or a library.
- Forge: `CombatUtil.validateBlocks`, `AttackConstraints.getRequirements` and `AttackRequirement.getViolatedCausesToAttack`.
- `viewer.html`: `commanders`, `epilogue`, `result`, `losses` and the bar in `draw`.
- `specs/041-games-with-a-commander.md` and `specs/097-commanders-with-a-friend.md`, for what is hidden.

If spec 089 is built first, the page is in `page/`.

**Looked up on 2026-12-31** in the saved Commander game of that match: of all permanents that came onto the battlefield, 8 stood in no line of the log: one creature back from exile, one fetched land and six tokens.

## 7. Open questions

1. **May the list of commander damage leave the bar?** Spec 100 is approved and keeps it. It is what made the bar grow and took the room from your board, and the ring says the same with `18/21`. Suggestion: yes, it goes, and the whole text is at the ring.
2. **When should this be built?** It changes `viewer.html` and the table, and needs the ring of spec 100. Suggestion: right after 100 and before 086. That moves 086 and everything after it by about two and a half hours.
3. **Should your own commander show what the next cast will cost while it is in play?** Forge can only say the exact cost in the command zone. The page could say `cast 2 times, so {4} more` from what is public. Suggestion: yes, in these words.
