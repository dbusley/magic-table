---
id: "088-say-what-happened"
title: "The page says what happened"
version: 1
status: draft
depends_on:
  - "077-see-that-something-happened"
  - "085-small-things-from-the-friend-games"
  - "087-do-not-waste-a-card"
produces: []
touches:
  - "src/main/java/com/dnabusleyllc/magictable/OpenLog.java"
  - "src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java"
  - "runtime.zip"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Table.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/PersonTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/FriendTest.java"
  - "viewer.html"
  - "tests/test_viewer.py"
  - "tests/test_layout.py"
  - "docs/ARCHITECTURE.md"
  - "specs/README.md"
---

# Spec 088: The page says what happened

## 1. Purpose

In two test games on 2026-12-30, between an agent on each of two computers, the players could play well, but often did not know what had just happened: which attacker a blocker blocks, that a spell did nothing, how large X was. The first hand could not be read while the other player was still thinking. This serves "follow what is happening and why" in `INTENT.md`.

## 2. Non-goals

- Saying of every spell that it changed nothing. Only a spell that Forge calls fizzled is named.
- New movement, sounds or pictures.
- What specs 080 and 085 do already: `Play again`, the end of a game, waiting, the order of triggers.
- Remembering the menu over a restart of the app, or for a friend.
- Icons for keywords.

## 3. Interfaces

**`OpenLog.open`** lets one more form through: a line that is as a whole `Resolve Stack: NAME ability fizzles.` The spell stood on the stack for all to see. All other lines that begin with `Resolve Stack: ` stay hidden.

**`Table`** gives a seat, with its own pictures, the text of the cards in its own hand from the first picture on, in the `cards` that it has already for other cards. It does so for that seat alone.

**`viewer.html`** gets two functions without side effects, for the tests:

    // The words of the keywords that a creature has now, from its rules text: flying, first strike, double strike and so on
    function keywords(card)
    // What an entry of the stack says besides its name: its targets and X
    function aim(entry)

The menu's choices are kept in the browser under the key `menu`, for the owner's page only: format, the two decks and the two seats. Nothing else is in it.

## 4. Behavior

| What was unclear | What the page does |
| --- | --- |
| **The first hand while you wait** | Your cards have cost, color, type and text at once, also in the text at the mouse. A friend's hand too, on the friend's page. |
| **Blocks** | As soon as an attacker is picked for a blocker, the blocker says `blocks Deceit`, and the attacker `blocked by Scavenger`. If two attackers have the same name, they get `(1)` and `(2)`, from the left, in both places, in the question and in the log. It is the same after `Done` and for the other player. |
| **A spell that fizzled** | The log says `Bitter Triumph did nothing: its target was gone or could not be chosen any more.` The line stands in "What happened", in "Since your last choice" and in the gold line. |
| **Targets and X on the stack** | An entry of the stack says `at Spider Token` and `X = 2`. For several targets, all of them. |
| **Triggers in the log** | `Ben's Superior Spider-Man triggered.` with ` at NAME` only if there is a target with a name. No `-> a spell`, and no second name that is the same as the first. |
| **A Saga that ended** | `Origin of Spider-Man is finished.` in place of `You lost Origin of Spider-Man.` |
| **"Since your last choice"** | It opens below its own line and pushes the log down, so that nothing is covered. The newest line of the log is in sight. |
| **Keywords in play** | A creature has its keywords in small letters below its name: flying, first strike, double strike, deathtouch, lifelink, trample, menace, reach, vigilance, hexproof, ward. Each stands once. What does not fit ends with `...`, and the text at the mouse has them all. |
| **The type of a creature that changed** | The text at the mouse has the type that it has now. |
| **LORE** | `LORE 1` also at the first chapter. A counter always has its number. |
| **The badge `active`** | Not there while the opening hands are chosen. |
| **"Nothing on the stack"** | Not said while a trigger waits for its target. Then it says `A trigger is on its way.` |
| **Yes and no** | `Pay 2 life for Watery Grave?` has `Pay 2 life` and `It enters tapped`. `Copy a creature with Superior Spider-Man?` takes the place of `Apply? copy a creature with Spider-Man`. |
| **Texts of Forge in brackets** | `[Zone Changer: ...]` and `[Added once: ...]` are not shown. |
| **A choice of a card, such as what the other player discards** | The text at the mouse comes on the button too. |
| **The power of a creature in the hand** | Its card and its text have power and toughness. |
| **`Pass until my turn` in the other player's end step** | Not there, because it does what `Pass` does. |
| **Looking back in a finished game** | The line in the middle says who won only at the last picture. |
| **The friend's link after the game** | With spec 080 it goes on working. The page never says `Send this link` for one that does not. |
| **A reload** | The menu has the choices of the last game that this browser started. A deck or a seat that is not there any more falls back to today's choice. |

