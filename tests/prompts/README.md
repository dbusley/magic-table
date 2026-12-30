# Saved prompts

Games replayed through the pilot. Every menu and prompt is committed, so a change to them shows in a diff. They also have to stay the same when the pilot reads the `SeatView` instead of the text (step R of `docs/java-move.md`). Spec 008 has the reasons.

    python3 tools/prompts.py            compare, print a diff, exit 1 if anything differs
    python3 tools/prompts.py --write    write the expected files again

Only write them again for a change whose approved spec changes prompts, menus or help, and show the owner the diff. In any other change a difference is a bug.

## The files

| File | What it is |
| --- | --- |
| `NAME.txt` | A transcript of Ada's seat: `seat1.txt` of one game, copied without changes |
| `NAME.plain.txt` | What the pilot makes of it without help |
| `NAME.help.txt` | The same with help. Only if the transcript has a line `  > facts` |
| `system.txt` | The system message and a line break |

Every `.txt` file is a transcript, except `system.txt` and names that end in `.plain.txt` or `.help.txt`. `made-by-hand.txt` was written by hand, with invented cards, for the kinds of question no saved game has. The others are copies of real games.

`advice.json` is not a transcript, and `tools/prompts.py` does not read it. It holds 50 single decisions with help, taken from 41 games of the evening of 2026-12-24, with only what their prompts are made from. Spec 018 has its format and what it is for.

`several.json` is not a transcript either. It holds 83 single decisions, taken from saved games, with only what their prompts are made from: the two deck lists as the table answered `deck`, the rules text of the cards, and for each decision its board, its last 18 events, its facts, the names seen and shown, and the question. Each has a label that says what is counted for it. Spec 028 has the rules for the labels, and `tools/several.py` reads the file. Like a transcript, it may not hold paths, web addresses or keys.

Nor is `advice.json`. It holds 50 single decisions, taken from saved games with help, with only what their prompts are made from: the deck list of the model's side as the table answered `deck`, the rules text of the other cards, and for each decision its board, its last 18 events, its facts, the names seen and shown, and the question. Each has a label that says what is counted for it. Spec 018 has the rules for the labels, and `tools/advice.py` reads the file. It may not hold paths, web addresses or keys either.

`tools/attacks.py` reads both `several.json` and `advice.json`, and takes the attacks with a clear label from each (spec 033). A change to either file changes what it measures. `tools/steps.py` reads both through `tools/attacks.py` (spec 034).

`walkers.json` has the format of `advice.json`. It holds 30 attacks with a planeswalker on the menu, from games that gave no case to the two other files: 10 where a planeswalker can be killed, 10 where none can, and 10 certain wins. `tools/walkers.py` reads it, and the other two through `tools/attacks.py`. `tools/target_first.py` reads all three through `tools/walkers.py` (spec 057). Spec 050 has the rules for the labels and what it is for.

A transcript holds only what one seat was shown. It may not hold paths, web addresses or keys.

## Replay rules

1. A line that starts with `  > ` is a command, unless it ends in ` (only choice)`. The text up to the next command is what the table answered. The text before the first command is the first question.
2. `deck`, `facts`, `mana`, `view` and `card NAME` are lookups. Everything else is a move. `tap idN for C` belongs to the move right after it, and the pilot gets both answers joined.
3. `card NAME` is answered from anywhere in the file, and a transcript may have such a block added at its end. `facts`, `mana` and `view` are answered only from the decision they were asked in. An empty answer is an answer.
4. The pilot's own loop runs, for a seat called Ada. Only sending to the table and deciding are replaced. Sending is answered from the transcript. Deciding writes down the menu, the automatic answer and the prompt, then returns what the game did.
5. Before decision 1 the plan is empty. After decision N it is `plan N`, because the real plan is not in a transcript.
6. If the game's choice is no longer on the menu, the replay writes that down and still follows the game.

If the pilot asks for something the transcript does not hold, the replay fails and names the decision and the lookup. Nothing is written.

## An expected file

One part for each decision, then a last part. Parts have an empty line between them.

    === 13
    menu:
    1. cast Hired Claw {{R}} => cast Hired Claw {{R}}  id17
    2. end the turn => turn
    asked: yes
    chosen: 2
    prompt:
    Your deck: ...

    === end
    decisions: 13
    helped: 5

Each menu line is the label, then `=>`, then the command. `asked: no, 1` gives the automatic answer, numbered from 1, or `none` for an empty one. There is a prompt only after `asked: yes`. `chosen` is what the game did: numbers from 1 separated by spaces, or `none`. If a choice is not on the menu, it is `not on the menu: COMMAND`.

Files are UTF-8, end lines with `\n`, and end with one line break.
