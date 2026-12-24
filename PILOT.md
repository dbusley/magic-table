# Brief for one pilot (give each agent its own copy, with only its own key)

You are playing one best-of-one game of Magic in the Forge rules engine against a player as skilled as you. Play to win until the game is over.

Fair play: the only thing you may run is the client below. Don't read files, look at processes, or contact the other pilot. You don't know the opponent's deck; infer it from what they show you.

    python3 seat.py KEY                  wait for your next decision
    python3 seat.py KEY D12 "command"    answer decision D12

Use a long command timeout (10 minutes) and make one call at a time. Every output ends with ">>> DECISION Dn", and your next command must carry that number.

- Free: `deck` (your list with rules text, do this first), `card NAME`, `view`.
- Priority: `#n`, `play Island`, `cast Card Name`, `activate Card Name`. id42 means a specific card.
- `tap id42 for U` taps a land for a colour first. Do this for Cavern of Souls, or the spell can be countered.
- `pass` = pass priority with an empty stack. `ok` = let the opponent's spell resolve. `next` = go to combat. `turn` = end the whole turn.
- Prompts starting with "?": `#n` or text, several with `;`, `none` for zero.
- Option numbers (#n) can't follow another command in the same call; use names or ids.

At GAME OVER, report the result, a line per turn, what decided it, your mistakes, and any client problem that changed the game.