**Hidden information.** The table gives the text of cards in a hand only to the seat whose hand it is, and never to the page of somebody who watches a game with a friend. When that text comes says nothing: the other seat's answer is the same, byte for byte. A block, a target and X are shown only when Forge has made them public. What you pick before `Done` is on your own page alone.

**What models read.** The line for a fizzled spell also reaches the seat of a model and of a Claude agent, because they get the lines that `OpenLog` lets through. It is public, and so far they were not told. Nothing else changes for them.

**When something is missing**, such as a target that the page cannot read, the entry is as today. A text that does not match a form is shown as it is.

## 5. Acceptance criteria

- **AC-1** From the first picture on, a seat's hand has cost, type and text, while the other seat's question is open. This test fails before the change.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/PersonTest.java::theFirstHandCanBeRead
- **AC-2** The friend's page gets the text of the friend's hand and not of the owner's. Two games that differ only in the owner's hand give the friend the same answers, byte for byte.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/FriendTest.java::theFirstHandTellsNothing
- **AC-3** `Resolve Stack: Bitter Triumph ability fizzles.` is open. Other lines with `Resolve Stack: `, and one that has this text only as a part, are not.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::aFizzledSpellIsTold
- **AC-4** Blocks are shown on both creatures before and after `Done`, with numbers for equal names, and go away when the pick is taken back.
  Check: tests/test_viewer.py::Seat.test_who_blocks_whom
- **AC-5** Targets and X of an entry of the stack, for a spell, a trigger, two targets, a player as target, and none.
  Check: tests/test_viewer.py::Page.test_what_a_spell_aims_at
- **AC-6** The lines for a fizzled spell, for triggers and for a finished Saga. A Saga that was destroyed is lost, as before.
  Check: tests/test_viewer.py::Page.test_what_happened_in_words
- **AC-7** Keywords on a creature: printed, from an Aura, gone again, each once, and none on a face-down card.
  Check: tests/test_viewer.py::Page.test_keywords_in_play
- **AC-8** The other rows of the table: the type at the mouse, LORE, the badge, the empty stack, yes and no, texts in brackets, the button with the text of its card, power in the hand, `Pass until my turn`, and looking back.
  Check: tests/test_viewer.py::Seat.test_small_words
- **AC-9** After a reload the menu has the last choices. An unknown deck, broken data and a browser without storage give today's menu. The friend's page stores nothing.
  Check: tests/test_viewer.py::Seat.test_the_menu_remembers
- **AC-10** "Since your last choice" covers no line of the log, open and closed, at 1440x813, 1280x720 and 900x700. Cards keep their size with the new lines, and the names, life and power stay readable.
  Check: tests/test_layout.py::Layout.test_nothing_covers_the_log
- **AC-11** Names with HTML in them stay text in all new lines.
  Check: tests/test_viewer.py::Seat.test_new_lines_are_text
- **AC-12** The saved prompts are unchanged.
  Check: tests/test_prompts.py::Prompts.test_saved_prompts
- **AC-13** It helps.
  Check: manual: play a game with a friend with decks/dimir.txt and decks/auras.txt. Read your first hand while your friend chooses, block with two creatures, and look at what the log says after a spell that fizzled

## 6. Context files

- `Table.java`: `publish`, `describe`, `seen` and `Sight`. The full picture has the text of every card, also of hidden ones, so the names are taken from the seat's own hand only.
- `OpenLog.java`: the forms that are open. `specs/049` and `specs/063` say why the others are not.
- `viewer.html`: `actions`, `state`, `tellSince`, `newest`, `side`, `card`, `question`, `choices` and `phases`.

About 300 lines of code are expected, most of them in `viewer.html`.

## 7. Open questions

1. **May models be told that a spell fizzled?** It is public, but it changes what they read, so results before and after are not quite the same. Suggestion: yes. The case is rare, and hiding it from them would need a second rule for the same log.
2. **Keywords on the card in words?** They make a creature one short line higher. Icons would be smaller, but have to be learned. Suggestion: words, and only for creatures in play.
3. **May the browser remember the last decks and seats?** Today it remembers only whether the sound is off. Suggestion: yes. It holds no name, no key and no link.
