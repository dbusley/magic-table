---
id: "092-easier-for-a-new-player"
title: "Triggers by themselves, clearer words, a clear sign for your turn, and a sound at the end"
version: 3
status: implemented
depends_on:
  - "078-sounds-for-spells-and-damage"
  - "085-small-things-from-the-friend-games"
  - "088-say-what-happened"
produces: []
touches:
  - "src/main/java/com/dnabusleyllc/magictable/ClaudeController.java"
  - "src/forge-changes.patch"
  - "src/test/java/com/dnabusleyllc/magictable/PersonTest.java"
  - "src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java"
  - "runtime.zip"
  - "viewer.html"
  - "tests/test_viewer.py"
  - "tests/test_layout.py"
  - "docs/ARCHITECTURE.md"
  - "README.md"
  - "specs/README.md"
---

# Spec 092: Triggers by themselves, clearer words, a clear sign for your turn, and a sound at the end

## 1. Purpose

On 2026-12-30 a newer player tried the page without help. Putting triggers in order confused her, and it was not obvious enough when it was her turn. The gold line in the strip says what happened since the last choice, but not that this is what it is, and it has sentences that say nothing. The owner likes the sounds of spec 078 and wants one for a win and one for a loss.

## 2. Non-goals

- A better order than the one of Forge's AI. A person who cares picks the order by hand.
- Choosing targets for triggers, or answering "you may". Those questions come as before.
- What models and Claude agents are asked. Their triggers are ordered by Forge's AI already.
- Music, or a sound for each step of a turn.

## 3. Interfaces

**The order question** (`kind: "order"`) keeps its form. New is only the order in which its choices stand: the one that Forge's AI would use, the first being the one that goes on the stack first. An answer with all choices as they stand is therefore the answer of Forge's AI.

**The browser** keeps one more choice in `localStorage`, under `triggers`: `auto` or `own`. Nothing there means `auto`. Besides it there are only `sound` and, on the owner's page, `menu` from spec 088. A friend's page never keeps `menu`.

**In `viewer.html`:** the class `turn` stands on the half of the player whose turn it is, and `yours` on `#ask` while the game waits for an answer from this page.

## 4. Behavior

### Triggers by themselves

- With `auto`, the page answers the order question at once, with the choices as they stand. No question is shown, and nothing blinks.
- Then "Since your last choice" has the line `Forge put your 3 triggers in order.` with a button `Order them myself`. The button changes the setting to `own` for the next time. It does not change what is on the stack.
- With `own`, the question comes as spec 085 has it. Below it stands a button `Let Forge do it`, which answers as above and sets `auto`.
- The setting is in `What Forge decides for you` too, as a box `Put my triggers in order for me`.
- Each player has their own setting, a friend too. It is kept in their browser.
- If the answer is refused or does not arrive, the question is shown, as with `own`. With two tabs open both may answer, and the refusal of the second is not shown.
- If Forge's AI cannot order the triggers because of an error, the choices stand as today, and the game goes on.

### Whose turn it is

The text of spec 085 flies by once. This stays:

- **The half of the player whose turn it is** has a light edge all around, 3 pixels wide, in a color of its own that is not gold, because gold means that something can be chosen. The badge `active` becomes `Your turn`, or `Ben's turn`, in the same color.
- **While the game waits for you**, the strip in the middle has the same light edge, and its title starts with `Your move:`, for example `Your move: your first main phase.`
- **The tab** of the browser is called `Your move - Magic table` while the game waits for you, and otherwise as today. So one sees it from another tab too.
- The two are separate: in Ben's turn the game can wait for you, and in your turn it can wait for Ben.
- Who only watches, and a replay, have the edge and the badge with names, and never `Your`.
- It does not depend on color alone, because the words say the same. A screen reader hears nothing new.
- Nothing on the board moves or changes its size.

### The gold line

