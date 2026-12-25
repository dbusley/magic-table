# Blocked: 012-clearer-questions

**The sentence.** Section 4, "What the opponent has shown", ends with:

> **If a card is on neither public place, it is not on the opponent's list, whatever else mentions it.**

The same paragraph starts with three places, not two: the opponent's side of the board, the opponent's graveyard, "or on the stack and put there by the opponent".

**The ways to read it.**

- A: all three places count, and the last sentence means "none of these places". AC-6 also names the `STACK` line.
- B: only the board and the graveyard count. A card seen only on the stack stays off the opponent's list.

It matters in `red-lantern 21` and `red-lantern 23`. There the opponent's Countersculpt is on the stack and in neither other place. Under A it is on the opponent's list, under B it is not.

**What is needed.** The owner says which reading is right and corrects the sentence.

**What is already changed.** The spec is built on this branch with reading A, and `make verify` passes. B would need a change to `_shown` in `tools/formats.py` and to `test_owners_hides`.

One review was done. It found no wrong behaviour in the code, and one test gap that is still open: no test fails if the damage amount is read from the card's text and not from the `BURN` line. AC-15 has not been done.
