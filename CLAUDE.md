# Notes for Claude Code

Two pilots play Magic in the Forge rules engine on this computer. Read README.md for what it does. This file is what you need to change it safely.

## Map

- `app.py`: browser menu that launches games. `Launcher` checks every value against known lists.
- `play.py`: `Model` (LM Studio, Ollama), `Seat` (one pilot's loop), `one_game`, and the command line.
- `viewer.py`, `viewer.html`: local web page, live view and replays. `Recorder` polls the table and saves `replay.json.gz`.
- `table.py`, `seat.py`, `PILOT.md`: the raw table for Claude agents, one private key per seat.
- `runtime.py`: unpacks `runtime.zip` (Forge classes, jars, card data) into `runtime/`.
- `src/Duel.java`: opens the table, serves each seat over a localhost socket, and answers `spectate` with JSON.
- `src/forge/ai/ClaudeController.java`: a Forge player whose choices come from its seat's channel. `facts()` does the combat math.
- `tools/build_runtime.py`: rebuilds `runtime.zip` from a Forge checkout.

## Rules that matter

- **Hidden information.** A seat may only ever be told public information and its own hand. The viewer shows both hands, except when a person is playing. Keep it that way in logs, `--show` and the live feed.
- **Both servers bind to 127.0.0.1.** `viewer.html` runs under a CSP that pins its script by hash, which `viewer.py` works out at startup. POSTs need the `X-Magic-Table` header.
- **Python standard library only**, 3.9 and up. Shell scripts must run on macOS bash 3.2.
- **After changing Java:** recompile (see README), put the same controller text in `src/forge-changes.patch`, and rebuild `runtime.zip`. A test fails if the patch and the source differ. GPL-3.0 needs them to match.
- Do not commit `runtime/`, `games/`, keys or personal paths.

## Protocol gotchas

- Every prompt has a decision number. A command with an old number is rejected. This exists because pilots used to send "end turn" for a board they had not read.
- `ok` lets the opponent's spell resolve, `pass` passes with an empty stack, `next` goes to combat, `turn` ends the turn.
- You cannot respond to your own spell while it is on top of the stack.
- Menus shown to a model start at 1. Inside `play.py` they start at 0. `Seat.zero` converts.
- A few spells with extra costs are offered but then refused by the engine. The seat stops offering them for that turn.
- Superior Spider-Man can copy another Superior Spider-Man forever if a pilot keeps saying yes, and that overflows the stack.

## Testing

    python3 -m unittest discover tests
    python3 play.py decks/red.txt decks/auras.txt --ada ai --ben ai --no-view

Then play a real game with a local model and read `games/*/decisions-Ada.txt`. It holds every choice, its reason, and every reply that could not be used.

## Where it stands (December 2026)

- Gemma 3 4B connects and plays full games at about 2 seconds a call. It reached 2 life away from beating Forge's AI in a mono-red mirror, and lost because it missed a burn-plus-attack win. `WINCAST` in `facts()` now catches that.
- `mirror-test.command` has not been run with a real model yet, so nobody knows how much the help is worth.

## Ideas, most promising first

1. Run the mirror test with a model around 14B, then again with Gemma.
2. Catch wins that need two burn spells. Only one spell plus the attack is checked today.
3. Let Forge's AI shortlist three moves for the model to choose from.
4. Trim the prompt for small models. They mix up who is who and quote cards that are not in play.
5. Let a person play a seat in the browser.
