# Spec 075 is blocked: the page cannot know that a card is on a player

## The sentence

Section 4, "Auras and Equipment", the table: "| A player | As a card of its own, with `on Ben` |".
AC-6 asks `wearing` to give that table.

## What is wrong

Section 3 gives a card in a picture `on`, "the id of the permanent this one is attached to", and
`SeatView.Shown.attachedTo`, which is a card's id too. AC-5 says that no other new field reaches the
page. Nothing in a picture or a view says that a card is attached to a player. In Forge,
`getAttachedTo()` is null then, and the player is in `getPlayerAttachedTo()`.

The log's "targeting [Ben]" is no way to know it: it says what was aimed at, not where the card is
now.

## Ways to read it

1. **Drop the row (recommended).** A card on a player lies on the board as it does today, without
   `on Ben`. No card of the shipped decks is put on a player. Nothing else changes.
2. **A new field.** For example `"onPlayer": "Ben"` in a picture and one more part of `Shown`,
   copied by `Table.java`. The spec has to name it, and AC-1 and AC-5 have to cover it.
3. **`on` may be a player's name.** That changes the type of `on`, in the view too.

## A second question, so both can be answered at once

Section 4, "Copies": "`now` is there when the card's current type or rules text differs from what is
printed under its current name because it copied something or because it is a prepared spell."

A prepared spell of an Emeritus of Ideation that copied nothing is called Ancestral Recall, and has
the type and text that are printed under that name. By this sentence it has no `now`. Then the page
cannot tell that it is a prepared spell, although the same section says "its line says `prepared
spell`", and AC-3 says "A prepared spell in exile has its own type and text in `now`."

Recommended: every prepared spell in exile has `now`, and the page says `prepared spell` for a card
in exile that has `now`. The other reading: only one whose type or text differs, as Superior
Spider-Man's does, and a plain one has no such words.

## A note that needs no decision

Section 6 points at `Card.getCloneOrigin` for what was copied. At the pinned commit only tokens set
it (`TokenEffectBase`), so it would say nothing for Superior Spider-Man. The clone state keeps the
copied card (`CardCloneStates.getOrigin()`), which is what "if Forge remembers it" can use. A card
that was face down when it was copied needs care, so that no wrong name is given.

## What is needed

The owner's answer to the first question, and yes or no to the recommendation for the second.

## What has been changed

No code and no tests. Only this note. Forge's source at the pinned commit was fetched into
`build/forge`, which is not committed.
