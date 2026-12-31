---
id: "099-take-a-spell-back"
title: "Take a spell back before it is cast, and no click that does nothing"
version: 1
status: draft
depends_on:
  - "087-do-not-waste-a-card"
  - "089-the-page-in-readable-files"
  - "090-java-and-python-in-one-format"
  - "096-pay-costs-yourself"
  - "098-say-your-move"
produces: []
touches:
  - "src/main/java/com/dnabusleyllc/magictable/ClaudeController.java"
  - "src/forge-changes.patch"
  - "src/test/java/com/dnabusleyllc/magictable/PersonTest.java"
  - "src/test/java/com/dnabusleyllc/magictable/Board.java"
  - "runtime.zip"
  - "viewer.html"
  - "page/"
  - "tests/test_viewer.py"
  - "tests/test_layout.py"
  - "docs/ARCHITECTURE.md"
  - "README.md"
  - "specs/README.md"
---

# Spec 099: Take a spell back before it is cast, and no click that does nothing

## 1. Purpose

In a test match between two computers on 2026-12-31 both players ran into the same kind of trouble with a click:

- **No way back.** A player clicked Ethereal Armor while only the opponent had creatures. The page asked for a target, without a `Cancel`, and Escape did nothing. The Aura had to go on an opponent's creature, or the game had to be conceded.
- **No question at all.** Requiting Hex had exactly one legal target. One click cast it on that creature.
- **A click that does nothing.** While the mouse rests and the board changes, a click does not count until the mouse has moved (spec 087). There is no time limit and no sign. One player clicked a bright `Let it resolve` four times in six seconds and nothing happened.

This serves "The engine does rules and arithmetic" in `INTENT.md`: the decisions stay with the player.

**Size.** About 120 lines of code. If it grows past 250, stop and follow rule 8.

## 2. Non-goals

- Taking back a spell that is on the stack, a land, an attack, or lands that were tapped by hand.
- Triggers, and cards that are cast by an effect while something resolves. Nobody chose to start those, so there is nothing to take back.
- Models, Claude agents and Forge's AI. They are asked as before, and the saved prompts do not change.
- Advice on whether a target is a good one.
- Paying for costs. Spec 096 lets a person take a spell back there.

## 3. Interfaces

No new names. For a spell or ability that a person started, the questions `X for`, `MODE for`, `TARGET for` and `SHARE for` take one more answer, `back`, which takes it back. Their view says so with a new field beside `min` and `max`:

    "back":true

A question without the field does not know the answer `back`. `none` keeps its meaning, such as no target for `up to one target creature`.

## 4. Behavior

### Taking a spell back

- A person can take back a spell or an ability that they started, as long as nothing was paid. That is while the page asks for X, a mode, a target or how to share.
- In the strip stands the button `Take it back`. Escape does the same, if no window or list is open that Escape closes first.
- Then nothing has happened: the card is where it was, no mana was spent, nothing is tapped or untapped, no target is kept, and the question before comes again with the same choices. It is offered again, also for the third time. Mana that was floating is still floating.
- For a spell with several targets, `Take it back` takes the whole spell back, not only the last target. A click on a picked target still removes that one.
- On a friend's page it works in the same way for the friend's own spells.

### Exactly one legal target

- When a person casts a spell or uses an ability that needs a target, and there is only one legal one, the question comes all the same. The target has the gold edge, and a click on it, or on its button, casts the spell.
- For a trigger with one legal target nothing changes: it takes it without a question.

### A click always does something, or says why not

This replaces the first rule under "Nothing slides under the mouse" in spec 087:

- After the board has changed under a resting mouse, a click on something else than before does not count for one second. After that second it counts, also if the mouse has not moved.
- A click that does not count says so in the strip: `The board has just changed. Click again.` The line goes with the next click, or after three seconds. It moves nothing.
- A new question takes no click for 0.4 seconds, as today. Such a click gets the same line.
- Touch and keys are as today.

### Hidden cards

The other player must not learn that a spell was started, or which one. While the questions are open, and after it was taken back, their view, the pictures, the log and the size of the hand are the same as if nothing had been clicked. That needs care: Forge moves a card to the stack before it asks for targets, and writes a line with the card's number into its log when it takes a cast back. So a person is asked before Forge begins to cast. Only the time that passes can be seen, as with every decision.

### When something goes wrong

- If Forge refuses the spell after all, it is as today: `The game could not cast it.`, and the question before comes again.
- `runtime/` may be older than the page. Then the field `back` is missing, and the page has no button.
- Concede and Stop work while such a question is open.

## 5. Acceptance criteria

- **AC-1** An Aura is started, and taken back at its target question. Hand, lands, floating mana and the choices of the question before are the same as before. The same for a spell with X, one with modes, one that shares damage, and an ability with a target.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::takesASpellBack
- **AC-2** After it was taken back three times it can still be cast, and then resolves with the chosen target.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::castsItAfterAll
- **AC-3** While the target question is open and after the spell was taken back, the other seat's text and view, the pictures and the log lines are the same, byte for byte, as in a game in which nothing was started.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::nobodySeesASpellThatWasTakenBack
- **AC-4** For `up to one target`, `none` casts the spell without a target and `back` takes it back. A question without the field refuses `back` with today's message.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::noTargetIsNotTakenBack
- **AC-5** With exactly one legal target a person is asked. A trigger with one is not, and a seat without a person is not.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::asksForTheOnlyTarget
- **AC-6** The saved prompts are unchanged.
  Check: tests/test_prompts.py::Prompts.test_saved_prompts
- **AC-7** `Take it back` is there with the field and not without it. It and Escape send the right answer once. Escape closes an open list or window first.
  Check: tests/test_viewer.py::Seat.test_take_a_spell_back
- **AC-8** With a resting mouse and a board that has changed, a click on another card or button within a second does nothing but show the line. After a second it counts. With the same thing below the mouse it counts at once.
  Check: tests/test_layout.py::Layout.test_a_click_that_comes_too_early_says_so
- **AC-9** A touch and a key count at once, as before.
  Check: tests/test_layout.py::Layout.test_nothing_slides_under_the_mouse
- **AC-10** The new button and the line move nothing on the board at 1440x813, 1280x720 and 390x844.
  Check: tests/test_layout.py::Layout.test_room_to_take_a_spell_back
- **AC-11** By hand: take an Aura back, cast it afterwards, and cast a removal spell at the only creature.
  Check: manual: play decks/auras.txt against Forge's AI, and once with a friend who says what they saw

## 6. Context files

- `ClaudeController.java`: `playChosenSpellAbility`, `askTargets`, `share`, `pick` (it answers by itself when there is one choice), `chooseModeForAbility`, `playSaFromPlayEffect`, and what spec 096 adds for its costs.
- Forge's `PlayerControllerAi.playWithRollback`: what it remembers and logs about a cast that failed. A spell that a person took back must not get there.
- The page: `note087`, `held087`, `aim`, `mark`, `respond`, `panel`.
- `docs/adr/0008-friends-through-tailscale-serve.md`

## 7. Open questions

1. **Should the page always ask when there is only one legal target?** It costs one more click for each such spell. Suggestion: yes. The click that casts is then always the click on the target, and it is the same every time.
2. **How long may a click be held back?** Too short, and a card that slides under the mouse is cast by accident again. Too long, and the page seems to hang. Suggestion: one second, with the line that says so.
