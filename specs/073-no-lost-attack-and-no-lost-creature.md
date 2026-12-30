---
id: "073-no-lost-attack-and-no-lost-creature"
title: "A second click keeps your attack, and the page names what you lost"
version: 1
status: draft
depends_on:
  - "071-results-and-room-on-the-page"
produces: []
touches:
  - "viewer.html"
  - "tests/test_viewer.py"
  - "docs/ARCHITECTURE.md"
  - "specs/README.md"
---

# Spec 073: A second click keeps your attack, and the page names what you lost

## 1. Purpose

On 2026-12-29 two people's seats were played over the network on `main` with specs 070 and 071. Both fixes worked. The game showed five smaller problems:

1. **A second click cancels the attack.** `Attack with all` marks the creatures. Their buttons grow, the row moves, and `No attack` lands under the mouse. A second click there sent it at once, with no question, and the attack was gone. This was measured at 1440 by 813.
2. **The line above the question names no lost creature.** It tells lost life only. Both players had to read the list to learn how they had lost one, three times on one side.
3. **`Since your last choice` is closed when it has most to say.** It opens only with four lines or fewer.
4. **Long abilities push the opponent off the page.** With Chandra's three abilities among the options at 1424 by 749, the opponent's name and life scrolled out of sight.
5. **Some lines mislead.** A creature and its trigger give the same sentence twice. A spell that targets you does not say so. A creature that was sacrificed as a cost seems to die from the spell before it. `Choose what Ada discards` is said to Ada.

It serves "follow what is happening and why" in `INTENT.md`.

## 2. Non-goals

- Any change outside `viewer.html`, its tests and the documents. The table tells the page all it needs.
- Hiding the panel on the right. Both players needed it, and its width was never missed.
- What backlog item 53 lists: the order of triggers, the flat ending, `Keep` and `Mulligan`, Auras on their creature.
- A question before `No attack` or `Done`.
- The chance to win (spec 072).

## 3. Interfaces

No new request, field or option. Three functions between `pure:start` and `pure:end`:

    function losses(before, after)    // a sentence for each player who lost permanents since the last answer, yours first
    function onStack(view)            // the sentence about the top of the stack, or ''
    function costsAfter(lines)        // the log's lines, with a cost that was paid below the line it was paid for

| Case | Sentence |
| --- | --- |
| You lost one or more | `You lost Hired Claw.` `You lost Hired Claw and 2 Spider Tokens.` |
| The opponent did | `Ben lost Nova Hellkite.` |
| One that went away face down | `You lost a face-down card.` |
| A spell, no target or another target | `Ben has Burst Lightning on the stack.` (as today) |
| A spell that targets you | `Ben has Burst Lightning on the stack. It targets you.` |
| A trigger or an ability | `Ben has an ability of Stingcaster Mage on the stack.` |
| The same, yours | `Your Burst Lightning is on the stack.` `Your ability of Stingcaster Mage is on the stack.` |

## 4. Behavior

### Attacking and blocking

- **The buttons that act stand first.** When you pick attackers or blockers, `Attack with all`, `Done` and `No attack` (or `No block`) are the first buttons, in this order, and the creatures come after them. Creature buttons can grow as they like: the three never move while a question is open.
- **The second click of a double click does nothing** on `Done`, `No attack` and `No block`.
- `Done` stays as it is otherwise, also for other questions with more than one pick. Those get the same order: `Done`, `None`, then the choices.
- The keyboard goes through the buttons in the order in which they stand.

### What you lost

- `#went` begins with `lives`, then `losses`, then what went by without a question.
- A permanent counts as lost if it was on the battlefield in the view before, and the log since then says that it went to the graveyard or to exile from there. It is the same rule as `result` in spec 071. A token that came and went between two questions is in the lists, not here.
- Equal names are counted: `2 Spider Tokens`. The plural is the name with an `s`.
- With more than five names for one player, the line gives four and `and 3 more`.
- Without a view before this one, as after a reload, it says nothing about losses.
- The names come from the log that the seat is told. Nothing hidden is named.

### Since your last choice

- It is open whenever it has something to say. A player who closes it finds it closed until they open it again or a new game starts.
- It keeps its largest height and scrolls. The newest line stays in sight, as today.
- It must not make the panel higher than it is with the list closed, from 861 pixels of width on. If there is less room, the list is lower and scrolls.

### Long options

