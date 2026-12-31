---
id: "067-the-coach-on-the-page"
title: "The page shows the coach's move and reason, and coached games are told apart"
version: 2
status: implemented
depends_on:
  - "045-play-in-the-browser"
  - "046-click-cards-and-follow-the-game"
  - "047-index-of-games"
  - "048-win-probability-data-and-test"
  - "058-keep-first-and-concede-in-the-panel"
  - "061-a-deck-builder-on-the-page"
  - "062-play-with-a-commander-in-the-browser"
  - "066-a-coach-in-the-app"
produces: []
touches:
  - "viewer.html"
  - "tools/games_db.py"
  - "training/data.py"
  - "tests/test_viewer.py"
  - "tests/test_games_db.py"
  - "tests/test_training.py"
  - "README.md"
  - "docs/ARCHITECTURE.md"
  - "specs/README.md"
  - "specs/047-index-of-games.md"
  - "specs/048-win-probability-data-and-test.md"
---

# Spec 067: The coach on the page

## 1. Purpose

The last of four parts. Spec 065 has the split and the words that `INTENT.md` needs first, and 066 the server. Here a person turns the coach on in the New game menu or during the game, sees the suggested move marked among their options with a reason, and can go back over it after the game. The index of games and the training data learn to tell coached games apart. It serves "follow what is happening and why" in `INTENT.md`.

Version 2, on the owner's word of 2026-12-30: the suggestion is also marked on the board. Since spec 076 most choices are made by clicking a card, and their buttons are hidden, so a mark on the buttons alone was seldom seen.

## 2. Non-goals

- Any change to the server, to `coach.py`, or to a prompt.
- A button that plays the advice, and picking the suggested choice in advance.
- Leaving out, sorting or hiding a choice because of the advice.
- Sounds, a chat with the coach, and a graph of how often it was right.
- Saying whether the advice was good.
- Any change to `bench.py` or `tools/blunders.py`. They read games that `play.py` played for models, and there is no coach in those.

## 3. Interfaces

### `viewer.html`

New functions between `// pure:start` and `// pure:end`:

    // What the panel says of the coach: {text, why, problem}. Each may be ''. n is the open question.
    function coaching(coach,view,n)
    // The entries of choices(view) that the advice picks: [{id, n}]. id is the entry's, n how many of it.
    // 'none' as id for a suggestion to pick nothing.
    function advised(coach,view,n)
    // The saved decisions in words, for "What happened": [{at, text, why}]
    function reviewed(coach)

New elements: `<select id="coach">` in the New game menu with the label `Coach`, and in the panel `<div id="advice">` between `#told` and `#q`, and `<select id="coaching">` with the label `Coach` beside `#concede`.

### `tools/games_db.py`

Two more columns of `games`, after `help_b`: `coach_a` and `coach_b`, `TEXT`. The models that coached this seat, in the order they were first turned on, joined with `, `, from `summary.json`. NULL without a coach.

### `training/data.py`

`_usable` is false for a game with `coach_a` or `coach_b`, whoever plays. `View` and `Example` do not change.

## 4. Behavior

### Turning it on

- **In the menu**, `Coach` has `Off` first and then the models of `/options`. It is shown only when `/options` has `coach`, exactly one seat is `Me`, the format is Constructed, and there is a model. It stands on `Off` each time the menu opens. What is hidden is sent as `""`.
- **In the panel**, `Coach` has the same entries and shows what is on. Changing it sends `/coach` at once. A refusal is shown in the panel as today's are, and the select goes back to what is on. It is there while `seat` has `coach`. It asks for `/options` when it gets the focus, so the list is fresh.
- Like Concede, it is outside `#moves`, keeps its focus when a new question comes, and works while an answer is being sent.

### The advice

`#advice` says one of these. `NAME` is the model.

| `state` | Text |
| --- | --- |
| `off`, or no `coach` | Hidden |
| `loading` | `Coach NAME is loading. You can play on.` |
| `thinking` | `Coach NAME is thinking. You can answer now.` |
| `ready` | `Coach NAME suggests: ` and the choices, then the reason |
| `failed` | `No advice from coach NAME: ` and the problem |
| `idle` | `Coach NAME is on.` |

