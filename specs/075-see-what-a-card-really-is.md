---
id: "075-see-what-a-card-really-is"
title: "See what a card is on, what it copied, and what lies in the piles"
version: 1
status: draft
depends_on:
  - "030-seat-view"
  - "046-click-cards-and-follow-the-game"
  - "056-card-pictures"
  - "073-no-lost-attack-and-no-lost-creature"
produces: []
touches:
  - "src/main/java/com/dnabusleyllc/magictable/Duel.java"
  - "src/main/java/com/dnabusleyllc/magictable/SeatView.java"
  - "src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Table.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/TableTest.java"
  - "viewer.html"
  - "tests/test_viewer.py"
  - "runtime.zip"
  - "README.md"
  - "docs/ARCHITECTURE.md"
  - "specs/README.md"
---

# Spec 075: See what a card is on, what it copied, and what lies in the piles

## 1. Purpose

Five things confused the players in a game with a friend on 2026-12-29:

- Ethereal Armor lay beside a Spider Token and Spellbook Vendor, and nothing said which one it was on.
- Superior Spider-Man had copied Emeritus of Ideation. He had flying, ward {2} and an attack ability, but the page showed his own printed text and did not say that he had copied anything. A prepared spell that came with it lay in exile under his name.
- The graveyard and the exile are only a number and a list of names. A player needs to read those cards.
- Damage on a creature is a small gray word, easy to miss.
- The friend cast Lightning Strike at a creature with ward {2} while two of their lands were untapped. Before ward asked for {2}, they cast a second one with those lands. So the table asked nothing and countered both, which is right by the rules. Nobody had told them that the question was still to come.

All of it is public, and at a real table everybody can see it. It serves "start a game from the browser in under a minute" in `INTENT.md`, for a player who wants to finish the game too.

## 2. Non-goals

- Anything new for a model. No prompt, menu or help changes, and the saved prompts stay as they are.
- What changed a creature's power, one effect after the other.
- Showing a card's changed text in a transcript, in `seat.py` or in `gamelog.txt`.
- Searching or sorting a pile, and the library.
- Giving a card the name of what it copied. Its name is part of the game.
- Repairing older replays. They show what their pictures have.

## 3. Interfaces

**A card in a picture (`Duel.js`)** gets two fields. Both are left out when there is nothing to say.

    "on": 41                                     // on the battlefield: the id of the permanent this one is attached to
    "now": {"as": "Emeritus of Ideation",        // what it copied, or "" if Forge does not say
            "type": "Creature - Human Wizard Spider Hero",
            "text": "Flying, ward {2}\n..."}

**`SeatView.Shown`** gets one more part at its end, `Now now`, null when there is nothing to say. `attachedTo` is there already.

    /** A card that is not what is printed under its name. as: what it copied, or "". */
    record Now(String as, String type, String text) {}

    /** What this card is now, or null if it is as printed, or if this viewer may not look at it. */
    static Now now(Card c, Player viewer)

`Duel` uses the same method, with null for the viewer, which means nobody in particular. It gives null for every card that lies face down.

**`Table.java`** adds `on` and `now` to the fields of a card that `seen` copies.

**`viewer.html`** has these functions, next to the others that need no page:

    function wearing(player,players)   // Map: id of a permanent -> the cards attached to it, of both players, in the order of the battlefield
    function pile(cards,texts)         // [{name,as,cost,type,text}], newest first, for a pile's window
    function textOf(card,texts)        // {name,as,cost,type,text}: `now` where the card has it, else what is printed
    function hurt(card)                // 'damage 2, 3 left', or '' for no damage or no toughness
    function wardNote(stack,own)       // the note for a ward of the other player on the stack, or ''

## 4. Behavior

### Auras and Equipment

A card attached to a permanent that has a card of its own on the page is shown **on that card**: a small line with its name, below the other notes. It has no card of its own then, so the board also needs less room. If the other player controls it, its name comes after theirs: `Ben's Pacifism`.

Pointing at the line, or reaching it with Tab, shows the attached card's own text and picture. Where the attached card can be chosen, for a target or an ability, the line is what is clicked, as the card is today.

