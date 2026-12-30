# ADR 0009: The page works out the chance to win

Date: 2026-12-29
Status: accepted, with spec 072

## Context

The model for win probability is in `training/model.py`, in Python, with packages. The page shows the chance in live games and in replays. Playing without a model must never need Python (ADR 0007), and a page in a person's game must never learn anything from the other hand.

## Decision

Training, testing and exporting stay in Python, as ADR 0007 decides. The page holds the weights and does the sum, because playing without a model must never need Python, and because the page already has only what its viewer may see.

## Consequences

Easier:

- A live game and a replay need no Python, no package and no new file.
- No number can depend on a card that the page was never sent.

Harder:

- A change to `features()` has to be made twice, in `training/model.py` and in `viewer.html`. A test compares the two.
- After a change of the model, `training/export.py` has to run again. `make verify` fails until it has.

We would change our minds if a model needs more than the page can work out, such as a large network.