- The choices are in the page's own words, those of the buttons, joined with `; `. A suggestion of nothing is called what its button is called: `No attack`, `No block` or `None`.
- Below, in smaller text and always while the coach is on, stands `measured` as the server gives it. That is how the model did against Forge's AI, or that nobody has measured it.
- **The mark.** Each suggested button gets an outline and the word `Coach` in it, so that it does not depend on color. If a button stands for several choices and the advice wants more than one of them, it says `Coach: 2`. In an `order` it has its place, `Coach: 1st`.
- **The mark on the board.** Each card, player or entry of the stack that answers a suggested choice by a click has the small tag `Coach`. The word is the mark, and it is not the gold ring, because gold means that something can be chosen.
  - When you attack, every suggested attacker has it. When you block, every suggested blocker has it, and the text says what it blocks.
  - If one element stands for several cards, such as `3 Mountain`, and the advice wants more than one of them, it says `Coach: 2`.
  - If a click on the card opens a list, the suggested entry of the list has the word too.
  - The tag takes no click, and does not change the size or the place of the card or of anything else. A screen reader hears `suggested by the coach` with the card.
  - It is there exactly as long as the mark on the buttons, and only on the page of the person who is coached.
- **Advice for another question is not shown.** If `coach.decision` is not the number of the open question, the page shows neither text nor mark, whatever the server sent.
- **Advice changes nothing else.** When it comes, no button moves, the focus stays, nothing is picked, a half-made choice stays, and the 0.4 seconds in which a new question takes no answer do not begin again. The place for the text is kept free while the coach is on, so the buttons do not jump. A long reason scrolls inside it.
- While looking back and during the opponent's moves one by one, the advice is hidden with the choices.
- A screen reader is told the text once, politely (`aria-live`).

### Going back over it

When the game is over, or in a replay, "What happened" has a line for each saved decision with advice that was `seen`, at its picture:

    The coach suggested: cast Shock. You did: play Mountain.
    You followed the coach: cast Shock.

It opens the reason like the lines of a model do, marked `why`. Ids and `{{`, `}}` are taken out of the labels. Where the coach was turned on and off there is a line too: `Coach google/gemma-3-4b was turned on.` The first line of the game says how it went: `Coached by google/gemma-3-4b: you followed 20 of 31 suggestions.`

### Telling coached games apart

- `games_db.py` fills the two columns. A `coach` in the summary that is not in the form of spec 066 makes the game unreadable, as other damaged fields do.
- `training/data.py` leaves every coached game out. It already leaves out each game with a person. The new rule is there so that coached games stay out if a person's games are ever let in.
- **A database from before this spec** does not have the columns. `load` reads it as if nobody was coached, which is true of every game saved until then.

### Safety

The model's name, reason and problem, and `measured`, are set with `textContent`. The page still has one script and builds no HTML from text.

### Served by the other two

`app.py` and `viewer.py` do not send `coach`, so there the page looks and works as before. A replay with a `coach` shows its lines there too.

### Other files

- `README.md`: the coach, what it sees and what not, that it is only for games against an AI, that it has the combat math and the guardrails of the models while you see every option, and what is saved.
- `docs/ARCHITECTURE.md`: the rows of `viewer.html`, `tools/games_db.py` and `training/data.py`.
- `specs/README.md`: backlog item 52 is done.
- `specs/047-index-of-games.md` and `specs/048-win-probability-data-and-test.md`, one version up each: the two columns, and the rule for coached games.

Expect about 200 lines of code in three files: 180 in `viewer.html`, 12 in `tools/games_db.py` and 8 in `training/data.py`. If it grows past 250, stop and follow rule 8.

## 5. Acceptance criteria

**Turning it on**

- **AC-1** The menu has `Coach` only in the cases of section 4, on `Off` each time, and `/start` gets the model that was chosen, or `""`.
  Check: tests/test_viewer.py::Seat.test_coach_in_the_menu
- **AC-2** During a game, the select sends one `/coach` for each change, with the game and the seat. A refusal is shown and the select goes back.
  Check: tests/test_viewer.py::Seat.test_coach_on_and_off