- The text of an option is at most two lines high. A longer one ends in `…`, and its whole text shows when the mouse is over the button or the keyboard is on it, in the same box as the text of a card (`#tip`). A screen reader gets the whole text.
- From 861 pixels of width on, the bar with a player's name and life never scrolls out of sight. If a half of the table does not fit, only the cards below the bar scroll.

### Lines that mislead

- **What is on the stack.** `onStack` takes the newest line `Add To Stack` that names the top of the stack: `cast`, `activated` or `triggered`, and its targets. If the log since the last question has no such line, the sentence is as today.
- **A cost.** If the log says that a card went from the battlefield to the graveyard or to exile, and the very next line that is shown says that a player activated that same card, the two change places. This holds in both lists. Any other order stays as the log has it: a page that guesses more would be wrong at times.
- **Discarding.** `Choose what Ada discards for Tersa Lightshatter.` becomes `Choose what to discard for Tersa Lightshatter.` when Ada is the one who reads it.

**Size.** About 75 lines in one code file: 10 for the buttons, 20 for losses, 10 for the list, 15 for long options and 20 for the lines.

**Not tried.** Nothing of the page was built. That the buttons stay in place follows from their order in the row, and AC-1 measures it.

## 5. Acceptance criteria

- **AC-1** With two attackers and two things to attack, `Attack with all`, `Done` and `No attack` are at the same place before and after `Attack with all` is clicked, at 1440 by 813, 1280 by 720 and 1024 by 700.
  Check: manual: measure the three buttons in the headless browser before and after the click. The pull request has the numbers.
- **AC-2** The three buttons come before every creature in the page's order, for attackers and for blockers, and `Done` and `None` come before the choices of other questions with more than one pick.
  Check: tests/test_viewer.py::Seat.test_the_buttons_that_act_stand_first
- **AC-3** The second click of a double click on `Done`, `No attack` and `No block` sends nothing. A first click does.
  Check: tests/test_viewer.py::Seat.test_a_double_click_sends_nothing_more
- **AC-4** `losses` gives the sentences of the table, counts equal names, stops at five, leaves out what came and went in between, and is empty without a view before.
  Check: tests/test_viewer.py::Page.test_what_you_lost_is_named
- **AC-5** `#went` has life first, then losses, then what went by.
  Check: tests/test_viewer.py::Seat.test_losses_stand_above_the_question
- **AC-6** The list is open with one line and with twenty. Closed by the player, it stays closed at the next question, and is open in a new game.
  Check: tests/test_viewer.py::Seat.test_the_list_is_open_until_you_close_it
- **AC-7** The panel is not higher with the list open and twenty lines in it than with the list closed.
  Check: manual: measure the panel in the headless browser at the three sizes, and at 2482 by 1175.
- **AC-8** With Chandra's three abilities and two more options at 1424 by 749, no option is higher than two lines and its hint, both players' names and life are in sight, and the whole text shows on hover and on focus.
  Check: manual: the headless browser, with a saved question. The pull request has a picture.
- **AC-9** An option's button has its whole text for a screen reader, also when it is cut.
  Check: tests/test_viewer.py::Seat.test_a_cut_option_keeps_its_whole_text
- **AC-10** `onStack` gives the sentences of the table, and today's sentence when the log does not name the top of the stack.
  Check: tests/test_viewer.py::Page.test_what_is_on_the_stack
- **AC-11** `costsAfter` puts Fanatical Firebrand's way to the graveyard below its activation in the log of that game, and changes nothing in a log where another card died before an activation.
  Check: tests/test_viewer.py::Page.test_a_cost_stands_below_what_it_paid_for
- **AC-12** The discard question says `Choose what to discard` to the player who discards, and names the other player otherwise.
  Check: tests/test_viewer.py::Page.test_you_discard_not_ada

## 6. Context files

- `viewer.html`: `build`, `panel`, `tellSince`, `lives`, `result`, `question`, `side`, and the style of `#ask`, `#ch` and `#since`.
- `specs/071-results-and-room-on-the-page.md`: the results and the room that this builds on.
- `tests/test_viewer.py`: how `Page` calls one function and how `Seat` runs the page.

## 7. Open questions

1. **May a long ability be cut after two lines?** It keeps the opponent in sight on a laptop, but you read the whole text only when the mouse is on the button. Suggestion: yes. You can also read it by pointing at the card itself.
2. **Should the line above the question also name what the opponent lost?** It is good to know after your own attack, and it makes the line longer. Suggestion: yes, after your own losses.
