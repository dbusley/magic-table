---
id: "094-respond-at-any-time"
title: "Respond at any time: full control, and a stop before the attack"
version: 1
status: draft
depends_on:
  - "080-the-same-link-for-the-next-game"
  - "087-do-not-waste-a-card"
produces: []
touches:
  - "src/main/java/com/dnabusleyllc/magictable/ClaudeController.java"
  - "src/main/java/com/dnabusleyllc/magictable/SeatView.java"
  - "src/main/java/com/dnabusleyllc/magictable/Duel.java"
  - "src/forge-changes.patch"
  - "src/test/java/com/dnabusleyllc/magictable/PersonTest.java"
  - "src/test/java/com/dnabusleyllc/magictable/EngineTest.java"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Table.java"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Launcher.java"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Web.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/FriendTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/WebTest.java"
  - "runtime.zip"
  - "viewer.html"
  - "tests/test_viewer.py"
  - "tests/test_layout.py"
  - "docs/ARCHITECTURE.md"
  - "README.md"
  - "specs/README.md"
---

# Spec 094: Respond at any time: full control, and a stop before the attack

## 1. Purpose

The table asks a person only at some of the points at which the rules let a player act. On the other player's turn, with an empty stack, those are after attacks, after blocks and at the end. In a game with a friend on 2026-12-30 that went wrong twice:

- The owner made Restless Reef a creature, let the ability resolve and went to combat. The friend had Erode in hand and was not asked before the attack. By the rules a player can act when the other one leaves the main phase, and again at the beginning of combat.
- The friend wanted to cast a spell in the other player's upkeep, and was never asked there.

This serves "full rules" in `INTENT.md`.

## 2. Non-goals

- What models, Claude agents and Forge's AI are asked. Their games stay comparable.
- Single stops that one picks for each step, as Arena has them beside its full control.
- Paying mana by hand for everything, and the order of triggers. Specs 087 and 092 have those.
- A clock for an answer.

## 3. Interfaces

**In the view (`SeatView`)** there is a new field `fullControl`, true or false. It is about this seat only. Neither the other seat's view nor a picture says that it is on.

**`POST /control`** with `{"as": "Ada", "game": "...", "on": true}`, on the owner's port. On the friends' port the same without `as`, with the secret in the header. It answers like `/concede` and has the same checks. It needs no open question and no decision number.

**From the app to the table** goes the line `control on` or `control off` for a person's seat. The seat takes it at once. It is not an answer, it does not wait behind one, and it does not close a question that is open. For a seat that is not a person's it is refused, as any unknown command.

## 4. Behavior

### Before the attack, for everybody

On the other player's turn a person is asked at the beginning of combat if

- that player has a permanent that is a creature now and became one this turn, and did not come onto the battlefield as one: a land that was animated, a vehicle with a crew, a planeswalker or an artifact that became a creature, and
- the person has something to play, as at every other stop.

The question is an ordinary one, before the attackers are chosen. `Pass until my turn` skips it, as it skips the others.

### Full control

- **While it is on, a person is asked each time the rules let them act:** in the upkeep, the draw step, both main phases, each step of combat and the end step, on both players' turns, and also with their own spell or ability on top of the stack.
- **They are asked even with nothing to play.** So the other player cannot tell from a wait that there is something in the hand.
- In the untap step and the cleanup step nobody can act, so nobody is asked, unless the rules allow it there after a trigger.
- `Pass` lets one step go. `Pass until my turn` and `End turn` work as before and are not taken back by full control: whoever presses one wants to skip. They are over at the same point as today.
- Turned on in the middle of a turn, it counts from the next point at which the person could act. A question that is open stays. Turned off, it is the same.
- It holds until it is turned off, or until the game is over. A new game starts without it.

### On the page