| Attached to | Shown |
| --- | --- |
| A creature, planeswalker or other permanent with a card of its own | On it |
| A land | As a card of its own, with `on Plains` |
| A player | As a card of its own, with `on Ben` |
| Nothing, such as Equipment that nobody wears | As today |
| Something with a card attached to it in turn | Each on the one it is attached to. The line of the second stands below the first. |

A creature's own marks, such as `attacking` and its counters, come first and are never pushed out of sight by these lines. More than three lines become two and `and 3 more`, which shows all their names when it is pointed at.

### Copies

`now` is there when the card's current type or rules text differs from what is printed under its current name because it copied something or because it is a prepared spell. Power, counters, and keywords that another card gives do not count: the page shows those already.

- `as` is the name of what was copied, if Forge remembers it and the name differs from the card's own. The card says `copy of Emeritus of Ideation` among its notes.
- `text` and `type` are what the card has now. The box shows them in place of what is printed, with `Now a copy of Emeritus of Ideation. Printed: ` and the printed text below.
- A prepared spell in exile keeps the name that Forge gives it, and its line says `prepared spell`. Its type and text are its own, so it can be told from the creature.
- A token that copies a card has that card's name and text already, and stays as it is.

If Forge does not know what was copied, the type and the text are there without a name. A wrong name would be worse than none.

### Damage

A creature with damage has its own note, `damage 2, 3 left`, in the red that the page uses for a loss of life, before its other notes. It is never among those that are shortened. Power and toughness stay as the game has them. With deathtouch or indestructible the note is the same: it only subtracts. For a planeswalker nothing changes, because its loyalty goes down at once. The damage is gone when the turn ends, as in the game.

### Ward

While a ward ability of the other player is on the stack, the player it asks sees below the stack: `Ward: keep {2} ready. You are asked to pay when this resolves.` The cost is the one in the ability's own text. If the text has no cost that can be read, the note is `Ward: you are asked to pay when this resolves.` With several on the stack it stands once, for the top one. The player who controls the ward sees no note, and neither does a replay. When the table asks and when it does not stay as they are.

### The piles

