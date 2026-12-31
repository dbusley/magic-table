---
id: "098-say-your-move"
title: "Type or dictate your move"
version: 1
status: draft
depends_on:
  - "045-play-in-the-browser"
  - "085-small-things-from-the-friend-games"
  - "086-find-a-card-by-part-of-its-name"
produces: []
touches:
  - "viewer.html"
  - "tests/test_viewer.py"
  - "tests/test_layout.py"
  - "README.md"
  - "docs/ARCHITECTURE.md"
  - "specs/README.md"
---

# Spec 098: Type or dictate your move

## 1. Purpose

A person plays by clicking. This spec adds a second way: a text field in which they write `cast Lightning Strike on the Spider` or `attack with everything`. The page finds the choice that fits, shows it, and Enter plays it. It serves "try decks and matchups" and playing in the browser in `INTENT.md`, and it is step 1 of backlog item 13.

It is also the way to speak. The dictation that macOS and Windows bring writes into any text field. So a person can say their move from this spec on, and the page needs no microphone. A button with a microphone can follow in a spec of its own. It needs a way to recognise speech that keeps the sound on this computer.

**When to build it.** After 086, whose search for names it uses, and before 089, which splits `viewer.html`.

**Size.** About 220 lines of code, all in `viewer.html`. If it grows past 350, stop and follow rule 8.

## 2. Non-goals

- A microphone in the page, recognising speech, or anything that is sent to another computer.
- A model that reads the text. The words are matched by rules that anyone can read.
- Anything that a click cannot do. The table gets the same answers as today, and nothing new.
- Several moves in one line, such as `tap Island and Swamp, then cast Duress`. One line is one move, with its target.
- Models, Claude agents, `seat.py`, saved prompts and the menus of models.
- Advice. A line that fits no choice is not turned into one that would be good.

## 3. Interfaces

Three elements in `viewer.html`:

| Element | What it is |
| --- | --- |
| `#say` | A button `Type a move` in the strip, beside the buttons that pass. Shown when a person has a seat in a running game |
| `#saybox` | The panel that it opens over the lower edge of the board: the field `#line` and the list `#fits` below it |
| `#line` | A text field, `autocomplete="off"`, with the label `Your move` |

One new function between `// pure:start` and `// pure:end`:

    // What a line means for the open question of this view: {moves,rest}.
    // moves: at most 8 of {ids,text,near}, best first. ids is what reply(view,ids) takes, text is what stands on the page,
    // near is true if a name was only nearly right. rest is the target that was named for a later question, or ''.
    function understood(line,view)

It depends on its two arguments alone. The choices and their words come from `choices(view)`, and names are compared with `plainName` and the rules for nearly right names of spec 086.

## 4. Behavior

### The field

- A click on `Type a move`, or the key `/` when no field has the focus, opens the panel with an empty field that has the focus. Escape closes it, and the focus goes back to where it was.
- It stays open for the next question, so a person can go on writing. A new question empties the field only if the line has been played.
- While the other player decides, the field can be written in, and the list says `Waiting for Ben`, as the strip does. Nothing is kept to be played later by itself.
- The panel covers neither the question nor the buttons, and opening it moves nothing on the board. On a narrow page it lies above the strip in the full width.

### What the page shows

With every letter, the list shows the moves that fit, at most eight, in the words of the buttons, such as `Cast Lightning Strike, {1}{R}, then Spider Token`. The first line is marked. The arrow keys move the mark, and a click on a line plays it.

| What fits | Enter |
| --- | --- |
| One move, with every name right | plays it |
| One move, with a name that is only nearly right | marks it and says `Did you mean this? Enter again plays it.` |
| Several | plays nothing until a line was marked with the arrow keys. Below stands `Several moves fit. Pick one, or add a word.` |
| None | plays nothing. Below stands `No move like this now.` |

Playing a line does what the same clicks do. The questions that a click asks first come here too: a land that was not played, or ending a turn too early. So nothing gets past them.

### The words

Capital letters, accents, punctuation, and the words `a, an, the, my, your, to, please, now, i, will` do not count. Numbers can be words up to twenty.

| A line | When | What it is |
| --- | --- | --- |
| `cast NAME`, `play NAME`, or only `NAME` | your priority | the choices that cast or play this card. With several costs, a word of the cost picks one, such as `with kicker` |
| `use NAME`, `activate NAME` | your priority | the abilities of this card. A word of the ability's text picks one |
| `tap NAME`, `tap NAME for blue` | your priority | the mana ability of the card, by its color |
| one of the above, then `on NAME`, `targeting NAME`, `at NAME` | your priority | the same, and NAME is kept as the target |
| `pass`, `ok`, `resolve`, `end turn`, `next`, `go to combat` | your priority | the button that does this now, if there is one |
| `attack with NAME and NAME`, `attack with everything`, `attack with two NAME`, `no attack` | which creatures attack | the whole answer. With a planeswalker to attack, `attack NAME with NAME` |
| `block NAME with NAME and NAME`, several joined by `, ` or `and block`, `no block` | which creatures block | the whole answer |
| `yes`, `no`, `keep`, `mulligan` | a question with these buttons | the button |
| a number | how many, or X | the choice with this number |
| `NAME`, or several joined by `and` | every other question that offers cards, players or texts | these choices, as many as the question takes |
| `me`, `myself`, the other player's name, `opponent`, `face` | a question that offers players | the player |

