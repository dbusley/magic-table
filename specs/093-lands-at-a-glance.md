---
id: "093-lands-at-a-glance"
title: "Lands: what is untapped, and which mana it gives"
version: 4
status: implemented
depends_on:
  - "075-see-what-a-card-really-is"
  - "077-see-that-something-happened"
  - "092-easier-for-a-new-player"
produces: []
touches:
  - "src/main/java/com/dnabusleyllc/magictable/Duel.java"
  - "src/main/java/com/dnabusleyllc/magictable/SeatView.java"
  - "src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java"
  - "src/test/java/com/dnabusleyllc/magictable/Board.java"
  - "runtime.zip"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Table.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/TableTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/WebTest.java"
  - "viewer.html"
  - "tests/test_viewer.py"
  - "tests/test_layout.py"
  - "docs/ARCHITECTURE.md"
  - "README.md"
  - "specs/README.md"
---

# Spec 093: Lands: what is untapped, and which mana it gives

## 1. Purpose

On the board, lands are small labels such as `3 Hallowed Fountain`, and `tapped` stands behind the name in small gray letters. In a test with a newer player on 2026-12-30 the owner saw that it is not obvious which lands are tapped, and that some lands are very complicated. Gloomlake Verge, for example, makes black mana only with another land beside it.

It serves "The engine does rules and arithmetic" in `INTENT.md`: the table says which mana a land can make.

## 2. Non-goals

- Which spells can be paid for. The gold edge in the hand shows that already.
- Other permanents that make mana, such as Treasures and creatures.
- Tapping lands by hand. That is spec 087.
- An explanation for every land. Only the common kinds of section 4 have one, and the whole text is always there.
- What models and Claude agents are told.

## 3. Interfaces

**In a picture (`Duel.java`) and in the view of a seat (`SeatView.java`)** a land on the battlefield has two new fields, each a text of the letters `W`, `U`, `B`, `R`, `G`, `C` in that order:

| Picture | View | What it says |
| --- | --- | --- |
| `m` | `makes` | The mana that its abilities can make now, if it were untapped |
| `mo` | `couldMake` | The mana that is printed on it but cannot be made now, because a condition is not met |

An empty one is left out. Both are public, so they are there for both players. A face-down land has neither.