`graveyard 5` and `exile 2` in a player's bar become buttons, for both players. A click, or Enter, opens a window: `Ben's graveyard, newest first`. It has one row for each card, with its picture if there is one, its name, cost, type and **whole rules text**. Equal cards that lie next to each other are not put together, because the order can matter.

- The window works in a live game, a person's own game, a friend's page, a replay and a finished game. It follows the picture on screen while it is open.
- It closes with Esc, with its button and with a click beside it. The keyboard's focus goes back to where it was. A question that waits is not answered and not lost, and marks of attackers and blockers stay.
- An empty graveyard opens too, and says `There is nothing here.` An empty exile has no button, as today.
- Pointing at the number shows the list of names, as today.
- Pictures for the window are asked for in the same way as for the battlefield, one at a time, and only for the window that is open.

### Hidden information

- A card that lies face down in exile stays `A face-down card`, without a type, a text or a picture, for everyone who may not look at it. Whoever may look at it sees it as today.
- `now` is never there for a permanent that is face down, for anybody. Otherwise its text could tell what it is.
- `on` names only a permanent that both players see.
- The names of the exile and the graveyard come from the picture of the viewer and never from the log.

### When things go wrong

| What happens | What the page does |
| --- | --- |
| An older replay has no `on` and no `now` | It looks as today. |
| `on` names a card that is not in the picture | The card stands by itself, as today. |
| A card has no text yet, before the first question of a person's game | The window has its name alone. |
| Forge throws while it is asked what a card is now | `now` is left out. The game and the picture go on. |

### Other files

- `runtime.zip` is rebuilt with `make runtime` and committed. Only `Duel` and `SeatView` change in it. The patch for Forge does not.
- `README.md`: one sentence on the piles where it describes the page.
- `docs/ARCHITECTURE.md`: the row of `viewer.html`, and the fields of a picture.

## 5. Acceptance criteria

- **AC-1** An Aura on a creature has `on` with that creature's id in the picture and in the view, an Equipment that nobody wears has none, and both players' pictures have the same.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::anAuraSaysWhatItIsOn
- **AC-2** A creature that keeps its name while it copies another has `now` with the copied card's name, its type and its rules text. A card as printed, a creature with a counter and one with a keyword from an Aura have none.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::aCopySaysWhatItIsNow
- **AC-3** A prepared spell in exile has its own type and text in `now`.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::aPreparedSpellHasItsOwnText
- **AC-4** A face-down permanent that has copied something has no `now` in any picture or view, and a card face down in exile has neither a name nor a text for a player who may not look.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::faceDownTellsNothing
- **AC-5** `on` and `now` reach a person's page and a friend's page, and no other new field does.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/TableTest.java::whatACardIsReachesThePage
- **AC-6** `wearing` gives the table under "Auras and Equipment", with cards of both players and a card on a card.
  Check: tests/test_viewer.py::Page.test_what_a_card_wears
- **AC-7** The attached card stands on its creature and nowhere else, its text shows on hover and on focus, and it can be chosen as a target by clicking the line.
  Check: tests/test_viewer.py::Seat.test_an_aura_is_on_its_creature
- **AC-8** The box of a copy has what the card is now and what is printed, and its card says what it copied. Without `as` there is no name.
  Check: tests/test_viewer.py::Page.test_a_copy_says_what_it_is_now
- **AC-9** The window of a pile has every card of it, newest first, with the whole text, for both players. A face-down card has nothing but those words.
  Check: tests/test_viewer.py::Page.test_a_pile_has_the_whole_text
- **AC-10** The window opens with a click and with Enter, closes with Esc and gives the focus back, and an open question with marks is the same afterwards.
  Check: tests/test_viewer.py::Seat.test_a_pile_opens_beside_a_question
- **AC-11** A replay without the new fields looks as before.
  Check: tests/test_viewer.py::Page.test_an_older_replay_looks_as_before
- **AC-12** `hurt` and the red note: a 4/4 with 1 damage, one with none, a card without toughness, and a creature with an Aura, counters and damage, where the damage stays in sight.
  Check: tests/test_viewer.py::Page.test_damage_is_easy_to_see
- **AC-13** The player who has to pay for ward sees the note with the cost while it is on the stack, the other player and a replay do not, and two wards give one note.
  Check: tests/test_viewer.py::Seat.test_ward_says_that_a_question_comes
- **AC-14** The saved prompts do not change.
  Check: manual: `git diff` shows nothing under `tests/prompts/`, and `make verify` passes.
- **AC-15** With five creatures, two of them with Auras, both names and life totals are in sight at 1440 by 813 and 1280 by 720, and the buttons of an attack do not move when a creature with an Aura is marked. The pull request has the numbers and a picture.
  Check: manual: the headless browser.
- **AC-16** It works in a real game.
  Check: manual: play the deck with Ethereal Armor and the one with Superior Spider-Man. Put the Armor on a creature, copy a creature from a graveyard, and read both piles of each player. Aim a spell at a creature with ward, once with the mana to pay and once without.

## 6. Context files

- `SeatView.java`: `shown`, `cards`, `info`. `Duel.java`: `js` and `spectate`.
- Forge at the commit in `THIRD-PARTY.md`: `CloneEffect`, `Card.getCloneOrigin`, `AlterAttributeEffect` for prepared spells. `getCloneOrigin` is set only by cards that ask for it, so `as` can be empty.
- `Table.java`, `seen` and `player`: a list of fields, so that nothing new gets out by accident.
- `viewer.html`: `card`, `lands`, `side`, `inPlay`, `point`, `placeList`, and the measuring in `fit` and `share` from spec 073.
- `specs/063-invite-a-friend-the-server.md`, "What each side may know".

About 265 lines of code are expected: 45 in Java and 220 in `viewer.html`.

## 7. Open questions

1. **Where should an Aura be shown?** On its creature, as a line with its name, or as a card of its own that says `on Spider Token`. The line takes less room and leaves no doubt, but the Aura's picture then shows only when you point at it. Suggestion: on its creature.
2. **How should a pile open?** In a window over the board, or always open at the side. The panel on the right stays as it is, as both players of the second game said. Suggestion: a window that opens with a click.
3. **What should a copy show: what it is now, or also what is printed?** The printed text explains why he is still called Superior Spider-Man, but makes the box longer. Suggestion: both, with what it is now first.
4. **Should Auras, copies and piles be one spec?** All three need the same functions of the page, and the first two the same rebuild of `runtime.zip`. Suggestion: one.
5. **Should the page warn about ward before it asks?** The note is a hint that no other ability gets. But whoever spends the mana first loses the spell without a question. Suggestion: yes, for ward only.