- A card is meant by its whole name, by a part of it as in groups 1 to 4 of spec 086, or by a name that is nearly right as in its group 5. A creature type or `token` counts as a name if exactly one kind of card among the choices has it, so `the Spider` is enough when there is one.
- Cards that the buttons join to one entry are one here too: `attack with two Soldiers` takes two of them. Cards that the buttons set apart, such as a tapped and an untapped one, are several moves, and a word that stands on the button picks one: `the tapped Soldier`.
- `everything` and `all` in an attack are all creatures that may attack, each at the player. If the rules want some to stay at home, the table says so, as after the same clicks.
- If the line has a word that the page does not understand, the move is shown and the word is named: `Not understood: tomorrow`. Enter then marks first, as for a name that is nearly right.

### The target

After a spell or ability with a named target, the page waits for the question `TARGET for` of that same card. In between only questions about that card's own costs may come, and they are answered as always.

- If exactly one of its choices fits, and the name was right, the page answers with it.
- Otherwise the field has the target's name in it, and the list shows what fits.
- The named target is forgotten when any other question comes, when the person answers by a click, or when the spell is taken back.

### Hidden cards

The page matches only against the choices of its own open question. It says `No move like this now.` for every line that fits none, whether such a card is in a hidden hand or not. A friend's page works in the same way with the friend's own question. No line is saved, sent or written into the game's files. The table and the app do not learn that a move was typed.

### When something goes wrong

- A question that changes while a person writes: the list is made again for the new question. A line that was played for an old question is refused by its decision number, as today, and stays in the field.
- When the table refuses a move, the strip says why, as today, and the line stays in the field.
- The question that names a card (spec 086) has its own field. There `#say` is hidden.

## 5. Acceptance criteria

- **AC-1** `understood` gives the right ids for each row of the table "The words", with the examples there, on views from the real engine.
  Check: tests/test_viewer.py::Page.test_what_a_typed_move_means
- **AC-2** Several, none and nearly right: the order of the moves, eight at most, `near`, and words that are not understood.
  Check: tests/test_viewer.py::Page.test_a_typed_move_that_is_not_clear
- **AC-3** For every choice of every view in `tests/`, the text of its button, typed as a line, gives this choice, alone or first in the list. Where the buttons cannot be told apart, all of them are in the list.
  Check: tests/test_viewer.py::Page.test_every_button_can_be_typed
- **AC-4** Each `ids` that `understood` gives is accepted by `reply`, for attacks and blocks too. A blocker is never used twice, and an attacker with menace never gets one blocker alone.
  Check: tests/test_viewer.py::Page.test_a_typed_move_is_a_legal_answer
- **AC-5** The table of Enter: one move is played once, a name that is nearly right needs a second Enter, several and none play nothing.
  Check: tests/test_viewer.py::Seat.test_enter_plays_only_what_is_clear
- **AC-6** The questions that a click asks first come for a typed line too.
  Check: tests/test_viewer.py::Seat.test_a_typed_move_asks_what_a_click_asks
- **AC-7** A named target is sent for the question of the same card, after a question about its cost too. It is forgotten in each of the cases of section 4.
  Check: tests/test_viewer.py::Seat.test_a_typed_target
- **AC-8** With another hand of the opponent, the list and every word in the panel are the same for the same line.
  Check: tests/test_viewer.py::Seat.test_a_typed_move_tells_nothing_hidden
- **AC-9** `/`, Escape, the arrow keys and Enter do what section 4 says, `/` writes a plain sign in every other field, and the focus comes back. A screen reader hears the marked line and the words below.
  Check: tests/test_viewer.py::Seat.test_type_a_move_by_keyboard
- **AC-10** At 1440x813, 1280x720, 390x844 and 375 wide, opening the panel moves nothing, and it covers neither the question nor a button.
  Check: tests/test_layout.py::Layout.test_the_field_for_a_move
- **AC-11** A line with HTML in it stays text.
  Check: tests/test_viewer.py::Seat.test_a_typed_move_is_text
- **AC-12** It helps, typed and spoken.
  Check: manual: play one game against Forge's AI with typed moves only. Then play some turns with the dictation of macOS in the field, and write down which card names it gets wrong.

## 6. Context files

- `viewer.html`: `choices`, `question`, `reply`, `openQuestion`, `respond`, `panel`, `sureTo`, `tapping`, `TITLES`, and from spec 086 `plainName` and `findNames`.
- Specs 045 and 046 for the choices and the clicks, 058 and 087 for the questions that come first, 076 for the strip.
- `docs/adr/0008-friends-through-tailscale-serve.md`: what a friend's page may do.

## 7. Open questions

1. **Should one Enter be enough when a move is clear?** The page shows what it understood while you write, so Enter already is the "yes". A second one makes every move slower. Suggestion: one Enter if exactly one move fits and every name is right. A second one after a name that is only nearly right, which is what dictation often brings.
2. **Should a target that you named be sent by itself?** `cast Lightning Strike on the Spider` would then be one line and one Enter. Suggestion: yes, if exactly one target fits and the name was right. Otherwise the page asks.
3. **Should the button be there for everybody?** It takes a little room in the strip, and some will never type. Suggestion: yes. A small button and the key `/`, without a setting. Who does not want it does not open it.
