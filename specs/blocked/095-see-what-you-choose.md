# 095: blocked before any code

## The sentence that is the problem

Section 4, "What was chosen for a card":

> On the board the choice stands on the card, where a creature type stands today: `named: Watery
> Grave`, `chosen: blue`. It is there for both players, for who watches and in a replay, for as long
> as Forge keeps it.

AC-12 says the same, with the log and the gold line.

## Why it cannot be built as listed

While a person plays, the app copies only some fields of a card from each picture:
`Table.seen`, the set `CARD`, in `app/src/main/java/com/dnabusleyllc/magictable/app/Table.java`.
`ct` is not in it, and `cn` and `cc` would not be. The file is not in `produces` or `touches`.

So in a game with a person, the owner's page, the friend's page and a watcher get no choice in any
picture. It would show only while that player's own question is open, and in the saved replay. The
line in "What happened" is made from two pictures, so it would be missing too. Games between two AIs
are not filtered.

`kd` and `mo` are not affected: the stack is copied whole.

The filter drops `ct` on purpose: until now it could hold a type chosen in secret. `TableTest`
(`secret`, about line 1251) and `WebTest` (about line 780) put a secret into `ct` and require that it
is not told.

## Ways to read it

1. Add `app/.../app/Table.java` to `touches`: `CARD` gets `ct`, `cn` and `cc`, which `Duel.js` now
   takes from Forge's public view. The two app tests then put their secret into another field.
2. Keep the app as it is, and change section 4 and AC-12: the choice shows only during one's own
   question, in games between two AIs and in replays. The friend's complaint would stay.

The first is what the spec means.

## A second thing to decide with it

In a game with a person, a card of the library that is asked about gets no picture, unless a card of
that name is also in a picture. `Table.describe` adds texts, and with them picture names, only for
names that are in the last picture. The page would show the name, cost, type and rules text, which
section 4 allows ("Without one it has..."). "Each card is its picture" would then seldom hold for
surveil and scry. If the pictures are wanted, `Table.describe` must also take the names of the cards
in the question, for the sight of the seat that is asked and no other. That is the same file.

## What I need

A yes to option 1 (`touches` gets `app/src/main/java/com/dnabusleyllc/magictable/app/Table.java`),
and a yes or no on the pictures of library cards.

## What has been changed

Nothing but this note.