**The app** (`Table.java`) passes on only the fields of a card that it knows. In a game with a person it now passes on `m` and `mo` too, for cards on the battlefield only. (Added in version 3, on the owner's yes of 2027-01-01.)

**In `viewer.html`**, between `// pure:start` and `// pure:end`:

    // What is special about a land, in plain sentences, from its rules text. [] for an ordinary one
    function landNotes(text)

## 4. Behavior

### What a land looks like

**Changed in version 2, on the owner's yes of 2026-12-30:** a second friend asked for the art of nonbasic lands on the board.

- **A nonbasic land is a card with its picture**, as large as a creature's card on this board, with its mana below the picture. Where creatures have no picture because the cards are small, or where the picture is missing, it is a tile like a basic one. So a low window loses no room.
- **When a half is full, its nonbasic lands become tiles first.** Only if that is not enough do its creatures lose their pictures. So lands never cost a creature its picture where it would have one without them. (Added in version 4, on the owner's yes of 2027-01-01.)
- A basic land is a tile. A snow-covered one and Wastes are basic too.
- What stands below about mana, groups, `tapped`, the star and equal lands holds for cards and tiles alike. Cards and tiles stand in the same two groups, the cards first.
- A tile is about 96 by 38 pixels, with its name on the first line and its mana on the second. The name is cut with `…`, and the whole name is in the window for the card.
- **Mana** is one round sign for each letter in `m`, in the colors that the page has for them, with the letter in it. One for `mo` is an empty ring with a gray letter. A land that makes no mana has none.
- Equal lands are one tile with their number, such as `3`, large at the left. **Tapped and untapped ones are never in one tile.**
- **Untapped lands stand first, then the tapped ones, with a gap between.** A tapped tile leans by 6 degrees, is dimmed and gray, and says `tapped` in place of its mana. The picture of a card is never changed, so on a tapped land only the rest of the card is dimmed and gray.
- Lands that can do more than make mana have a small star after the name.
- Lands are the row next to the hand, on a line of their own below the creatures where there is room. In low windows they follow in the same line, as today.
- What a click on a land does, the gold edge, the tag `Coach` and the movement of spec 077 are as before. A question about one of several equal lands works as today.
- When a land is tapped or untapped it goes to the other group. Nothing slides under the mouse (spec 087).

### How many are left

The bar of each player has, after the cards in the library, `4 of 6 lands untapped`. With no lands there is nothing. In narrow windows it is `4/6 lands`.

### The text of a land

The window that shows a card has, above the rules text of a land, up to three plain sentences:

| In the rules text | Sentence |
| --- | --- |
| `Activate only if you control` | `Makes some mana only while you control ...`, with the words of the card |
| `enters tapped unless` | `Enters tapped, unless ...`, with the words of the card |
| `enters tapped` without a condition | `Enters tapped, so you can use it from the next turn on.` |
| `you may pay 2 life. If you don't, it enters tapped` | `Pay 2 life to use it at once. Otherwise it enters tapped.` |
| `becomes a ... creature` | `Can become a 4/4 creature for {2}{U}{B}.`, with its numbers and cost |
| `Sacrifice this land` in the cost of an ability | `Can be sacrificed for an effect.` |
| `deals 1 damage to you` | `Costs you life when you tap it for some mana.` |
| `choose a ... type` or `choose a ... name` | `You choose something when it enters.` The choice stands on the tile, as today |

- If a text fits none of them, there is no sentence. A sentence that is not certain is left out.
- With `mo`, there is also what is missing: `Cannot make {B} right now.`

### When things go wrong

If the table cannot work out the mana of a land, both fields are left out for it, and the tile has no signs. The game goes on. A replay from before this spec has no fields: its tiles show the colors that the page finds in the rules text, as rings are never shown there.

## 5. Acceptance criteria

- **AC-1** Basic lands, Watery Grave, Gloomlake Verge with and without an Island or a Swamp, a land that makes any color, one that makes colorless mana, Petrified Hamlet's effect on another land, and a land that is tapped have the right `makes` and `couldMake`.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::whichManaALandMakes
- **AC-2** The picture has the same letters as the view, for both players. A face-down land has none. Asking for them changes nothing in the game and takes no mana.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::landsInThePicture
- **AC-3** An error in one land leaves its fields out and ends no game.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::aLandThatCannotBeWorkedOut
- **AC-4** Five equal lands, two of them tapped, are two tiles with 3 and 2, untapped first. Signs, rings, the star and `tapped` are right, and a screen reader hears `3 Hallowed Fountain, untapped, makes white or blue`.
  Check: tests/test_viewer.py::Seat.test_lands_at_a_glance
- **AC-5** A click on a tile, a target among equal lands, the gold edge and the coach's tag send and show the same as before, also when tapped and untapped ones are apart.
  Check: tests/test_viewer.py::Seat.test_lands_can_be_chosen_as_before
- **AC-6** The bar counts right for 0, 1 and 6 lands, for creature lands, for both players and in a replay.
  Check: tests/test_viewer.py::Seat.test_how_many_lands_are_left
- **AC-7** `landNotes` gives the sentences of section 4 for a real card of each row, and none for a basic land and for five complicated lands that fit no row.
  Check: tests/test_viewer.py::Seat.test_land_notes
- **AC-8** With 10 lands, 6 of them nonbasic and all different, 8 creatures and 7 cards in hand on each side, no tile covers anything, the leaning ones included, and the hand is as visible as before, at 1440x813, 1280x720, 900x700 and 390x844.
  Check: tests/test_layout.py::Layout.test_many_lands
- **AC-9** An old replay opens and shows its lands.
  Check: tests/test_viewer.py::Seat.test_lands_of_an_old_replay
- **AC-10** The saved prompts are unchanged.
  Check: tests/test_prompts.py::Prompts.test_saved_prompts
- **AC-11** One sees at a glance what is untapped.
  Check: manual: play with decks/dimir.txt, which has many kinds of lands. Look at the board for one second and say how much mana you have. Best with a new player again
- **AC-12** A nonbasic land is a card with its picture, for both players and for a friend. It is a tile in a low window and without a picture. Basic lands are tiles.
  Check: tests/test_viewer.py::Seat.test_nonbasic_lands_have_their_picture

- **AC-13** In a game with a person the app passes `m` and `mo` on for a land on the battlefield, to both seats and to who watches, and for no card in another zone.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/TableTest.java::manaOfALandIsPassedOn
- **AC-14** At 1440x813, 4 creatures keep their pictures beside 2 nonbasic lands, and 5 beside 3, with the lands as tiles. With 2 creatures and 3 nonbasic lands both have pictures.
  Check: tests/test_layout.py::Layout.test_lands_make_room_for_creatures

## 6. Context files

- `Duel.java`: `js`, which writes the pictures. `SeatView.java`: the record for a card.
- Forge: `Card.getManaAbilities`, `AbilityManaPart`, and the restrictions of a `SpellAbility`. The answer must not depend on whether the land is tapped.
- `viewer.html`: `lands`, `paint`, `tint`, `COL`, and the window for a card. The class `ld` is used by the movements, the coach and the clicks.

If spec 089 is built first, the page is in `page/`.

About 260 lines of code are expected, 50 of them in Java.

## 7. Open questions

None