- It starts with `Since your last action:` in plain letters, and then says what happened, in gold: `Since your last action: Ben lost Tersa Lightshatter.` Without anything to say, neither is there.
- **These sentences go:** `Your turn ended.`, `... went by, as you asked.` and `... went by without a question. You are only asked when you have something to play.` The edge, the badge and the text that flies by say whose turn it is.
- If the other player had a whole turn meanwhile, the line says what they did in it, as "What happened" words it, the last three things at most: `Ben played Mountain. Ben cast Tersa Lightshatter. You went from 13 to 12 life.` If they did nothing: `Ben did nothing on Ben's turn 9.`
- `There was no attack: none of your creatures could.`, the cards that somebody lost and a spell that did nothing (spec 088) stay.
- Things stand in the order in which they happened. The line is one line high as today, and pointing at it shows all of it.
- **It never covers a button or a card that can be clicked,** also when it is open, however many sentences it has and from wherever the mouse comes. A click on `Pass`, `End turn` or a phase always reaches it. If all of it does not fit then, it scrolls. (Before, it opened over `End turn` when the mouse came from above, and the click did nothing.)
- What was refused, a lost connection and other errors are no part of it and have no such beginning.
- The list that opens is called `Since your last action` too, so that one thing has one name.

### A sound at the end

| When | Sound |
| --- | --- |
| This page's player wins | A short fanfare: four rising notes, at most 1.5 seconds |
| This page's player loses, also by conceding | Three falling notes, softer, at most 1.5 seconds |
| A draw, a stopped game, a void one, or a page that only watches | None |

- They are made by the page, as those of spec 078, and are never louder than 0.25. The button for the sound turns them off too.
- A sound for the last hit or lost life ends first, or is left out if it would overlap.
- Each game has one at most: not again after a reload, after looking back or in a replay.

## 5. Acceptance criteria

- **AC-1** The choices of the order question stand as Forge's AI would put them on the stack, and an answer with all of them as they stand gives the same stack as the AI's. An error there leaves the order as today.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::triggersStandInForgesOrder
- **AC-2** With `auto` the page sends that answer once, shows no question, and has the line with the right number.
  Check: tests/test_viewer.py::Seat.test_triggers_by_themselves
- **AC-3** Both buttons and the box change the setting, it is there after a reload, and a friend's page has its own. A refused answer shows the question.
  Check: tests/test_viewer.py::Seat.test_the_setting_for_triggers
- **AC-4** The page keeps nothing in the browser but `sound` and `triggers`, each with one of its two words, and on the owner's page `menu`, as spec 088 has it. A friend's page keeps only the first two.
  Check: tests/test_viewer.py::Seat.test_two_values_in_the_browser
- **AC-5** The edge, the badge, `Your move:` and the tab's title are right in your turn and in Ben's, each with and without a question for you, for a friend, for who watches and in a replay.
  Check: tests/test_viewer.py::Seat.test_whose_turn_and_whose_move
- **AC-6** Nothing on the board has another place or size with and without the edge, at 1440x813, 1280x720 and 390x844.
  Check: tests/test_layout.py::Layout.test_the_edge_moves_nothing
- **AC-7** A win and a loss, also by conceding and for a friend, have their sound once, and the other cases have none. Length and loudness are within the limits.
  Check: tests/test_viewer.py::Seat.test_a_sound_at_the_end
- **AC-8** The gold line begins with `Since your last action:` and has the lines of section 4: after a whole turn of the other player with three, with five and with no actions, after a lost creature, and with nothing to say. The three sentences that go are nowhere on the page, and a refusal has no such beginning.
  Check: tests/test_viewer.py::Seat.test_since_your_last_action
- **AC-9** The saved prompts are unchanged.
  Check: tests/test_prompts.py::Prompts.test_saved_prompts
- **AC-10** It is clearer, and the sounds are not annoying.
  Check: manual: win a game and lose one. Look away in between, and see whether the page tells you at a glance that it is your move. Best with a new player again
- **AC-11** With one, four and eight sentences in the gold line, and the mouse moved from the other player's side down to each button of the strip and up again to each phase, the click reaches that button. At 1440x813, 1280x720, 900x700 and 390x844.
  Check: tests/test_layout.py::Layout.test_the_gold_line_covers_no_button

## 6. Context files

- `ClaudeController.java`: `askOrder` and `orderSimultaneousSa`. The super class is Forge's AI.
- `viewer.html`: `wentBy`, `since`, `tellSince`, `panel`, `happened`, `phases`, `sounds`, `tone`, `TUNES`, and the panel `#forge`.
- `tests/test_viewer.py`: two tests allow `sound` as the only stored value.

About 200 lines of code are expected, 15 of them in Java.

## 7. Open questions

None