- **AC-3** Without `coach` in `/options` and `/game`, the page sends the same requests as before and has none of the new elements in view.
  Check: tests/test_viewer.py::Seat.test_other_games_are_unchanged

**The advice**

- **AC-4** `coaching` gives the text of each row of its table, with the reason, and `measured` stands in the panel in every state but `off`.
  Check: tests/test_viewer.py::Seat.test_what_the_coach_says
- **AC-5** `advised` finds the button for one choice, several, two of three that read the same, an order, an attack, a block and nothing. The button has the word `Coach`.
  Check: tests/test_viewer.py::Seat.test_the_suggested_move_is_marked
- **AC-6** Advice with another decision number gives no text and no mark. After an answer, the old text and mark are gone before the next question is shown.
  Check: tests/test_viewer.py::Seat.test_old_advice_is_not_shown
- **AC-7** When advice comes while two attackers are picked and a button has the focus, the picks, the focus and the order of the buttons stay, nothing is sent, and a press right after it counts.
  Check: tests/test_viewer.py::Seat.test_advice_changes_nothing_else
- **AC-8** With `thinking` and with `failed`, every choice can be sent as without a coach.
  Check: tests/test_viewer.py::Seat.test_never_waits_for_the_coach
- **AC-9** A name, a reason and a problem with HTML in them are shown as text.
  Check: tests/test_viewer.py::Seat.test_builds_no_html_from_text

**Afterwards**

- **AC-10** `reviewed` gives the lines of section 4 for advice that was followed, not followed and never seen, and for a coach that was turned on and off. They are there in a replay, and not while the game is on.
  Check: tests/test_viewer.py::Seat.test_going_back_over_it
- **AC-11** `games_db.py` has the models in `coach_a` or `coach_b` for a coached game, two of them if there were two, and NULL for every other.
  Check: tests/test_games_db.py::Build.test_coached_games
- **AC-12** `training/data.py` gives no example of a coached game, also when both pilots have the names of models, and reads a database without the columns as before.
  Check: tests/test_training.py::Load.test_coached_games_are_left_out

**By hand**

- **AC-13** A person plays with a coach.
  Check: manual: with no benchmark running, start a game as `Me` against Forge's AI with Gemma 3 4B as the coach. Play five turns: once as it says, once otherwise, once before it answers. Turn it off and on. Stop the model server: the page says that there is no advice, and the game goes on. Concede, read the lines in "What happened", and open the replay with `python3 viewer.py` too.
- **AC-14** The buttons do not jump, and the panel does not cover the hand.
  Check: manual: at window widths of 1400, 900 and 600 pixels, watch a question of ten or more choices while the advice comes, with a reason of 300 characters.
- **AC-15** Two of the owner's own tabs, and the other two servers.
  Check: manual: open the game in two tabs and answer in one: the advice goes in both. Open the menu with `python3 app.py`: there is no `Coach`.

**The mark on the board**

- **AC-16** The tag stands on the right cards, players and entries of the stack for a cast, a land, a target, an attack, a block and a card with a list, and on nothing else. A group says how many. It goes with the advice, and there is none for advice with another decision number, while looking back, in a replay, or without a coach.
  Check: tests/test_viewer.py::Seat.test_the_suggested_card_is_marked
- **AC-17** With the tag, a click on the card sends the same answer as without it, and nothing on the board moves when it comes.
  Check: tests/test_viewer.py::Seat.test_the_coachs_tag_changes_nothing

## 6. Context files

- `specs/066-a-coach-in-the-app.md`: every field that the page reads and every field that is saved.
- `specs/076-play-from-the-middle.md`: which choices are made on the board. `viewer.html`: `mark` and `clicks`.
- `viewer.html`: `choices`, `seated`, `panel`, `build`, `happened`, `options` and `menu`. `tests/test_viewer.py`: `Page` and `Seat`.
- `specs/058-keep-first-and-concede-in-the-panel.md`: the place of Concede, and what may not move.
- `tools/games_db.py`: `_columns` and `_game`. `training/data.py`: `_usable`.

**Not tried:** no page was built.

## 7. Open questions

None