- `Full control` is a button at the top, beside `Concede`, for a person in a running game, for a friend too. `aria-pressed` says whether it is on, and it has the edge of a pressed button.
- While it is on, the strip in the middle says `Full control` before its question, so that nobody forgets it.
- What the button shows comes from the view. It is right after a reload and in a second tab.
- Pointing at it says: `You are asked at every step at which you may act, also in the other player's turn. The game takes longer.`
- The sentence under `Pass` names the step that comes next in the other player's turn: `Goes on to the draw step.`
- `What Forge decides for you` says when one is asked. Its last sentence gets the new stop and full control.

### When things go wrong

If `/control` is refused or does not arrive, the button stays as the view has it, and the strip says why, as for an answer. If the table cannot find out whether something became a creature, it does not ask, as today, and the game goes on.

## 5. Acceptance criteria

- **AC-1** Restless Reef is animated and the ability resolves. Its controller goes to combat. The other person, with a spell that destroys a creature, is asked before the attackers are chosen, and the land is gone when they are. This test fails today.
  Check: src/test/java/com/dnabusleyllc/magictable/EngineTest.java::aStopBeforeALandAttacks
- **AC-2** There is no such stop without a new creature, for a creature that came onto the battlefield this turn, with nothing to play, after `Pass until my turn`, and for a pilot that is not a person. A vehicle with a crew has one.
  Check: src/test/java/com/dnabusleyllc/magictable/EngineTest.java::noStopWithoutANewCreature
- **AC-3** With full control a person is asked in each step in which the rules let them act, on both turns, in the right order, also with an empty hand and with their own spell on the stack. A spell can be cast in the other player's upkeep.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::fullControlAsksAtEveryStep
- **AC-4** `control on` and `control off` work with a question open and with none, they do not answer it, and a queued answer keeps its place. `Pass until my turn` and `End turn` still skip.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::fullControlOnAndOff
- **AC-5** The other seat's view, the pictures, the log and the friend's page are the same, byte for byte, whether a person has it on or off while the same things are played.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::nobodyIsToldAboutFullControl
- **AC-6** `/control` on both ports: right, with the id of another game, for the other seat, for a seat without a person, with no secret, an old and a wrong one, without the header `X-Magic-Table`, and with a body that is none.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/FriendTest.java::fullControlForAFriend, app/src/test/java/com/dnabusleyllc/magictable/app/WebTest.java::fullControl
- **AC-7** The button, its state after a reload and in a second tab, the words in the strip, a refusal, and none for who watches, in a replay and between games.
  Check: tests/test_viewer.py::Seat.test_full_control
- **AC-8** With it on and off, the top and the strip have the height they have today at 1440x813, 1280x720, 861x700 and 390x844, and no sentence is cut.
  Check: tests/test_layout.py::Layout.test_full_control_takes_no_room
- **AC-9** The saved prompts are unchanged, and games between models and Forge's AIs ask what they asked before.
  Check: tests/test_prompts.py::Prompts.test_saved_prompts
- **AC-10** It works between two people.
  Check: manual: play with a friend. Animate Restless Reef and go to combat: they are asked first. Then let them turn on full control and cast an instant in your upkeep

## 6. Context files

- `ClaudeController.java`: `chooseSpellAbilityToPlay`, with `stop`, `untilMine`, `skipTurn` and `nextPh`, and the first lines, which do not ask with an own spell on top. `next` and `take`: how a line reaches the seat.
- Forge: `PhaseHandler`, and in which steps it gives priority.
- `Table.java`: `concede`, and how a line is written to the table. `Web.java`: the paths of the friends' port.
- `docs/adr/0008-friends-through-tailscale-serve.md`.
- `viewer.html`: `skips`, `FORGE`, `passOn`, and the top of the page.

About 170 lines of code are expected, 90 of them in Java.

## 7. Open questions

1. **Does full control ask even when you have nothing to play?** Arena does, and otherwise a wait gives away that you hold something. But you press `Pass` very often. Suggestion: yes, always ask.
2. **Does it stay on until you turn it off, or only for one turn?** Suggestion: until you turn it off, and each new game starts without it.
3. **Is the other player told that it is on?** A slow game may puzzle them. Suggestion: no. They see that the game waits for you, as today.
