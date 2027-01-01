---
id: "112-what-a-card-holds-in-exile"
title: "What a card holds in exile, such as Portable Hole"
version: 1
status: draft
depends_on:
  - "093-lands-at-a-glance"
  - "101-commander-and-the-board-in-view"
  - "105-nothing-vanishes"
produces: []
touches:
  - "src/main/java/com/dnabusleyllc/magictable/SeatView.java"
  - "src/main/java/com/dnabusleyllc/magictable/Duel.java"
  - "src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Table.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/TableTest.java"
  - "viewer.html"
  - "tests/test_viewer.py"
  - "tests/test_layout.py"
  - "runtime.zip"
  - "docs/ARCHITECTURE.md"
  - "specs/README.md"
---

# Spec 112: What a card holds in exile, such as Portable Hole

## 1. Purpose

Portable Hole exiles a permanent until Portable Hole leaves the battlefield. On the board it is then a card like any other, and nothing says what it took. The owner noticed it in a game on 2027-01-01. It matters at every decision: whoever destroys the Hole gets the card back, and with two of them one has to know which is which.

After this spec the Hole says what is under it, and the exiled card says what holds it. It repairs "follow what is happening and why" in `INTENT.md`.

## 2. Non-goals

- Cards that are exiled for good, such as by Path to Exile, or cards that a permanent eats from a graveyard. They lie in the pile as today.
- Cards that were exiled for a time and come back by themselves, and cards on an adventure.
- What models, Claude agents, Forge's AI and the coach are told. Their texts and the saved prompts do not change.

## 3. Interfaces

**A permanent in a picture (`Duel.java`) and in the view of a seat (`SeatView.Shown`)** has one new field, `holds`: the numbers of the cards in exile that it holds, such as `[57]`, in the order in which they were exiled. It is left out when there is none.

**The app** (`Table.java`) passes `holds` on for cards on the battlefield only, and only if it is a list of numbers.

**In `viewer.html`**, between `// pure:start` and `// pure:end`:

    // For each card in exile that a permanent holds: its id to {id, name, who} of that permanent
    function held(players)

## 4. Behavior

**Which cards a permanent holds.** Those in exile that come back when it leaves the battlefield. Also those that it exiled and that its own rules text speaks of later, as `the exiled card` or `exiled with`. So Portable Hole, Banisher Priest, Oblivion Ring and a card with imprint have them, and a creature that only exiles cards from graveyards has none.

**On the board**

- A permanent that holds a card has a line for it, in the place where a creature shows its Equipment: `Holds Optimistic Scavenger`. Pointing at the line, or going to it with the keyboard, shows that card, with its picture and text.
- With three or more there are two lines and `and 2 more`. The window for the card names all of them.
- The window for the permanent says it too: `Holds Optimistic Scavenger. It comes back when Portable Hole leaves the battlefield.` The second sentence is there only if it is so.
- Two of the same permanent, each with another card, are never shown as one.

**In the pile.** A card that is held has a line in the window for the exile pile: `held by Ben's Portable Hole`, or `held by your Portable Hole`.

**When it ends.** If the permanent leaves, or the card leaves exile, both lines are gone with the next picture. That the card came back is told as spec 101 says. A token that was exiled is gone for good, so nothing is held.

**Hidden information.** A card that lies face down in exile is `a face-down card` in every line, for both players, also if one of them may look at it. Its own window goes on telling that player what it tells today. The number of held cards is open to all.

**When something goes wrong.** If the table cannot work it out for a permanent, the field is left out and the game goes on. A replay from before this spec has no lines. A number without a card on the page is left out.

## 5. Acceptance criteria

- **AC-1** In the real engine Portable Hole, Oblivion Ring and a card with imprint hold the right card, in the picture and in the view of both seats. Two Holes hold one each. Path to Exile, a creature that exiles from a graveyard, an exiled token and a card on an adventure give nothing.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::whatAPermanentHolds
- **AC-2** When the permanent leaves, `holds` is gone and the card is back. The same if the card leaves exile before.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::whatItHeldComesBack
- **AC-3** A card that is held face down has no name and no text for either seat in `holds`, in the picture or in the view, beyond what the seat may see today.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::aHeldFaceDownCardStaysHidden
- **AC-4** The app passes the field on for the battlefield, and drops one of another type or on a card elsewhere. The coach does not get it.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/TableTest.java::whatIsHeldIsPassedOn
- **AC-5** The lines on the board, for one, two and four cards, a face-down one, two Holes, and whose Hole it is in the pile, in the live game, for a friend and in a replay. Names with HTML in them stay text.
  Check: tests/test_viewer.py::Page.test_what_a_card_holds
- **AC-6** Pointing at the line, and reaching it with the keyboard, shows the held card.
  Check: tests/test_viewer.py::Page.test_the_held_card_can_be_read
- **AC-7** With a Hole that holds a card, six lands and three creatures nothing of a half scrolls at 1440x813, and nothing lies over a picture.
  Check: tests/test_layout.py::Layout.test_held_cards_fit
- **AC-8** The saved prompts are unchanged.
  Check: tests/test_prompts.py::Prompts.test_saved_prompts
- **AC-9** It helps.
  Check: manual: a game in which both players have a Portable Hole. Say at any time what is under each, without looking into a pile

## 6. Context files

- `Duel.java`, where a picture of a card is written, next to `on`; `SeatView.java`, `Shown` and `attachedTo`.
- Forge: `Card.getUntilLeavesBattlefield`, `getExiledCards`, `getImprintedCards` and `getExiledWith`, and `SpellAbilityEffect.handleExiledWith`.
- `viewer.html`: `wearing` and `wornLines`, which show Equipment, and `openHeap` and `drawHeap`.
- `Table.java`: the set of the fields of a card that it passes on. Spec 093 adds to it.

## 7. Open questions

1. **Which cards count as held?** Forge links every card with what exiled it, also where it no longer matters. Showing all would give long lists under some creatures. Suggestion: only cards that come back, and those that the permanent's own text speaks of later.
